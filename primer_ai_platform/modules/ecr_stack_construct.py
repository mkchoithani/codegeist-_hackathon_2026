from aws_cdk import (
    Stack,
    aws_ecr as ecr,
    CfnOutput,
    RemovalPolicy,
)
from constructs import Construct
from typing import Dict


class EcrStackConstruct(Construct):
    """
    CDK Construct for ECR Repositories
    
    This construct creates ECR repositories for Lambda container images
    with consistent naming conventions for cross-stack imports.
    """
    
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        environment: str,
        tags: Dict[str, str],
        **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        
        # ECR repository naming convention: primer-ai-platform-lambda-{function-type}-{environment}
        self.chatbot_repo = ecr.Repository(
            self, "ChatbotRepository",
            repository_name=f"primer-ai-platform-lambda-chatbot-simple-{environment}",
            image_scan_on_push=True,
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep last 10 images",
                    max_image_count=10
                )
            ],
            removal_policy=RemovalPolicy.DESTROY
        )
        
        self.data_loader_repo = ecr.Repository(
            self, "DataLoaderRepository", 
            repository_name=f"primer-ai-platform-lambda-data-loader-{environment}",
            image_scan_on_push=True,
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep last 10 images",
                    max_image_count=10
                )
            ],
            removal_policy=RemovalPolicy.DESTROY
        )
        
        self.ecs_batch_processor_repo = ecr.Repository(
            self, "EcsBatchProcessorRepository", 
            repository_name=f"primer-ai-platform-ecs-batch-processor-{environment}",
            image_scan_on_push=True,
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep last 10 images",
                    max_image_count=10
                )
            ],
            removal_policy=RemovalPolicy.DESTROY
        )
        
        self.auth_endpoints_repo = ecr.Repository(
            self, "AuthEndpointsRepository",
            repository_name=f"primer-ai-platform-lambda-auth-endpoints-{environment}",
            image_scan_on_push=True,
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep last 10 images",
                    max_image_count=10
                )
            ],
            removal_policy=RemovalPolicy.DESTROY
        )
        
        self.auth_authorizer_repo = ecr.Repository(
            self, "AuthAuthorizerRepository",
            repository_name=f"primer-ai-platform-lambda-auth-lambda-authorizer-{environment}",
            image_scan_on_push=True,
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep last 10 images",
                    max_image_count=10
                )
            ],
            removal_policy=RemovalPolicy.DESTROY
        )
        
        self.seed_users_repo = ecr.Repository(
            self, "SeedUsersRepository",
            repository_name=f"primer-ai-platform-lambda-seed-users-{environment}",
            image_scan_on_push=True,
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep last 10 images",
                    max_image_count=10
                )
            ],
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Apply tags
        for key, value in tags.items():
            self.chatbot_repo.node.add_metadata(key, value)
            self.data_loader_repo.node.add_metadata(key, value)
            self.ecs_batch_processor_repo.node.add_metadata(key, value)
            self.auth_endpoints_repo.node.add_metadata(key, value)
            self.auth_authorizer_repo.node.add_metadata(key, value)
            self.seed_users_repo.node.add_metadata(key, value)
        
        # Outputs for cross-stack references
        self.chatbot_repo_output = CfnOutput(
            self, "ChatbotRepositoryUri",
            description="ECR Repository URI for Chatbot Lambda",
            value=self.chatbot_repo.repository_uri,
            export_name=f"{environment}:ChatbotRepositoryUri"
        )
        
        self.chatbot_repo_name_output = CfnOutput(
            self, "ChatbotRepositoryName", 
            description="ECR Repository Name for Chatbot Lambda",
            value=self.chatbot_repo.repository_name,
            export_name=f"{environment}:ChatbotRepositoryName"
        )
        
        self.data_loader_repo_output = CfnOutput(
            self, "DataLoaderRepositoryUri",
            description="ECR Repository URI for Data Loader Lambda", 
            value=self.data_loader_repo.repository_uri,
            export_name=f"{environment}:DataLoaderRepositoryUri"
        )
        
        self.data_loader_repo_name_output = CfnOutput(
            self, "DataLoaderRepositoryName",
            description="ECR Repository Name for Data Loader Lambda",
            value=self.data_loader_repo.repository_name, 
            export_name=f"{environment}:DataLoaderRepositoryName"
        )
        
        self.ecs_batch_processor_repo_output = CfnOutput(
            self, "EcsBatchProcessorRepositoryUri",
            description="ECR Repository URI for ECS Batch Processor", 
            value=self.ecs_batch_processor_repo.repository_uri,
            export_name=f"{environment}:EcsBatchProcessorRepositoryUri"
        )
        
        self.ecs_batch_processor_repo_name_output = CfnOutput(
            self, "EcsBatchProcessorRepositoryName",
            description="ECR Repository Name for ECS Batch Processor",
            value=self.ecs_batch_processor_repo.repository_name, 
            export_name=f"{environment}:EcsBatchProcessorRepositoryName"
        )
        
        self.auth_endpoints_repo_output = CfnOutput(
            self, "AuthEndpointsRepositoryUri",
            description="ECR Repository URI for Auth Endpoints Lambda",
            value=self.auth_endpoints_repo.repository_uri,
            export_name=f"{environment}:AuthEndpointsRepositoryUri"
        )
        
        self.auth_endpoints_repo_name_output = CfnOutput(
            self, "AuthEndpointsRepositoryName",
            description="ECR Repository Name for Auth Endpoints Lambda",
            value=self.auth_endpoints_repo.repository_name,
            export_name=f"{environment}:AuthEndpointsRepositoryName"
        )
        
        self.auth_authorizer_repo_output = CfnOutput(
            self, "AuthAuthorizerRepositoryUri",
            description="ECR Repository URI for Auth Authorizer Lambda",
            value=self.auth_authorizer_repo.repository_uri,
            export_name=f"{environment}:AuthAuthorizerRepositoryUri"
        )
        
        self.auth_authorizer_repo_name_output = CfnOutput(
            self, "AuthAuthorizerRepositoryName",
            description="ECR Repository Name for Auth Authorizer Lambda",
            value=self.auth_authorizer_repo.repository_name,
            export_name=f"{environment}:AuthAuthorizerRepositoryName"
        )
        
        self.seed_users_repo_output = CfnOutput(
            self, "SeedUsersRepositoryUri",
            description="ECR Repository URI for Seed Users Lambda",
            value=self.seed_users_repo.repository_uri,
            export_name=f"{environment}:SeedUsersRepositoryUri"
        )
        
        self.seed_users_repo_name_output = CfnOutput(
            self, "SeedUsersRepositoryName",
            description="ECR Repository Name for Seed Users Lambda",
            value=self.seed_users_repo.repository_name,
            export_name=f"{environment}:SeedUsersRepositoryName"
        )