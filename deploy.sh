#!/bin/bash

# Primer AI Platform Deployment Script
set -e

# Default values
AWS_PROFILE=""
ENVIRONMENT="dev"
STACK_NAME="PrimerAiPlatformStack"
COMMAND="deploy"
EXTERNAL_S3_BUCKET=""

# Function to show usage
show_usage() {
    echo "Usage: $0 COMMAND -p AWS_PROFILE [-e ENVIRONMENT] [-s STACK_NAME] [-b S3_BUCKET]"
    echo ""
    echo "Commands:"
    echo "  deploy   Deploy the stack and all components (default)"
    echo "  destroy  Destroy the stack and all components"
    echo ""
    echo "Options:"
    echo "  -p  AWS profile to use (required)"
    echo "  -e  Environment (default: dev)"
    echo "  -s  Stack name (default: PrimerAiPlatformStack)"
    echo "  -b  External S3 bucket name for Lambda/ECS read access (optional)"
    echo "  -h  Show this help"
    exit 1
}

# Parse command
if [[ $# -gt 0 ]] && [[ "$1" != -* ]]; then
    COMMAND="$1"
    shift
fi

# Validate command
if [[ "$COMMAND" != "deploy" && "$COMMAND" != "destroy" ]]; then
    echo "Error: Invalid command '$COMMAND'"
    show_usage
fi

# Parse arguments
while getopts "p:e:s:b:h" opt; do
    case $opt in
        p) AWS_PROFILE="$OPTARG" ;;
        e) ENVIRONMENT="$OPTARG" ;;
        s) STACK_NAME="$OPTARG" ;;
        b) EXTERNAL_S3_BUCKET="$OPTARG" ;;
        h) show_usage ;;
        *) show_usage ;;
    esac
done

# Validate required parameters
if [[ -z "$AWS_PROFILE" ]]; then
    echo "Error: AWS profile is required (-p)"
    show_usage
fi

# Bedrock agent management functions
get_all_bedrock_agents() {
    # Find all agents that match our naming patterns
    local agent_patterns=(
        "document-analysis-agent-v1-${ENVIRONMENT}"
        "document-analysis-agent-v2-${ENVIRONMENT}"
        "document-analysis-agent-v3-${ENVIRONMENT}"
        "quote-generation-agent-v1-${ENVIRONMENT}"
        "request-router-agent-v1-${ENVIRONMENT}"
    )
    
    echo "Searching for existing Bedrock agents..."
    local all_agents=""
    
    for pattern in "${agent_patterns[@]}"; do
        local agent_info=$(aws bedrock-agent list-agents \
            --profile "$AWS_PROFILE" \
            --query "agentSummaries[?agentName=='$pattern'].[agentId,agentStatus,agentName]" \
            --output text 2>/dev/null)
        
        if [[ -n "$agent_info" ]]; then
            echo "Found agent: $agent_info"
            all_agents="$all_agents$agent_info"$'\n'
        fi
    done
    
    echo "$all_agents"
}

deactivate_bedrock_agent() {
    echo "Checking for existing Bedrock agents..."
    local all_agents=$(get_all_bedrock_agents)
    local deactivated_agents=""
    
    if [[ -n "$all_agents" && "$all_agents" != $'\n' ]]; then
        echo "Found Bedrock agents, deactivating them to prevent conflicts..."
        
        while IFS=$'\t' read -r agent_id agent_status agent_name; do
            if [[ -n "$agent_id" && "$agent_status" != "NOT_PREPARED" ]]; then
                echo "Deactivating agent: $agent_name ($agent_id)"
                
                # Get the current agent's role ARN
                local agent_role_arn=$(aws bedrock-agent get-agent \
                    --agent-id "$agent_id" \
                    --profile "$AWS_PROFILE" \
                    --query 'agent.agentResourceRoleArn' \
                    --output text 2>/dev/null)
                
                if [[ -n "$agent_role_arn" && "$agent_role_arn" != "None" ]]; then
                    aws bedrock-agent update-agent \
                        --agent-id "$agent_id" \
                        --agent-name "deactivated-agent-${ENVIRONMENT}-$(date +%s)" \
                        --agent-resource-role-arn "$agent_role_arn" \
                        --foundation-model "anthropic.claude-3-haiku-20240307-v1:0" \
                        --instruction "Temporarily deactivated for deployment to prevent conflicts during infrastructure updates" \
                        --idle-session-ttl-in-seconds 1800 \
                        --profile "$AWS_PROFILE" > /dev/null
                    
                    deactivated_agents="$deactivated_agents$agent_id "
                    echo "Agent $agent_name deactivated successfully"
                else
                    echo "Warning: Could not retrieve agent role ARN for $agent_name, skipping deactivation"
                fi
            elif [[ -n "$agent_id" ]]; then
                echo "Agent $agent_name already in NOT_PREPARED state"
                deactivated_agents="$deactivated_agents$agent_id "
            fi
        done <<< "$all_agents"
        
        # Save all deactivated agent IDs for reactivation
        echo "$deactivated_agents" > .bedrock_agent_ids
        echo "All agents deactivated successfully"
    else
        echo "No existing Bedrock agents found"
        echo "" > .bedrock_agent_ids
    fi
}

