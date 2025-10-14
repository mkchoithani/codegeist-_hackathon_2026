from aws_cdk import (
    Stack,
    aws_lambda as _lambda,
    aws_ecs as ecs,
    aws_ec2 as ec2,
    aws_iam as iam,
    aws_logs as logs,
    aws_ssm as ssm,
    aws_sqs as sqs,
    aws_ecr as ecr,
    custom_resources as cr,
    Fn,
    RemovalPolicy,
    Duration,
    Size,
)
import json
from constructs import Construct
from typing import Dict, Any, List

class ComputeStackConstruct(Construct):
    """
    CDK Construct for Compute Resources
    
    This construct creates:
    - Lambda functions for chatbot and data loading
    - SQS queues for batch processing
    - ECS cluster and task definition for batch processing
    - CloudWatch log groups (AWS managed encryption)
    - IAM roles and security groups
    """
    
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        vpc: ec2.Vpc,
        aurora_secret_arn: str,
        knowledge_base_bucket_arn: str,
        lambda_ecr_repo_uri: str,
        ecs_batch_processor_ecr_repo_uri: str,
        environment: str,
        account_id: str,
        region: str,
        tags: Dict[str, str],
        external_s3_bucket: str = None,
        **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        
        
        # Create common Lambda execution role
        lambda_execution_role_policy = iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=[
                "bedrock:InvokeAgent",
                "bedrock:InvokeModel", 
                "bedrock:Retrieve",
                "bedrock:RetrieveAndGenerate"
            ],
            resources=["*"]
        )
        
        db_access_policy = iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=[
                "rds-data:BatchExecuteStatement",
                "rds-data:ExecuteStatement",
                "secretsmanager:GetSecretValue"
            ],
            resources=[
                f"arn:aws:rds:{region}:{account_id}:cluster:*",
                f"arn:aws:secretsmanager:{region}:{account_id}:secret:*"
            ]
        )
        
        ssm_access_policy = iam.PolicyStatement(
            effect=iam.Effect.ALLOW,
            actions=["ssm:GetParameter"],
            resources=[f"arn:aws:ssm:{region}:{account_id}:parameter/primer-ai-platform/{environment}/*"]
        )
        
        # Create Chatbot Simple Lambda
        chatbot_role = iam.Role(
            self, "chatbot_simple/ServiceRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaBasicExecutionRole"),
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaVPCAccessExecutionRole")
            ]
        )
        
        chatbot_role.add_to_policy(lambda_execution_role_policy)
        chatbot_role.add_to_policy(db_access_policy)
        chatbot_role.add_to_policy(ssm_access_policy)
        
        # Add specific SSM parameter access for primer namespace  
        chatbot_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["ssm:GetParameter", "ssm:GetParameters"],
                resources=[f"arn:aws:ssm:{region}:{account_id}:parameter/primer/*"]
            )
        )
        
        # Add Bedrock permissions for agent invocation
        chatbot_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "bedrock:InvokeAgent",
                    "bedrock:InvokeModel",
                    "bedrock:GetAgent",
                    "bedrock:GetAgentAlias",
                    "bedrock:ListAgents",
                    "bedrock:ListAgentAliases"
                ],
                resources=["*"]
            )
        )
        
        chatbot_sg = ec2.SecurityGroup(
            self, "chatbot_simple/SecurityGroup",
            vpc=vpc,
            description="Automatic security group for Lambda Function PrimerComputeStackDevchatbotsimpleD7D78C31",
            allow_all_outbound=True
        )
        
        # Import ECR repository from the ECR stack
        chatbot_repo = ecr.Repository.from_repository_name(
            self, "ImportedChatbotRepo",
            repository_name=f"primer-ai-platform-lambda-chatbot-simple-{environment}"
        )
        
        self.chatbot_lambda = _lambda.DockerImageFunction(
            self, "chatbot_simple",
            function_name=f"primer-ai-platform-lambda-chatbot-simple-{environment}",
            description="Simple text-only chatbot - handles API Gateway requests and Agent Action Group calls",
            code=_lambda.DockerImageCode.from_ecr(chatbot_repo, tag="latest"),
            memory_size=1024,
            timeout=Duration.seconds(300),
            ephemeral_storage_size=Size.mebibytes(512),
            role=chatbot_role,
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            security_groups=[chatbot_sg],
            environment={
                "DEPLOY_ENV": environment,
                "DB_SECRET_ARN": aurora_secret_arn,
                "DB_NAME": "vectors",
                "EMBEDDING_MODEL": "cohere.embed-english-v3",
                "LLM_MODEL": "anthropic.claude-3-haiku-20240307-v1:0",
                "SSM_AGENT_ID_PARAM": f"/primer/{environment}/bedrock_agent_id",
                "SSM_AGENT_ALIAS_ID_PARAM": f"/primer/{environment}/bedrock_agent_alias_id",
                "SESSION_TABLE_NAME": f"chat-sessions-{environment}",
                "HYBRID_MODE_ENABLED": "false",
                "CACHE_ENABLED": "true",
                "CACHE_TTL_SECONDS": "3600",
                "TOP_K": "30",
                "MIN_SIMILARITY": "0.3"
            }
        )
        
        # Create log group for chatbot
        chatbot_log_group = logs.LogGroup(
            self, "chatbot_simpleLogGroup",
            log_group_name=f"/aws/lambda/primer-chatbot-simple-{environment}",
            retention=logs.RetentionDays.ONE_YEAR,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Create SQS Queue for ECS Fargate tasks
        self.batch_processing_queue = sqs.Queue(
            self, "BatchProcessingQueue",
            queue_name=f"primer-batch-processing-{environment}",
            visibility_timeout=Duration.seconds(1800),  # 30 minutes
            retention_period=Duration.days(14),
            encryption=sqs.QueueEncryption.KMS_MANAGED,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Create DLQ for failed messages
        self.batch_processing_dlq = sqs.Queue(
            self, "BatchProcessingDLQ", 
            queue_name=f"primer-batch-processing-dlq-{environment}",
            encryption=sqs.QueueEncryption.KMS_MANAGED,
            removal_policy=RemovalPolicy.DESTROY
        )

        # Create Data Load Trigger Lambda
        data_load_role = iam.Role(
            self, "data_load_trigger/ServiceRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaBasicExecutionRole"),
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaVPCAccessExecutionRole")
            ]
        )
        
        data_load_role.add_to_policy(lambda_execution_role_policy)
        data_load_role.add_to_policy(db_access_policy)
        data_load_role.add_to_policy(ssm_access_policy)
        
        # Add S3 access for data loading
        data_load_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["s3:GetObject", "s3:ListBucket"],
                resources=[
                    knowledge_base_bucket_arn,
                    f"{knowledge_base_bucket_arn}/*"
                ]
            )
        )
        
        # Add SQS permissions for data load lambda to send messages
        data_load_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "sqs:SendMessage",
                    "sqs:GetQueueUrl",
                    "sqs:GetQueueAttributes"
                ],
                resources=[self.batch_processing_queue.queue_arn]
            )
        )
        
        
        # Add IAM PassRole permission for ECS task execution (will be added after ECS roles are created)
        
        # Add external S3 bucket permissions if provided
        if external_s3_bucket:
            external_s3_arn = f"arn:aws:s3:::{external_s3_bucket}"
            data_load_role.add_to_policy(
                iam.PolicyStatement(
                    effect=iam.Effect.ALLOW,
                    actions=[
                        "s3:GetObject",
                        "s3:ListBucket"
                    ],
                    resources=[
                        external_s3_arn,
                        f"{external_s3_arn}/*"
                    ]
                )
            )
        
        data_load_sg = ec2.SecurityGroup(
            self, "data_load_trigger/SecurityGroup",
            vpc=vpc,
            description="Security group for data load trigger Lambda function",
            allow_all_outbound=True
        )
        
        # Create security group for ECS tasks (needed for Lambda environment variables)
        ecs_sg = ec2.SecurityGroup(
            self, "ECSTaskSecurityGroup",
            vpc=vpc,
            description="Security group for ECS batch processing tasks",
            allow_all_outbound=True
        )
        
        # Import ECR repository for data loader
        data_loader_repo = ecr.Repository.from_repository_name(
            self, "ImportedDataLoaderRepo",
            repository_name=f"primer-ai-platform-lambda-data-loader-{environment}"
        )
        
        self.data_load_lambda = _lambda.DockerImageFunction(
            self, "data_load_trigger",
            function_name=f"primer-ai-platform-lambda-data-loader-{environment}",
            description="Trigger data loading processes for knowledge base",
            code=_lambda.DockerImageCode.from_ecr(data_loader_repo, tag="latest"),
            memory_size=2048,
            timeout=Duration.seconds(900),
            ephemeral_storage_size=Size.mebibytes(512),
            role=data_load_role,
            vpc=vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            security_groups=[data_load_sg],
            environment={
                "DB_SECRET_ARN": aurora_secret_arn,
                "DB_NAME": "vectors",
                "EMBEDDING_MODEL": "cohere.embed-english-v3",
                "EMBEDDING_DIMENSION": "1024",
                "INCREMENTAL_MODE": "true",
                "SQS_QUEUE_URL": self.batch_processing_queue.queue_url,
                "ECS_CLUSTER_NAME": f"primer-ai-platform-batch-{environment}",
                "ECS_TASK_DEFINITION": f"primer-ai-platform-batch-processor-{environment}",
                "ECS_SUBNET_IDS": ",".join([subnet.subnet_id for subnet in vpc.private_subnets]),
                "ECS_SECURITY_GROUP_ID": ecs_sg.security_group_id,
                "ECS_TASK_COUNT_DEFAULT": "10",
                "EXTERNAL_S3_BUCKET": external_s3_bucket or ""
            }
        )
        
        # Create log group for data load trigger
        data_load_log_group = logs.LogGroup(
            self, "data_load_triggerLogGroup",
            log_group_name=f"/aws/lambda/primer-data-load-trigger-{environment}",
            retention=logs.RetentionDays.ONE_YEAR,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Authentication Lambda Functions
        
        # Create role for auth lambda functions
        auth_role = iam.Role(
            self, "auth_lambda/ServiceRole",
            assumed_by=iam.ServicePrincipal("lambda.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AWSLambdaBasicExecutionRole")
            ]
        )
        
        # Add DynamoDB permissions for users table
        auth_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "dynamodb:GetItem",
                    "dynamodb:PutItem",
                    "dynamodb:UpdateItem",
                    "dynamodb:Scan",
                    "dynamodb:Query"
                ],
                resources=[f"arn:aws:dynamodb:{region}:{account_id}:table/primer-users-{environment}"]
            )
        )
        
        # Create auth endpoints Lambda
        auth_repo = ecr.Repository.from_repository_name(
            self, "ImportedAuthRepo",
            repository_name=f"primer-ai-platform-lambda-auth-endpoints-{environment}"
        )
        
        self.auth_lambda = _lambda.DockerImageFunction(
            self, "auth_endpoints",
            function_name=f"primer-ai-platform-lambda-auth-endpoints-{environment}",
            description="Authentication endpoints for login/logout/register",
            code=_lambda.DockerImageCode.from_ecr(auth_repo, tag="latest"),
            memory_size=512,
            timeout=Duration.seconds(30),
            role=auth_role,
            environment={
                "JWT_SECRET": "your-secret-key-change-in-production",
                "JWT_EXPIRY_HOURS": "24",
                "USERS_TABLE_NAME": f"primer-users-{environment}"
            }
        )
        
        # Create auth authorizer Lambda
        auth_authorizer_repo = ecr.Repository.from_repository_name(
            self, "ImportedAuthAuthorizerRepo", 
            repository_name=f"primer-ai-platform-lambda-auth-lambda-authorizer-{environment}"
        )
        
        self.auth_authorizer_lambda = _lambda.DockerImageFunction(
            self, "auth_authorizer",
            function_name=f"primer-ai-platform-lambda-auth-authorizer-{environment}",
            description="Lambda authorizer for API Gateway JWT validation",
            code=_lambda.DockerImageCode.from_ecr(auth_authorizer_repo, tag="latest"),
            memory_size=256,
            timeout=Duration.seconds(10),
            role=auth_role,
            environment={
                "JWT_SECRET": "your-secret-key-change-in-production",
                "USERS_TABLE_NAME": f"primer-users-{environment}"
            }
        )
        
        # Create user seeding Lambda
        seed_users_repo = ecr.Repository.from_repository_name(
            self, "ImportedSeedUsersRepo",
            repository_name=f"primer-ai-platform-lambda-seed-users-{environment}"
        )
        
        self.seed_users_lambda = _lambda.DockerImageFunction(
            self, "seed_users",
            function_name=f"primer-ai-platform-lambda-seed-users-{environment}",
            description="Seed users table with default POC users",
            code=_lambda.DockerImageCode.from_ecr(seed_users_repo, tag="latest"),
            memory_size=256,
            timeout=Duration.seconds(30),
            role=auth_role,
            environment={
                "USERS_TABLE_NAME": f"primer-users-{environment}"
            }
        )
        
        # Create log groups for auth lambdas
        auth_log_group = logs.LogGroup(
            self, "auth_endpointsLogGroup",
            log_group_name=f"/aws/lambda/primer-auth-endpoints-{environment}",
            retention=logs.RetentionDays.ONE_YEAR,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        auth_authorizer_log_group = logs.LogGroup(
            self, "auth_authorizerLogGroup",
            log_group_name=f"/aws/lambda/primer-auth-authorizer-{environment}",
            retention=logs.RetentionDays.ONE_YEAR,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        seed_users_log_group = logs.LogGroup(
            self, "seed_usersLogGroup",
            log_group_name=f"/aws/lambda/primer-seed-users-{environment}",
            retention=logs.RetentionDays.ONE_YEAR,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Create ECS Cluster
        self.ecs_cluster = ecs.Cluster(
            self, "ECSClusterbatch_processing",
            cluster_name=f"primer-ai-platform-batch-{environment}",
            vpc=vpc,
            container_insights=True
        )
        
        # Create ECS Task Definition
        ecs_execution_role = iam.Role(
            self, "ECSTaskDefparquet_batch_importerExecutionRole",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("service-role/AmazonECSTaskExecutionRolePolicy")
            ]
        )
        
        # Add ECR permissions for execution role
        ecs_execution_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "ecr:BatchCheckLayerAvailability",
                    "ecr:BatchGetImage", 
                    "ecr:GetDownloadUrlForLayer"
                ],
                resources=[f"arn:aws:ecr:{region}:{account_id}:repository/cdk-hnb659fds-container-assets-{account_id}-{region}"]
            )
        )
        
        ecs_execution_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["ecr:GetAuthorizationToken"],
                resources=["*"]
            )
        )
        
        ecs_task_role = iam.Role(
            self, "ECSTaskDefparquet_batch_importerTaskRole",
            assumed_by=iam.ServicePrincipal("ecs-tasks.amazonaws.com")
        )
        
        # Add permissions for task role
        ecs_task_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["s3:GetObject", "s3:ListBucket"],
                resources=["arn:aws:s3:::*"]
            )
        )
        
        ecs_task_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "bedrock:InvokeModel",
                    "bedrock:InvokeModelWithResponseStream"
                ],
                resources=["*"]
            )
        )
        
        ecs_task_role.add_to_policy(db_access_policy)
        ecs_task_role.add_to_policy(ssm_access_policy)
        
        # Add SQS permissions for ECS task
        ecs_task_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "sqs:ReceiveMessage",
                    "sqs:DeleteMessage", 
                    "sqs:GetQueueAttributes",
                    "sqs:GetQueueUrl"
                ],
                resources=[
                    self.batch_processing_queue.queue_arn,
                    self.batch_processing_dlq.queue_arn
                ]
            )
        )
        
        # Add external S3 bucket permissions to ECS task if provided
        if external_s3_bucket:
            external_s3_arn = f"arn:aws:s3:::{external_s3_bucket}"
            ecs_task_role.add_to_policy(
                iam.PolicyStatement(
                    effect=iam.Effect.ALLOW,
                    actions=[
                        "s3:GetObject",
                        "s3:ListBucket"
                    ],
                    resources=[
                        external_s3_arn,
                        f"{external_s3_arn}/*"
                    ]
                )
            )
        
        # Create log group for ECS
        ecs_log_group = logs.LogGroup(
            self, "ECSTaskDefparquet_batch_importerLogGroup",
            log_group_name=f"/ecs/primer-ai-platform-batch-processor-{environment}",
            retention=logs.RetentionDays.ONE_YEAR,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Grant log permissions to execution role
        ecs_log_group.grant_write(ecs_execution_role)
        
        # Add IAM PassRole permission to data load lambda for ECS task execution
        data_load_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=["iam:PassRole"],
                resources=[
                    ecs_execution_role.role_arn,
                    ecs_task_role.role_arn
                ]
            )
        )
        
        
        self.ecs_task_definition = ecs.FargateTaskDefinition(
            self, "ECSTaskDefparquet_batch_importer",
            family=f"primer-ai-platform-batch-processor-{environment}",
            cpu=1024,
            memory_limit_mib=4096,
            execution_role=ecs_execution_role,
            task_role=ecs_task_role
        )
        
        container = self.ecs_task_definition.add_container(
            "Container",
            image=ecs.ContainerImage.from_registry(f"{ecs_batch_processor_ecr_repo_uri}:latest"),
            essential=True,
            environment={
                "PYTHONUNBUFFERED": "1",
                "DB_SECRET_ARN": aurora_secret_arn,
                "DB_NAME": "vectors",
                "DEPLOY_ENV": environment,
                "EMBEDDING_MODEL": "cohere.embed-english-v3",
                "EMBEDDING_DIMENSION": "1024",
                "INCREMENTAL_MODE": "true",
                "AWS_REGION": region,
                "BULK_INSERT_BATCH_SIZE": "5000",
                "BULK_INSERT_COMMIT_FREQUENCY": "50000",
                "DEFER_INDEX_CREATION": "true",
                "USE_COPY_OPTIMIZATION": "false",
                "SQS_QUEUE_URL": self.batch_processing_queue.queue_url
            },
            logging=ecs.LogDrivers.aws_logs(
                stream_prefix="ecs",
                log_group=ecs_log_group
            )
        )
        
        # Add ECS permissions for data load lambda to trigger tasks
        data_load_role.add_to_policy(
            iam.PolicyStatement(
                effect=iam.Effect.ALLOW,
                actions=[
                    "ecs:RunTask",
                    "ecs:DescribeTasks",
                    "ecs:DescribeTaskDefinition"
                ],
                resources=[
                    self.ecs_cluster.cluster_arn,
                    self.ecs_task_definition.task_definition_arn
                ]
            )
        )
        
        # Apply tags
        for key, value in tags.items():
            self.chatbot_lambda.node.add_metadata(key, value)
            self.data_load_lambda.node.add_metadata(key, value)
            self.batch_processing_queue.node.add_metadata(key, value)
            self.batch_processing_dlq.node.add_metadata(key, value)
            self.ecs_cluster.node.add_metadata(key, value)
            self.ecs_task_definition.node.add_metadata(key, value)
        
        
        # Create test case for data loader Lambda to load from sample S3 bucket
        data_loader_test_event = {
            "Records": [
                {
                    "eventSource": "aws:sqs", 
                    "body": json.dumps({
                        "action": "load_data",
                        "source_type": "s3",
                        "s3_bucket": external_s3_bucket or "sample-data-bucket",
                        "s3_prefix": "sample-data/",
                        "data_format": "parquet",
                        "batch_size": 1000,
                        "test_mode": True
                    })
                }
            ]
        }
        
        # Custom resource to test data loader during deployment
        test_data_loader = cr.AwsCustomResource(
            self, "TestDataLoaderLambda",
            on_create=cr.AwsSdkCall(
                service="Lambda",
                action="invoke",
                parameters={
                    "FunctionName": self.data_load_lambda.function_name,
                    "InvocationType": "Event",  # Async invocation
                    "Payload": json.dumps(data_loader_test_event)
                },
                physical_resource_id=cr.PhysicalResourceId.of("test-data-loader-lambda")
            ),
            policy=cr.AwsCustomResourcePolicy.from_statements([
                iam.PolicyStatement(
                    actions=["lambda:InvokeFunction"],
                    resources=[self.data_load_lambda.function_arn]
                )
            ])
        )
        
        # Add Bedrock permission for Lambda function
        self.chatbot_lambda.add_permission(
            "AllowBedrockInvoke", 
            principal=iam.ServicePrincipal("bedrock.amazonaws.com"),
            action="lambda:InvokeFunction"
        )
        
        # Create IAM role for EC2 instance with SSM access
        ec2_role = iam.Role(
            self, "EC2SSMRole",
            assumed_by=iam.ServicePrincipal("ec2.amazonaws.com"),
            managed_policies=[
                iam.ManagedPolicy.from_aws_managed_policy_name("AmazonSSMManagedInstanceCore")
            ]
        )
        
        # Create instance profile
        instance_profile = iam.CfnInstanceProfile(
            self, "EC2InstanceProfile",
            roles=[ec2_role.role_name]
        )
        
        # Create security group for EC2 instance
        ec2_sg = ec2.SecurityGroup(
            self, "EC2SecurityGroup",
            vpc=vpc,
            description="Security group for EC2 instance",
            allow_all_outbound=True
        )
        
        # Create EC2 instance in private subnet
        self.ec2_instance = ec2.CfnInstance(
            self, "EC2Instance",
            image_id="ami-0c02fb55956c7d316",  # Amazon Linux 2023
            instance_type="t3.micro",
            subnet_id=vpc.private_subnets[0].subnet_id,
            security_group_ids=[ec2_sg.security_group_id],
            iam_instance_profile=instance_profile.ref,
            tags=[
                {"key": "Name", "value": f"primer-ec2-{environment}"}
            ]
        )
        
        # Export chatbot lambda ARN for cross-stack references
        self.chatbot_lambda_arn = self.chatbot_lambda.function_arn
    
    def set_api_gateway_permissions(self, rest_api_id: str) -> None:
        """
        Set API Gateway permissions for the chatbot Lambda function
        
        Args:
            rest_api_id: The REST API ID from API Gateway
        """
        self.chatbot_lambda.add_permission(
            "AllowApiGatewayInvoke",
            principal=iam.ServicePrincipal("apigateway.amazonaws.com"),
            action="lambda:InvokeFunction",
            source_arn=f"arn:aws:execute-api:{Stack.of(self).region}:{Stack.of(self).account}:{rest_api_id}/*/*"
        )
        
        # Add API Gateway permission for auth Lambda
        self.auth_lambda.add_permission(
            "AllowApiGatewayInvokeAuth",
            principal=iam.ServicePrincipal("apigateway.amazonaws.com"),
            action="lambda:InvokeFunction",
            source_arn=f"arn:aws:execute-api:{Stack.of(self).region}:{Stack.of(self).account}:{rest_api_id}/*/*"
        )
        
        # Add API Gateway permission for auth authorizer Lambda
        self.auth_authorizer_lambda.add_permission(
            "AllowApiGatewayInvokeAuthorizer",
            principal=iam.ServicePrincipal("apigateway.amazonaws.com"),
            action="lambda:InvokeFunction",
            source_arn=f"arn:aws:execute-api:{Stack.of(self).region}:{Stack.of(self).account}:{rest_api_id}/authorizers/*"
        )