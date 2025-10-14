"""
Simple Text-Only Chatbot Lambda (Bedrock Agent + Aurora pgvector).

This Lambda serves TWO purposes:
1. Entry point for API Gateway (user questions) → Invokes Bedrock Agent
2. Action Group executor for Bedrock Agent (tool calls) → Queries Aurora pgvector

Capabilities:
- ✅ Text-only Q&A
- ✅ Semantic search (vector similarity)
- ✅ SQL aggregation (counts, grouping)
- ❌ No PDF processing
- ❌ No media/image handling
- ❌ No session history

For PDF/media capabilities, swap to chatbot_pdf or chatbot_history variants.
"""

import json
import os
import boto3
import hashlib
import re
import time
import yaml
from typing import List, Dict, Any, Optional, Tuple

# AWS clients
bedrock_agent_runtime = boto3.client('bedrock-agent-runtime', region_name=os.getenv('AWS_REGION', 'us-east-1'))
bedrock_runtime = boto3.client('bedrock-runtime', region_name=os.getenv('AWS_REGION', 'us-east-1'))
secrets_client = boto3.client('secretsmanager')
ssm_client = boto3.client('ssm')
dynamodb = boto3.resource('dynamodb')
lambda_client = boto3.client('lambda')

# Configuration
DB_SECRET_ARN = os.getenv('DB_SECRET_ARN', '')
if not DB_SECRET_ARN or DB_SECRET_ARN.startswith('${'):
    print(f"⚠️  DB_SECRET_ARN not configured properly: {DB_SECRET_ARN}")
    DB_SECRET_ARN = None
else:
    print(f"✓ Using DB_SECRET_ARN: {DB_SECRET_ARN[:40]}...")

DB_NAME = os.getenv('DB_NAME', 'vectors')
EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'cohere.embed-english-v3')
LLM_MODEL = os.getenv('LLM_MODEL', 'anthropic.claude-3-haiku-20240307-v1:0')
SUMMARY_MODEL = os.getenv('SUMMARY_MODEL', 'anthropic.claude-3-haiku-20240307-v1:0')
TOP_K = int(os.getenv('TOP_K', '30'))  # Increased from 5 to 30 for better recall
MIN_SIMILARITY = float(os.getenv('MIN_SIMILARITY', '0.3'))

# Training materials configuration
TRAINING_MATERIALS_PATH = '/opt/training_materials'

# Lambda configuration
LAMBDA_CONFIG_PATH = '/opt/lambda_config'
OPERATIONS_CONFIG_FILE = 'function_operations.yaml'

# Cache for operations config
_operations_config = None

def load_base_system_prompt() -> str:
    """Load base system instructions from training materials."""
    filepath = os.path.join(TRAINING_MATERIALS_PATH, 'system_instructions', 'base_system_prompt.md')
    
    if not os.path.exists(filepath):
        raise FileNotFoundError(f"Base system prompt file not found: {filepath}")
    
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception as e:
        raise Exception(f"Error loading base system prompt from {filepath}: {e}")

def load_training_context() -> str:
    """Load context prompts and agent instructions from training materials."""
    try:
        context_parts = []
        
        # Load context prompts
        context_files = [
            'manufacturing_quotes.md',
            'cost_analysis.md', 
            'quote_similarity_matching.md'
        ]
        
        for filename in context_files:
            try:
                filepath = os.path.join(TRAINING_MATERIALS_PATH, 'context_prompts', filename)
                if os.path.exists(filepath):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        content = f.read()
                        context_parts.append(f"## {filename.replace('.md', '').replace('_', ' ').title()}\n{content}")
            except Exception as e:
                print(f"Warning: Could not load {filename}: {e}")
                continue
                
        # Load agent instructions
        agent_files = [
            'manufacturing_quotes_agent.md',
            'cost_analysis_agent.md',
            'quote_similarity_agent.md'
        ]
        
        for filename in agent_files:
            try:
                filepath = os.path.join(TRAINING_MATERIALS_PATH, 'agent_instructions', filename)
                if os.path.exists(filepath):
                    with open(filepath, 'r', encoding='utf-8') as f:
                        content = f.read()
                        context_parts.append(f"## {filename.replace('.md', '').replace('_', ' ').title()}\n{content}")
            except Exception as e:
                print(f"Warning: Could not load {filename}: {e}")
                continue
        
        if context_parts:
            return "\n\n".join(context_parts)
        else:
            return ""
            
    except Exception as e:
        print(f"Error loading training context: {e}")
        return ""


def load_operations_config() -> Dict[str, Any]:
    """Load operations configuration from YAML file."""
    global _operations_config
    
    if _operations_config is not None:
        return _operations_config
    
    # Try enhanced config first, fallback to original
    enhanced_config_path = os.path.join(LAMBDA_CONFIG_PATH, 'enhanced_function_operations.yaml')
    original_config_path = os.path.join(LAMBDA_CONFIG_PATH, OPERATIONS_CONFIG_FILE)
    
    config_file_path = enhanced_config_path if os.path.exists(enhanced_config_path) else original_config_path
    
    try:
        if not os.path.exists(config_file_path):
            print(f"⚠️ Operations config file not found: {config_file_path}")
            # Return default fallback config
            return {
                'operations': {
                    'searchProjects': {'description': 'Default semantic search'},
                    'findSimilarQuotes': {'description': 'Default similarity search'}, 
                    'analyzeQuoteCosts': {'description': 'Default cost analysis'}
                }
            }
        
        with open(config_file_path, 'r', encoding='utf-8') as f:
            _operations_config = yaml.safe_load(f)
            print(f"✓ Loaded operations config from {config_file_path}")
            return _operations_config
            
    except Exception as e:
        print(f"❌ Error loading operations config: {e}")
        # Return default fallback config
        return {
            'operations': {
                'searchProjects': {'description': 'Default semantic search'},
                'findSimilarQuotes': {'description': 'Default similarity search'}, 
                'analyzeQuoteCosts': {'description': 'Default cost analysis'}
            }
        }

# Agent IDs: Read from SSM at runtime (breaks circular dependency)
SSM_AGENT_ID_PARAM = os.getenv('SSM_AGENT_ID_PARAM', '')
SSM_AGENT_ALIAS_ID_PARAM = os.getenv('SSM_AGENT_ALIAS_ID_PARAM', '')
AGENT_ID_CACHE = None
AGENT_ALIAS_ID_CACHE = None

# Hybrid mode configuration
HYBRID_MODE_ENABLED = os.getenv('HYBRID_MODE_ENABLED', 'true').lower() == 'true'
CACHE_ENABLED = os.getenv('CACHE_ENABLED', 'true').lower() == 'true'
CACHE_TTL_SECONDS = int(os.getenv('CACHE_TTL_SECONDS', '3600'))
SESSION_TABLE_NAME = os.getenv('SESSION_TABLE_NAME', 'chat-sessions-dev')

# DynamoDB table (lazy-loaded)
_session_table = None

def get_session_table():
    """Lazy-load DynamoDB table."""
    global _session_table
    if _session_table is None and SESSION_TABLE_NAME:
        try:
            _session_table = dynamodb.Table(SESSION_TABLE_NAME)
        except Exception as e:
            print(f"⚠️  DynamoDB table not available: {e}")
    return _session_table


def get_agent_ids():
    """
    Lazy-load Agent IDs from SSM using parameter names from config.

    This breaks the circular CDK dependency:
    - ComputeStack sets SSM param names in env vars (from config)
    - BedrockStack writes actual Agent IDs to those SSM params
    - Lambda reads Agent IDs from SSM at runtime (first invocation)

    All names are config-driven via configs/app.yaml.
    """
    global AGENT_ID_CACHE, AGENT_ALIAS_ID_CACHE

    # Return cached values
    if AGENT_ID_CACHE and AGENT_ALIAS_ID_CACHE:
        return AGENT_ID_CACHE, AGENT_ALIAS_ID_CACHE

    # Validate config
    if not SSM_AGENT_ID_PARAM or not SSM_AGENT_ALIAS_ID_PARAM:
        print(f"⚠️  SSM parameter names not configured in environment")
        print(f"   SSM_AGENT_ID_PARAM: {SSM_AGENT_ID_PARAM}")
        print(f"   SSM_AGENT_ALIAS_ID_PARAM: {SSM_AGENT_ALIAS_ID_PARAM}")
        return None, None

    try:
        # Read from SSM using config-driven parameter names
        print(f"📡 Reading Agent ID from SSM: {SSM_AGENT_ID_PARAM}")
        response_id = ssm_client.get_parameter(Name=SSM_AGENT_ID_PARAM)

        print(f"📡 Reading Agent Alias ID from SSM: {SSM_AGENT_ALIAS_ID_PARAM}")
        response_alias = ssm_client.get_parameter(Name=SSM_AGENT_ALIAS_ID_PARAM)

        AGENT_ID_CACHE = response_id['Parameter']['Value']
        AGENT_ALIAS_ID_CACHE = response_alias['Parameter']['Value']

        print(f"✓ Loaded Agent ID: {AGENT_ID_CACHE}")
        print(f"✓ Loaded Agent Alias ID: {AGENT_ALIAS_ID_CACHE}")

        return AGENT_ID_CACHE, AGENT_ALIAS_ID_CACHE

    except ssm_client.exceptions.ParameterNotFound as e:
        print(f"⚠️  SSM parameters not found: {e}")
        print(f"   This is expected on first deployment before BedrockStack creates the Agent")
        return None, None

    except Exception as e:
        print(f"❌ Failed to load Agent IDs from SSM: {e}")
        import traceback
        traceback.print_exc()
        return None, None


# Three-Agent System: Agent ID caches
THREE_AGENT_CACHE = {}

