# Training Materials Configuration Guide

The `training_materials` folder is the **control center** for customizing this platform for different use cases. All domain-specific behavior, AI instructions, and processing rules are defined here.

## 📁 Folder Structure

```
training_materials/
├── agent_instructions/              # 🤖 AI Agent Behavior
│   ├── bedrock_agent_config.yaml   # API operations & agent settings  
│   ├── bedrock_agent_instructions.md # Detailed behavior instructions
│   └── README.md                    # Version management guide
├── system_instructions/             # 🧠 Domain Expertise
│   └── base_system_prompt.md       # Core domain knowledge
├── context_prompts/                 # 💬 Conversation Context
│   ├── cost_analysis.md
│   ├── manufacturing_quotes.md
│   └── quote_similarity_matching.md
├── sample_prompts/                  # 📝 Example Interactions
│   ├── cost_analysis_examples.md
│   ├── manufacturing_quotes_examples.md
│   └── quote_similarity_examples.md
└── lambda_config/                   # ⚙️ Processing Pipeline
    └── function_operations.yaml    # Document processing rules
```

## 🤖 Agent Instructions

### `bedrock_agent_config.yaml`
**Controls the AI agent's capabilities and API operations**

```yaml
agent:
  name: "document-analysis-agent-v1"    # ⚠️ Increment version for updates
  description: "Your agent description"
  foundation_model: "anthropic.claude-3-haiku-20240307-v1:0"
  idle_session_ttl_seconds: 1800

api_schema:
  # Define your custom operations here
  paths:
    /findSimilarDocuments:
      # Your operation definition
```

**Key Customization Points:**
- **Agent Name**: Must increment version (v1 → v2) when updating
- **API Operations**: Define what functions the agent can call
- **Request/Response Schemas**: Structure of data exchange

### `bedrock_agent_instructions.md`
**Detailed AI behavior instructions**

This file contains the "personality" and working instructions for your AI agent:

```markdown
# Your Domain Agent Instructions

You are a specialized [YOUR DOMAIN] assistant with access to...

## Your Core Purpose
[Define what the agent should help users accomplish]

## Database Content  
[Describe what data the agent has access to]

## Core Functions
[List the main capabilities]
```

**Customization Areas:**
- **Domain Expertise**: What the agent specializes in
- **Response Style**: How formal/informal, technical level
- **Function Usage**: When to call which operations
- **Quality Standards**: How to evaluate and cite sources

## 🧠 System Instructions

### `base_system_prompt.md`
**Core domain knowledge and expertise**

This defines the agent's deep expertise in your domain:

```markdown
# Your Domain Expert System Instructions

You are an expert [YOUR DOMAIN] assistant specializing in:
- [Key expertise area 1]
- [Key expertise area 2]
- [Key expertise area 3]

## Core Expertise Areas
[Detailed domain knowledge]

## Process Knowledge
[How things work in your domain]
```

## 💬 Context Prompts

Domain-specific conversation templates and context:

- **[domain]_analysis.md**: How to analyze domain-specific data
- **[domain]_operations.md**: Core operations in your field
- **similarity_matching.md**: How to find similar items

## 📝 Sample Prompts

Examples of conversations and interactions:

- **[domain]_examples.md**: Real conversation examples
- Shows expected input/output patterns
- Demonstrates proper agent responses

## ⚙️ Processing Configuration

### `function_operations.yaml`
**Controls document processing and data enrichment**

```yaml
operations:
  findSimilarDocuments:
    description: "Find similar documents based on content"
    search_fields:
      - "document_content"
      - "document_metadata"
    metadata_fields:
      - "document_id"
      - "document_type"
      - "created_date"
    similarity_threshold: 0.4
    max_results: 10

data_enrichment:
  your_document_type:
    template: "Document {doc_id} about {subject}: {content_summary}"
    required_fields:
      - "doc_id" 
      - "subject"
```

**Key Configuration Areas:**
- **Operations**: What functions are available
- **Search Fields**: Which document fields to search
- **Metadata Fields**: What structured data to extract
- **Enrichment Templates**: How to create natural language descriptions

## 🔄 Configuration Workflow

### 1. Define Your Use Case
- What type of documents will you analyze?
- What questions will users ask?
- What operations do they need?

### 2. Update Agent Instructions
- Modify `bedrock_agent_instructions.md` for your domain
- Update `bedrock_agent_config.yaml` with your operations
- **Increment version number** in agent name

### 3. Configure Document Processing
- Update `function_operations.yaml` with your document fields
- Define enrichment templates for your document types
- Set appropriate similarity thresholds

### 4. Add Domain Expertise
- Update `base_system_prompt.md` with your domain knowledge
- Create context prompts for your specific scenarios
- Add sample conversations showing expected behavior

### 5. Deploy and Test
```bash
# Deploy with new configuration
./deploy.sh deploy -p your-profile -e dev

# Test with sample documents
# Iterate on configuration as needed
```

## 📋 Common Use Case Adaptations

### Legal Document Analysis
```yaml
# function_operations.yaml
operations:
  findSimilarCases:
    search_fields: ["case_summary", "legal_issues", "precedents"]
    metadata_fields: ["case_number", "court", "date", "outcome"]
  
  analyzeLegalRisk:
    search_fields: ["risk_factors", "compliance_issues"]
```

### Medical Records Processing  
```yaml
operations:
  findSimilarPatients:
    search_fields: ["symptoms", "diagnosis", "treatment_history"]
    metadata_fields: ["patient_id", "condition", "treatment_outcome"]
```

### Financial Document Review
```yaml
operations:
  findSimilarTransactions:
    search_fields: ["transaction_details", "risk_assessment"]
    metadata_fields: ["amount", "date", "risk_score", "approval_status"]
```

## ⚠️ Important Notes

### Version Management
- **Always increment the agent version** when making changes
- Agent name must be unique: `your-agent-v1` → `your-agent-v2`
- This prevents deployment conflicts with existing agents

### Field Consistency
- Ensure metadata fields in YAML match your actual data
- Use consistent field names across all configuration files
- Test with sample data to verify field mappings

### Performance Tuning
- Adjust `similarity_threshold` based on your data quality
- Set appropriate `max_results` for your use case
- Monitor search performance and adjust as needed

## 🚀 Quick Start Templates

See `docs/use-cases/` for complete configuration examples for different domains.