reactivate_bedrock_agent() {
    if [[ -f ".bedrock_agent_ids" ]]; then
        echo "Reactivating deactivated Bedrock agents..."
        
        # Get all deactivated agents
        local deactivated_agents=$(aws bedrock-agent list-agents \
            --profile "$AWS_PROFILE" \
            --query "agentSummaries[?contains(agentName, 'deactivated-agent-${ENVIRONMENT}')].{AgentId:agentId,AgentName:agentName}" \
            --output text 2>/dev/null)
        
        if [[ -n "$deactivated_agents" && "$deactivated_agents" != $'\n' ]]; then
            echo "Found deactivated agents, renaming them back..."
            
            while IFS=$'\t' read -r agent_id agent_name; do
                if [[ -n "$agent_id" ]]; then
                    # Determine the correct agent name based on CDK outputs
                    local new_agent_name=""
                    
                    # Check if this is the document analysis agent
                    local doc_agent_id=$(get_output "BedrockAgentAgentIdDocumentAnalysis09FE3522" 2>/dev/null)
                    if [[ -z "$doc_agent_id" ]]; then
                        doc_agent_id=$(get_output "BedrockAgentId" 2>/dev/null)
                    fi
                    
                    local quote_agent_id=$(get_output "BedrockAgentAgentIdQuoteGeneration15D5E305" 2>/dev/null)
                    local router_agent_id=$(get_output "BedrockAgentAgentIdRouter82F122E7" 2>/dev/null)
                    
                    if [[ "$agent_id" == "$doc_agent_id" ]]; then
                        new_agent_name="document-analysis-agent-v3-${ENVIRONMENT}"
                    elif [[ "$agent_id" == "$quote_agent_id" ]]; then
                        new_agent_name="quote-generation-agent-v1-${ENVIRONMENT}"
                    elif [[ "$agent_id" == "$router_agent_id" ]]; then
                        new_agent_name="request-router-agent-v1-${ENVIRONMENT}"
                    else
                        echo "Warning: Unknown agent $agent_id, skipping..."
                        continue
                    fi
                    
                    echo "Reactivating agent: $agent_name -> $new_agent_name"
                    
                    # Get the current agent's role ARN
                    local agent_role_arn=$(aws bedrock-agent get-agent \
                        --agent-id "$agent_id" \
                        --profile "$AWS_PROFILE" \
                        --query 'agent.agentResourceRoleArn' \
                        --output text 2>/dev/null)
                    
                    if [[ -n "$agent_role_arn" && "$agent_role_arn" != "None" ]]; then
                        # Determine the correct instruction and foundation model for each agent
                        local instruction=""
                        local foundation_model="anthropic.claude-3-haiku-20240307-v1:0"
                        
                        if [[ "$new_agent_name" == *"document-analysis"* ]]; then
                            instruction="Advanced document analysis agent with hierarchical search capabilities for comprehensive information retrieval with Aurora pgvector backend"
                        elif [[ "$new_agent_name" == *"quote-generation"* ]]; then
                            instruction="Specialized agent for generating manufacturing quotes and cost estimates using historical data"
                        elif [[ "$new_agent_name" == *"router"* ]]; then
                            instruction="Intelligent request routing agent that analyzes user queries and routes them to appropriate specialized agents"
                        fi
                        
                        aws bedrock-agent update-agent \
                            --agent-id "$agent_id" \
                            --agent-name "$new_agent_name" \
                            --agent-resource-role-arn "$agent_role_arn" \
                            --foundation-model "$foundation_model" \
                            --instruction "$instruction" \
                            --idle-session-ttl-in-seconds 1800 \
                            --profile "$AWS_PROFILE" > /dev/null
                        
                        echo "Agent reactivated as: $new_agent_name"
                    else
                        echo "Warning: Could not retrieve agent role ARN for $agent_name, skipping reactivation"
                    fi
                fi
            done <<< "$deactivated_agents"
        else
            echo "No deactivated agents found"
        fi
        
        # Get the new agent info from CloudFormation for preparation
        local doc_agent_id=$(get_output "BedrockAgentAgentIdDocumentAnalysis09FE3522")
        local doc_alias_id=$(get_output "BedrockAgentAgentAliasIdDocumentAnalysis7843B292")
        local quote_agent_id=$(get_output "BedrockAgentAgentIdQuoteGeneration15D5E305" 2>/dev/null)
        local quote_alias_id=$(get_output "BedrockAgentAgentAliasIdQuoteGeneration37BE07B4" 2>/dev/null)
        local router_agent_id=$(get_output "BedrockAgentAgentIdRouter82F122E7" 2>/dev/null)
        local router_alias_id=$(get_output "BedrockAgentAgentAliasIdRouterB7F7AC3F" 2>/dev/null)
        
        # Also get legacy outputs for backward compatibility
        if [[ -z "$doc_agent_id" ]]; then
            doc_agent_id=$(get_output "BedrockAgentId")
            doc_alias_id=$(get_output "BedrockAgentAliasId")
        fi
        
        # Prepare all agents after reactivation
        if [[ -n "$doc_agent_id" ]]; then
            echo "Preparing Document Analysis agent: $doc_agent_id"
            aws bedrock-agent prepare-agent \
                --agent-id "$doc_agent_id" \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            echo "Document Analysis Agent ID: $doc_agent_id, Alias ID: $doc_alias_id"
        fi
        
        if [[ -n "$quote_agent_id" ]]; then
            echo "Preparing Quote Generation agent: $quote_agent_id"
            aws bedrock-agent prepare-agent \
                --agent-id "$quote_agent_id" \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            echo "Quote Generation Agent ID: $quote_agent_id, Alias ID: $quote_alias_id"
        fi
        
        if [[ -n "$router_agent_id" ]]; then
            echo "Preparing Router agent: $router_agent_id"
            aws bedrock-agent prepare-agent \
                --agent-id "$router_agent_id" \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            echo "Router Agent ID: $router_agent_id, Alias ID: $router_alias_id"
        fi
        
        echo "All Bedrock agents reactivated and prepared successfully"
        
        # Update SSM parameters for all three agents
        echo "Updating SSM parameters for three-agent system..."
        
        if [[ -n "$doc_agent_id" && -n "$doc_alias_id" ]]; then
            aws ssm put-parameter \
                --name "/primer/${ENVIRONMENT}/bedrock_agent_id_document_analysis" \
                --value "$doc_agent_id" \
                --type "String" \
                --overwrite \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            aws ssm put-parameter \
                --name "/primer/${ENVIRONMENT}/bedrock_agent_alias_id_document_analysis" \
                --value "$doc_alias_id" \
                --type "String" \
                --overwrite \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            echo "✓ Document Analysis agent SSM parameters updated"
        fi
        
        if [[ -n "$quote_agent_id" && -n "$quote_alias_id" ]]; then
            aws ssm put-parameter \
                --name "/primer/${ENVIRONMENT}/bedrock_agent_id_quote_generation" \
                --value "$quote_agent_id" \
                --type "String" \
                --overwrite \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            aws ssm put-parameter \
                --name "/primer/${ENVIRONMENT}/bedrock_agent_alias_id_quote_generation" \
                --value "$quote_alias_id" \
                --type "String" \
                --overwrite \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            echo "✓ Quote Generation agent SSM parameters updated"
        fi
        
        if [[ -n "$router_agent_id" && -n "$router_alias_id" ]]; then
            aws ssm put-parameter \
                --name "/primer/${ENVIRONMENT}/bedrock_agent_id_router" \
                --value "$router_agent_id" \
                --type "String" \
                --overwrite \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            aws ssm put-parameter \
                --name "/primer/${ENVIRONMENT}/bedrock_agent_alias_id_router" \
                --value "$router_alias_id" \
                --type "String" \
                --overwrite \
                --profile "$AWS_PROFILE" > /dev/null 2>&1
            echo "✓ Router agent SSM parameters updated"
        fi
        
        # Clean up temporary file
        rm -f .bedrock_agent_ids
    elif [[ -f ".bedrock_agent_id" ]]; then
        # Legacy support for single agent file
        echo "Found legacy agent file, cleaning up..."
        rm -f .bedrock_agent_id
    fi
}