def get_specific_agent_ids(agent_type: str):
    """
    Get specific agent IDs for the three-agent system.
    
    Args:
        agent_type: 'document_analysis', 'quote_generation', or 'router'
    
    Returns:
        tuple: (agent_id, agent_alias_id) or (None, None) if not found
    """
    global THREE_AGENT_CACHE
    
    # Return cached values
    if agent_type in THREE_AGENT_CACHE:
        return THREE_AGENT_CACHE[agent_type]
    
    # Get environment from existing SSM path
    environment = 'dev'  # Default
    if SSM_AGENT_ID_PARAM:
        # Extract environment from path like /primer/{environment}/bedrock_agent_id
        path_parts = SSM_AGENT_ID_PARAM.split('/')
        if len(path_parts) >= 3:
            environment = path_parts[2]
    
    try:
        # Construct SSM parameter names for specific agent
        agent_id_param = f"/primer/{environment}/bedrock_agent_id_{agent_type}"
        agent_alias_id_param = f"/primer/{environment}/bedrock_agent_alias_id_{agent_type}"
        
        print(f"📡 Reading {agent_type} agent ID from SSM: {agent_id_param}")
        response_id = ssm_client.get_parameter(Name=agent_id_param)
        agent_id = response_id['Parameter']['Value']
        
        print(f"📡 Reading {agent_type} agent alias ID from SSM: {agent_alias_id_param}")
        response_alias = ssm_client.get_parameter(Name=agent_alias_id_param)
        agent_alias_id = response_alias['Parameter']['Value']
        
        # Cache the result
        THREE_AGENT_CACHE[agent_type] = (agent_id, agent_alias_id)
        
        print(f"✅ {agent_type} agent IDs loaded - Agent: {agent_id}, Alias: {agent_alias_id}")
        return agent_id, agent_alias_id
        
    except Exception as e:
        print(f"❌ Failed to load {agent_type} agent IDs from SSM: {e}")
        THREE_AGENT_CACHE[agent_type] = (None, None)
        return None, None


# ============================================================================
# HYBRID MODE: Query Classification
# ============================================================================

def is_simple_query(query: str) -> bool:
    """
    Classify query as simple (direct search) vs complex (Agent) using configuration.
    """
    query_lower = query.lower().strip()
    
    config = load_operations_config()
    classification_config = config.get('query_classification', {})
    
    # Check simple patterns from config
    simple_patterns = classification_config.get('simple_patterns', [])
    for pattern_config in simple_patterns:
        pattern = pattern_config.get('pattern', '')
        if pattern and re.search(pattern, query_lower):
            print(f"🎯 Classified as SIMPLE query (pattern: {pattern})")
            return True

    # Check complex patterns from config
    complex_patterns = classification_config.get('complex_patterns', [])
    for pattern_config in complex_patterns:
        pattern = pattern_config.get('pattern', '')
        if pattern and re.search(pattern, query_lower):
            print(f"🧠 Classified as COMPLEX query (pattern: {pattern})")
            return False

    # Default: if query is short and specific, treat as simple
    if len(query.split()) <= 15:
        print(f"🎯 Classified as SIMPLE query (short and specific)")
        return True

    print(f"🧠 Classified as COMPLEX query (default)")
    return False


# Database connection (lazy-loaded)
_db_connection = None


def get_db_connection():
    """Get or create database connection."""
    global _db_connection

    if _db_connection is None:
        import psycopg2

        if not DB_SECRET_ARN:
            raise ValueError("DB_SECRET_ARN not configured")

        # Get database credentials from Secrets Manager
        secret_response = secrets_client.get_secret_value(SecretId=DB_SECRET_ARN)
        secret = json.loads(secret_response['SecretString'])

        _db_connection = psycopg2.connect(
            host=secret['host'],
            port=secret.get('port', 5432),
            database=DB_NAME,
            user=secret['username'],
            password=secret['password']
        )

    return _db_connection


def generate_embedding_cohere(text: str) -> List[float]:
    """Generate embedding using Cohere model."""
    response = bedrock_runtime.invoke_model(
        modelId=EMBEDDING_MODEL,
        body=json.dumps({
            "texts": [text],
            "input_type": "search_query",
            "embedding_types": ["float"]
        })
    )

    result = json.loads(response['body'].read())
    return result['embeddings']['float'][0]


def semantic_search(query: str, top_k: int = TOP_K, min_similarity: float = MIN_SIMILARITY, use_hnsw: bool = True) -> List[Dict]:
    """Execute semantic search with HNSW/IVFFlat index optimization."""
    print(f"📊 Generating query embedding (Cohere)...")
    query_embedding = generate_embedding_cohere(query)

    print(f"🔎 Searching Aurora pgvector (top_k={top_k})...")
    conn = get_db_connection()
    cursor = conn.cursor()

    results = []
    similarity_scores = []

    try:
        if use_hnsw:
            # Optimize for HNSW index usage
            cursor.execute("SET enable_seqscan = OFF")
            cursor.execute("SET enable_indexscan = ON")
            print("🚀 Using HNSW index for vector search")
        
        cursor.execute("""
            SELECT
                id,
                text,
                embedding,
                metadata,
                source_bucket,
                source_key,
                file_name,
                file_summary,
                file_type,
                file_size,
                created_at,
                1 - (embedding <=> %s::vector) as similarity
            FROM vectors
            WHERE 1 - (embedding <=> %s::vector) > %s
            ORDER BY embedding <=> %s::vector
            LIMIT %s
        """, (query_embedding, query_embedding, min_similarity, query_embedding, top_k))

        for row in cursor.fetchall():
            doc_id, text, embedding, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at, similarity = row
            similarity_scores.append(similarity)
            
            # Build file reference object
            file_reference = None
            if source_bucket and source_key:
                file_reference = {
                    'bucket': source_bucket,
                    'key': source_key,
                    'name': file_name,
                    'type': file_type,
                    'size': file_size
                }
            
            results.append({
                'id': doc_id,
                'text': text,
                'metadata': metadata,
                'similarity': float(similarity),
                'similarity_score': float(similarity),
                'search_type': 'semantic',
                'file_reference': file_reference,
                'summary': file_summary,
                'created_at': created_at.isoformat() if created_at else None
            })
        
    except Exception as e:
        print(f"⚠️ HNSW search failed, falling back to IVFFlat: {e}")
        cursor.execute("SET enable_seqscan = ON")  # Reset settings
        
        # Retry with same query (will use IVFFlat backup index)
        try:
            cursor.execute("""
                SELECT
                    id,
                    text,
                    embedding,
                    metadata,
                    source_bucket,
                    source_key,
                    file_name,
                    file_summary,
                    file_type,
                    file_size,
                    created_at,
                    1 - (embedding <=> %s::vector) as similarity
                FROM vectors
                WHERE 1 - (embedding <=> %s::vector) > %s
                ORDER BY embedding <=> %s::vector
                LIMIT %s
            """, (query_embedding, query_embedding, min_similarity, query_embedding, top_k))

            for row in cursor.fetchall():
                doc_id, text, embedding, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at, similarity = row
                similarity_scores.append(similarity)
                
                # Build file reference object
                file_reference = None
                if source_bucket and source_key:
                    file_reference = {
                        'bucket': source_bucket,
                        'key': source_key,
                        'name': file_name,
                        'type': file_type,
                        'size': file_size
                    }
                
                results.append({
                    'id': doc_id,
                    'text': text,
                    'metadata': metadata,
                    'similarity': float(similarity),
                    'similarity_score': float(similarity),
                    'search_type': 'semantic_ivfflat',
                    'file_reference': file_reference,
                    'summary': file_summary,
                    'created_at': created_at.isoformat() if created_at else None
                })
                
        except Exception as e2:
            print(f"❌ Both HNSW and IVFFlat failed: {e2}")
            raise e2
    
    finally:
        cursor.close()

    if similarity_scores:
        print(f"Similarity scores: {similarity_scores}")

    print(f"✓ Found {len(results)} relevant documents")
    return results


