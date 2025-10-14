import json
import boto3
import hashlib
import uuid
from datetime import datetime
import os

# Environment variables
USERS_TABLE_NAME = os.environ.get('USERS_TABLE_NAME', 'primer-users-dev')

# DynamoDB client
dynamodb = boto3.resource('dynamodb')
users_table = dynamodb.Table(USERS_TABLE_NAME)

def lambda_handler(event, context):
    """
    Seed the users table with a default admin user for POC
    """
    try:
        # Default POC user
        default_user = {
            'user_id': str(uuid.uuid4()),
            'email': 'admin@primer.com',
            'name': 'Primer Admin',
            'password_hash': hash_password('admin123'),  # Simple password for POC
            'role': 'admin',
            'created_at': datetime.utcnow().isoformat(),
            'last_login': None,
            'active': True
        }
        
        # Check if user already exists
        existing_users = users_table.scan(
            FilterExpression='email = :email',
            ExpressionAttributeValues={':email': 'admin@primer.com'}
        )
        
        if existing_users['Items']:
            return {
                'statusCode': 200,
                'body': json.dumps({
                    'message': 'Default user already exists',
                    'user': {
                        'email': 'admin@primer.com',
                        'name': 'Primer Admin'
                    }
                })
            }
        
        # Create default user
        users_table.put_item(Item=default_user)
        
        # Also create a regular user for testing
        regular_user = {
            'user_id': str(uuid.uuid4()),
            'email': 'user@primer.com',
            'name': 'Primer User',
            'password_hash': hash_password('user123'),  # Simple password for POC
            'role': 'user',
            'created_at': datetime.utcnow().isoformat(),
            'last_login': None,
            'active': True
        }
        
        users_table.put_item(Item=regular_user)
        
        return {
            'statusCode': 200,
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*'
            },
            'body': json.dumps({
                'message': 'Users seeded successfully',
                'users': [
                    {
                        'email': 'admin@primer.com',
                        'password': 'admin123',
                        'role': 'admin',
                        'name': 'Primer Admin'
                    },
                    {
                        'email': 'user@primer.com', 
                        'password': 'user123',
                        'role': 'user',
                        'name': 'Primer User'
                    }
                ],
                'note': 'These are POC credentials - change in production!'
            })
        }
        
    except Exception as e:
        print(f"Error seeding users: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*'
            },
            'body': json.dumps({
                'error': 'Failed to seed users',
                'details': str(e)
            })
        }

def hash_password(password: str) -> str:
    """Hash password using SHA-256"""
    return hashlib.sha256(password.encode()).hexdigest()