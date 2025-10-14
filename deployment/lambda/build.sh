#!/bin/bash

# Primer AI Platform Lambda Container Build Script
# Builds Docker images for different lambda functions and pushes to ECR

set -e

# Configuration
AWS_REGION=${AWS_REGION:-us-east-1}
AWS_ACCOUNT_ID=${AWS_ACCOUNT_ID:-}
ECR_REGISTRY=${ECR_REGISTRY:-}
IMAGE_TAG=${IMAGE_TAG:-latest}
ENVIRONMENT=${ENVIRONMENT:-dev}
PROJECT_NAME="primer-ai-platform-lambda"

# Available lambda functions
LAMBDA_FUNCTIONS=(
    "chatbot-simple"
    "data-loader"
    "auth-lambda-authorizer"
    "auth-endpoints"
    "seed-users"
)

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Helper functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Function to get AWS account ID
get_aws_account_id() {
    if [ -z "$AWS_ACCOUNT_ID" ]; then
        AWS_ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
        if [ $? -ne 0 ]; then
            log_error "Failed to get AWS account ID. Make sure AWS CLI is configured."
            exit 1
        fi
    fi
    echo $AWS_ACCOUNT_ID
}

# Function to set ECR registry URL
set_ecr_registry() {
    if [ -z "$ECR_REGISTRY" ]; then
        ECR_REGISTRY="${AWS_ACCOUNT_ID}.dkr.ecr.${AWS_REGION}.amazonaws.com"
    fi
    echo $ECR_REGISTRY
}

# Function to create ECR repository if it doesn't exist
create_ecr_repo() {
    local repo_name=$1
    log_info "Checking if ECR repository exists: $repo_name"
    
    if ! aws ecr describe-repositories --repository-names $repo_name --region $AWS_REGION >/dev/null 2>&1; then
        log_info "Creating ECR repository: $repo_name"
        aws ecr create-repository --repository-name $repo_name --region $AWS_REGION
        log_success "ECR repository created: $repo_name"
    else
        log_info "ECR repository already exists: $repo_name"
    fi
}

# Function to authenticate Docker with ECR
ecr_login() {
    log_info "Authenticating Docker with ECR..."
    aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $ECR_REGISTRY
    if [ $? -eq 0 ]; then
        log_success "Docker authenticated with ECR"
    else
        log_error "Failed to authenticate Docker with ECR"
        exit 1
    fi
}

# Function to build a specific lambda function
build_lambda() {
    local lambda_name=$1
    local repo_name="${PROJECT_NAME}-${lambda_name}-${ENVIRONMENT}"
    local image_name="${ECR_REGISTRY}/${repo_name}:${IMAGE_TAG}"
    
    log_info "Building lambda function: $lambda_name"
    
    # Create ECR repository
    create_ecr_repo $repo_name
    
    # Build Docker image
    log_info "Building Docker image: $image_name"
    docker build --target $lambda_name -t $image_name .
    
    if [ $? -eq 0 ]; then
        log_success "Successfully built: $image_name"
        return 0
    else
        log_error "Failed to build: $lambda_name"
        return 1
    fi
}

# Function to push image to ECR
push_lambda() {
    local lambda_name=$1
    local repo_name="${PROJECT_NAME}-${lambda_name}-${ENVIRONMENT}"
    local image_name="${ECR_REGISTRY}/${repo_name}:${IMAGE_TAG}"
    
    log_info "Pushing image to ECR: $image_name"
    docker push $image_name
    
    if [ $? -eq 0 ]; then
        log_success "Successfully pushed: $image_name"
        echo "Image URI: $image_name"
        return 0
    else
        log_error "Failed to push: $lambda_name"
        return 1
    fi
}