def full_text_search(query: str, top_k: int = 10) -> List[Dict]:
    """Execute full-text search using GIN index on text field."""
    print(f"📝 Performing full-text search for: '{query}'")
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT
                id,
                text,
                metadata,
                source_bucket,
                source_key,
                file_name,
                file_summary,
                file_type,
                file_size,
                created_at,
                ts_rank(to_tsvector('english', text || ' ' || COALESCE(file_summary, '')), plainto_tsquery('english', %s)) as rank
            FROM vectors
            WHERE to_tsvector('english', text || ' ' || COALESCE(file_summary, '')) @@ plainto_tsquery('english', %s)
            ORDER BY rank DESC
            LIMIT %s
        """, (query, query, top_k))
        
        results = []
        for row in cursor.fetchall():
            doc_id, text, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at, rank = row
            
            # Build file reference object
            file_reference = None
            if source_bucket and source_key:
                file_reference = {
                    'bucket': source_bucket,
                    'key': source_key,
                    'name': file_name,
                    'type': file_type,
                    'size': file_size
                }
            
            results.append({
                'id': doc_id,
                'text': text,
                'metadata': metadata,
                'similarity': float(rank),
                'similarity_score': float(rank),
                'search_type': 'full_text',
                'file_reference': file_reference,
                'summary': file_summary,
                'created_at': created_at.isoformat() if created_at else None
            })
        
        print(f"✓ Found {len(results)} documents via full-text search")
        return results
        
    except Exception as e:
        print(f"❌ Full-text search failed: {e}")
        return []
    finally:
        cursor.close()


def metadata_search(filters: Dict[str, Any], top_k: int = 50) -> List[Dict]:
    """Execute metadata-based queries using GIN index."""
    print(f"🔍 Searching by metadata filters: {filters}")
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        # Build dynamic query based on filters
        conditions = []
        params = []
        
        for key, value in filters.items():
            if isinstance(value, str):
                conditions.append("metadata->>%s = %s")
                params.extend([key, value])
            elif isinstance(value, list):
                # Handle array of values with ANY
                conditions.append("metadata->>%s = ANY(%s)")
                params.extend([key, value])
            elif isinstance(value, dict) and 'contains' in value:
                # Handle substring matching
                conditions.append("metadata->>%s ILIKE %s")
                params.extend([key, f"%{value['contains']}%"])
        
        if not conditions:
            print("⚠️ No valid filters provided")
            return []
        
        where_clause = " AND ".join(conditions)
        
        cursor.execute(f"""
            SELECT id, text, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at, 1.0 as similarity
            FROM vectors
            WHERE {where_clause}
            ORDER BY id
            LIMIT %s
        """, params + [top_k])
        
        results = []
        for row in cursor.fetchall():
            doc_id, text, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at, similarity = row
            
            # Build file reference object
            file_reference = None
            if source_bucket and source_key:
                file_reference = {
                    'bucket': source_bucket,
                    'key': source_key,
                    'name': file_name,
                    'type': file_type,
                    'size': file_size
                }
            
            results.append({
                'id': doc_id,
                'text': text,
                'metadata': metadata,
                'similarity': float(similarity),
                'similarity_score': float(similarity),
                'search_type': 'metadata',
                'file_reference': file_reference,
                'summary': file_summary,
                'created_at': created_at.isoformat() if created_at else None
            })
        
        print(f"✓ Found {len(results)} documents via metadata search")
        return results
        
    except Exception as e:
        print(f"❌ Metadata search failed: {e}")
        return []
    finally:
        cursor.close()


def search_by_file_reference(bucket: str, key: str) -> List[Dict]:
    """Search for documents by their original S3 file reference."""
    print(f"📁 Searching for file: s3://{bucket}/{key}")
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT id, text, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at
            FROM vectors
            WHERE source_bucket = %s AND source_key = %s
            ORDER BY id
        """, (bucket, key))
        
        results = []
        for row in cursor.fetchall():
            doc_id, text, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at = row
            
            file_reference = {
                'bucket': source_bucket,
                'key': source_key,
                'name': file_name,
                'type': file_type,
                'size': file_size
            }
            
            results.append({
                'id': doc_id,
                'text': text,
                'metadata': metadata,
                'similarity': 1.0,
                'similarity_score': 1.0,
                'search_type': 'file_reference',
                'file_reference': file_reference,
                'summary': file_summary,
                'created_at': created_at.isoformat() if created_at else None
            })
        
        print(f"✓ Found {len(results)} documents for file reference")
        return results
        
    except Exception as e:
        print(f"❌ File reference search failed: {e}")
        return []
    finally:
        cursor.close()


