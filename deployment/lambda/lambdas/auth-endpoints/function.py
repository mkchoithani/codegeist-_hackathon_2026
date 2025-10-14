import json
import jwt
import hashlib
import os
import boto3
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, Optional

# Environment variables
JWT_SECRET = os.environ.get('JWT_SECRET', 'your-secret-key-change-in-production')
JWT_EXPIRY_HOURS = int(os.environ.get('JWT_EXPIRY_HOURS', '24'))
USERS_TABLE_NAME = os.environ.get('USERS_TABLE_NAME', 'primer-users-dev')

# DynamoDB client
dynamodb = boto3.resource('dynamodb')
users_table = dynamodb.Table(USERS_TABLE_NAME)

def lambda_handler(event: Dict[str, Any], context) -> Dict[str, Any]:
    """
    Authentication endpoints handler
    Handles /auth/login, /auth/logout, /auth/verify, /auth/register
    """
    print(f"Auth event: {json.dumps(event, default=str)}")
    
    try:
        # Handle CORS preflight
        if event.get('httpMethod') == 'OPTIONS':
            return cors_response(200, {})
        
        # Extract path and method
        path = event.get('path', '')
        method = event.get('httpMethod', 'GET')
        
        # Route to appropriate handler
        if path.endswith('/login') and method == 'POST':
            return handle_login(event)
        elif path.endswith('/logout') and method == 'POST':
            return handle_logout(event)
        elif path.endswith('/verify') and method == 'POST':
            return handle_verify(event)
        elif path.endswith('/register') and method == 'POST':
            return handle_register(event)
        else:
            return cors_response(404, {'error': 'Endpoint not found'})
            
    except Exception as e:
        print(f"Auth handler error: {str(e)}")
        return cors_response(500, {'error': 'Internal server error'})