echo "Running $COMMAND for Primer AI Platform with profile: $AWS_PROFILE"

if [[ "$COMMAND" == "destroy" ]]; then
    # Deactivate Bedrock agent before destroying infrastructure
    deactivate_bedrock_agent
    
    # Destroy CDK stacks in reverse order
    echo "Destroying CDK infrastructure..."
    export AWS_PROFILE="$AWS_PROFILE"
    
    # Destroy main stack first
    cdk destroy "$STACK_NAME" --profile "$AWS_PROFILE" --force
    
    # Destroy ECR stack
    cdk destroy "PrimerAiEcrStack" --profile "$AWS_PROFILE" --force
    
    echo "Stack destruction completed!"
    exit 0
fi

# Deploy ECR stack first
echo "Deploying ECR repositories..."
export AWS_PROFILE="$AWS_PROFILE"
cdk deploy "PrimerAiEcrStack" --profile "$AWS_PROFILE" --require-approval never --context environment="$ENVIRONMENT"

# Build and push Lambda container images to ECR BEFORE main CDK deployment
echo "Building and pushing Lambda container images..."
if [[ -f "deployment/lambda/build.sh" ]]; then
    cd deployment/lambda
    
    # Set environment variables for lambda build
    export AWS_REGION=$(aws configure get region --profile "$AWS_PROFILE" || echo "us-east-1")
    export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --profile "$AWS_PROFILE" --query Account --output text)
    export ENVIRONMENT="$ENVIRONMENT"
    export IMAGE_TAG="latest"
    
    echo "Lambda build parameters:"
    echo "  AWS_REGION: $AWS_REGION"
    echo "  AWS_ACCOUNT_ID: $AWS_ACCOUNT_ID"
    echo "  ENVIRONMENT: $ENVIRONMENT"
    echo "  IMAGE_TAG: $IMAGE_TAG"
    
    # Make build script executable
    chmod +x build.sh
    
    # Build and push ALL container images (including auth functions)
    echo "Building and pushing all Lambda container images..."
    ./build.sh deploy-all
    
    if [[ $? -ne 0 ]]; then
        echo "Error: Lambda container build failed"
        cd ../..
        exit 1
    fi
    
    cd ../..
    echo "All Lambda container images built and pushed successfully!"
