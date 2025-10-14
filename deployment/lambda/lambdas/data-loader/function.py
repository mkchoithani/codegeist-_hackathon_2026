"""
Data Loader Lambda - S3 Object Discovery and SQS Queue Manager

This Lambda function searches S3 buckets for objects matching specified criteria
and queues them for processing via SQS. Designed for batch data processing workflows.

Key Features:
- Flexible S3 object matching with prefix and pattern filters
- Batch SQS message sending for efficiency
- Progress tracking and error handling
- Supports large buckets with pagination
- Configurable message batching and retry logic

Event Format:
{
    "bucket": "my-data-bucket",
    "prefix": "data/parquet/",
    "queue_url": "https://sqs.us-east-1.amazonaws.com/123456789012/processing-queue",
    "matching": {
        "suffixes": [".txt", ".json", ".csv", ".xml", ".pdf", ".xls", ".xlsx", ".xlsm", ".doc", ".docx"],
        "contains": "dataset=inventory",
        "exclude": ["_temp", ".tmp"],
        "max_size_mb": 100,
        "min_size_mb": 0.1
    },
    "batch_size": 10,
    "max_objects": 1000
}
"""

import json
import os
import boto3
import re
from typing import List, Dict, Any, Optional
from datetime import datetime
from urllib.parse import unquote_plus

# AWS clients
s3_client = boto3.client('s3')
sqs_client = boto3.client('sqs')
ecs_client = boto3.client('ecs')

# Configuration
DEFAULT_BATCH_SIZE = 10  # SQS batch limit
MAX_BATCH_SIZE = 10
DEFAULT_MAX_OBJECTS = 1000


def lambda_handler(event, context):
    """
    Main handler for S3 object discovery and SQS queuing.
    
    Event can be:
    1. Direct invocation with search parameters
    2. S3 event notification (auto-discovery mode)
    3. Scheduled event (periodic discovery)
    """
    
    print(f"🚀 Data Loader started - v2.1")
    print(f"📋 Event: {json.dumps(event, default=str)}")
    
    try:
        # Handle different event sources
        if 'Records' in event and event['Records'][0].get('eventSource') == 'aws:s3':
            # S3 event notification - auto-discovery mode
            return handle_s3_event(event, context)
        else:
            # Direct invocation - search and queue mode
            return handle_search_and_queue(event, context)
            
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': str(e),
                'type': type(e).__name__
            })
        }


def handle_s3_event(event, context):
    """Handle S3 event notification - queue the specific object that triggered the event."""
    
    print("📥 Handling S3 event notification")
    
    # Extract S3 event details
    record = event['Records'][0]
    bucket = record['s3']['bucket']['name']
    key = unquote_plus(record['s3']['object']['key'])
    
    # Get queue URL from environment variable (required for S3 event mode)
    queue_url = os.environ.get('SQS_QUEUE_URL')
    if not queue_url:
        raise ValueError("SQS_QUEUE_URL environment variable required for S3 event mode")
    
    print(f"📦 S3 Object: s3://{bucket}/{key}")
    print(f"📤 Queue URL: {queue_url}")
    
    # Create message for the triggered object
    message = {
        'bucket': bucket,
        'key': key,
        'fileName': key.split('/')[-1],  # Extract filename from key for display
        'size': record['s3']['object'].get('size', 0),
        'event_time': record['eventTime'],
        'event_name': record['eventName'],
        'source': 's3_event'
    }
    
    # Send to SQS
    result = send_messages_to_sqs([message], queue_url)
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'S3 event processed successfully',
            'bucket': bucket,
            'key': key,
            'queue_url': queue_url,
            'messages_sent': result['successful_messages']
        })
    }


