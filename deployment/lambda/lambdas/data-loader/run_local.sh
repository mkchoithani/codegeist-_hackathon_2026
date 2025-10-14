#!/bin/bash

# Local Data Loader Lambda Test Script
# Invokes the data-loader lambda function with test parameters

set -e

# Configuration
AWS_PROFILE=${AWS_PROFILE:-primer}
FUNCTION_NAME="primer-ai-platform-lambda-data-loader-dev"
TEST_FILE="test_adient.json"
RESPONSE_FILE="response.json"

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

# Function to check prerequisites
check_prerequisites() {
    # Check if AWS CLI is available
    if ! command -v aws &> /dev/null; then
        log_error "AWS CLI is not installed or not in PATH"
        exit 1
    fi
    
    # Check if jq is available for JSON parsing
    if ! command -v jq &> /dev/null; then
        log_warn "jq is not installed. Response parsing will be limited."
    fi
    
    # Check if test file exists
    if [ ! -f "$TEST_FILE" ]; then
        log_error "Test file not found: $TEST_FILE"
        exit 1
    fi
    
    # Verify AWS profile works
    if ! aws sts get-caller-identity --profile "$AWS_PROFILE" >/dev/null 2>&1; then
        log_error "AWS profile '$AWS_PROFILE' is not configured or invalid"
        exit 1
    fi
}

# Function to invoke lambda
invoke_lambda() {
    log_info "Invoking Lambda function: $FUNCTION_NAME"
    log_info "Using AWS profile: $AWS_PROFILE"
    log_info "Test payload: $TEST_FILE"
    
    # Invoke the lambda function
    aws lambda invoke \
        --profile "$AWS_PROFILE" \
        --function-name "$FUNCTION_NAME" \
        --payload fileb://"$TEST_FILE" \
        "$RESPONSE_FILE"
    
    if [ $? -eq 0 ]; then
        log_success "Lambda invocation completed"
    else
        log_error "Lambda invocation failed"
        exit 1
    fi
}

# Function to parse and display results
parse_response() {
    log_info "Parsing response..."
    
    if [ -f "$RESPONSE_FILE" ]; then
        if command -v jq &> /dev/null; then
            # Parse with jq if available
            local status_code=$(jq -r '.statusCode' "$RESPONSE_FILE" 2>/dev/null || echo "unknown")
            local body=$(jq -r '.body' "$RESPONSE_FILE" 2>/dev/null || echo "{}")
            
            echo ""
            echo "📋 Lambda Response:"
            echo "   Status Code: $status_code"
            
            if [ "$body" != "{}" ] && [ "$body" != "null" ]; then
                echo ""
                echo "📊 Results:"
                echo "$body" | jq -r '
                    "   Bucket: " + .bucket + 
                    "\n   Prefix: " + .prefix + 
                    "\n   Objects Found: " + (.objects_found | tostring) + 
                    "\n   Messages Sent: " + (.messages_sent | tostring) + 
                    "\n   Failed Messages: " + (.failed_messages | tostring) +
                    "\n   ECS Tasks Started: " + (.ecs_tasks_started | tostring) +
                    "\n   ECS Tasks Failed: " + (.ecs_tasks_failed | tostring) +
                    "\n   Queue URL: " + .queue_url
                ' 2>/dev/null || echo "   Raw body: $body"
            fi
        else
            # Fallback without jq
            echo ""
            echo "📋 Raw Response:"
            cat "$RESPONSE_FILE"
        fi
        echo ""
    else
        log_error "Response file not found: $RESPONSE_FILE"
    fi
}

# Function to show usage
show_usage() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  -p, --profile PROFILE    AWS profile to use (default: primer)"
    echo "  -f, --function FUNCTION  Lambda function name (default: primer-ai-platform-lambda-data-loader-dev)"
    echo "  -t, --test-file FILE     Test JSON file (default: test_adient.json)"
    echo "  -h, --help              Show this help message"
    echo ""
    echo "Examples:"
    echo "  $0                                    # Use defaults"
    echo "  $0 -p prod -f my-function            # Use different profile and function"
    echo "  $0 -t custom_test.json               # Use different test file"
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -p|--profile)
            AWS_PROFILE="$2"
            shift 2
            ;;
        -f|--function)
            FUNCTION_NAME="$2"
            shift 2
            ;;
        -t|--test-file)
            TEST_FILE="$2"
            shift 2
            ;;
        -h|--help)
            show_usage
            exit 0
            ;;
        *)
            log_error "Unknown option: $1"
            show_usage
            exit 1
            ;;
    esac
done

# Main execution
main() {
    log_info "Starting Data Loader Lambda test..."
    
    check_prerequisites
    invoke_lambda
    parse_response
    
    log_success "Test completed successfully!"
}

# Run main function
main "$@"