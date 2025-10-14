#!/bin/bash

# Primer AI Platform Lambda Deployment Script
# Updates existing Lambda functions with new container images from ECR

set -e

# Configuration
AWS_REGION=${AWS_REGION:-us-east-1}
AWS_ACCOUNT_ID=${AWS_ACCOUNT_ID:-}
ECR_REGISTRY=${ECR_REGISTRY:-}
IMAGE_TAG=${IMAGE_TAG:-latest}
PROJECT_NAME="primer-ai-platform-lambda"

# Lambda function mappings (ECR repo name -> Lambda function name)
# Function names must be provided by environment variables from main deployment script
# Using simple variables instead of associative arrays for bash 3.2 compatibility
LAMBDA_TYPES="chatbot-simple data-loader auth-lambda-authorizer auth-endpoints seed-users"

# Environment suffix for function names
ENV_SUFFIX=${ENV_SUFFIX:-dev}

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

# Function to get lambda function name for a given type
get_function_name() {
    local lambda_type=$1
    case "$lambda_type" in
        "chatbot-simple")
            echo "$CHATBOT_FUNCTION_NAME"
            ;;
        "data-loader")
            echo "$DATA_LOAD_FUNCTION_NAME"
            ;;
        "auth-lambda-authorizer")
            echo "$AUTH_AUTHORIZER_FUNCTION_NAME"
            ;;
        "auth-endpoints")
            echo "$AUTH_ENDPOINTS_FUNCTION_NAME"
            ;;
        "seed-users")
            echo "$SEED_USERS_FUNCTION_NAME"
            ;;
        *)
            echo ""
            ;;
    esac
}

# Function to check if Lambda function exists
check_lambda_exists() {
    local function_name=$1
    
    aws lambda get-function --function-name "$function_name" --region "$AWS_REGION" >/dev/null 2>&1
    return $?
}

# Function to update Lambda function code
update_lambda_function() {
    local lambda_type=$1
    local function_name=$2
    local repo_name="${PROJECT_NAME}-${lambda_type}-${ENV_SUFFIX}"
    local image_uri="${ECR_REGISTRY}/${repo_name}:${IMAGE_TAG}"
    
    log_info "Updating Lambda function: $function_name"
    log_info "Image URI: $image_uri"
    
    # Check if function exists
    if ! check_lambda_exists "$function_name"; then
        log_error "Lambda function '$function_name' does not exist"
        return 1
    fi
    
    # Get the digest of the latest image
    local image_digest
    image_digest=$(aws ecr describe-images \
        --repository-name "${repo_name}" \
        --region "$AWS_REGION" \
        --query 'sort_by(imageDetails, &imagePushedAt)[-1].imageDigest' \
        --output text 2>/dev/null)
    
    if [ "$image_digest" != "None" ] && [ -n "$image_digest" ]; then
        # Use digest instead of tag to force update
        local digest_uri="${ECR_REGISTRY}/${repo_name}@${image_digest}"
        log_info "Using image digest: $digest_uri"
        image_uri="$digest_uri"
    fi
    
    # Update function code
    local update_output
    update_output=$(aws lambda update-function-code \
        --function-name "$function_name" \
        --image-uri "$image_uri" \
        --region "$AWS_REGION" \
        --output json 2>&1)
    
    if [ $? -eq 0 ]; then
        log_success "Successfully updated Lambda function: $function_name"
        
        # Extract and display version info
        local version=$(echo "$update_output" | jq -r '.Version // "N/A"')
        local code_sha256=$(echo "$update_output" | jq -r '.CodeSha256 // "N/A"')
        
        log_info "New version: $version"
        log_info "Code SHA256: $code_sha256"
        
        # Wait for function to be updated
        log_info "Waiting for function update to complete..."
        aws lambda wait function-updated --function-name "$function_name" --region "$AWS_REGION"
        
        if [ $? -eq 0 ]; then
            log_success "Function update completed successfully"
        else
            log_warn "Function update may still be in progress"
        fi
        
        return 0
    else
        log_error "Failed to update Lambda function: $function_name"
        log_error "Error: $update_output"
        return 1
    fi
}

# Function to get Lambda function status
get_function_status() {
    local function_name=$1
    
    log_info "Getting status for: $function_name"
    
    local function_info
    function_info=$(aws lambda get-function --function-name "$function_name" --region "$AWS_REGION" --output json 2>/dev/null)
    
    if [ $? -eq 0 ]; then
        local state=$(echo "$function_info" | jq -r '.Configuration.State // "Unknown"')
        local last_update_status=$(echo "$function_info" | jq -r '.Configuration.LastUpdateStatus // "Unknown"')
        local runtime=$(echo "$function_info" | jq -r '.Configuration.PackageType // "Unknown"')
        local image_uri=$(echo "$function_info" | jq -r '.Code.ImageUri // "N/A"')
        
        echo "  State: $state"
        echo "  Last Update Status: $last_update_status"
        echo "  Package Type: $runtime"
        echo "  Current Image URI: $image_uri"
    else
        log_error "Failed to get function information"
    fi
}