else
    echo "Error: deployment/lambda/build.sh not found"
    exit 1
fi

# Deactivate Bedrock agent before CDK deployment to prevent ActionGroup conflicts
deactivate_bedrock_agent

# Deploy main CDK stack
echo "Deploying CDK infrastructure..."
if [[ -n "$EXTERNAL_S3_BUCKET" ]]; then
    echo "Granting Lambda/ECS access to external S3 bucket: $EXTERNAL_S3_BUCKET"
    cdk deploy "$STACK_NAME" --profile "$AWS_PROFILE" --require-approval never --context externalS3Bucket="$EXTERNAL_S3_BUCKET" --context environment="$ENVIRONMENT"
else
    cdk deploy "$STACK_NAME" --profile "$AWS_PROFILE" --require-approval never --context environment="$ENVIRONMENT"
fi

# Get stack outputs
echo "Retrieving stack outputs..."
get_output() {
    aws cloudformation describe-stacks \
        --stack-name "$STACK_NAME" \
        --profile "$AWS_PROFILE" \
        --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" \
        --output text
}

# Get outputs needed for deployments
API_GATEWAY_URL=$(get_output "ApiGatewayUrl")
CHATBOT_LAMBDA_NAME=$(get_output "ChatbotLambdaFunctionName")
DATA_LOAD_LAMBDA_NAME=$(get_output "DataLoadTriggerLambdaFunctionName")
FRONTEND_BUCKET_NAME=$(aws cloudformation describe-stacks \
    --stack-name "$STACK_NAME" \
    --profile "$AWS_PROFILE" \
    --query "Stacks[0].Outputs[?OutputKey=='FrontendBucketName'].OutputValue" \
    --output text 2>/dev/null || echo "")