def search_by_file_name_pattern(pattern: str, top_k: int = 50) -> List[Dict]:
    """Search for documents by file name pattern."""
    print(f"📄 Searching for files matching pattern: '{pattern}'")
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            SELECT id, text, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at
            FROM vectors
            WHERE file_name ILIKE %s
            ORDER BY file_name
            LIMIT %s
        """, (f'%{pattern}%', top_k))
        
        results = []
        for row in cursor.fetchall():
            doc_id, text, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at = row
            
            file_reference = None
            if source_bucket and source_key:
                file_reference = {
                    'bucket': source_bucket,
                    'key': source_key,
                    'name': file_name,
                    'type': file_type,
                    'size': file_size
                }
            
            results.append({
                'id': doc_id,
                'text': text,
                'metadata': metadata,
                'similarity': 1.0,
                'similarity_score': 1.0,
                'search_type': 'file_name_pattern',
                'file_reference': file_reference,
                'summary': file_summary,
                'created_at': created_at.isoformat() if created_at else None
            })
        
        print(f"✓ Found {len(results)} documents matching file name pattern")
        return results
        
    except Exception as e:
        print(f"❌ File name pattern search failed: {e}")
        return []
    finally:
        cursor.close()


def hybrid_search(query: str, metadata_filters: Dict = None, top_k: int = TOP_K) -> List[Dict]:
    """Combine semantic search, full-text search, and metadata filtering."""
    print(f"🔄 Performing hybrid search for: '{query}'")
    results = []
    
    # Semantic search (primary method)
    try:
        semantic_results = semantic_search(query, top_k//2)
        results.extend(semantic_results)
        print(f"📊 Semantic search contributed {len(semantic_results)} results")
    except Exception as e:
        print(f"⚠️ Semantic search failed: {e}")
    
    # Full-text search (secondary method)
    try:
        fulltext_results = full_text_search(query, top_k//2)
        results.extend(fulltext_results)
        print(f"📝 Full-text search contributed {len(fulltext_results)} results")
    except Exception as e:
        print(f"⚠️ Full-text search failed: {e}")
    
    # Metadata filtering (if provided)
    if metadata_filters:
        try:
            metadata_results = metadata_search(metadata_filters, top_k//4)
            results.extend(metadata_results)
            print(f"🔍 Metadata search contributed {len(metadata_results)} results")
        except Exception as e:
            print(f"⚠️ Metadata search failed: {e}")
    
    # Deduplicate and sort by similarity
    seen_ids = set()
    unique_results = []
    for result in sorted(results, key=lambda x: x['similarity'], reverse=True):
        if result['id'] not in seen_ids:
            unique_results.append(result)
            seen_ids.add(result['id'])
    
    final_results = unique_results[:top_k]
    print(f"✓ Hybrid search returned {len(final_results)} unique documents")
    return final_results


def find_similar_quotes(query: str, similarity_threshold: float = None, max_results: int = None) -> List[Dict]:
    """Find similar manufacturing quotes based on specifications using configuration."""
    print("🔍 Finding similar quotes based on specifications...")
    
    config = load_operations_config()
    operation_config = config.get('operations', {}).get('findSimilarQuotes', {})
    defaults = config.get('defaults', {})
    
    # Use config values with fallbacks
    similarity_threshold = similarity_threshold or operation_config.get('similarity_threshold', defaults.get('similarity_threshold', 0.4))
    max_results = max_results or operation_config.get('max_results', defaults.get('max_results', 10))
    
    # Use semantic search with quote-specific filtering
    results = semantic_search(query, top_k=max_results, min_similarity=similarity_threshold)
    
    # Apply filters from config
    filters = operation_config.get('filters', [])
    filtered_results = []
    
    for result in results:
        metadata = result.get('metadata', {})
        
        # Check all configured filters
        passes_filters = True
        for filter_config in filters:
            field = filter_config.get('field')
            value = filter_config.get('value')
            required = filter_config.get('required', False)
            
            if field and value:
                if metadata.get(field) != value:
                    passes_filters = False
                    break
            elif required and field:
                if not metadata.get(field):
                    passes_filters = False
                    break
        
        if passes_filters:
            filtered_results.append(result)
    
    print(f"✓ Found {len(filtered_results)} similar quotes")
    return filtered_results[:max_results]


def execute_configurable_query(query_config: Dict[str, Any], query_params: Dict[str, Any] = None) -> List[Dict]:
    """Execute a SQL query from configuration with parameter substitution."""
    sql_template = query_config.get('sql', '')
    result_template = query_config.get('result_template', '')
    metadata_mapping = query_config.get('metadata_mapping', {})
    
    if not sql_template:
        return []
    
    config = load_operations_config()
    database_config = config.get('database', {})
    defaults = config.get('defaults', {})
    
    # Prepare parameters for SQL template
    params = {
        'table_name': database_config.get('table_name', 'vectors'),
        'limit': defaults.get('sql_limit', 100),
        **(query_params or {})
    }
    
    # Format SQL with parameters
    try:
        formatted_sql = sql_template.format(**params)
    except KeyError as e:
        print(f"⚠️ Missing parameter for SQL template: {e}")
        return []
    
    conn = get_db_connection()
    cursor = conn.cursor()
    results = []
    
    try:
        cursor.execute(formatted_sql)
        
        for row in cursor.fetchall():
            # Map database columns to result dictionary
            row_dict = {}
            for i, value in enumerate(row):
                # Get column name from cursor description
                column_name = cursor.description[i][0]
                row_dict[column_name] = value
            
            # Format result text using template
            try:
                if result_template:
                    # Format numeric values for currency display
                    formatted_row = {}
                    for key, value in row_dict.items():
                        if isinstance(value, (int, float)) and 'cost' in key.lower():
                            formatted_row[key] = value
                        else:
                            formatted_row[key] = value
                    
                    text = result_template.format(**formatted_row)
                else:
                    text = str(row_dict)
            except (KeyError, ValueError) as e:
                print(f"⚠️ Template formatting error: {e}")
                text = str(row_dict)
            
            # Build metadata from mapping or use all fields
            metadata = {}
            if metadata_mapping:
                for result_key, db_key in metadata_mapping.items():
                    if isinstance(db_key, str) and db_key in row_dict:
                        metadata[result_key] = row_dict[db_key]
                    elif isinstance(db_key, (int, float, str)) and not db_key in row_dict:
                        metadata[result_key] = db_key  # Static value
            else:
                metadata = {k: float(v) if isinstance(v, (int, float)) else v for k, v in row_dict.items()}
            
            results.append({
                'id': f"{metadata.get('type', 'result')}_{hash(text) % 10000}",
                'text': text,
                'metadata': metadata,
                'similarity': 1.0
            })
            
    except Exception as e:
        print(f"❌ SQL execution error: {e}")
        return []
    finally:
        cursor.close()
    
    return results


def analyze_quote_costs(query: str, group_by: str = None) -> List[Dict]:
    """Analyze cost breakdowns from historical quotes using configuration."""
    print("💰 Analyzing quote costs and breakdowns...")
    
    config = load_operations_config()
    operation_config = config.get('operations', {}).get('analyzeQuoteCosts', {})
    queries_config = operation_config.get('queries', {})
    
    query_lower = query.lower()
    results = []
    
    # Determine which analysis to run based on query content and config
    detected_group_by = group_by
    if not detected_group_by:
        group_by_options = operation_config.get('group_by_options', [])
        for option in group_by_options:
            field = option.get('field', '')
            keywords = option.get('keywords', [])
            
            for keyword in keywords:
                if keyword in query_lower:
                    detected_group_by = field
                    break
            if detected_group_by:
                break
    
    # Execute appropriate analysis based on detected grouping
    if detected_group_by == 'customer' and 'customer_analysis' in queries_config:
        print("💰 Running customer cost analysis")
        results.extend(execute_configurable_query(queries_config['customer_analysis']))
        
    elif detected_group_by == 'material_type' and 'material_analysis' in queries_config:
        print("💰 Running material cost analysis")
        results.extend(execute_configurable_query(queries_config['material_analysis']))
        
    elif 'general_summary' in queries_config:
        print("💰 Running general cost summary")
        results.extend(execute_configurable_query(queries_config['general_summary']))
    
    # Fallback to legacy hardcoded queries if config missing
    if not results:
        print("⚠️ Config-driven analysis failed, using legacy implementation")
        results = analyze_quote_costs_legacy(query, group_by)
    
    print(f"✓ Analyzed {len(results)} cost breakdowns")
    return results


def analyze_quote_costs_legacy(query: str, group_by: str = None) -> List[Dict]:
    """Legacy implementation for backward compatibility."""
    query_lower = query.lower()
    conn = get_db_connection()
    cursor = conn.cursor()
    results = []
    
    # Customer analysis
    if 'customer' in query_lower or 'by customer' in query_lower:
        cursor.execute("""
            SELECT
                metadata->>'customer' as customer,
                COUNT(*) as quote_count,
                AVG((metadata->>'total_cost')::numeric) as avg_total_cost,
                SUM((metadata->>'total_cost')::numeric) as total_revenue
            FROM vectors
            WHERE metadata->>'document_type' = 'quote'
              AND metadata->>'customer' IS NOT NULL
              AND metadata->>'total_cost' IS NOT NULL
            GROUP BY metadata->>'customer'
            ORDER BY total_revenue DESC
            LIMIT 50
        """)
        
        for row in cursor.fetchall():
            customer, quote_count, avg_total, total_revenue = row
            text = f"Customer: {customer}\nQuotes: {quote_count}\nAvg Cost: ${avg_total:,.2f}\nTotal Revenue: ${total_revenue:,.2f}"
            results.append({
                'id': f'cost_customer_{customer}',
                'text': text,
                'metadata': {
                    'customer': customer,
                    'quote_count': quote_count,
                    'avg_total_cost': float(avg_total) if avg_total else 0,
                    'total_revenue': float(total_revenue) if total_revenue else 0,
                    'type': 'cost_analysis_customer'
                },
                'similarity': 1.0
            })
    
    cursor.close()
    return results


def search_projects(query: str, document_type: str = None, status: str = None) -> List[Dict]:
    """General semantic search across all project data."""
    print("🔎 Performing general project search...")
    
    config = load_operations_config()
    operation_config = config.get('operations', {}).get('searchProjects', {})
    
    search_fields = operation_config.get('search_fields', ['project_description', 'quote_details', 'customer_requirements'])
    metadata_fields = operation_config.get('metadata_fields', ['document_type', 'project_id', 'quote_number', 'customer'])
    filter_options = operation_config.get('filter_options', {})
    
    # Build metadata filters based on parameters and query
    metadata_filters = {}
    
    if document_type:
        metadata_filters['document_type'] = document_type
    elif any(doc_type in query.lower() for doc_type in ['quote', 'invoice', 'project', 'specification']):
        for doc_type in ['quote', 'invoice', 'project_description', 'technical_specification']:
            if doc_type.replace('_', ' ') in query.lower():
                metadata_filters['document_type'] = doc_type
                break
    
    if status:
        metadata_filters['status'] = status
    elif any(stat in query.lower() for stat in ['active', 'completed', 'cancelled']):
        for stat in ['active', 'completed', 'cancelled']:
            if stat in query.lower():
                metadata_filters['status'] = stat
                break
    
    # Use hybrid search for best results
    if metadata_filters:
        print(f"🔍 Using hybrid search with filters: {metadata_filters}")
        results = hybrid_search(query, metadata_filters, top_k=TOP_K)
    else:
        print("📊 Using semantic search for general project search")
        results = semantic_search(query, top_k=TOP_K)
    
    print(f"✓ Found {len(results)} project documents")
    return results


def aggregate_data(query: str) -> List[Dict]:
    """Execute SQL aggregation queries for both legacy inventory and new quote data using configuration."""
    print("🔢 Using comprehensive aggregation for inventory and quote data...")
    
    config = load_operations_config()
    operation_config = config.get('operations', {}).get('aggregateData', {})
    legacy_inventory = operation_config.get('legacy_inventory', {})
    
    query_lower = query.lower()
    results = []

    # NEW QUOTE FUNCTIONALITY - Use configuration-driven approach
    if any(kw in query_lower for kw in ['customer', 'customers', 'by customer']) and any(kw in query_lower for kw in ['quote', 'cost', 'revenue']):
        print("💰 Running customer quote analysis")
        quote_results = analyze_quote_costs(query, 'customer')
        results.extend(quote_results)

    # NEW QUOTE FUNCTIONALITY - Project status (fallback to direct query for now)
    elif any(kw in query_lower for kw in ['project', 'projects', 'status']) and any(kw in query_lower for kw in ['active', 'completed', 'all projects']):
        print("📈 Running project status analysis")
        try:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute("""
                SELECT
                    metadata->>'status' as status,
                    COUNT(*) as project_count,
                    COUNT(DISTINCT metadata->>'customer') as unique_customers
                FROM vectors
                WHERE metadata->>'document_type' IN ('quote', 'project_description')
                  AND metadata->>'status' IS NOT NULL
                GROUP BY metadata->>'status'
                ORDER BY project_count DESC
            """)
            
            for row in cursor.fetchall():
                status, project_count, unique_customers = row
                text = f"Status: {status}\nProjects: {project_count}\nCustomers: {unique_customers}"
                results.append({
                    'id': f'status_{status}',
                    'text': text,
                    'metadata': {
                        'status': status,
                        'project_count': project_count,
                        'unique_customers': unique_customers,
                        'type': 'status_summary'
                    },
                    'similarity': 1.0
                })
            cursor.close()
            print(f"✓ Added {len(results)} project status summaries")
        except Exception as e:
            print(f"⚠️ Project status analysis failed: {e}")

    # LEGACY INVENTORY FUNCTIONALITY - Multi-location parts
    if 'part' in query_lower and any(kw in query_lower for kw in ['across all', 'all sites', 'all locations', 'every location']):
        if 'multi_location_parts' in legacy_inventory:
            print("📦 Running multi-location parts analysis (config-driven)")
            query_config = legacy_inventory['multi_location_parts']
            parts_results = execute_configurable_query(query_config)
            results.extend(parts_results)
        else:
            print("📦 Running multi-location parts analysis (legacy)")
            # Fallback to hardcoded query
            try:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute("""
                    SELECT
                        metadata->>'part_number' as part_number,
                        COUNT(DISTINCT metadata->>'location') as location_count,
                        STRING_AGG(DISTINCT metadata->>'location', ', ' ORDER BY metadata->>'location') as locations,
                        SUM((metadata->>'qty_available')::numeric) as total_qty
                    FROM vectors
                    WHERE metadata->>'dataset' = 'inventory_on_hand_qty'
                      AND metadata->>'part_number' IS NOT NULL
                      AND metadata->>'location' IS NOT NULL
                      AND metadata->>'qty_available' IS NOT NULL
                    GROUP BY metadata->>'part_number'
                    HAVING COUNT(DISTINCT metadata->>'location') > 1
                    ORDER BY location_count DESC, total_qty DESC
                    LIMIT 50
                """)

                for row in cursor.fetchall():
                    part_number, location_count, locations, total_qty = row
                    text = f"Part: {part_number}\nAvailable at {location_count} locations: {locations}\nTotal quantity: {total_qty}"
                    results.append({
                        'id': f'part_{part_number}',
                        'text': text,
                        'metadata': {
                            'part_number': part_number,
                            'location_count': location_count,
                            'locations': locations,
                            'total_qty': float(total_qty) if total_qty else 0,
                            'type': 'multi_location_part'
                        },
                        'similarity': 1.0
                    })
                cursor.close()
                print(f"✓ Added {len(results)} multi-location parts")
            except Exception as e:
                print(f"⚠️ Legacy parts analysis failed: {e}")

    # LEGACY INVENTORY FUNCTIONALITY - Automotive parts list
    elif 'automotive parts' in query_lower and any(kw in query_lower for kw in ['list', 'show', 'what automotive parts', 'which automotive parts', 'distinct', 'all automotive parts']):
        if 'automotive_parts_list' in legacy_inventory:
            print("🚗 Running automotive parts list (config-driven)")
            query_config = legacy_inventory['automotive_parts_list']
            auto_results = execute_configurable_query(query_config)
            results.extend(auto_results)
        else:
            print("🚗 Running automotive parts list (legacy)")
            # Fallback implementation omitted for brevity
            pass

    # LEGACY INVENTORY FUNCTIONALITY - Location list
    elif 'location' in query_lower and any(kw in query_lower for kw in ['list all', 'show all', 'all locations']):
        if 'location_list' in legacy_inventory:
            print("📍 Running location list (config-driven)")
            query_config = legacy_inventory['location_list']
            location_results = execute_configurable_query(query_config)
            results.extend(location_results)
        else:
            print("📍 Running location list (legacy)")
            # Fallback implementation omitted for brevity
            pass
    print(f"✓ Retrieved {len(results)} aggregated summaries (inventory + quotes)")
    return results


# ============================================================================
# HIERARCHICAL SEARCH SYSTEM WITH SUMMARIES
# ============================================================================

def summary_semantic_search(query: str, top_k: int = 10, min_similarity: float = 0.3) -> List[Dict]:
    """
    Search document summaries for high-level document discovery.
    Uses summary_embedding column for faster document-level search.
    """
    print(f"📋 Performing summary-level semantic search for: {query[:100]}...")
    
    try:
        # Generate embedding for the query
        query_embedding = generate_embedding(query)
        if not query_embedding:
            print("❌ Failed to generate embedding for summary search")
            return []

        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Search using summary embeddings
        cursor.execute("""
            SELECT 
                id,
                file_summary,
                file_name,
                source_bucket,
                source_key,
                file_type,
                file_size,
                metadata,
                1 - (summary_embedding <=> %s::vector) as similarity
            FROM vectors 
            WHERE summary_embedding IS NOT NULL
              AND file_summary IS NOT NULL
              AND 1 - (summary_embedding <=> %s::vector) >= %s
            ORDER BY summary_embedding <=> %s::vector
            LIMIT %s
        """, (query_embedding, query_embedding, min_similarity, query_embedding, top_k))
        
        results = []
        for row in cursor.fetchall():
            doc_id, summary, file_name, bucket, key, file_type, file_size, metadata, similarity = row
            
            results.append({
                'id': f'summary_{doc_id}',
                'text': f"Document: {file_name}\n\nSummary: {summary}",
                'metadata': {
                    'document_id': doc_id,
                    'file_name': file_name,
                    'source_bucket': bucket,
                    'source_key': key,
                    'file_type': file_type,
                    'file_size': file_size,
                    'search_type': 'summary',
                    **(metadata or {})
                },
                'similarity': float(similarity)
            })
        
        cursor.close()
        print(f"✅ Found {len(results)} document summaries")
        return results
        
    except Exception as e:
        print(f"❌ Summary search error: {e}")
        return []


def semantic_search_by_ids(query: str, doc_ids: List[int], top_k: int = 20) -> List[Dict]:
    """
    Detailed content search within specific documents identified by IDs.
    """
    print(f"🔍 Performing detailed search within {len(doc_ids)} documents...")
    
    if not doc_ids:
        return []
    
    try:
        # Generate embedding for the query
        query_embedding = generate_embedding(query)
        if not query_embedding:
            print("❌ Failed to generate embedding for detailed search")
            return []

        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Search within specific documents using their embeddings
        cursor.execute("""
            WITH doc_files AS (
                SELECT DISTINCT source_bucket, source_key, file_name
                FROM vectors 
                WHERE id = ANY(%s)
            )
            SELECT 
                v.id,
                v.text,
                v.metadata,
                v.file_name,
                v.source_bucket,
                v.source_key,
                1 - (v.embedding <=> %s::vector) as similarity
            FROM vectors v
            INNER JOIN doc_files df ON v.source_bucket = df.source_bucket 
                                   AND v.source_key = df.source_key
            WHERE v.embedding IS NOT NULL
              AND 1 - (v.embedding <=> %s::vector) >= %s
            ORDER BY v.embedding <=> %s::vector
            LIMIT %s
        """, (doc_ids, query_embedding, query_embedding, MIN_SIMILARITY, query_embedding, top_k))
        
        results = []
        for row in cursor.fetchall():
            doc_id, text, metadata, file_name, bucket, key, similarity = row
            
            results.append({
                'id': f'detail_{doc_id}',
                'text': text,
                'metadata': {
                    'document_id': doc_id,
                    'file_name': file_name,
                    'source_bucket': bucket,
                    'source_key': key,
                    'search_type': 'detailed',
                    **(metadata or {})
                },
                'similarity': float(similarity)
            })
        
        cursor.close()
        print(f"✅ Found {len(results)} detailed content matches")
        return results
        
    except Exception as e:
        print(f"❌ Detailed search error: {e}")
        return []


def classify_query_type(query: str) -> str:
    """
    Determine if query needs summary-level, detail-level, or hierarchical search.
    """
    query_lower = query.lower()
    
    summary_indicators = [
        "what types of", "overview of", "documents about", "files containing", 
        "summary of", "list of", "what documents", "what files", "show me files",
        "what projects", "documentation available", "types of projects"
    ]
    
    detail_indicators = [
        "specific", "exact", "how to", "step by step", "detailed", 
        "specifications", "procedure", "instructions", "requirements",
        "implementation", "configuration", "settings"
    ]
    
    if any(indicator in query_lower for indicator in summary_indicators):
        return "summary_search"
    elif any(indicator in query_lower for indicator in detail_indicators):
        return "content_search"
    else:
        return "hierarchical_search"


def hierarchical_search(query: str, top_k: int = TOP_K) -> List[Dict]:
    """
    Two-stage hierarchical search: summaries first for document discovery, 
    then detailed content search within discovered documents.
    """
    print(f"🏗️ Performing hierarchical search for: {query[:100]}...")
    
    try:
        # Stage 1: Summary search for document discovery
        print("📋 Stage 1: Document discovery via summaries...")
        summary_results = summary_semantic_search(query, top_k=min(10, top_k // 2))
        
        if summary_results:
            # Extract document IDs from summary results
            doc_ids = [r['metadata']['document_id'] for r in summary_results 
                      if 'document_id' in r['metadata']]
            
            if doc_ids:
                print(f"📄 Stage 2: Detailed search within {len(doc_ids)} documents...")
                # Stage 2: Detailed content search within discovered documents
                detailed_results = semantic_search_by_ids(query, doc_ids, top_k)
                
                if detailed_results:
                    # Combine and deduplicate results, prioritizing detailed content
                    combined_results = detailed_results
                    
                    # Add summary results for documents not covered in detail
                    covered_files = {r['metadata'].get('source_key') for r in detailed_results}
                    for summary_result in summary_results:
                        if summary_result['metadata'].get('source_key') not in covered_files:
                            combined_results.append(summary_result)
                    
                    print(f"✅ Hierarchical search found {len(combined_results)} total results")
                    return combined_results[:top_k]
        
        # Fallback to full content search if summary search didn't work well
        print("🔄 No good summary matches, falling back to full content search...")
        return semantic_search(query, top_k)
        
    except Exception as e:
        print(f"❌ Hierarchical search error: {e}")
        # Final fallback to basic semantic search
        return semantic_search(query, top_k)


def execute_summary_search(parameters: dict) -> dict:
    """
    Action group function for summary-based document discovery.
    """
    query = parameters.get('query', '')
    top_k = int(parameters.get('top_k', 10))
    
    print(f"🎯 Executing summary search for: {query}")
    results = summary_semantic_search(query, top_k)
    
    return {
        'search_type': 'summary_semantic',
        'query': query,
        'results': results,
        'total_found': len(results)
    }


def execute_hierarchical_search(parameters: dict) -> dict:
    """
    Action group function for hierarchical search.
    """
    query = parameters.get('query', '')
    top_k = int(parameters.get('top_k', TOP_K))
    
    print(f"🎯 Executing hierarchical search for: {query}")
    results = hierarchical_search(query, top_k)
    
    return {
        'search_type': 'hierarchical',
        'query': query,
        'results': results,
        'total_found': len(results)
    }


def generate_answer(query: str, context_docs: List[Dict]) -> str:
    """Generate natural language answer using Bedrock LLM with configurable prompts."""
    if not context_docs:
        return "I couldn't find any relevant information to answer your question."

    print("🤖 Generating answer with Bedrock...")

    # Build context from retrieved documents with explicit metadata fields
    context_parts = []
    for i, doc in enumerate(context_docs[:10]):
        metadata = doc.get('metadata', {})

        # Format metadata fields explicitly for better extraction
        metadata_lines = []
        for key, value in metadata.items():
            if value is not None and value != '':
                metadata_lines.append(f"  - {key}: {value}")

        metadata_text = "\n".join(metadata_lines) if metadata_lines else "  (no metadata)"

        context_parts.append(
            f"Document {i+1}:\n"
            f"Text: {doc['text']}\n"
            f"Metadata:\n{metadata_text}"
        )

    context = "\n\n".join(context_parts)

    # Use configurable prompt template
    config = load_operations_config()
    prompt_config = config.get('prompts', {}).get('answer_generation', {})
    
    if prompt_config.get('template'):
        # Use configured prompt template
        numeric_fields = prompt_config.get('numeric_fields', 'costs, delivery times, dates, quote numbers, project IDs')
        prompt = prompt_config['template'].format(
            numeric_fields=numeric_fields,
            context=context,
            query=query
        )
    else:
        # Fallback to hardcoded prompt
        prompt = f"""Based on the following information from the database, answer the user's question.