def handle_search_and_queue(event, context):
    """Handle search and queue mode - discover objects matching criteria."""
    
    print("🔍 Handling search and queue mode")
    
    # Parse and validate input
    bucket = event.get('bucket')
    prefix = event.get('prefix', '')
    queue_url = event.get('queue_url')
    
    # Check for external S3 bucket from environment if not provided in event
    if not bucket:
        bucket = os.environ.get('EXTERNAL_S3_BUCKET')
        if not bucket:
            raise ValueError("Missing required field: bucket (not provided in event or EXTERNAL_S3_BUCKET environment)")
    
    # Use environment queue URL if not provided in event
    if not queue_url:
        queue_url = os.environ.get('BATCH_PROCESSING_QUEUE_URL')
        if not queue_url:
            raise ValueError("Missing required field: queue_url (not provided in event or BATCH_PROCESSING_QUEUE_URL environment)")
    
    # Parse matching criteria
    matching = event.get('matching', {})
    batch_size = min(event.get('batch_size', DEFAULT_BATCH_SIZE), MAX_BATCH_SIZE)
    max_objects = event.get('max_objects', DEFAULT_MAX_OBJECTS)
    
    print(f"📦 Bucket: {bucket}")
    print(f"📁 Prefix: {prefix}")
    print(f"📤 Queue: {queue_url}")
    print(f"🔍 Matching criteria: {matching}")
    print(f"📊 Batch size: {batch_size}, Max objects: {max_objects}")
    
    # Search S3 for matching objects
    objects = search_s3_objects(bucket, prefix, matching, max_objects)
    print(f"✓ Found {len(objects)} matching objects")
    
    if not objects:
        return {
            'statusCode': 200,
            'body': json.dumps({
                'message': 'No matching objects found',
                'bucket': bucket,
                'prefix': prefix,
                'objects_found': 0
            })
        }
    
    # Send objects to SQS in batches
    result = send_messages_to_sqs(objects, queue_url, batch_size)
    
    # Trigger ECS tasks for processing after queuing messages
    ecs_result = trigger_ecs_tasks(event)
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'Objects queued and ECS tasks triggered successfully',
            'bucket': bucket,
            'prefix': prefix,
            'objects_found': len(objects),
            'messages_sent': result['successful_messages'],
            'failed_messages': result['failed_messages'],
            'ecs_tasks_started': ecs_result['tasks_started'],
            'ecs_tasks_failed': ecs_result['tasks_failed'],
            'queue_url': queue_url
        })
    }


def search_s3_objects(bucket: str, prefix: str, matching: Dict[str, Any], max_objects: int) -> List[Dict[str, Any]]:
    """
    Search S3 bucket for objects matching the specified criteria.
    
    Args:
        bucket: S3 bucket name
        prefix: Object key prefix to search within
        matching: Dict with matching criteria:
            - suffix: Single file extension to match (e.g., ".parquet")
            - suffixes: List of file extensions to match (e.g., [".txt", ".json"])
            - contains: String that must be in the key
            - exclude: List of strings to exclude
            - max_size_mb: Maximum file size in MB
            - min_size_mb: Minimum file size in MB
            Note: If neither suffix nor suffixes is specified, defaults to [".txt", ".json", ".csv", ".xml", ".pdf", ".xls", ".xlsx", ".xlsm", ".doc", ".docx"]
        max_objects: Maximum number of objects to return
    
    Returns:
        List of dicts with object metadata
    """
    
    print(f"🔍 Searching s3://{bucket}/{prefix} with criteria: {matching}")
    
    # Extract matching criteria
    suffix = matching.get('suffix', '')
    suffixes = matching.get('suffixes', [])
    contains = matching.get('contains', '')
    exclude = matching.get('exclude', [])
    max_size_mb = matching.get('max_size_mb')
    min_size_mb = matching.get('min_size_mb')
    
    # If no suffix or suffixes specified, default to allowed extensions
    if not suffix and not suffixes:
        suffixes = ['.txt', '.json', '.csv', '.xml', '.pdf', '.xls', '.xlsx', '.xlsm', '.doc', '.docx']
    
    # Convert size limits to bytes
    max_size_bytes = max_size_mb * 1024 * 1024 if max_size_mb else None
    min_size_bytes = min_size_mb * 1024 * 1024 if min_size_mb else None
    
    matching_objects = []
    continuation_token = None
    
    while len(matching_objects) < max_objects:
        # List objects with pagination
        list_params = {
            'Bucket': bucket,
            'Prefix': prefix,
            'MaxKeys': min(1000, max_objects - len(matching_objects))  # S3 pagination limit
        }
        
        if continuation_token:
            list_params['ContinuationToken'] = continuation_token
        
        try:
            response = s3_client.list_objects_v2(**list_params)
        except Exception as e:
            print(f"❌ Error listing objects: {e}")
            break
        
        # Process objects in this batch
        objects = response.get('Contents', [])
        print(f"   Processing {len(objects)} objects in this batch...")
        
        for obj in objects:
            key = obj['Key']
            size = obj['Size']
            
            # Apply file extension filters
            if suffix and not key.endswith(suffix):
                continue
            elif suffixes and not any(key.endswith(ext) for ext in suffixes):
                continue
                
            if contains and contains not in key:
                continue
                
            if exclude and any(ex in key for ex in exclude):
                continue
                
            if max_size_bytes and size > max_size_bytes:
                continue
                
            if min_size_bytes and size < min_size_bytes:
                continue
            
            # Object matches all criteria
            matching_objects.append({
                'bucket': bucket,
                'key': key,
                'fileName': key.split('/')[-1],  # Extract filename from key for display
                'size': size,
                'last_modified': obj['LastModified'].isoformat(),
                'etag': obj['ETag'].strip('"'),
                'storage_class': obj.get('StorageClass', 'STANDARD'),
                'source': 'search_discovery'
            })
            
            # Stop if we've reached the limit
            if len(matching_objects) >= max_objects:
                break
        
        # Check if there are more objects to process
        if not response.get('IsTruncated', False):
            break
            
        continuation_token = response.get('NextContinuationToken')
        if not continuation_token:
            break
    
    print(f"✓ Found {len(matching_objects)} objects matching criteria")
    
    # Log some examples
    if matching_objects:
        print(f"   Examples:")
        for i, obj in enumerate(matching_objects[:3]):
            size_mb = obj['size'] / (1024 * 1024)
            print(f"   {i+1}. {obj['key']} ({size_mb:.2f} MB)")
        if len(matching_objects) > 3:
            print(f"   ... and {len(matching_objects) - 3} more")
    
    return matching_objects


