# Primer AI Platform - Data Loader Service

A containerized Node.js service that processes files from S3 via SQS messages and stores data in a PostgreSQL vector database.

## Features

- **SQS Message Processing**: Polls SQS queue for file processing tasks
- **S3 File Download**: Downloads files from S3 buckets for processing
- **File Processing**: Supports text, JSON, CSV, XML, and generic file types
- **Vector Database**: PostgreSQL with pgvector extension for embedding storage
- **Health Monitoring**: REST endpoints for service and database health
- **ECS Deployment**: Ready for AWS ECS/Fargate deployment

## Environment Variables

### Required
- `DB_SECRET_ARN`: AWS Secrets Manager ARN containing database credentials
- `SQS_QUEUE_URL`: SQS queue URL for processing file messages

### Optional
- `PORT`: Server port (default: 3000)
- `NODE_ENV`: Environment name (default: development)
- `DB_NAME`: Database name (default: vectors)
- `DOWNLOAD_DIR`: Local download directory (default: /tmp/downloads)
- `IDLE_TIMEOUT_MINUTES`: Minutes to wait before exiting when no messages (default: 5)

### Database Credentials (in Secrets Manager)
```json
{
  "host": "your-db-host",
  "port": 5432,
  "username": "your-username",
  "password": "your-password"
}
```

## SQS Message Format

The service expects SQS messages with the following JSON format:

```json
{
  "bucket": "your-s3-bucket",
  "key": "path/to/file.txt",
  "fileName": "optional-display-name.txt"
}
```

## API Endpoints

### Service Status
- `GET /` - Service information and status
- `GET /health` - Health check (returns 200 if healthy)

### Database Management
- `GET /db/status` - Database connection and table status
- `POST /db/initialize` - Initialize database and tables

### Processing Control
- `GET /processing/status` - SQS processing status
- `POST /processing/start` - Start SQS message processing
- `POST /processing/stop` - Stop SQS message processing

## File Processing

Supports the following file types:
- **Text files** (.txt): Line count, word count, preview
- **JSON files** (.json): Structure analysis, validation
- **CSV files** (.csv): Row/column count, headers, preview
- **XML files** (.xml): Root element extraction, validation
- **Excel files** (.xlsx, .xls, .xlsm): Multi-sheet analysis, headers, data preview from all tabs
- **PDF files** (.pdf): Text extraction, metadata, with intelligent image-only PDF detection
- **Word documents** (.docx, .doc): Text extraction, word/paragraph counts, formatting preserved
- **Generic files**: Basic metadata and file information

## Deployment

### Local Development
```bash
npm install
npm start
```

### Docker
```bash
docker build -t primer-ai-platform .
docker run -p 3000:3000 \
  -e DB_SECRET_ARN=your-secret-arn \
  -e SQS_QUEUE_URL=your-queue-url \
  primer-ai-platform
```

### ECS Deployment
```bash
./deploy.sh --ecr-repo your-ecr-repo --profile your-aws-profile --run-data-load
```

## Architecture

1. **Initialization**: Database and tables are created on startup
2. **Main Loop**: SQS polling starts after database initialization
3. **Message Processing**: 
   - Receive message from SQS
   - Download file from S3
   - Process file based on content type
   - Delete SQS message on success
4. **Error Handling**: Failed messages return to queue after visibility timeout

## Security

- Non-root user in Docker container
- Database credentials stored in AWS Secrets Manager
- File type validation and size limits
- Cleanup of temporary downloaded files