# Function to build and push all lambdas
build_all() {
    log_info "Building all lambda functions..."
    
    local failed_builds=()
    
    for lambda_func in "${LAMBDA_FUNCTIONS[@]}"; do
        if build_lambda $lambda_func; then
            log_success "Built: $lambda_func"
        else
            failed_builds+=($lambda_func)
        fi
    done
    
    if [ ${#failed_builds[@]} -gt 0 ]; then
        log_error "Failed to build: ${failed_builds[*]}"
        return 1
    fi
    
    log_success "All lambda functions built successfully"
    return 0
}

# Function to push all built images
push_all() {
    log_info "Pushing all lambda images to ECR..."
    
    local failed_pushes=()
    
    for lambda_func in "${LAMBDA_FUNCTIONS[@]}"; do
        if push_lambda $lambda_func; then
            log_success "Pushed: $lambda_func"
        else
            failed_pushes+=($lambda_func)
        fi
    done
    
    if [ ${#failed_pushes[@]} -gt 0 ]; then
        log_error "Failed to push: ${failed_pushes[*]}"
        return 1
    fi
    
    log_success "All lambda images pushed successfully"
    return 0
}

# Function to list available lambda functions
list_functions() {
    log_info "Available lambda functions:"
    for func in "${LAMBDA_FUNCTIONS[@]}"; do
        echo "  - $func"
    done
}

# Function to show usage
show_usage() {
    echo "Usage: $0 [COMMAND] [OPTIONS]"
    echo ""
    echo "Commands:"
    echo "  build <function>     Build specific lambda function"
    echo "  build-all           Build all lambda functions"
    echo "  push <function>      Push specific lambda function to ECR"
    echo "  push-all            Push all lambda functions to ECR"
    echo "  deploy <function>    Build and push specific lambda function"
    echo "  deploy-all          Build and push all lambda functions"
    echo "  list                List available lambda functions"
    echo "  help                Show this help message"
    echo ""
    echo "Environment Variables:"
    echo "  AWS_REGION          AWS region (default: us-east-1)"
    echo "  AWS_ACCOUNT_ID      AWS account ID (auto-detected if not set)"
    echo "  ECR_REGISTRY        ECR registry URL (auto-generated if not set)"
    echo "  IMAGE_TAG           Docker image tag (default: latest)"
    echo ""
    echo "Examples:"
    echo "  $0 build rag-chatbot"
    echo "  $0 deploy-all"
    echo "  $0 push chatbot-simple"
}

# Main script logic
main() {
    # Check if Docker is running
    if ! docker info >/dev/null 2>&1; then
        log_error "Docker is not running. Please start Docker and try again."
        exit 1
    fi
    
    # Get AWS account ID and set ECR registry
    AWS_ACCOUNT_ID=$(get_aws_account_id)
    ECR_REGISTRY=$(set_ecr_registry)
    
    log_info "AWS Account ID: $AWS_ACCOUNT_ID"
    log_info "ECR Registry: $ECR_REGISTRY"
    log_info "AWS Region: $AWS_REGION"
    log_info "Image Tag: $IMAGE_TAG"
    
    case "$1" in
        "build")
            if [ -z "$2" ]; then
                log_error "Please specify a lambda function name"
                show_usage
                exit 1
            fi
            
            if [[ " ${LAMBDA_FUNCTIONS[@]} " =~ " $2 " ]]; then
                build_lambda $2
            else
                log_error "Unknown lambda function: $2"
                list_functions
                exit 1
            fi
            ;;
        "build-all")
            build_all
            ;;
        "push")
            if [ -z "$2" ]; then
                log_error "Please specify a lambda function name"
                show_usage
                exit 1
            fi
            
            if [[ " ${LAMBDA_FUNCTIONS[@]} " =~ " $2 " ]]; then
                ecr_login
                push_lambda $2
            else
                log_error "Unknown lambda function: $2"
                list_functions
                exit 1
            fi
            ;;
        "push-all")
            ecr_login
            push_all
            ;;
        "deploy")
            if [ -z "$2" ]; then
                log_error "Please specify a lambda function name"
                show_usage
                exit 1
            fi
            
            if [[ " ${LAMBDA_FUNCTIONS[@]} " =~ " $2 " ]]; then
                build_lambda $2 && ecr_login && push_lambda $2
            else
                log_error "Unknown lambda function: $2"
                list_functions
                exit 1
            fi
            ;;
        "deploy-all")
            build_all && ecr_login && push_all
            ;;
        "list")
            list_functions
            ;;
        "help"|"--help"|"-h")
            show_usage
            ;;
        "")
            log_error "No command specified"
            show_usage
            exit 1
            ;;
        *)
            log_error "Unknown command: $1"
            show_usage
            exit 1
            ;;
    esac
}

# Run main function with all arguments
main "$@"