IMPORTANT: Pay close attention to ALL metadata fields, especially numeric values like costs, delivery times, dates, quote numbers, project IDs, etc.
Extract specific values from the metadata when answering questions about numbers, costs, or project details.

Context:
{context}

Question: {query}

Answer (be specific and include exact values from metadata when available):"""

    response = bedrock_runtime.invoke_model(
        modelId=LLM_MODEL,
        body=json.dumps({
            "messages": [{"role": "user", "content": [{"text": prompt}]}],
            "inferenceConfig": {
                "maxTokens": 1024,
                "temperature": 0.1,
                "topP": 0.9,
            }
        })
    )

    result = json.loads(response['body'].read())
    return result['output']['message']['content'][0]['text'].strip()


# ============================================================================
# DUAL-PURPOSE HANDLERS
# ============================================================================

def handle_user_request(event: dict) -> dict:
    """
    Handle user request from API Gateway.

    HYBRID MODE:
    - Simple queries: Direct pgvector search (<3s)
    - Complex queries: Bedrock Agent orchestration (async if needed)
    """
    print("📥 Handling user request from API Gateway")
    start_time = time.time()

    # Parse request - handle null body
    raw_body = event.get('body')
    if raw_body is None:
        body = {}
    else:
        try:
            body = json.loads(raw_body)
        except (json.JSONDecodeError, TypeError):
            body = {}
    
    prompt = body.get('prompt') or body.get('query')
    session_id = body.get('session_id')

    if not prompt:
        return {
            'statusCode': 400,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type',
                'Access-Control-Allow-Methods': 'OPTIONS,POST',
                'Content-Type': 'application/json'
            },
            'body': json.dumps({'error': 'Missing prompt'})
        }

    # Create new session if none provided
    if not session_id:
        session_id = create_session()
        if not session_id:
            return {
                'statusCode': 500,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Headers': 'Content-Type',
                    'Access-Control-Allow-Methods': 'OPTIONS,POST',
                    'Content-Type': 'application/json'
                },
                'body': json.dumps({'error': 'Failed to create session'})
            }

    # Save user message to session
    save_message(session_id, 'user', prompt)

    # Get conversation history for context
    history = get_session_history(session_id)
    contextual_prompt = build_conversation_context(history[:-1], prompt)  # Exclude current message

    # HYBRID MODE: Classify query and choose optimal search strategy
    if HYBRID_MODE_ENABLED and is_simple_query(prompt):
        print("🚀 Using OPTIMIZED DIRECT SEARCH (bypassing Agent for speed)")
        try:
            # Classify query type and use appropriate search strategy
            query_type = classify_query_type(contextual_prompt)
            print(f"🎯 Query classified as: {query_type}")
            
            if query_type == "summary_search":
                print("📋 Using summary-level search for document discovery")
                results = summary_semantic_search(contextual_prompt, top_k=min(10, TOP_K))
            elif query_type == "hierarchical_search":
                print("🏗️ Using hierarchical search for comprehensive results")
                results = hierarchical_search(contextual_prompt, top_k=TOP_K)
            else:
                print("🔍 Using detailed content search")
                results = semantic_search(contextual_prompt, top_k=TOP_K)

            # Use LLM to generate clean answer from search results
            if results:
                answer = generate_answer(contextual_prompt, results)
                
                # Save assistant response to session
                save_message(session_id, 'assistant', answer, {
                    'mode': 'direct_search',
                    'results_count': len(results)
                })
                
                elapsed = time.time() - start_time
                print(f"✅ Direct search completed in {elapsed:.2f}s")

                return {
                    'statusCode': 200,
                    'headers': {
                        'Access-Control-Allow-Origin': '*',
                        'Access-Control-Allow-Headers': 'Content-Type',
                        'Access-Control-Allow-Methods': 'OPTIONS,POST',
                        'Content-Type': 'application/json'
                    },
                    'body': json.dumps({
                        'text': answer,
                        'session_id': session_id,
                        'mode': 'direct_search',
                        'elapsed_seconds': round(elapsed, 2)
                    })
                }
            else:
                print("⚠️  No results from direct search, falling back to Agent")
        except Exception as e:
            print(f"⚠️  Direct search failed: {e}, falling back to Agent")

    # Complex query or direct search failed → use Three-Agent System
    print("🎭 Using THREE-AGENT ORCHESTRATION (router + specialist agents)")

    try:
        # Build conversation context for routing
        conversation_context = {
            'session_id': session_id,
            'previous_messages': history[-5:] if history else [],  # Last 5 messages for context
        }
        
        # Use three-agent orchestration system
        response = orchestrate_three_agent_request(contextual_prompt, session_id, conversation_context)
        
        # Extract response text and metadata
        answer = response.get('text', 'I apologize, but I was unable to process your request.')
        
        # Save assistant response to session
        save_message(session_id, 'assistant', answer, {
            'mode': 'three_agent_orchestration',
            'response_metadata': {
                'images': response.get('images', []),
                'links': response.get('links', [])
            }
        })
        
        elapsed = time.time() - start_time
        print(f"✅ Three-agent orchestration completed in {elapsed:.2f}s")

        return {
            'statusCode': 200,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type',
                'Access-Control-Allow-Methods': 'OPTIONS,POST',
                'Content-Type': 'application/json'
            },
            'body': json.dumps({
                'text': answer,
                'session_id': session_id,
                'mode': 'three_agent_orchestration',
                'elapsed_seconds': round(elapsed, 2),
                'images': response.get('images', []),
                'links': response.get('links', [])
            })
        }

    except Exception as e:
        print(f"❌ Three-agent orchestration failed: {e}")
        
        # Fallback to hybrid mode if orchestration fails
        try:
            print("🔄 Falling back to hybrid response mode")
            fallback_response = hybrid_response(contextual_prompt)
            answer = fallback_response.get('text', 'I apologize, but I encountered an error processing your request.')
            
            # Save fallback response to session
            save_message(session_id, 'assistant', answer, {
                'mode': 'hybrid_fallback',
                'error': str(e)
            })
            
            return {
                'statusCode': 200,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Headers': 'Content-Type',
                    'Access-Control-Allow-Methods': 'OPTIONS,POST',
                    'Content-Type': 'application/json'
                },
                'body': json.dumps({
                    'text': answer,
                    'session_id': session_id,
                    'mode': 'hybrid_fallback'
                })
            }
        except Exception as fallback_error:
            print(f"❌ Fallback also failed: {fallback_error}")
            return {
                'statusCode': 500,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Headers': 'Content-Type',
                    'Access-Control-Allow-Methods': 'OPTIONS,POST',
                    'Content-Type': 'application/json'
                },
                'body': json.dumps({'error': 'Internal server error'})
            }


def handle_action_group(event: dict) -> dict:
    """Handle Agent Action Group request - Execute database operations."""
    print("📥 Handling Bedrock Agent Action Group request")

    # Get operation from API path
    api_path = event.get('apiPath', '')
    operation = 'semanticSearch'  # default

    if '/findSimilarQuotes' in api_path:
        operation = 'findSimilarQuotes'
    elif '/analyzeQuoteCosts' in api_path:
        operation = 'analyzeQuoteCosts'
    elif '/searchProjects' in api_path:
        operation = 'searchProjects'
    elif '/aggregateData' in api_path:
        operation = 'aggregateData'  # Legacy support
    elif '/semanticSearch' in api_path:
        operation = 'semanticSearch'
    elif '/fullTextSearch' in api_path:
        operation = 'fullTextSearch'
    elif '/metadataSearch' in api_path:
        operation = 'metadataSearch'
    elif '/hybridSearch' in api_path:
        operation = 'hybridSearch'
    elif '/fileReference' in api_path:
        operation = 'fileReference'
    elif '/fileNameSearch' in api_path:
        operation = 'fileNameSearch'
    elif '/summarySearch' in api_path:
        operation = 'summarySearch'
    elif '/hierarchicalSearch' in api_path:
        operation = 'hierarchicalSearch'

    print(f"🔧 Operation: {operation}")

    # Extract parameters
    if event.get('parameters'):
        parameters = {p['name']: p['value'] for p in event.get('parameters', [])}
    elif event.get('requestBody', {}).get('content', {}).get('application/json', {}).get('properties'):
        properties = event['requestBody']['content']['application/json']['properties']
        parameters = {p['name']: p['value'] for p in properties}
    else:
        parameters = {}

    print(f"📋 Extracted parameters: {parameters}")

    query = parameters.get('query')
    if not query:
        return {
            'messageVersion': '1.0',
            'response': {
                'actionGroup': event.get('actionGroup'),
                'apiPath': api_path,
                'httpMethod': event.get('httpMethod'),
                'httpStatusCode': 400,
                'responseBody': {
                    'application/json': {
                        'body': json.dumps({'error': 'Missing query parameter'})
                    }
                }
            }
        }

    print(f"🔍 Query: {query}")

    try:
        # Execute operation
        if operation == 'findSimilarQuotes':
            print(f"🔍 Query type: Find Similar Quotes")
            context_docs = find_similar_quotes(query)
        elif operation == 'analyzeQuoteCosts':
            print(f"💰 Query type: Analyze Quote Costs")
            context_docs = analyze_quote_costs(query)
        elif operation == 'searchProjects':
            print(f"🔎 Query type: Search Projects")
            context_docs = search_projects(query)
        elif operation == 'aggregateData':
            print(f"📊 Query type: Comprehensive Analytics (Inventory + Quotes)")
            # Use comprehensive aggregation covering both legacy inventory and new quote data
            context_docs = aggregate_data(query)
        elif operation == 'fullTextSearch':
            print(f"📝 Query type: Full-Text Search")
            context_docs = full_text_search(query, top_k=TOP_K)
        elif operation == 'metadataSearch':
            print(f"🔍 Query type: Metadata Search")
            # Extract metadata filters from parameters
            metadata_filters = {}
            for key, value in parameters.items():
                if key != 'query' and value:  # Skip empty values and query param
                    metadata_filters[key] = value
            context_docs = metadata_search(metadata_filters, top_k=TOP_K)
        elif operation == 'hybridSearch':
            print(f"🔄 Query type: Hybrid Search")
            # Extract metadata filters from parameters
            metadata_filters = {}
            for key, value in parameters.items():
                if key != 'query' and value:  # Skip empty values and query param
                    metadata_filters[key] = value
            context_docs = hybrid_search(query, metadata_filters, top_k=TOP_K)
        elif operation == 'fileReference':
            print(f"📁 Query type: File Reference Search")
            bucket = parameters.get('bucket', '')
            key = parameters.get('key', '')
            if bucket and key:
                context_docs = search_by_file_reference(bucket, key)
            else:
                context_docs = []
        elif operation == 'fileNameSearch':
            print(f"📄 Query type: File Name Pattern Search")
            pattern = parameters.get('pattern') or query
            context_docs = search_by_file_name_pattern(pattern, top_k=TOP_K)
        elif operation == 'summarySearch':
            print(f"📋 Query type: Summary Search")
            top_k = int(parameters.get('top_k', 10))
            result = execute_summary_search({'query': query, 'top_k': top_k})
            context_docs = result['results']
        elif operation == 'hierarchicalSearch':
            print(f"🏗️ Query type: Hierarchical Search")
            top_k = int(parameters.get('top_k', TOP_K))
            result = execute_hierarchical_search({'query': query, 'top_k': top_k})
            context_docs = result['results']
        else:
            print(f"📊 Query type: Semantic Search (default)")
            # ALWAYS use TOP_K from env var (Agent can't override it)
            context_docs = semantic_search(query, top_k=TOP_K)

        # Return raw results - let the Agent synthesize the answer
        # The Agent (Claude Sonnet) is smart enough to extract metadata and generate answers
        print(f"✅ Returning {len(context_docs)} results to Agent for synthesis")

        return {
            'messageVersion': '1.0',
            'response': {
                'actionGroup': event.get('actionGroup'),
                'apiPath': api_path,
                'httpMethod': event.get('httpMethod'),
                'httpStatusCode': 200,
                'responseBody': {
                    'application/json': {
                        'body': json.dumps({
                            'results': context_docs[:20],  # Return up to 20 results for Agent to analyze
                            'total_results': len(context_docs),
                            'query': query
                        })
                    }
                }
            }
        }

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

        return {
            'messageVersion': '1.0',
            'response': {
                'actionGroup': event.get('actionGroup'),
                'apiPath': api_path,
                'httpMethod': event.get('httpMethod'),
                'httpStatusCode': 500,
                'responseBody': {
                    'application/json': {
                        'body': json.dumps({'error': str(e)})
                    }
                }
            }
        }


# ============================================================================
# MAIN HANDLER - Detects which role to play
# ============================================================================

# Session Management Functions
def create_session(user_id: str = None, title: str = "New Conversation") -> str:
    """Create a new chat session and return session ID."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        query = """
            INSERT INTO chat_sessions (user_id, title) 
            VALUES (%s, %s) 
            RETURNING id
        """
        cursor.execute(query, (user_id, title))
        session_id = cursor.fetchone()[0]
        conn.commit()
        print(f"✓ Created new session: {session_id}")
        return str(session_id)
    except Exception as e:
        print(f"❌ Failed to create session: {e}")
        return None
    finally:
        cursor.close()

def save_message(session_id: str, role: str, content: str, metadata: dict = None):
    """Save a message to the session history."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        query = """
            INSERT INTO chat_messages (session_id, role, content, metadata) 
            VALUES (%s, %s, %s, %s)
        """
        cursor.execute(query, (session_id, role, content, json.dumps(metadata or {})))
        conn.commit()
        print(f"✓ Saved {role} message to session {session_id}")
    except Exception as e:
        print(f"❌ Failed to save message: {e}")
    finally:
        cursor.close()

def get_session_history(session_id: str, limit: int = 20) -> List[Dict]:
    """Get conversation history for a session."""
    if not session_id:
        return []
        
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        query = """
            SELECT role, content, created_at 
            FROM chat_messages 
            WHERE session_id = %s 
            ORDER BY created_at ASC 
            LIMIT %s
        """
        cursor.execute(query, (session_id, limit))
        rows = cursor.fetchall()
        
        history = []
        for role, content, created_at in rows:
            history.append({
                'role': role,
                'content': content,
                'created_at': created_at.isoformat() if created_at else None
            })
        
        print(f"✓ Retrieved {len(history)} messages from session {session_id}")
        return history
    except Exception as e:
        print(f"❌ Failed to get session history: {e}")
        return []
    finally:
        cursor.close()

def build_conversation_context(history: List[Dict], current_prompt: str) -> str:
    """Build conversation context for the AI model."""
    if not history:
        return current_prompt
    
    context_parts = ["Previous conversation:"]
    
    for msg in history[-10:]:  # Last 10 messages for context
        role = "Human" if msg['role'] == 'user' else "Assistant"
        context_parts.append(f"{role}: {msg['content']}")
    
    context_parts.append(f"\nCurrent question: {current_prompt}")
    return "\n".join(context_parts)


def list_sessions(user_id: str = None, limit: int = 50) -> List[Dict]:
    """List chat sessions for a user."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        if user_id:
            query = """
                SELECT id, user_id, title, created_at, updated_at
                FROM chat_sessions 
                WHERE user_id = %s 
                ORDER BY updated_at DESC 
                LIMIT %s
            """
            cursor.execute(query, (user_id, limit))
        else:
            query = """
                SELECT id, user_id, title, created_at, updated_at
                FROM chat_sessions 
                ORDER BY updated_at DESC 
                LIMIT %s
            """
            cursor.execute(query, (limit,))
        
        sessions = []
        for session_id, user_id, title, created_at, updated_at in cursor.fetchall():
            sessions.append({
                'id': str(session_id),
                'user_id': user_id,
                'title': title,
                'created_at': created_at.isoformat() if created_at else None,
                'updated_at': updated_at.isoformat() if updated_at else None
            })
        
        print(f"✓ Retrieved {len(sessions)} sessions")
        return sessions
        
    except Exception as e:
        print(f"❌ Failed to list sessions: {e}")
        return []
    finally:
        cursor.close()


