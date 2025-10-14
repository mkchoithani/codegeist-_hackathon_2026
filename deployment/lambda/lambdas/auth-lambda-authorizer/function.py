import json
import jwt
import os
import boto3
from typing import Dict, Any, Optional

# Environment variables
JWT_SECRET = os.environ.get('JWT_SECRET', 'your-secret-key-change-in-production')
USERS_TABLE_NAME = os.environ.get('USERS_TABLE_NAME', 'primer-users-dev')

# DynamoDB client
dynamodb = boto3.resource('dynamodb')
users_table = dynamodb.Table(USERS_TABLE_NAME)

def lambda_handler(event: Dict[str, Any], context) -> Dict[str, Any]:
    """
    Lambda Authorizer for API Gateway
    Validates JWT tokens and returns IAM policy
    """
    print(f"Authorizer event: {json.dumps(event, default=str)}")
    
    try:
        # Extract token from Authorization header
        token = extract_token(event)
        if not token:
            print("No token found in request")
            raise Exception('Unauthorized')
        
        # Validate and decode JWT token
        decoded_token = validate_jwt_token(token)
        if not decoded_token:
            print("Invalid or expired token")
            raise Exception('Unauthorized')
        
        user_id = decoded_token.get('user_id')
        email = decoded_token.get('email')
        
        if not user_id or not email:
            print("Token missing required fields")
            raise Exception('Unauthorized')
        
        # Verify user exists in database
        user = get_user_from_db(user_id)
        if not user or user.get('email') != email:
            print(f"User not found or email mismatch: {user_id}")
            raise Exception('Unauthorized')
        
        # Generate IAM policy
        policy = generate_policy(user_id, 'Allow', event['methodArn'])
        
        # Add user context to the policy
        policy['context'] = {
            'userId': user_id,
            'email': email,
            'role': user.get('role', 'user')
        }
        
        print(f"Authorization successful for user: {email}")
        return policy
        
    except Exception as e:
        print(f"Authorization failed: {str(e)}")
        # Return explicit deny policy
        return generate_policy('user', 'Deny', event['methodArn'])

def extract_token(event: Dict[str, Any]) -> Optional[str]:
    """Extract JWT token from Lambda authorizer event"""
    try:
        # For Lambda authorizer, token comes in authorizationToken field
        auth_header = event.get('authorizationToken')
        
        if not auth_header:
            print("No authorizationToken found in event")
            return None
            
        # Extract token from "Bearer <token>" format
        if auth_header.startswith('Bearer '):
            return auth_header[7:]  # Remove "Bearer " prefix
            
        return auth_header
        
    except Exception as e:
        print(f"Error extracting token: {str(e)}")
        return None

def validate_jwt_token(token: str) -> Optional[Dict[str, Any]]:
    """Validate and decode JWT token"""
    try:
        # Decode and verify JWT token
        decoded = jwt.decode(
            token, 
            JWT_SECRET, 
            algorithms=['HS256'],
            options={
                'verify_exp': True,
                'verify_iat': True,
                'verify_signature': True
            }
        )
        
        print(f"Token decoded successfully for user: {decoded.get('email')}")
        return decoded
        
    except jwt.ExpiredSignatureError:
        print("Token has expired")
        return None
    except jwt.InvalidTokenError as e:
        print(f"Invalid token: {str(e)}")
        return None
    except Exception as e:
        print(f"Token validation error: {str(e)}")
        return None

def get_user_from_db(user_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve user from DynamoDB"""
    try:
        response = users_table.get_item(Key={'user_id': user_id})
        return response.get('Item')
        
    except Exception as e:
        print(f"Error retrieving user from database: {str(e)}")
        return None

def generate_policy(principal_id: str, effect: str, resource: str) -> Dict[str, Any]:
    """Generate IAM policy for API Gateway"""
    
    # Extract API Gateway ARN components
    tmp = resource.split(':')
    api_gateway_arn_tmp = tmp[5].split('/')
    aws_account_id = tmp[4]
    region = tmp[3]
    rest_api_id = api_gateway_arn_tmp[0]
    stage = api_gateway_arn_tmp[1]
    
    policy = {
        'principalId': principal_id,
        'policyDocument': {
            'Version': '2012-10-17',
            'Statement': [
                {
                    'Action': 'execute-api:Invoke',
                    'Effect': effect,
                    'Resource': f'arn:aws:execute-api:{region}:{aws_account_id}:{rest_api_id}/{stage}/*'
                }
            ]
        }
    }
    
    return policy

def handle_cors_preflight(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle CORS preflight requests"""
    return {
        'statusCode': 200,
        'headers': {
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token',
            'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
            'Access-Control-Max-Age': '86400'
        },
        'body': ''
    }