# Primer AI Platform CDK Constructs

This directory contains CDK constructs converted from the original CloudFormation templates. Each construct represents a logical grouping of AWS resources that were previously defined in separate CDK stacks.

## Resource Analysis Summary

### PrimerAPIStackDev Resources
- **API Gateway REST API** (`AWS::ApiGateway::RestApi`) - chatbot_simple_api
- **API Gateway Deployment** (`AWS::ApiGateway::Deployment`) 
- **API Gateway Stage** (`AWS::ApiGateway::Stage`) - prod stage
- **API Gateway Methods** (`AWS::ApiGateway::Method`) - OPTIONS, GET, POST for / and /chat
- **API Gateway Resource** (`AWS::ApiGateway::Resource`) - /chat resource
- **Lambda Permissions** (`AWS::Lambda::Permission`) - API Gateway invoke permissions
- **CloudFront Distribution** (`AWS::CloudFront::Distribution`) - Frontend distribution
- **Lambda Layer** (`AWS::Lambda::LayerVersion`) - AWS CLI layer for deployment
- **Custom Resources** - CDK bucket deployment
- **IAM Roles and Policies** - For Lambda deployment functions

### PrimerBaseStackDev Resources
- **VPC** (`AWS::EC2::VPC`) - 10.1.0.0/16 CIDR
- **Subnets** (`AWS::EC2::Subnet`) - 2 public, 2 private subnets across 2 AZs
- **Route Tables** (`AWS::EC2::RouteTable`) - For public and private subnets
- **Internet Gateway** (`AWS::EC2::InternetGateway`) - For internet access
- **NAT Gateway** (`AWS::EC2::NatGateway`) - For private subnet outbound access
- **Elastic IP** (`AWS::EC2::EIP`) - For NAT Gateway
- **Security Groups** (`AWS::EC2::SecurityGroup`) - VPC endpoints and Aurora
- **VPC Endpoints** (`AWS::EC2::VPCEndpoint`) - ECR Docker, ECR API, CloudWatch Logs, Secrets Manager, S3
- **S3 Buckets** (`AWS::S3::Bucket`) - Knowledge base and frontend buckets
- **S3 Bucket Policies** (`AWS::S3::BucketPolicy`) - Access policies
- **Aurora PostgreSQL Cluster** (`AWS::RDS::DBCluster`) - primer-ai-platform-pgvector-dev
- **Aurora DB Instances** (`AWS::RDS::DBInstance`) - Writer and Reader instances
- **DB Cluster Parameter Group** (`AWS::RDS::DBClusterParameterGroup`) - Custom parameters
- **DB Subnet Group** (`AWS::RDS::DBSubnetGroup`) - For Aurora placement
- **Secrets Manager Secret** (`AWS::SecretsManager::Secret`) - Aurora credentials
- **Secret Target Attachment** (`AWS::SecretsManager::SecretTargetAttachment`) 
- **DynamoDB Table** (`AWS::DynamoDB::Table`) - chat-sessions table
- **SSM Parameters** (`AWS::SSM::Parameter`) - Configuration parameters
- **CloudFront Origin Access Identity** (`AWS::CloudFront::CloudFrontOriginAccessIdentity`)
- **Custom Resources** - VPC security group restrictions, S3 auto-delete
- **Lambda Functions** - For custom resource providers

### PrimerBedrockStackDev Resources
- **Bedrock Agent** (`AWS::Bedrock::Agent`) - parts-manufacturing-maintenance-agent
- **Bedrock Agent Alias** (`AWS::Bedrock::AgentAlias`) - production alias
- **IAM Role** (`AWS::IAM::Role`) - Agent execution role
- **IAM Policy** (`AWS::IAM::Policy`) - Agent permissions
- **SSM Parameters** (`AWS::SSM::Parameter`) - Agent and alias IDs