def get_session_messages(session_id: str, limit: int = 100) -> List[Dict]:
    """Get all messages for a specific session."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    try:
        query = """
            SELECT id, role, content, metadata, created_at 
            FROM chat_messages 
            WHERE session_id = %s 
            ORDER BY created_at ASC 
            LIMIT %s
        """
        cursor.execute(query, (session_id, limit))
        
        messages = []
        for msg_id, role, content, metadata, created_at in cursor.fetchall():
            messages.append({
                'id': str(msg_id),
                'role': role,
                'content': content,
                'metadata': json.loads(metadata) if metadata else {},
                'created_at': created_at.isoformat() if created_at else None
            })
        
        print(f"✓ Retrieved {len(messages)} messages for session {session_id}")
        return messages
        
    except Exception as e:
        print(f"❌ Failed to get session messages: {e}")
        return []
    finally:
        cursor.close()


# ============================================================================
# SESSION MANAGEMENT API HANDLERS
# ============================================================================

def handle_create_session(event: dict) -> dict:
    """Handle POST /api/chat/sessions - Create new session."""
    print("📝 Creating new chat session")
    
    try:
        raw_body = event.get('body')
        if raw_body is None:
            body = {}
        else:
            try:
                body = json.loads(raw_body)
            except (json.JSONDecodeError, TypeError):
                body = {}
        
        user_id = body.get('user_id')
        title = body.get('title', 'New Conversation')
        
        session_id = create_session(user_id, title)
        
        if session_id:
            return {
                'statusCode': 201,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Headers': 'Content-Type,Authorization',
                    'Access-Control-Allow-Methods': 'OPTIONS,POST,GET',
                    'Content-Type': 'application/json'
                },
                'body': json.dumps({
                    'session_id': session_id,
                    'user_id': user_id,
                    'title': title,
                    'message': 'Session created successfully'
                })
            }
        else:
            return {
                'statusCode': 500,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Content-Type': 'application/json'
                },
                'body': json.dumps({'error': 'Failed to create session'})
            }
            
    except Exception as e:
        print(f"❌ Error creating session: {e}")
        return {
            'statusCode': 500,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Content-Type': 'application/json'
            },
            'body': json.dumps({'error': 'Internal server error'})
        }


def handle_list_sessions(event: dict) -> dict:
    """Handle GET /api/chat/sessions - List sessions."""
    print("📋 Listing chat sessions")
    
    try:
        query_params = event.get('queryStringParameters') or {}
        user_id = query_params.get('user_id')
        limit = int(query_params.get('limit', 50))
        
        sessions = list_sessions(user_id, limit)
        
        return {
            'statusCode': 200,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type,Authorization',
                'Access-Control-Allow-Methods': 'OPTIONS,POST,GET',
                'Content-Type': 'application/json'
            },
            'body': json.dumps({
                'sessions': sessions,
                'count': len(sessions)
            })
        }
        
    except Exception as e:
        print(f"❌ Error listing sessions: {e}")
        return {
            'statusCode': 500,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Content-Type': 'application/json'
            },
            'body': json.dumps({'error': 'Internal server error'})
        }


def handle_get_session_messages(event: dict) -> dict:
    """Handle GET /api/chat/sessions/{sessionId}/messages - Get session messages."""
    print("💬 Getting session messages")
    
    try:
        path_parameters = event.get('pathParameters') or {}
        session_id = path_parameters.get('sessionId')
        
        if not session_id:
            return {
                'statusCode': 400,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Content-Type': 'application/json'
                },
                'body': json.dumps({'error': 'Missing session ID'})
            }
        
        query_params = event.get('queryStringParameters') or {}
        limit = int(query_params.get('limit', 100))
        
        messages = get_session_messages(session_id, limit)
        
        return {
            'statusCode': 200,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type,Authorization',
                'Access-Control-Allow-Methods': 'OPTIONS,POST,GET',
                'Content-Type': 'application/json'
            },
            'body': json.dumps({
                'session_id': session_id,
                'messages': messages,
                'count': len(messages)
            })
        }
        
    except Exception as e:
        print(f"❌ Error getting session messages: {e}")
        return {
            'statusCode': 500,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Content-Type': 'application/json'
            },
            'body': json.dumps({'error': 'Internal server error'})
        }


# ============================================================================
# THREE-AGENT ORCHESTRATION SYSTEM
# ============================================================================

def route_user_request(user_message: str, conversation_context: dict = None) -> dict:
    """
    Route user request using the request router agent to determine appropriate specialist.
    
    Returns:
        dict: {
            'target_agent': 'document-analysis-agent' or 'quote-generation-agent',
            'confidence': float,
            'reasoning': str,
            'processed_query': str
        }
    """
    print(f"🔀 Routing user request: {user_message[:100]}...")
    
    try:
        # Create routing request using direct LLM call
        routing_prompt = f"""Analyze this user request and route it to the appropriate agent:

