# Platform Overview

## Architecture

The AI Document Analysis Platform is built on AWS using a modern, scalable architecture:

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────────┐
│   React Web     │    │   API Gateway    │    │   AWS Bedrock       │
│   Frontend      │◄───┤   + CloudFront   │◄───┤   Agent             │
│                 │    │                  │    │                     │
└─────────────────┘    └──────────────────┘    └─────────────────────┘
                                │                          │
                                │                          ▼
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────────┐
│   Users         │    │   Lambda         │    │   Document          │
│                 │    │   Functions      │    │   Processing        │
└─────────────────┘    └──────────────────┘    └─────────────────────┘
                                │                          │
                                │                          ▼
                       ┌──────────────────┐    ┌─────────────────────┐
                       │   Aurora         │    │   ECS Fargate       │
                       │   PostgreSQL     │    │   Batch Processing  │
                       │   + pgvector     │    │                     │
                       └──────────────────┘    └─────────────────────┘
```

## Core Components

### 🤖 AI Agent Layer
- **AWS Bedrock Agent**: Orchestrates conversations and function calls
- **Configurable Instructions**: Domain-specific behavior through external files
- **API Schema**: Defines available operations and data structures

### 🔍 Search & Analysis
- **Vector Search**: Semantic document search using embeddings
- **PostgreSQL + pgvector**: High-performance vector database
- **Multiple Search Types**: Similarity matching, cost analysis, aggregations

### 📊 Document Processing Pipeline
- **ECS Fargate**: Scalable batch processing for large documents
- **Lambda Functions**: Real-time processing and API responses
- **SQS Queues**: Reliable message queuing for batch jobs
- **File Support**: Excel, PDF, Word, CSV, JSON, and more

### 🌐 User Interface
- **React Frontend**: Modern, responsive chat interface
- **CloudFront CDN**: Global content delivery
- **API Gateway**: Secure, scalable API endpoints

### 🏗️ Infrastructure
- **AWS CDK**: Infrastructure as code with Python
- **VPC**: Secure networking with private subnets
- **ECR**: Container image registry
- **IAM**: Fine-grained security permissions

## Configuration System

The platform's behavior is controlled through external configuration files:

### Agent Configuration (`training_materials/agent_instructions/`)
- **bedrock_agent_config.yaml**: API operations, agent settings
- **bedrock_agent_instructions.md**: Detailed behavior instructions
- **Version Management**: Automatic agent versioning for updates

### Domain Expertise (`training_materials/system_instructions/`)
- **base_system_prompt.md**: Core domain knowledge and capabilities
- **Specialized Instructions**: Context-specific prompts and examples

### Processing Configuration (`training_materials/lambda_config/`)
- **function_operations.yaml**: Document processing and enrichment rules
- **Field Mappings**: Metadata extraction and search configurations

## Scalability Features

- **Auto-scaling ECS**: Handles variable document processing loads
- **Lambda Concurrency**: Scales to handle multiple simultaneous users
- **Aurora Serverless**: Database scales with demand
- **CloudFront**: Global edge caching for fast response times

## Security

- **VPC Isolation**: All resources in private subnets
- **IAM Least Privilege**: Minimal required permissions
- **Encryption**: Data encrypted at rest and in transit
- **Secret Management**: Database credentials in AWS Secrets Manager

## Monitoring & Observability

- **CloudWatch Logs**: Comprehensive logging across all components
- **ECS Insights**: Container performance monitoring
- **Lambda Metrics**: Function execution tracking
- **Aurora Monitoring**: Database performance insights

## Data Flow

1. **User Query** → React Frontend
2. **API Request** → API Gateway → Lambda
3. **Agent Invocation** → Bedrock Agent processes request
4. **Function Calls** → Agent calls configured operations
5. **Vector Search** → Aurora pgvector database
6. **Result Processing** → Lambda enriches and formats results
7. **Response** → Back through API Gateway to frontend

## Deployment Flexibility

- **Multi-Environment**: Dev, staging, production configurations
- **Region Agnostic**: Deploy in any AWS region
- **Configuration-Driven**: Change behavior without code changes
- **Version Management**: Safe agent updates with automatic versioning