def send_messages_to_sqs(objects: List[Dict[str, Any]], queue_url: str, batch_size: int = DEFAULT_BATCH_SIZE) -> Dict[str, int]:
    """
    Send objects to SQS queue in batches.
    
    Args:
        objects: List of object metadata dicts
        queue_url: SQS queue URL
        batch_size: Number of messages per batch (max 10 for SQS)
    
    Returns:
        Dict with success/failure counts
    """
    
    print(f"📤 Sending {len(objects)} messages to SQS in batches of {batch_size}")
    
    successful_messages = 0
    failed_messages = 0
    
    # Process in batches (SQS limit is 10 messages per batch)
    for i in range(0, len(objects), batch_size):
        batch = objects[i:i + batch_size]
        
        # Prepare batch messages
        entries = []
        for j, obj in enumerate(batch):
            message_body = json.dumps(obj, default=str)
            
            entries.append({
                'Id': f"msg_{i+j}",
                'MessageBody': message_body,
                'MessageAttributes': {
                    'bucket': {
                        'StringValue': obj['bucket'],
                        'DataType': 'String'
                    },
                    'key': {
                        'StringValue': obj['key'],
                        'DataType': 'String'
                    },
                    'size': {
                        'StringValue': str(obj['size']),
                        'DataType': 'Number'
                    },
                    'source': {
                        'StringValue': obj['source'],
                        'DataType': 'String'
                    }
                }
            })
        
        # Send batch to SQS
        try:
            response = sqs_client.send_message_batch(
                QueueUrl=queue_url,
                Entries=entries
            )
            
            # Count successes and failures
            batch_successful = len(response.get('Successful', []))
            batch_failed = len(response.get('Failed', []))
            
            successful_messages += batch_successful
            failed_messages += batch_failed
            
            print(f"   Batch {i//batch_size + 1}: {batch_successful} successful, {batch_failed} failed")
            
            # Log any failures
            for failure in response.get('Failed', []):
                print(f"   ❌ Failed message {failure['Id']}: {failure['Code']} - {failure['Message']}")
                
        except Exception as e:
            print(f"❌ Error sending batch {i//batch_size + 1}: {e}")
            failed_messages += len(batch)
    
    print(f"✓ SQS sending complete: {successful_messages} successful, {failed_messages} failed")
    
    return {
        'successful_messages': successful_messages,
        'failed_messages': failed_messages
    }


