# AI Document Analysis Platform - User Guide

A comprehensive, enterprise-grade AI chatbot platform that can be configured for any document analysis use case. Simply update the `training_materials` folder to customize for your domain.

## 🎯 What This Platform Does

Transform your documents into an intelligent, searchable knowledge base with AI-powered analysis:

- **📊 Manufacturing Quotes** (current setup) - Analyze quotes, find similar projects, cost breakdowns
- **⚖️ Legal Documents** - Case analysis, precedent matching, compliance checking
- **🏥 Medical Records** - Patient similarity, treatment analysis, diagnosis patterns
- **💰 Financial Reports** - Transaction analysis, risk assessment, audit support
- **📋 Contract Review** - Terms comparison, risk identification, compliance verification
- **🔬 Research Papers** - Literature review, methodology comparison, citation analysis

## 🚀 Quick Start (30 minutes)

### Prerequisites

1. **AWS Account** with administrative access
2. **AWS CLI** installed and configured
3. **Node.js** (v18+) and **npm**
4. **Python** (3.9+) and **pip**
5. **Docker** running locally
6. **AWS CDK** installed: `npm install -g aws-cdk`

### Step 1: Enable AWS Bedrock Models

**⚠️ CRITICAL: Do this FIRST or deployment will fail**

1. Go to [AWS Bedrock Console](https://console.aws.amazon.com/bedrock/)
2. Navigate to **"Model access"** in the left sidebar
3. Click **"Enable specific models"**
4. Enable these required models:
   - ✅ **Cohere Embed English** (`cohere.embed-english-v3`)
   - ✅ **Amazon Nova Lite** (`amazon.nova-lite-v1:0`)
   - ✅ **Claude 3 Haiku** (`anthropic.claude-3-haiku-20240307-v1:0`)
5. Wait for models to show "Available" status (can take 5-10 minutes)

### Step 2: Clone and Setup

```bash
# Clone the repository
git clone <your-repo-url>
cd ai-document-analysis-platform

# Create Python virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate.bat

# Install dependencies
pip install -r requirements.txt
npm install -g aws-cdk
```

### Step 3: Configure AWS Profile

```bash
# Configure AWS credentials (if not already done)
aws configure --profile your-profile-name
# Enter your AWS Access Key ID, Secret, Region (us-east-1 recommended), and output format (json)

# Verify access
aws sts get-caller-identity --profile your-profile-name
```

### Step 4: Bootstrap CDK (first time only)

```bash
# Bootstrap CDK for your account/region
cdk bootstrap --profile your-profile-name
```

### Step 5: Deploy the Platform

```bash
# Deploy with your AWS profile
./deploy.sh deploy -p your-profile-name -e dev

# This will:
# 1. Deploy ECR repositories
# 2. Build and push container images
# 3. Deploy infrastructure (VPC, Aurora, Lambda, ECS, Bedrock Agent)
# 4. Deploy frontend to S3/CloudFront
# 5. Take 15-20 minutes total
```

### Step 6: Get Your Application URL

After deployment completes, look for output like:
```
✅  PrimerAiPlatformStack

Outputs:
CloudFrontDistributionUrl = https://d1234567890.cloudfront.net
ApiGatewayUrl = https://api123.execute-api.us-east-1.amazonaws.com/prod/
```

**Your chatbot is now live at the CloudFront URL!** 🎉

## 📤 Loading Your Documents

### Upload Documents to S3

1. **Find your bucket name:**
```bash
aws s3 ls | grep knowledge-base
# Look for: knowledge-base-bucket-dev-xxxxx
```

2. **Upload your documents:**
```bash
# Upload individual files
aws s3 cp your-document.pdf s3://your-bucket-name/documents/

# Upload entire folder
aws s3 sync ./your-documents/ s3://your-bucket-name/documents/ --profile your-profile-name
```

3. **Trigger processing:**
```bash
# Get the data loader function name
aws lambda list-functions --profile your-profile-name --query 'Functions[?contains(FunctionName,`data-loader`)].FunctionName'

# Trigger processing for your uploaded files
aws lambda invoke \
  --function-name your-data-loader-function-name \
  --payload '{"bucket": "your-bucket-name", "key": "documents/your-file.pdf"}' \
  --profile your-profile-name \
  response.json
```

### Supported File Types
- **Excel**: `.xlsx`, `.xlsm`, `.xls`
- **PDF**: `.pdf`
- **Word**: `.docx`, `.doc`
- **Text**: `.txt`, `.csv`, `.json`, `.xml`

## 🔧 Customizing for Your Use Case

### Example: Legal Document Analysis

1. **Update Agent Instructions:**
```bash
# Edit the main agent behavior
nano training_materials/agent_instructions/bedrock_agent_instructions.md
```

Change from manufacturing quotes to legal analysis:
```markdown
# Legal Document Analysis Agent Instructions

You are a specialized legal document analysis assistant with access to a comprehensive database of legal documents, cases, and precedents.

## Your Core Purpose
Help legal professionals analyze documents, find similar cases, identify legal risks, and provide precedent analysis.

## Core Functions

### 1. Case Similarity Analysis
When asked to find similar cases:
1. Search using legal issues, facts, and case law
2. Identify comparable precedents and outcomes
3. Highlight relevant legal principles
```

2. **Update API Operations:**
```bash
# Edit the agent configuration
nano training_materials/agent_instructions/bedrock_agent_config.yaml
```

```yaml
agent:
  name: "legal-analysis-agent-v1"  # Changed name
  description: "Agent for legal document analysis and case research"

api_schema:
  paths:
    /findSimilarCases:
      post:
        summary: "Find similar legal cases"
        description: "Search for historically similar cases based on legal issues, facts, and precedents"
        operationId: "findSimilarCases"
        # ... rest of configuration
```

3. **Update Processing Rules:**
```bash
# Edit document processing configuration
nano training_materials/lambda_config/function_operations.yaml
```

```yaml
operations:
  findSimilarCases:
    description: "Find similar legal cases based on facts and legal issues"
    search_fields:
      - "case_facts"
      - "legal_issues"
      - "court_ruling"
    metadata_fields:
      - "case_number"
      - "court"
      - "decision_date"
      - "outcome"
      - "legal_precedents"

data_enrichment:
  legal_case:
    template: "Case {case_number} in {court}: {case_facts}. Court ruled: {outcome}. Legal precedents: {legal_precedents}. Decided on {decision_date}."
    required_fields:
      - "case_number"
      - "court"
      - "outcome"
```

4. **Deploy Updated Configuration:**
```bash
# Deploy with new configuration
./deploy.sh deploy -p your-profile-name -e dev
```

## 🛠️ Advanced Configuration

### Environment Variables

Create `.env` file for custom settings:
```bash
# .env
DEPLOY_ENV=dev
AWS_REGION=us-east-1
EXTERNAL_S3_BUCKET=your-existing-bucket  # Optional: grant access to external bucket
```

### Multiple Environments

```bash
# Deploy to staging
./deploy.sh deploy -p your-profile-name -e staging

# Deploy to production
./deploy.sh deploy -p your-profile-name -e prod
```

### Custom Domain (Optional)

1. **Get your CloudFront distribution ID:**
```bash
aws cloudformation describe-stacks \
  --stack-name PrimerAiPlatformStack \
  --profile your-profile-name \
  --query 'Stacks[0].Outputs[?OutputKey==`CloudFrontDistributionUrl`].OutputValue' \
  --output text
```

2. **Set up custom domain in Route53 and add certificate in ACM**

3. **Update CloudFront distribution with your domain**

## 📊 Monitoring and Maintenance

### View Logs

```bash
# Lambda function logs
aws logs describe-log-groups --profile your-profile-name | grep primer

# View specific log group
aws logs tail /aws/lambda/primer-chatbot-simple-dev --follow --profile your-profile-name

# ECS processing logs
aws logs tail /ecs/primer-ai-platform-batch-processor-dev --follow --profile your-profile-name
```

### Monitor Costs

```bash
# Check AWS costs by service
aws ce get-cost-and-usage \
  --time-period Start=2024-01-01,End=2024-01-31 \
  --granularity MONTHLY \
  --metrics BlendedCost \
  --group-by Type=DIMENSION,Key=SERVICE \
  --profile your-profile-name
```

### Database Access

```bash
# Connect to Aurora database (from EC2 instance with SSM)
aws ssm start-session --target i-1234567890abcdef0 --profile your-profile-name

# Once connected to EC2:
sudo yum install postgresql15
psql -h your-aurora-endpoint -U your-username -d vectors
```

## 🔍 Troubleshooting

### Common Issues

**1. Bedrock Models Not Available**
```bash
# Check model access
aws bedrock list-foundation-models --profile your-profile-name
# Ensure required models are enabled in Bedrock console
```

**2. Deployment Fails with "ActionGroup cannot be deleted"**
```bash
# List and disable existing agents
aws bedrock-agent list-agents --profile your-profile-name
aws bedrock-agent update-agent --agent-id AGENT_ID --agent-status DISABLED --profile your-profile-name
```

**3. Documents Not Processing**
```bash
# Check SQS queue for messages
aws sqs get-queue-attributes \
  --queue-url https://sqs.us-east-1.amazonaws.com/123456789012/primer-batch-processing-dev \
  --attribute-names All \
  --profile your-profile-name

# Check ECS task logs
aws logs tail /ecs/primer-ai-platform-batch-processor-dev --profile your-profile-name
```

**4. Frontend Not Loading**
```bash
# Check CloudFront distribution status
aws cloudfront list-distributions --profile your-profile-name

# Verify S3 bucket contents
aws s3 ls s3://your-frontend-bucket --profile your-profile-name
```

### Performance Optimization

**1. Adjust ECS Resources:**
```python
# In primer_ai_platform/modules/compute_stack_construct.py
cpu=2048,              # Increase for faster processing
memory_limit_mib=8192, # Increase for larger documents
```

**2. Tune Vector Search:**
```yaml
# In training_materials/lambda_config/function_operations.yaml
similarity_threshold: 0.3  # Lower = more results, higher = more precise
max_results: 20           # Increase for more comprehensive results
```

**3. Aurora Scaling:**
- Monitor Aurora ServerlessV2 scaling in AWS Console
- Adjust min/max capacity based on usage patterns

## 🔒 Security Best Practices

### 1. IAM Permissions
- Use least-privilege IAM policies
- Regularly audit permissions with Access Analyzer
- Enable CloudTrail for API auditing

### 2. Network Security
- All resources deployed in private subnets
- No direct internet access to databases
- Use VPC endpoints for AWS services

### 3. Data Protection
- All data encrypted at rest and in transit
- Database credentials stored in AWS Secrets Manager
- Enable backup encryption for Aurora

### 4. Access Control
- Use AWS SSO/IAM Identity Center for user access
- Enable MFA for all administrative accounts
- Regular credential rotation

## 📈 Scaling Guidelines

### Expected Capacity
- **Concurrent Users**: 50-100 (can scale higher)
- **Documents**: Millions (limited by Aurora storage)
- **Document Processing**: 100-1000 documents/hour
- **Query Response Time**: 2-5 seconds average

### Scaling Limits
- **Aurora**: 128TB storage, 8000 IOPS
- **Lambda**: 1000 concurrent executions (adjustable)
- **ECS**: 100 tasks per service (adjustable)
- **CloudFront**: Unlimited global scale

## 💰 Cost Estimation

### Typical Monthly Costs (USD)
- **Aurora Serverless V2**: $50-200 (depends on usage)
- **Lambda**: $10-50 (first 1M requests free)
- **ECS Fargate**: $30-100 (depends on processing volume)
- **Bedrock**: $20-100 (depends on query volume)
- **CloudFront**: $1-10 (depends on traffic)
- **S3**: $5-25 (depends on storage)

**Total Estimated Range: $116-485/month**

### Cost Optimization
- Use Aurora Pause/Resume for dev environments
- Optimize Lambda memory allocation
- Set up CloudWatch billing alerts
- Regular cleanup of old ECS task definitions

## 🤝 Getting Help

### Documentation
- **Platform Overview**: See `docs/platform-overview.md`
- **Configuration Guide**: See `docs/training-materials-guide.md`
- **API Reference**: See `docs/api-reference.md`

### Support Channels
- **Issues**: Open GitHub issues for bugs/feature requests
- **Community**: Join discussions for tips and best practices
- **Professional**: Contact for enterprise support and consulting

### Contributing
1. Fork the repository
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Update documentation for configuration changes
4. Submit pull request with detailed description

---

## 🎉 Success!

Your AI Document Analysis Platform is now ready! Upload your documents and start asking questions like:

- *"Find projects similar to this one"*
- *"What are the typical costs for projects like this?"*
- *"Show me all documents related to [topic]"*
- *"Analyze the cost breakdown of similar projects"*

The platform will intelligently search through your documents and provide comprehensive, cited answers with source references.

**Happy analyzing!** 🚀