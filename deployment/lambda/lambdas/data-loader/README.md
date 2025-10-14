# Data Loader Lambda

A flexible Lambda function for discovering S3 objects matching specified criteria and queuing them for processing via SQS.

## Overview

This Lambda function serves as a data pipeline orchestrator that:
1. Searches S3 buckets for objects matching specified criteria
2. Batches matching objects into SQS messages for downstream processing
3. Supports both event-driven and scheduled discovery modes

## Use Cases

- **Batch Data Processing**: Queue Parquet/JSON files for processing
- **Event-Driven Workflows**: Auto-process files as they arrive
- **Data Lake Discovery**: Find and process files matching patterns
- **Scheduled Batch Jobs**: Periodic discovery of new data

## Event Formats

### Direct Invocation (Search & Queue Mode)

```json
{
    "bucket": "my-data-bucket",
    "prefix": "data/parquet/",
    "queue_url": "https://sqs.us-east-1.amazonaws.com/123456789012/processing-queue",
    "matching": {
        "suffix": ".parquet",
        "contains": "dataset=inventory",
        "exclude": ["_temp", ".tmp"],
        "max_size_mb": 100,
        "min_size_mb": 0.1
    },
    "batch_size": 10,
    "max_objects": 1000
}
```

### S3 Event Notification (Auto-Discovery Mode)

```json
{
    "Records": [{
        "eventSource": "aws:s3",
        "eventName": "ObjectCreated:Put",
        "s3": {
            "bucket": {"name": "my-bucket"},
            "object": {"key": "data/file.parquet", "size": 1024}
        }
    }]
}
```

## Parameters

### Required
- `bucket`: S3 bucket name to search
- `queue_url`: SQS queue URL for message delivery

### Optional
- `prefix`: S3 key prefix to limit search scope (default: "")
- `batch_size`: Messages per SQS batch, max 10 (default: 10)
- `max_objects`: Maximum objects to process (default: 1000)

### Matching Criteria (`matching` object)
- `suffix`: File extension to match (e.g., ".parquet", ".json")
- `contains`: String that must appear in the object key
- `exclude`: Array of strings to exclude from keys
- `max_size_mb`: Maximum file size in megabytes
- `min_size_mb`: Minimum file size in megabytes

## SQS Message Format

Each queued object generates an SQS message with this structure:

```json
{
    "bucket": "my-bucket",
    "key": "data/file.parquet",
    "size": 1048576,
    "last_modified": "2024-01-15T10:30:00Z",
    "etag": "abc123def456",
    "storage_class": "STANDARD",
    "source": "search_discovery"
}
```

### Message Attributes
- `bucket`: S3 bucket name
- `key`: S3 object key
- `size`: File size in bytes
- `source`: Discovery method ("search_discovery" or "s3_event")

## Environment Variables

### For S3 Event Mode
- `SQS_QUEUE_URL`: Default queue URL when triggered by S3 events

## IAM Permissions Required

```json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Action": [
                "s3:ListBucket",
                "s3:GetObject"
            ],
            "Resource": [
                "arn:aws:s3:::my-bucket",
                "arn:aws:s3:::my-bucket/*"
            ]
        },
        {
            "Effect": "Allow",
            "Action": [
                "sqs:SendMessage",
                "sqs:SendMessageBatch"
            ],
            "Resource": "arn:aws:sqs:region:account:queue-name"
        }
    ]
}
```

## Examples

### Queue All Parquet Files

```json
{
    "bucket": "data-lake",
    "prefix": "datasets/",
    "queue_url": "https://sqs.us-east-1.amazonaws.com/123456789012/parquet-processor",
    "matching": {
        "suffix": ".parquet"
    }
}
```

### Queue Recent Large Files

```json
{
    "bucket": "uploads",
    "prefix": "incoming/",
    "queue_url": "https://sqs.us-east-1.amazonaws.com/123456789012/large-file-processor",
    "matching": {
        "min_size_mb": 10,
        "exclude": [".tmp", "_processing"]
    },
    "max_objects": 100
}
```

### Queue Inventory Data Files

```json
{
    "bucket": "primer-data",
    "prefix": "datasets/",
    "queue_url": "https://sqs.us-east-1.amazonaws.com/123456789012/inventory-processor",
    "matching": {
        "contains": "inventory",
        "suffix": ".jsonl",
        "max_size_mb": 50
    }
}
```

## Response Format

```json
{
    "statusCode": 200,
    "body": {
        "message": "Objects queued successfully",
        "bucket": "my-bucket",
        "prefix": "data/",
        "objects_found": 25,
        "messages_sent": 25,
        "failed_messages": 0,
        "queue_url": "https://sqs.us-east-1.amazonaws.com/123456789012/queue"
    }
}
```

## Error Handling

- **Invalid Parameters**: Returns 400 with error details
- **S3 Access Errors**: Returns 500 with S3 error information
- **SQS Delivery Failures**: Logs failures but continues processing
- **Partial Failures**: Reports both successful and failed message counts

## Performance Considerations

- **Large Buckets**: Use specific prefixes to limit search scope
- **Batch Processing**: Function processes up to 1000 objects by default
- **SQS Limits**: Messages are sent in batches of 10 (SQS limit)
- **Timeout**: Lambda timeout should account for bucket size and network latency

## Integration with Other Services

### Downstream Processing
Consuming lambdas can read SQS messages and process the referenced S3 objects:

```python
def process_sqs_message(event, context):
    for record in event['Records']:
        # Parse SQS message
        message = json.loads(record['body'])
        bucket = message['bucket']
        key = message['key']
        
        # Process the S3 object
        process_s3_object(bucket, key)
```

### EventBridge Scheduling
Schedule periodic discovery:

```json
{
    "scheduleExpression": "rate(1 hour)",
    "target": {
        "lambda": "data-loader",
        "input": {
            "bucket": "data-lake",
            "prefix": "hourly/",
            "queue_url": "https://sqs.../processor"
        }
    }
}
```

## Monitoring and Logging

The function provides detailed CloudWatch logs including:
- Object discovery progress
- Matching criteria results
- SQS batch sending status
- Error details and stack traces

Key metrics to monitor:
- Objects found vs. objects queued
- SQS message delivery success rate
- Lambda execution duration
- Error rates