# Function to update all Lambda functions
update_all_functions() {
    log_info "Updating all Lambda functions..."
    
    local failed_updates=""
    
    for lambda_type in $LAMBDA_TYPES; do
        local function_name=$(get_function_name "$lambda_type")
        
        if [ -z "$function_name" ]; then
            log_warn "No function name defined for lambda type: $lambda_type"
            continue
        fi
        
        # Allow environment suffix override
        if [ "$ENV_SUFFIX" != "dev" ]; then
            function_name=$(echo "$function_name" | sed "s/-dev$/-${ENV_SUFFIX}/")
        fi
        
        if update_lambda_function "$lambda_type" "$function_name"; then
            log_success "Updated: $function_name"
        else
            failed_updates="$failed_updates $function_name"
        fi
        
        echo "" # Add spacing between updates
    done
    
    if [ -n "$failed_updates" ]; then
        log_error "Failed to update:$failed_updates"
        return 1
    fi
    
    log_success "All Lambda functions updated successfully"
    return 0
}

# Function to update specific Lambda function
update_specific_function() {
    local lambda_type=$1
    
    # Check if lambda type is valid
    local valid_type=""
    for type in $LAMBDA_TYPES; do
        if [ "$type" = "$lambda_type" ]; then
            valid_type="true"
            break
        fi
    done
    
    if [ -z "$valid_type" ]; then
        log_error "Unknown lambda type: $lambda_type"
        log_info "Available types: $LAMBDA_TYPES"
        return 1
    fi
    
    local function_name=$(get_function_name "$lambda_type")
    
    if [ -z "$function_name" ]; then
        log_error "No function name defined for lambda type: $lambda_type"
        return 1
    fi
    
    # Allow environment suffix override
    if [ "$ENV_SUFFIX" != "dev" ]; then
        function_name=$(echo "$function_name" | sed "s/-dev$/-${ENV_SUFFIX}/")
    fi
    
    update_lambda_function "$lambda_type" "$function_name"
}

# Function to list available functions
list_functions() {
    log_info "Available lambda functions for deployment:"
    for lambda_type in $LAMBDA_TYPES; do
        local function_name=$(get_function_name "$lambda_type")
        
        if [ -n "$function_name" ]; then
            # Show with current environment suffix
            if [ "$ENV_SUFFIX" != "dev" ]; then
                function_name=$(echo "$function_name" | sed "s/-dev$/-${ENV_SUFFIX}/")
            fi
            
            echo "  $lambda_type -> $function_name"
        else
            echo "  $lambda_type -> [NOT CONFIGURED]"
        fi
    done
}

# Function to show function statuses
show_status() {
    log_info "Lambda function statuses:"
    
    for lambda_type in $LAMBDA_TYPES; do
        local function_name=$(get_function_name "$lambda_type")
        
        if [ -n "$function_name" ]; then
            # Allow environment suffix override
            if [ "$ENV_SUFFIX" != "dev" ]; then
                function_name=$(echo "$function_name" | sed "s/-dev$/-${ENV_SUFFIX}/")
            fi
            
            echo ""
            echo "📋 $lambda_type ($function_name):"
            get_function_status "$function_name"
        else
            echo ""
            echo "📋 $lambda_type: [NOT CONFIGURED]"
        fi
    done
}

# Function to show usage
show_usage() {
    echo "Usage: $0 [COMMAND] [OPTIONS]"
    echo ""
    echo "Commands:"
    echo "  update <function>       Update specific lambda function"
    echo "  update-all             Update all lambda functions"
    echo "  status                 Show status of all lambda functions"
    echo "  list                   List available lambda functions"
    echo "  help                   Show this help message"
    echo ""
    echo "Environment Variables:"
    echo "  AWS_REGION             AWS region (default: us-east-1)"
    echo "  AWS_ACCOUNT_ID         AWS account ID (auto-detected if not set)"
    echo "  ECR_REGISTRY           ECR registry URL (auto-generated if not set)"
    echo "  IMAGE_TAG              Docker image tag (default: latest)"
    echo "  ENV_SUFFIX             Environment suffix for function names (default: dev)"
    echo ""
    echo "Examples:"
    echo "  $0 update chatbot-simple"
    echo "  $0 update-all"
    echo "  ENV_SUFFIX=prod $0 update rag-chatbot"
    echo "  $0 status"
}

# Main script logic
main() {
    # Check if AWS CLI is available
    if ! command -v aws &> /dev/null; then
        log_error "AWS CLI is not installed or not in PATH"
        exit 1
    fi
    
    # Check if jq is available
    if ! command -v jq &> /dev/null; then
        log_error "jq is not installed. Please install jq for JSON parsing."
        exit 1
    fi
    
    # Get AWS account ID and set ECR registry
    AWS_ACCOUNT_ID=$(get_aws_account_id)
    ECR_REGISTRY=$(set_ecr_registry)
    
    log_info "AWS Account ID: $AWS_ACCOUNT_ID"
    log_info "ECR Registry: $ECR_REGISTRY"
    log_info "AWS Region: $AWS_REGION"
    log_info "Image Tag: $IMAGE_TAG"
    log_info "Environment: $ENV_SUFFIX"
    
    case "$1" in
        "update")
            if [ -z "$2" ]; then
                log_error "Please specify a lambda function name"
                show_usage
                exit 1
            fi
            
            update_specific_function "$2"
            ;;
        "update-all")
            update_all_functions
            ;;
        "status")
            show_status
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