def trigger_ecs_tasks(event: Dict[str, Any]) -> Dict[str, int]:
    """
    Trigger ECS Fargate tasks for batch processing.
    
    Args:
        event: Lambda event containing task_count override
    
    Returns:
        Dict with task start success/failure counts
    """
    
    # Get ECS configuration from environment variables
    cluster_name = os.environ.get('ECS_CLUSTER_NAME')
    task_definition = os.environ.get('ECS_TASK_DEFINITION')
    subnet_ids = os.environ.get('ECS_SUBNET_IDS', '').split(',')
    security_group_id = os.environ.get('ECS_SECURITY_GROUP_ID')
    default_task_count = int(os.environ.get('ECS_TASK_COUNT_DEFAULT', '10'))
    
    # Allow event to override task count
    task_count = event.get('task_count', default_task_count)
    
    print(f"🚀 Triggering {task_count} ECS tasks")
    print(f"   Cluster: {cluster_name}")
    print(f"   Task Definition: {task_definition}")
    print(f"   Subnets: {subnet_ids}")
    print(f"   Security Group: {security_group_id}")
    
    # Validate required configuration
    if not all([cluster_name, task_definition, subnet_ids[0], security_group_id]):
        print("❌ Missing ECS configuration in environment variables")
        return {'tasks_started': 0, 'tasks_failed': 0}
    
    tasks_started = 0
    tasks_failed = 0
    
    # Start ECS tasks
    for i in range(task_count):
        try:
            response = ecs_client.run_task(
                cluster=cluster_name,
                taskDefinition=task_definition,
                launchType='FARGATE',
                networkConfiguration={
                    'awsvpcConfiguration': {
                        'subnets': [s.strip() for s in subnet_ids if s.strip()],
                        'securityGroups': [security_group_id],
                        'assignPublicIp': 'DISABLED'
                    }
                },
                overrides={
                    'containerOverrides': [
                        {
                            'name': 'Container',
                            'environment': [
                                {
                                    'name': 'TASK_INDEX',
                                    'value': str(i)
                                },
                                {
                                    'name': 'TOTAL_TASKS',
                                    'value': str(task_count)
                                },
                                {
                                    'name': 'BATCH_ID',
                                    'value': f"batch_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{i}"
                                }
                            ]
                        }
                    ]
                }
            )
            
            if response['tasks']:
                task_arn = response['tasks'][0]['taskArn']
                tasks_started += 1
                print(f"   ✓ Started task {i+1}/{task_count}: {task_arn.split('/')[-1]}")
            else:
                tasks_failed += 1
                print(f"   ❌ Failed to start task {i+1}/{task_count}: No task returned")
                
        except Exception as e:
            tasks_failed += 1
            print(f"   ❌ Failed to start task {i+1}/{task_count}: {str(e)}")
    
    print(f"✓ ECS task triggering complete: {tasks_started} started, {tasks_failed} failed")
    
    return {
        'tasks_started': tasks_started,
        'tasks_failed': tasks_failed
    }


# Helper function for testing
def validate_event(event: Dict[str, Any]) -> bool:
    """Validate event structure and required fields."""
    
    required_fields = ['bucket', 'queue_url']
    
    for field in required_fields:
        if field not in event:
            raise ValueError(f"Missing required field: {field}")
    
    # Validate matching criteria if present
    if 'matching' in event:
        matching = event['matching']
        
        if 'exclude' in matching and not isinstance(matching['exclude'], list):
            raise ValueError("matching.exclude must be a list")
        
        if 'suffixes' in matching and not isinstance(matching['suffixes'], list):
            raise ValueError("matching.suffixes must be a list")
        
        for size_field in ['max_size_mb', 'min_size_mb']:
            if size_field in matching and not isinstance(matching[size_field], (int, float)):
                raise ValueError(f"matching.{size_field} must be a number")
    
    return True


if __name__ == "__main__":
    # Test event for local development
    test_event = {
        "bucket": "my-test-bucket",
        "prefix": "data/parquet/",
        "queue_url": "https://sqs.us-east-1.amazonaws.com/123456789012/test-queue",
        "task_count": 5,  # Override default ECS task count
        "matching": {
            "suffixes": [".txt", ".json", ".csv", ".xml", ".pdf", ".xls", ".xlsx", ".xlsm", ".doc", ".docx"],
            "contains": "dataset=inventory",
            "exclude": ["_temp", ".tmp"],
            "max_size_mb": 100,
            "min_size_mb": 0.1
        },
        "batch_size": 5,
        "max_objects": 50
    }
    
    # Validate test event
    try:
        validate_event(test_event)
        print("✓ Test event is valid")
    except ValueError as e:
        print(f"❌ Test event validation failed: {e}")