CLOUDFRONT_DISTRIBUTION_ID=$(get_output "CloudFrontDistributionId")

# If FrontendBucketName output doesn't exist, try to get bucket name from resources
if [[ -z "$FRONTEND_BUCKET_NAME" ]]; then
    FRONTEND_BUCKET_NAME=$(aws cloudformation list-stack-resources \
        --stack-name "$STACK_NAME" \
        --profile "$AWS_PROFILE" \
        --query "StackResourceSummaries[?contains(LogicalResourceId, 'frontend_bucket')].PhysicalResourceId" \
        --output text 2>/dev/null || echo "")
fi

echo "Stack outputs retrieved:"
echo "  API Gateway URL: $API_GATEWAY_URL"
echo "  Chatbot Lambda: $CHATBOT_LAMBDA_NAME"
echo "  Data Load Lambda: $DATA_LOAD_LAMBDA_NAME"
echo "  Frontend Bucket: $FRONTEND_BUCKET_NAME"
echo "  CloudFront Distribution: $CLOUDFRONT_DISTRIBUTION_ID"

# Deploy Lambda functions (update function code with new images)
echo "Updating Lambda functions with new container images..."
if [[ -f "deployment/lambda/deploy.sh" ]]; then
    cd deployment/lambda
    
    # Set environment variables for lambda deployment
    export AWS_REGION=$(aws configure get region --profile "$AWS_PROFILE" || echo "us-east-1")
    export AWS_ACCOUNT_ID=$(aws sts get-caller-identity --profile "$AWS_PROFILE" --query Account --output text)
    export ENV_SUFFIX="$ENVIRONMENT"
    export IMAGE_TAG="latest"
    export CHATBOT_FUNCTION_NAME="$CHATBOT_LAMBDA_NAME"
    export DATA_LOAD_FUNCTION_NAME="$DATA_LOAD_LAMBDA_NAME"
    export AUTH_AUTHORIZER_FUNCTION_NAME="primer-ai-platform-lambda-auth-authorizer-${ENVIRONMENT}"
    export AUTH_ENDPOINTS_FUNCTION_NAME="primer-ai-platform-lambda-auth-endpoints-${ENVIRONMENT}"
    export SEED_USERS_FUNCTION_NAME="primer-ai-platform-lambda-seed-users-${ENVIRONMENT}"
    
    echo "Lambda deployment parameters:"
    echo "  AWS_REGION: $AWS_REGION"
    echo "  AWS_ACCOUNT_ID: $AWS_ACCOUNT_ID"
    echo "  ENV_SUFFIX: $ENV_SUFFIX"
    echo "  IMAGE_TAG: $IMAGE_TAG"
    echo "  CHATBOT_FUNCTION_NAME: $CHATBOT_FUNCTION_NAME"
    echo "  DATA_LOAD_FUNCTION_NAME: $DATA_LOAD_FUNCTION_NAME"
    echo "  AUTH_AUTHORIZER_FUNCTION_NAME: $AUTH_AUTHORIZER_FUNCTION_NAME"
    echo "  AUTH_ENDPOINTS_FUNCTION_NAME: $AUTH_ENDPOINTS_FUNCTION_NAME"
    echo "  SEED_USERS_FUNCTION_NAME: $SEED_USERS_FUNCTION_NAME"
    
    # Make deploy script executable
    chmod +x deploy.sh
    
    # Update Lambda functions to use new images
    echo "Updating Lambda function code..."
    ./deploy.sh update-all
    
    if [[ $? -eq 0 ]]; then
        echo "Lambda deployment completed successfully!"
    else
        echo "Error: Lambda function update failed"
        cd ../..
        exit 1
    fi
    
    cd ../..
else
    echo "Warning: Lambda deploy script not found, skipping Lambda deployment"
fi

