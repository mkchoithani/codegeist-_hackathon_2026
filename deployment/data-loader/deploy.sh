#!/bin/bash

set -e

# Default values
AWS_REGION="us-east-1"
IMAGE_NAME="primer-ai-platform"
CLUSTER_NAME="primer-ai-cluster"
SERVICE_NAME="primer-ai-service"
RUN_DATA_LOAD=false

# Function to display usage
usage() {
    echo "Usage: $0 --ecr-repo <ecr-repository-uri> --profile <aws-profile> [--region <aws-region>] [--cluster <cluster-name>] [--service <service-name>]"
    echo ""
    echo "Required parameters:"
    echo "  --ecr-repo    ECR repository URI (e.g., 123456789012.dkr.ecr.us-east-1.amazonaws.com/my-app)"
    echo "  --profile     AWS profile to use for deployment"
    echo ""
    echo "Optional parameters:"
    echo "  --region      AWS region (default: us-east-1)"
    echo "  --cluster     ECS cluster name (default: primer-ai-cluster)"
    echo "  --service     ECS service name (default: primer-ai-service)"
    echo "  --run-data-load  Execute data load after deployment"
    exit 1
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --ecr-repo)
            ECR_REPO="$2"
            shift 2
            ;;
        --profile)
            AWS_PROFILE="$2"
            shift 2
            ;;
        --region)
            AWS_REGION="$2"
            shift 2
            ;;
        --cluster)
            CLUSTER_NAME="$2"
            shift 2
            ;;
        --service)
            SERVICE_NAME="$2"
            shift 2
            ;;
        --run-data-load)
            RUN_DATA_LOAD=true
            shift 1
            ;;
        -h|--help)
            usage
            ;;
        *)
            echo "Unknown parameter: $1"
            usage
            ;;
    esac
done

# Validate required parameters
if [ -z "$ECR_REPO" ] || [ -z "$AWS_PROFILE" ]; then
    echo "Error: Missing required parameters"
    usage
fi

# Extract account ID and repository name from ECR repo URI
ACCOUNT_ID=$(echo $ECR_REPO | cut -d'.' -f1)
REPO_NAME=$(echo $ECR_REPO | cut -d'/' -f2)

echo "=== Docker Build and ECS Deployment ==="
echo "ECR Repository: $ECR_REPO"
echo "AWS Profile: $AWS_PROFILE"
echo "AWS Region: $AWS_REGION"
echo "ECS Cluster: $CLUSTER_NAME"
echo "ECS Service: $SERVICE_NAME"
echo ""

# Set AWS profile
export AWS_PROFILE=$AWS_PROFILE
echo "Using AWS profile: $AWS_PROFILE"

# Get ECR login token
echo "Logging into ECR..."
aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $ECR_REPO

# Build Docker image
echo "Building Docker image..."
IMAGE_TAG="latest"
docker build -t $IMAGE_NAME:$IMAGE_TAG .

# Tag image for ECR
docker tag $IMAGE_NAME:$IMAGE_TAG $ECR_REPO:$IMAGE_TAG

# Push image to ECR
echo "Pushing image to ECR..."
docker push $ECR_REPO:$IMAGE_TAG

# Container image pushed successfully - ECS tasks will pull latest when launched
echo "Container image deployment completed!"
echo "Image available at: $ECR_REPO:$IMAGE_TAG"

# Execute data load if requested
if [ "$RUN_DATA_LOAD" = true ]; then
    echo "=== Running Data Load ==="
    
    # Run data load task in ECS
    TASK_DEFINITION_ARN=$(aws ecs describe-services \
        --cluster $CLUSTER_NAME \
        --services $SERVICE_NAME \
        --region $AWS_REGION \
        --query 'services[0].taskDefinition' \
        --output text)
    
    echo "Running data load task with definition: $TASK_DEFINITION_ARN"
    
    TASK_ARN=$(aws ecs run-task \
        --cluster $CLUSTER_NAME \
        --task-definition $TASK_DEFINITION_ARN \
        --launch-type FARGATE \
        --network-configuration "awsvpcConfiguration={subnets=[subnet-12345],securityGroups=[sg-12345],assignPublicIp=ENABLED}" \
        --overrides '{"containerOverrides":[{"name":"'$IMAGE_NAME'","command":["node","data-load.js"]}]}' \
        --region $AWS_REGION \
        --query 'tasks[0].taskArn' \
        --output text)
    
    echo "Data load task started: $TASK_ARN"
    echo "Waiting for data load task to complete..."
    
    aws ecs wait tasks-stopped \
        --cluster $CLUSTER_NAME \
        --tasks $TASK_ARN \
        --region $AWS_REGION
    
    # Check task exit code
    EXIT_CODE=$(aws ecs describe-tasks \
        --cluster $CLUSTER_NAME \
        --tasks $TASK_ARN \
        --region $AWS_REGION \
        --query 'tasks[0].containers[0].exitCode' \
        --output text)
    
    if [ "$EXIT_CODE" = "0" ]; then
        echo "Data load completed successfully"
    else
        echo "Data load failed with exit code: $EXIT_CODE"
        exit 1
    fi
fi

echo "=== Deployment completed successfully ==="