def handle_login(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle user login"""
    try:
        body = json.loads(event.get('body', '{}'))
        email = body.get('email', '').lower().strip()
        password = body.get('password', '')
        
        if not email or not password:
            return cors_response(400, {'error': 'Email and password are required'})
        
        # Get user from database
        user = get_user_by_email(email)
        if not user:
            return cors_response(401, {'error': 'Invalid credentials'})
        
        # Verify password
        if not verify_password(password, user['password_hash']):
            return cors_response(401, {'error': 'Invalid credentials'})
        
        # Generate JWT token
        token_payload = {
            'user_id': user['user_id'],
            'email': user['email'],
            'role': user.get('role', 'user'),
            'iat': datetime.utcnow(),
            'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRY_HOURS)
        }
        
        token = jwt.encode(token_payload, JWT_SECRET, algorithm='HS256')
        
        # Update last login
        update_last_login(user['user_id'])
        
        return cors_response(200, {
            'token': token,
            'user': {
                'id': user['user_id'],
                'email': user['email'],
                'name': user.get('name', ''),
                'role': user.get('role', 'user')
            },
            'expires_in': JWT_EXPIRY_HOURS * 3600  # seconds
        })
        
    except Exception as e:
        print(f"Login error: {str(e)}")
        return cors_response(500, {'error': 'Login failed'})

def handle_register(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle user registration"""
    try:
        body = json.loads(event.get('body', '{}'))
        email = body.get('email', '').lower().strip()
        password = body.get('password', '')
        name = body.get('name', '').strip()
        
        if not email or not password or not name:
            return cors_response(400, {'error': 'Email, password, and name are required'})
        
        if len(password) < 8:
            return cors_response(400, {'error': 'Password must be at least 8 characters'})
        
        # Check if user already exists
        if get_user_by_email(email):
            return cors_response(409, {'error': 'User already exists'})
        
        # Create new user
        user_id = str(uuid.uuid4())
        password_hash = hash_password(password)
        
        user_data = {
            'user_id': user_id,
            'email': email,
            'name': name,
            'password_hash': password_hash,
            'role': 'user',
            'created_at': datetime.utcnow().isoformat(),
            'last_login': None,
            'active': True
        }
        
        # Save to database
        users_table.put_item(Item=user_data)
        
        # Generate JWT token
        token_payload = {
            'user_id': user_id,
            'email': email,
            'role': 'user',
            'iat': datetime.utcnow(),
            'exp': datetime.utcnow() + timedelta(hours=JWT_EXPIRY_HOURS)
        }
        
        token = jwt.encode(token_payload, JWT_SECRET, algorithm='HS256')
        
        return cors_response(201, {
            'token': token,
            'user': {
                'id': user_id,
                'email': email,
                'name': name,
                'role': 'user'
            },
            'expires_in': JWT_EXPIRY_HOURS * 3600
        })
        
    except Exception as e:
        print(f"Registration error: {str(e)}")
        return cors_response(500, {'error': 'Registration failed'})

def handle_verify(event: Dict[str, Any]) -> Dict[str, Any]:
    """Verify JWT token"""
    try:
        # Extract token from Authorization header
        headers = event.get('headers', {})
        auth_header = headers.get('Authorization') or headers.get('authorization')
        
        if not auth_header or not auth_header.startswith('Bearer '):
            return cors_response(401, {'error': 'No valid token provided'})
        
        token = auth_header[7:]  # Remove "Bearer " prefix
        
        # Decode and verify token
        try:
            decoded = jwt.decode(token, JWT_SECRET, algorithms=['HS256'])
        except jwt.ExpiredSignatureError:
            return cors_response(401, {'error': 'Token has expired'})
        except jwt.InvalidTokenError:
            return cors_response(401, {'error': 'Invalid token'})
        
        # Get user from database
        user = get_user_by_id(decoded['user_id'])
        if not user or not user.get('active'):
            return cors_response(401, {'error': 'User not found or inactive'})
        
        return cors_response(200, {
            'valid': True,
            'user': {
                'id': user['user_id'],
                'email': user['email'],
                'name': user.get('name', ''),
                'role': user.get('role', 'user')
            }
        })
        
    except Exception as e:
        print(f"Token verification error: {str(e)}")
        return cors_response(500, {'error': 'Token verification failed'})

def handle_logout(event: Dict[str, Any]) -> Dict[str, Any]:
    """Handle user logout (client-side token removal)"""
    return cors_response(200, {'message': 'Logged out successfully'})

def get_user_by_email(email: str) -> Optional[Dict[str, Any]]:
    """Get user by email"""
    try:
        # Note: This requires a GSI on email field
        response = users_table.scan(
            FilterExpression='email = :email',
            ExpressionAttributeValues={':email': email}
        )
        items = response.get('Items', [])
        return items[0] if items else None
        
    except Exception as e:
        print(f"Error getting user by email: {str(e)}")
        return None

def get_user_by_id(user_id: str) -> Optional[Dict[str, Any]]:
    """Get user by ID"""
    try:
        response = users_table.get_item(Key={'user_id': user_id})
        return response.get('Item')
        
    except Exception as e:
        print(f"Error getting user by ID: {str(e)}")
        return None

def hash_password(password: str) -> str:
    """Hash password using SHA-256"""
    return hashlib.sha256(password.encode()).hexdigest()

def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against hash"""
    return hashlib.sha256(password.encode()).hexdigest() == password_hash

def update_last_login(user_id: str):
    """Update user's last login timestamp"""
    try:
        users_table.update_item(
            Key={'user_id': user_id},
            UpdateExpression='SET last_login = :timestamp',
            ExpressionAttributeValues={
                ':timestamp': datetime.utcnow().isoformat()
            }
        )
    except Exception as e:
        print(f"Error updating last login: {str(e)}")

def cors_response(status_code: int, body: Dict[str, Any]) -> Dict[str, Any]:
    """Return CORS-enabled response"""
    return {
        'statusCode': status_code,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token',
            'Access-Control-Allow-Methods': 'GET,POST,OPTIONS',
            'Access-Control-Max-Age': '86400'
        },
        'body': json.dumps(body, default=str)
    }