User Request: "{user_message}"

Context: {json.dumps(conversation_context) if conversation_context else 'None'}

Determine if this should go to:
1. document-analysis-agent (for information retrieval, document search, historical data)
2. quote-generation-agent (for manufacturing quotes, cost estimates, pricing)

Keywords for quote-generation-agent: quote, cost, price, estimate, how much, manufacturing cost, pricing, tooling cost, margin, profit
Keywords for document-analysis-agent: find, search, show me, documents, projects, history, information, similar projects

Respond with ONLY a JSON object:
{{
    "target_agent": "document-analysis-agent" or "quote-generation-agent",
    "confidence": 0.95,
    "reasoning": "explanation of routing decision",
    "processed_query": "optimized query for target agent"
}}"""

        response = bedrock_runtime.invoke_model(
            modelId=LLM_MODEL,
            body=json.dumps({
                "messages": [{"role": "user", "content": [{"text": routing_prompt}]}],
                "inferenceConfig": {
                    "maxTokens": 512,
                    "temperature": 0.1
                }
            })
        )
        
        response_body = json.loads(response['body'].read())
        routing_decision = response_body['output']['message']['content'][0]['text']
        
        # Parse JSON response
        try:
            # Try to extract JSON from the response (in case it's wrapped in markdown)
            json_match = re.search(r'```json\s*(\{.*?\})\s*```', routing_decision, re.DOTALL)
            if json_match:
                json_text = json_match.group(1)
            else:
                # Try to find JSON object directly
                json_match = re.search(r'\{.*\}', routing_decision, re.DOTALL)
                if json_match:
                    json_text = json_match.group(0)
                else:
                    json_text = routing_decision
            
            routing_result = json.loads(json_text)
            print(f"✓ Routing decision: {routing_result['target_agent']} (confidence: {routing_result['confidence']})")
            return routing_result
        except json.JSONDecodeError:
            print(f"❌ Failed to parse routing decision: {routing_decision}")
            # Fallback logic based on keywords
            if any(keyword in user_message.lower() for keyword in ['quote', 'cost', 'price', 'estimate', 'how much']):
                return {
                    'target_agent': 'quote-generation-agent',
                    'confidence': 0.7,
                    'reasoning': 'Keyword-based routing fallback - detected pricing intent',
                    'processed_query': user_message
                }
            else:
                return {
                    'target_agent': 'document-analysis-agent',
                    'confidence': 0.7,
                    'reasoning': 'Keyword-based routing fallback - default to document analysis',
                    'processed_query': user_message
                }
            
    except Exception as e:
        print(f"❌ Routing failed: {e}")
        # Default to document analysis on error
        return {
            'target_agent': 'document-analysis-agent',
            'confidence': 0.5,
            'reasoning': f'Routing error, defaulting to document analysis: {str(e)}',
            'processed_query': user_message
        }


def orchestrate_three_agent_request(prompt: str, session_id: str, conversation_context: dict = None) -> dict:
    """
    Orchestrate request through three-agent system:
    1. Route request to appropriate agent
    2. Execute specialized agent logic
    3. Return formatted response
    """
    print(f"🎭 Starting three-agent orchestration for session {session_id}")
    
    try:
        # Step 1: Route the request
        routing_result = route_user_request(prompt, conversation_context)
        target_agent = routing_result['target_agent']
        processed_query = routing_result['processed_query']
        
        print(f"🎯 Routed to: {target_agent}")
        
        # Step 2: Execute based on target agent
        if target_agent == 'quote-generation-agent':
            return handle_quote_generation_request(processed_query, session_id)
        else:  # document-analysis-agent (default)
            return handle_document_analysis_request(processed_query, session_id)
            
    except Exception as e:
        print(f"❌ Three-agent orchestration failed: {e}")
        # Fallback to current system
        return handle_document_analysis_request(prompt, session_id)


def handle_quote_generation_request(query: str, session_id: str) -> dict:
    """
    Handle quote generation requests - specialized for manufacturing quotes.
    """
    print(f"💰 Processing quote generation request: {query[:100]}...")
    
    try:
        # Use enhanced prompt for quote generation
        quote_prompt = f"""You are a specialized manufacturing quote generation expert for Primer AI Platform. 

