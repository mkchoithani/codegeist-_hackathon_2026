# AI Document Analysis Platform Documentation

## Table of Contents

1. [Platform Overview](./platform-overview.md) - Architecture and capabilities
2. [Quick Start Guide](./quick-start.md) - Get up and running fast
3. [Configuration Guide](./configuration-guide.md) - Customize for your use case
4. [Training Materials Guide](./training-materials-guide.md) - Configure domain-specific behavior
5. [Deployment Guide](./deployment-guide.md) - Production deployment best practices
6. [API Reference](./api-reference.md) - API endpoints and usage
7. [Troubleshooting](./troubleshooting.md) - Common issues and solutions
8. [Use Case Examples](./use-cases/) - Real-world implementation examples

## What is this Platform?

This is a **configurable AI document analysis platform** that can be adapted for multiple use cases:

- 📊 **Manufacturing Quote Analysis** (current configuration)
- ⚖️ **Legal Document Processing**
- 🏥 **Medical Records Analysis** 
- 💰 **Financial Document Review**
- 📋 **Contract Analysis**
- 🔍 **Research Paper Analysis**
- And many more...

## Core Architecture

- **AWS CDK Infrastructure** - Automated deployment and scaling
- **Aurora PostgreSQL + pgvector** - Vector database for semantic search
- **AWS Bedrock Agents** - AI orchestration and natural language processing
- **Lambda + ECS** - Scalable document processing pipeline
- **React Frontend** - User-friendly chat interface
- **CloudFront + API Gateway** - Global content delivery and API management

## Configuration-Driven Design

The entire platform behavior is controlled through the `training_materials` folder:

```
training_materials/
├── agent_instructions/          # AI agent behavior and API schema
├── system_instructions/         # Domain expertise and knowledge
├── context_prompts/            # Conversation context templates
├── sample_prompts/             # Example interactions
└── lambda_config/              # Processing pipeline configuration
```

**Change the training materials → Change the platform behavior**

## Getting Started

1. **[Quick Start](./quick-start.md)** - Deploy with current configuration
2. **[Configuration Guide](./configuration-guide.md)** - Customize for your use case
3. **[Training Materials Guide](./training-materials-guide.md)** - Deep customization

## Support

- 📖 **Documentation**: Comprehensive guides in this docs folder
- 🐛 **Issues**: Report problems and request features
- 💡 **Examples**: Check `docs/use-cases/` for real implementations