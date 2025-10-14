from aws_cdk import (
    Stack,
    aws_ec2 as ec2,
    aws_s3 as s3,
    aws_rds as rds,
    aws_dynamodb as dynamodb,
    aws_ssm as ssm,
    aws_secretsmanager as secretsmanager,
    aws_cloudfront as cloudfront,
    aws_iam as iam,
    aws_lambda as _lambda,
    aws_kms as kms,
    aws_ecr as ecr,
    RemovalPolicy,
    CfnOutput,
    Duration,
)
from constructs import Construct
from typing import Dict, Any, List

class BaseStackConstruct(Construct):
    """
    CDK Construct for Base Infrastructure
    
    This construct creates:
    - VPC with public/private subnets
    - S3 buckets for knowledge base and frontend
    - ECR repositories for API and Lambda
    - Aurora PostgreSQL cluster with pgvector
    - DynamoDB table for chat sessions
    - SSM parameters
    - CloudFront Origin Access Identity
    """
    
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        environment: str,
        account_id: str,
        region: str,
        tags: Dict[str, str],
        **kwargs
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)
        
        # Create VPC
        self.vpc = ec2.Vpc(
            self, "VPC",
            ip_addresses=ec2.IpAddresses.cidr("10.1.0.0/16"),
            max_azs=2,
            enable_dns_hostnames=True,
            enable_dns_support=True,
            subnet_configuration=[
                ec2.SubnetConfiguration(
                    name="Public",
                    subnet_type=ec2.SubnetType.PUBLIC,
                    cidr_mask=24
                ),
                ec2.SubnetConfiguration(
                    name="Private",
                    subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS,
                    cidr_mask=24
                )
            ]
        )
        
        
        # Create Knowledge Base S3 Bucket
        self.knowledge_base_bucket = s3.Bucket(
            self, "knowledge_base_bucket_bucket",
            bucket_name=f"primer-ai-platform-{account_id}-{environment}",
            encryption=s3.BucketEncryption.S3_MANAGED,
            auto_delete_objects=True,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Create Frontend S3 Bucket
        self.frontend_bucket = s3.Bucket(
            self, "frontend_bucket_bucket",
            bucket_name=f"primer-frontend-app-{environment}",
            encryption=s3.BucketEncryption.S3_MANAGED,
            auto_delete_objects=True,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Create CloudFront Origin Access Identity
        self.origin_access_identity = cloudfront.OriginAccessIdentity(
            self, "PrimerAPIStackDevFrontendDistributionOrigin10FA94A67S3Origin",
            comment="Identity for PrimerAPIStackDevFrontendDistributionOrigin10FA94A67"
        )
        
        # Grant CloudFront OAI access to frontend bucket
        self.frontend_bucket.grant_read(self.origin_access_identity)
        
        # Create ECR repositories
        
        self.lambda_ecr_repo = ecr.Repository(
            self, "lambda_ecr_repository", 
            repository_name=f"primer-ai-platform-lambda-{environment}",
            image_scan_on_push=True,
            lifecycle_rules=[
                ecr.LifecycleRule(
                    description="Keep last 10 images",
                    max_image_count=10
                )
            ],
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Create Aurora PostgreSQL Security Group
        aurora_sg = ec2.SecurityGroup(
            self, "pgvector_clusterSecurityGroup",
            vpc=self.vpc,
            description="Security group for Aurora PostgreSQL with pgvector",
            allow_all_outbound=True
        )
        
        aurora_sg.add_ingress_rule(
            peer=ec2.Peer.ipv4(self.vpc.vpc_cidr_block),
            connection=ec2.Port.tcp(5432),
            description="Allow PostgreSQL from VPC (Lambda functions)"
        )
        
        # Create Aurora PostgreSQL Cluster
        self.aurora_secret = rds.DatabaseSecret(
            self, "pgvector_clusterSecret",
            username="postgres",
            secret_name=f"primer-ai-platform-pgvector-{environment}-credentials"
        )
        
        # Create parameter group
        parameter_group = rds.ParameterGroup(
            self, "pgvector_clusterParameterGroup",
            engine=rds.DatabaseClusterEngine.aurora_postgres(
                version=rds.AuroraPostgresEngineVersion.VER_15_5
            ),
            description="Cluster parameter group for aurora-postgresql15",
            parameters={
                "max_connections": "100",
                "work_mem": "32768",
                "maintenance_work_mem": "131072",
                "shared_buffers": "262144",
                "effective_cache_size": "524288",
                "random_page_cost": "1.1",
                "max_parallel_workers_per_gather": "4",
                "max_worker_processes": "8",
                "max_parallel_workers": "8"
            }
        )
        
        self.aurora_cluster = rds.DatabaseCluster(
            self, "pgvector_cluster",
            engine=rds.DatabaseClusterEngine.aurora_postgres(
                version=rds.AuroraPostgresEngineVersion.VER_15_5
            ),
            cluster_identifier=f"primer-ai-platform-pgvector-{environment}",
            credentials=rds.Credentials.from_secret(self.aurora_secret),
            default_database_name="vectors",
            parameter_group=parameter_group,
            backup=rds.BackupProps(retention=Duration.days(7)),
            vpc=self.vpc,
            vpc_subnets=ec2.SubnetSelection(subnet_type=ec2.SubnetType.PRIVATE_WITH_EGRESS),
            security_groups=[aurora_sg],
            serverless_v2_min_capacity=0.5,
            serverless_v2_max_capacity=32,
            writer=rds.ClusterInstance.serverless_v2("Writer"),
            deletion_protection=False,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        
        # Create DynamoDB Table for Chat Sessions
        self.chat_sessions_table = dynamodb.Table(
            self, "chat_sessions_table",
            table_name=f"chat-sessions-{environment}",
            partition_key=dynamodb.Attribute(
                name="session_id",
                type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            time_to_live_attribute="expires_at",
            point_in_time_recovery=False,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Create DynamoDB Table for Users
        self.users_table = dynamodb.Table(
            self, "users_table",
            table_name=f"primer-users-{environment}",
            partition_key=dynamodb.Attribute(
                name="user_id",
                type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            point_in_time_recovery=False,
            removal_policy=RemovalPolicy.DESTROY
        )
        
        # Create SSM Parameters
        self.knowledge_base_bucket_name_param = ssm.StringParameter(
            self, "knowledge_base_bucketNameParam",
            parameter_name=f"/primer-ai-platform/{environment}/knowledge_base_bucket_name",
            string_value=self.knowledge_base_bucket.bucket_name
        )
        
        self.knowledge_base_bucket_arn_param = ssm.StringParameter(
            self, "knowledge_base_bucketArnParam",
            parameter_name=f"/primer-ai-platform/{environment}/knowledge_base_bucket_arn",
            string_value=self.knowledge_base_bucket.bucket_arn
        )
        
        self.frontend_bucket_name_param = ssm.StringParameter(
            self, "frontend_bucketNameParam",
            parameter_name=f"/primer-ai-platform/{environment}/frontend_bucket_name",
            string_value=self.frontend_bucket.bucket_name
        )
        
        self.frontend_bucket_arn_param = ssm.StringParameter(
            self, "frontend_bucketArnParam",
            parameter_name=f"/primer-ai-platform/{environment}/frontend_bucket_arn",
            string_value=self.frontend_bucket.bucket_arn
        )
        
        self.aurora_endpoint_param = ssm.StringParameter(
            self, "pgvector_clusterEndpointParam",
            parameter_name=f"/primer-ai-platform/{environment}/pgvector_cluster_endpoint",
            string_value=self.aurora_cluster.cluster_endpoint.hostname
        )
        
        self.aurora_secret_param = ssm.StringParameter(
            self, "pgvector_clusterSecretParam",
            parameter_name=f"/primer-ai-platform/{environment}/pgvector_cluster_secret_arn",
            string_value=self.aurora_secret.secret_arn
        )
        
        self.chat_sessions_name_param = ssm.StringParameter(
            self, "chat_sessionsNameParam",
            parameter_name=f"/primer-ai-platform/{environment}/chat_sessions_name",
            string_value=self.chat_sessions_table.table_name
        )
        
        self.users_table_name_param = ssm.StringParameter(
            self, "usersTableNameParam",
            parameter_name=f"/primer-ai-platform/{environment}/users_table_name",
            string_value=self.users_table.table_name
        )
        
        
        self.lambda_ecr_repo_uri_param = ssm.StringParameter(
            self, "lambda_ecrRepoUriParam",
            parameter_name=f"/primer-ai-platform/{environment}/lambda_ecr_repo_uri",
            string_value=self.lambda_ecr_repo.repository_uri
        )
        
        # Apply tags
        for key, value in tags.items():
            self.vpc.node.add_metadata(key, value)
            self.knowledge_base_bucket.node.add_metadata(key, value)
            self.frontend_bucket.node.add_metadata(key, value)
            self.lambda_ecr_repo.node.add_metadata(key, value)
            self.aurora_cluster.node.add_metadata(key, value)
            self.chat_sessions_table.node.add_metadata(key, value)
            self.users_table.node.add_metadata(key, value)
        
        # Export values for cross-stack references
        self.vpc_id = self.vpc.vpc_id
        self.private_subnet_ids = [subnet.subnet_id for subnet in self.vpc.private_subnets]
        self.aurora_secret_arn = self.aurora_secret.secret_arn