Generate a detailed manufacturing quote based on this request: "{query}"

Provide your response in the following format:

QUOTE ANALYSIS:
- Part description and specifications
- Manufacturing process recommendations
- Material requirements
- Volume considerations

COST BREAKDOWN (CSV format):
Provide a complete CSV table with these columns:
Part Number,Description,Quote #,Plant,Annual Volume,Tooling $,Gauge $,Pc Price (no packaging),Packaging cost,Piece price with packaging,Direct material,Direct Labour,Burden Costs,Total Costs,Margin/ part,Material Type,Press,Tool Process,AVERAGE MARGIN % W/SCRAP

Example line:
BRAKE-001,Brake Caliper Bracket,Q-2024-001,Mexico,50000,75000,2500,3.2500,0.0000,3.2500,1.4500,0.1250,0.4200,2.0450,1.2050,1008/1010 HRPODQ,600 Ton Press 144,1 - Out Prog Die,18.2

SUMMARY:
- Total unit cost: $X.XX per piece
- Tooling investment: $XX,XXX (one-time)
- Lead time: XX weeks
- Key considerations and recommendations

Base your estimates on realistic automotive stamping costs and processes."""

        # Try to use the specific quote generation agent first
        quote_agent_id, quote_agent_alias_id = get_specific_agent_ids('quote_generation')
        
        if quote_agent_id:
            # Use dedicated Quote Generation Agent
            print(f"🔄 Using dedicated Quote Generation Agent: {quote_agent_id}")
            # Use Bedrock Agent directly
            effective_alias_id = quote_agent_alias_id if quote_agent_alias_id else "TSTALIASID"
            agent_response = bedrock_agent_runtime.invoke_agent(
                agentId=quote_agent_id,
                agentAliasId=effective_alias_id,
                sessionId=session_id,
                inputText=quote_prompt
            )
            
            # Stream response
            answer = ""
            for event_chunk in agent_response.get('completion', []):
                if 'chunk' in event_chunk:
                    chunk_data = event_chunk['chunk']
                    if 'bytes' in chunk_data:
                        answer += chunk_data['bytes'].decode('utf-8')
            
            response = {
                'text': answer,
                'images': [],
                'links': []
            }
        else:
            # Fallback to main document analysis agent
            print(f"🔄 Quote agent not available, using main document analysis agent")
            agent_id, agent_alias_id = get_agent_ids()
            if agent_id:
                # Use fallback Bedrock Agent directly
                effective_alias_id = agent_alias_id if agent_alias_id else "TSTALIASID"
                agent_response = bedrock_agent_runtime.invoke_agent(
                    agentId=agent_id,
                    agentAliasId=effective_alias_id,
                    sessionId=session_id,
                    inputText=quote_prompt
                )
                
                # Stream response
                answer = ""
                for event_chunk in agent_response.get('completion', []):
                    if 'chunk' in event_chunk:
                        chunk_data = event_chunk['chunk']
                        if 'bytes' in chunk_data:
                            answer += chunk_data['bytes'].decode('utf-8')
                
                response = {
                    'text': answer,
                    'images': [],
                    'links': []
                }
            else:
                # Fallback to direct LLM call
                response = bedrock_runtime.invoke_model(
                modelId=LLM_MODEL,
                body=json.dumps({
                    "messages": [{"role": "user", "content": [{"text": quote_prompt}]}],
                    "inferenceConfig": {
                        "maxTokens": 2048,
                        "temperature": 0.2
                    }
                })
            )
            
            response_body = json.loads(response['body'].read())
            agent_response = response_body['output']['message']['content'][0]['text']
            
            response = {
                'text': agent_response,
                'images': [],
                'links': []
            }
        
        return response
        
    except Exception as e:
        print(f"❌ Quote generation failed: {e}")
        return {
            'text': f"I apologize, but I encountered an error while generating the quote: {str(e)}. Please try again with more specific part requirements.",
            'images': [],
            'links': []
        }


def handle_document_analysis_request(query: str, session_id: str) -> dict:
    """
    Handle document analysis and information retrieval requests.
    """
    print(f"📄 Processing document analysis request: {query[:100]}...")
    
    try:
        # Use existing document analysis logic (current system)
        agent_id, agent_alias_id = get_agent_ids()
        
        if agent_id:
            # Use current Bedrock Agent system
            # Use current Bedrock Agent system directly
            effective_alias_id = agent_alias_id if agent_alias_id else "TSTALIASID"
            agent_response = bedrock_agent_runtime.invoke_agent(
                agentId=agent_id,
                agentAliasId=effective_alias_id,
                sessionId=session_id,
                inputText=query
            )
            
            # Stream response
            answer = ""
            for event_chunk in agent_response.get('completion', []):
                if 'chunk' in event_chunk:
                    chunk_data = event_chunk['chunk']
                    if 'bytes' in chunk_data:
                        answer += chunk_data['bytes'].decode('utf-8')
            
            return {
                'text': answer,
                'images': [],
                'links': []
            }
        else:
            # Fallback to hybrid mode
            print("🔄 Bedrock Agent not available, using hybrid mode")
            return hybrid_response(query)
            
    except Exception as e:
        print(f"❌ Document analysis failed: {e}")
        return {
            'text': f"I apologize, but I encountered an error while searching for information: {str(e)}. Please try again.",
            'images': [],
            'links': []
        }


def lambda_handler(event, context):
    """
    Unified Lambda handler - detects event source and routes accordingly.

    Three modes:
    1. API Gateway request (user question) → Invoke Agent
    2. Agent Action Group request (tool call) → Execute DB operation  
    3. Session Management API requests → Handle session operations
    """

    # Detect event source
    if event.get('messageVersion') and event.get('agent'):
        # Called BY Agent (Action Group)
        return handle_action_group(event)
    else:
        # Called BY API Gateway - check if it's session management or chat
        path = event.get('path', '')
        method = event.get('httpMethod', '')
        
        # Session Management Routes
        if path == '/api/chat/sessions' and method == 'POST':
            return handle_create_session(event)
        elif path == '/api/chat/sessions' and method == 'GET':
            return handle_list_sessions(event)
        elif path.startswith('/api/chat/sessions/') and path.endswith('/messages') and method == 'GET':
            return handle_get_session_messages(event)
        elif method == 'OPTIONS':
            # Handle CORS preflight requests
            return {
                'statusCode': 200,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Headers': 'Content-Type,Authorization',
                    'Access-Control-Allow-Methods': 'OPTIONS,POST,GET',
                    'Content-Type': 'application/json'
                },
                'body': ''
            }
        else:
            # Default: Chat request
            return handle_user_request(event)
