from constructs import Construct
from aws_cdk import Stack, CfnOutput
from .modules.base_stack_construct import BaseStackConstruct
from .modules.compute_stack_construct import ComputeStackConstruct
from .modules.api_stack_construct import ApiStackConstruct
from .modules.bedrock_stack_construct import BedrockStackConstruct


class PrimerAiPlatformStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)
        
        # Environment configuration
        environment = self.node.try_get_context("environment") or "dev"
        account_id = self.account
        region = self.region
        
        # Get external S3 bucket from context (optional)
        external_s3_bucket = self.node.try_get_context("externalS3Bucket")
        
        # Common tags
        tags = {
            "Environment": environment,
            "Project": "primer-ai-platform",
            "Stack": construct_id
        }
        
        # Create base infrastructure
        self.base_construct = BaseStackConstruct(
            self, "BaseInfrastructure",
            environment=environment,
            account_id=account_id,
            region=region,
            tags=tags
        )
        
        # Create compute resources
        self.compute_construct = ComputeStackConstruct(
            self, "ComputeResources",
            vpc=self.base_construct.vpc,
            aurora_secret_arn=self.base_construct.aurora_secret.secret_arn,
            knowledge_base_bucket_arn=self.base_construct.knowledge_base_bucket.bucket_arn,
            lambda_ecr_repo_uri=self.base_construct.lambda_ecr_repo.repository_uri,
            ecs_batch_processor_ecr_repo_uri=f"{account_id}.dkr.ecr.{region}.amazonaws.com/primer-ai-ecs-batch-processor-{environment}",
            external_s3_bucket=external_s3_bucket,
            environment=environment,
            account_id=account_id,
            region=region,
            tags=tags
        )
        
        # Create Bedrock Agent
        self.bedrock_construct = BedrockStackConstruct(
            self, "BedrockAgent",
            chatbot_lambda_arn=self.compute_construct.chatbot_lambda_arn,
            environment=environment,
            tags=tags
        )
        
        # Create API Gateway and CloudFront
        self.api_construct = ApiStackConstruct(
            self, "ApiGateway",
            frontend_bucket=self.base_construct.frontend_bucket,
            chatbot_lambda_arn=self.compute_construct.chatbot_lambda.function_arn,
            auth_lambda_arn=self.compute_construct.auth_lambda.function_arn,
            auth_authorizer_lambda_arn=self.compute_construct.auth_authorizer_lambda.function_arn,
            origin_access_identity=self.base_construct.origin_access_identity,
            tags=tags
        )
        
        # Set API Gateway permissions on Lambda function
        self.compute_construct.set_api_gateway_permissions(
            self.api_construct.api.rest_api_id
        )
        
        # Export Lambda function names
        CfnOutput(
            self, "ChatbotLambdaFunctionName",
            value=self.compute_construct.chatbot_lambda.function_name,
            description="Chatbot Lambda function name",
            export_name=f"PrimerAiPlatform-{environment}-ChatbotLambdaName"
        )
        
        CfnOutput(
            self, "DataLoadTriggerLambdaFunctionName", 
            value=self.compute_construct.data_load_lambda.function_name,
            description="Data load trigger Lambda function name",
            export_name=f"PrimerAiPlatform-{environment}-DataLoadLambdaName"
        )
        
        CfnOutput(
            self, "AuthLambdaFunctionName",
            value=self.compute_construct.auth_lambda.function_name,
            description="Authentication endpoints Lambda function name",
            export_name=f"PrimerAiPlatform-{environment}-AuthLambdaName"
        )
        
        CfnOutput(
            self, "AuthAuthorizerLambdaFunctionName",
            value=self.compute_construct.auth_authorizer_lambda.function_name,
            description="Authentication authorizer Lambda function name",
            export_name=f"PrimerAiPlatform-{environment}-AuthAuthorizerLambdaName"
        )
        
        CfnOutput(
            self, "SeedUsersLambdaFunctionName",
            value=self.compute_construct.seed_users_lambda.function_name,
            description="Seed users Lambda function name",
            export_name=f"PrimerAiPlatform-{environment}-SeedUsersLambdaName"
        )
        
        # Export ECR repository URIs
        
        CfnOutput(
            self, "LambdaEcrRepositoryUri",
            value=self.base_construct.lambda_ecr_repo.repository_uri,
            description="Lambda ECR repository URI", 
            export_name=f"PrimerAiPlatform-{environment}-LambdaEcrUri"
        )
        
        CfnOutput(
            self, "EcsBatchProcessorRepositoryUri",
            value=f"{account_id}.dkr.ecr.{region}.amazonaws.com/primer-ai-ecs-batch-processor-{environment}",
            description="ECS Batch Processor ECR repository URI",
            export_name=f"PrimerAiPlatform-{environment}-EcsBatchProcessorEcrUri"
        )
        
        # Export frontend bucket name
        CfnOutput(
            self, "FrontendBucketName",
            value=self.base_construct.frontend_bucket.bucket_name,
            description="Frontend S3 bucket name for React app",
            export_name=f"PrimerAiPlatform-{environment}-FrontendBucket"
        )
        
        # Export SQS queue URL
        CfnOutput(
            self, "BatchProcessingQueueUrl",
            value=self.compute_construct.batch_processing_queue.queue_url,
            description="Batch processing SQS queue URL",
            export_name=f"PrimerAiPlatform-{environment}-BatchQueueUrl"
        )
        
        # Export ECS cluster name
        CfnOutput(
            self, "EcsClusterName",
            value=self.compute_construct.ecs_cluster.cluster_name,
            description="ECS cluster name for batch processing",
            export_name=f"PrimerAiPlatform-{environment}-EcsClusterName"
        )
        
        # Export ECS cluster ARN
        CfnOutput(
            self, "EcsClusterArn",
            value=self.compute_construct.ecs_cluster.cluster_arn,
            description="ECS cluster ARN for batch processing",
            export_name=f"PrimerAiPlatform-{environment}-EcsClusterArn"
        )
        
        # Export ECS task definition ARN
        CfnOutput(
            self, "EcsTaskDefinitionArn",
            value=self.compute_construct.ecs_task_definition.task_definition_arn,
            description="ECS task definition ARN for batch processor",
            export_name=f"PrimerAiPlatform-{environment}-EcsTaskDefArn"
        )
        
        # Export Aurora cluster endpoint
        CfnOutput(
            self, "AuroraClusterEndpoint",
            value=self.base_construct.aurora_cluster.cluster_endpoint.hostname,
            description="Aurora PostgreSQL cluster endpoint",
            export_name=f"PrimerAiPlatform-{environment}-AuroraEndpoint"
        )
        
        # Export API Gateway URL
        CfnOutput(
            self, "ApiGatewayUrl",
            value=self.api_construct.api.url,
            description="API Gateway URL for Primer AI Platform",
            export_name=f"PrimerAiPlatform-{environment}-ApiUrl"
        )
        
        # Export CloudFront distribution URL
        CfnOutput(
            self, "CloudFrontDistributionUrl",
            value=f"https://{self.api_construct.distribution.distribution_domain_name}",
            description="CloudFront distribution URL for React frontend",
            export_name=f"PrimerAiPlatform-{environment}-CloudFrontUrl"
        )
        
        # Export Bedrock Agent IDs
        CfnOutput(
            self, "BedrockAgentId",
            value=self.bedrock_construct.agent.attr_agent_id,
            description="Bedrock Agent ID",
            export_name=f"PrimerAiPlatform-{environment}-BedrockAgentId"
        )
        
        CfnOutput(
            self, "BedrockAgentAliasId", 
            value=self.bedrock_construct.agent_alias.attr_agent_alias_id,
            description="Bedrock Agent Alias ID",
            export_name=f"PrimerAiPlatform-{environment}-BedrockAgentAliasId"
        )