# Deploy data-loader (ECS container) if available
if [[ -d "deployment/data-loader" ]] && [[ -f "deployment/data-loader/deploy.sh" ]]; then
    echo "Deploying data-loader container to ECS..."
    
    # Get ECS outputs for data-loader deployment
    ECS_CLUSTER_NAME=$(get_output "EcsClusterName")
    ECS_BATCH_PROCESSOR_ECR_REPO_URI=$(get_output "EcsBatchProcessorRepositoryUri")
    
    if [[ -z "$ECS_CLUSTER_NAME" ]] || [[ -z "$ECS_BATCH_PROCESSOR_ECR_REPO_URI" ]]; then
        echo "Warning: Required ECS outputs not available for data-loader deployment"
        echo "  ECS_CLUSTER_NAME: $ECS_CLUSTER_NAME"
        echo "  ECS_BATCH_PROCESSOR_ECR_REPO_URI: $ECS_BATCH_PROCESSOR_ECR_REPO_URI"
        echo "Skipping data-loader deployment"
    else
        cd deployment/data-loader
        
        echo "Deploying data-loader with:"
        echo "  ECR_REPO: $ECS_BATCH_PROCESSOR_ECR_REPO_URI"
        echo "  ECS_CLUSTER: $ECS_CLUSTER_NAME"
        echo "  AWS_PROFILE: $AWS_PROFILE"
        echo "  AWS_REGION: $AWS_REGION"
        
        # Make deploy script executable
        chmod +x deploy.sh
        
        # Deploy data-loader container
        ./deploy.sh \
            --ecr-repo "$ECS_BATCH_PROCESSOR_ECR_REPO_URI" \
            --profile "$AWS_PROFILE" \
            --region "$AWS_REGION" \
            --cluster "$ECS_CLUSTER_NAME" \
            --service "primer-data-loader-service"
        
        cd ../..
        echo "Data-loader deployment completed successfully!"
    fi
else
    echo "Warning: deployment/data-loader directory or deploy.sh not found"
    echo "Skipping data-loader deployment"
fi

# Execute chatbot (React frontend) deployment
if [[ -d "deployment/chatbot" ]] && [[ -f "deployment/chatbot/package.json" ]]; then
    echo "Deploying React frontend to S3..."
    
    if [[ -z "$API_GATEWAY_URL" ]] || [[ -z "$FRONTEND_BUCKET_NAME" ]]; then
        echo "Error: Required outputs not available for frontend deployment"
        echo "  API_GATEWAY_URL: $API_GATEWAY_URL"
        echo "  FRONTEND_BUCKET_NAME: $FRONTEND_BUCKET_NAME"
        exit 1
    fi
    
    cd deployment/chatbot
    
    # Install dependencies if needed
    if [[ ! -d "node_modules" ]]; then
        echo "Installing npm dependencies..."
        npm install
    fi
    
    # Set environment variables and deploy
    echo "Deploying frontend with:"
    echo "  S3_BUCKET_NAME=$FRONTEND_BUCKET_NAME"
    echo "  REACT_APP_API_URL=/api/chat"
    echo "  AWS_PROFILE=$AWS_PROFILE"
    echo "  CLOUDFRONT_DISTRIBUTION_ID=$CLOUDFRONT_DISTRIBUTION_ID"
    
    AWS_PROFILE="$AWS_PROFILE" \
    S3_BUCKET_NAME="$FRONTEND_BUCKET_NAME" \
    REACT_APP_API_URL="/api/chat" \
    CLOUDFRONT_DISTRIBUTION_ID="$CLOUDFRONT_DISTRIBUTION_ID" \
    npm run deploy
    
    cd ../..
    echo "Frontend deployment completed successfully!"
else
    echo "Warning: deployment/chatbot directory or package.json not found"
    echo "CDK deployment completed, but frontend deployment skipped"
fi

# Reactivate Bedrock agent after all deployments are complete
reactivate_bedrock_agent

echo ""
echo "🎉 Primer AI Platform deployment completed successfully!"
echo ""
echo "📋 Deployment Summary:"
echo "  Environment: $ENVIRONMENT"
echo "  Stack Name: $STACK_NAME"
echo "  API Gateway URL: $API_GATEWAY_URL"
echo "  Frontend Bucket: $FRONTEND_BUCKET_NAME"
echo ""
echo "🚀 Your AI Document Analysis Platform is ready to use!"