### PrimerComputeStackDev Resources
- **KMS Key** (`AWS::KMS::Key`) - Log encryption key
- **Lambda Functions** (`AWS::Lambda::Function`):
  - `primer-ai-platform-lambda-chatbot-simple-dev` - Main chatbot function
  - `primer-pgvector-ingestion-dev` - JSONL ingestion
  - `primer-query-vectors-dev` - Database queries
  - `primer-aurora-admin-dev` - Database administration
  - `primer-parquet-importer-v2-dev` - Parquet batch import
- **IAM Roles** (`AWS::IAM::Role`) - Lambda execution roles
- **IAM Policies** (`AWS::IAM::Policy`) - Lambda permissions
- **Security Groups** (`AWS::EC2::SecurityGroup`) - Lambda VPC security groups
- **CloudWatch Log Groups** (`AWS::Logs::LogGroup`) - Lambda and ECS logging
- **ECS Cluster** (`AWS::ECS::Cluster`) - primer-ai-platform-batch-dev
- **ECS Task Definition** (`AWS::ECS::TaskDefinition`) - parquet-batch-importer
- **IAM Roles** - ECS task execution and task roles

## Construct Files

### `api_stack_construct.py`
**ApiStackConstruct** - Contains API Gateway, CloudFront distribution, and frontend deployment resources.

Key Features:
- REST API with CORS support
- CloudFront CDN for frontend
- S3 bucket deployment automation

### `base_stack_construct.py`
**BaseStackConstruct** - Contains core infrastructure including VPC, databases, and storage.

Key Features:
- VPC with public/private subnets across 2 AZs
- VPC endpoints for AWS services
- Aurora PostgreSQL with pgvector extension
- S3 buckets for data and frontend
- DynamoDB for session management
- SSM parameters for configuration

### `bedrock_stack_construct.py`
**BedrockStackConstruct** - Contains Bedrock AI agent and related resources.

Key Features:
- Bedrock Agent with OpenAPI schema
- Agent alias for production deployment
- IAM roles for agent permissions
- SSM parameters for agent configuration

### `compute_stack_construct.py`
**ComputeStackConstruct** - Contains Lambda functions, ECS cluster, and compute resources.

Key Features:
- Multiple Lambda functions for different workloads
- ECS cluster for batch processing
- KMS encryption for logs
- Comprehensive IAM roles and security groups

## Usage

These constructs can be imported and used in CDK applications:

```python
from modules import ApiStackConstruct, BaseStackConstruct, BedrockStackConstruct, ComputeStackConstruct

# Example usage in a CDK stack
class MyStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, **kwargs):
        super().__init__(scope, construct_id, **kwargs)
        
        # Create base infrastructure
        base = BaseStackConstruct(
            self, "Base",
            environment="dev",
            account_id="123456789012",
            region="us-east-1",
            tags={"Environment": "dev"}
        )
        
        # Create compute resources
        compute = ComputeStackConstruct(
            self, "Compute",
            vpc=base.vpc,
            aurora_secret_arn=base.aurora_secret_arn,
            knowledge_base_bucket_arn=base.knowledge_base_bucket.bucket_arn,
            environment="dev",
            account_id="123456789012", 
            region="us-east-1",
            tags={"Environment": "dev"}
        )
        
        # Create Bedrock agent
        bedrock = BedrockStackConstruct(
            self, "Bedrock",
            chatbot_lambda_arn=compute.chatbot_lambda_arn,
            environment="dev",
            tags={"Environment": "dev"}
        )
        
        # Create API and frontend
        api = ApiStackConstruct(
            self, "API",
            frontend_bucket=base.frontend_bucket,
            chatbot_lambda_arn=compute.chatbot_lambda_arn,
            origin_access_identity=base.origin_access_identity,
            tags={"Environment": "dev"}
        )
```

## Notes

- All constructs include proper tagging support
- IAM roles and policies follow least privilege principles
- Security groups are configured for VPC isolation
- Resources include proper dependencies and cross-references
- KMS encryption is used for sensitive data (logs, secrets)
- Removal policies are set appropriately for each resource type