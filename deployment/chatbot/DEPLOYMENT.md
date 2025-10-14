# Deployment Guide

This React application can be deployed to AWS S3 for static website hosting.

## Prerequisites

1. **AWS CLI** - Install and configure AWS CLI
   ```bash
   # Install AWS CLI (if not already installed)
   curl "https://awscli.amazonaws.com/AWSCLIV2.pkg" -o "AWSCLIV2.pkg"
   sudo installer -pkg AWSCLIV2.pkg -target /
   
   # Configure AWS credentials
   aws configure
   
   # Or configure multiple profiles for different accounts
   aws configure --profile production
   aws configure --profile staging
   ```

2. **Node.js and npm** - Make sure you have Node.js 16+ installed

3. **S3 Bucket** - Create an S3 bucket configured for static website hosting

## Quick Deployment

### Method 1: Environment Variables (Recommended)

```bash
# Install dependencies
npm install

# Set environment variables and deploy
S3_BUCKET_NAME=your-bucket-name REACT_APP_API_URL=https://your-api.execute-api.region.amazonaws.com/prod/chat npm run deploy

# Deploy to specific AWS account using profile
AWS_PROFILE=production S3_BUCKET_NAME=your-bucket-name REACT_APP_API_URL=https://your-api.execute-api.region.amazonaws.com/prod/chat npm run deploy

# Full example with all options
AWS_PROFILE=production AWS_REGION=us-west-2 S3_BUCKET_NAME=your-bucket-name REACT_APP_API_URL=https://your-api.execute-api.region.amazonaws.com/prod/chat CLOUDFRONT_DISTRIBUTION_ID=E1234567890ABC npm run deploy
```

### Method 2: Edit Configuration

1. Edit `deploy-s3.js` and update the `config` object:
   ```javascript
   const config = {
     bucketName: 'your-actual-bucket-name',
     region: 'us-east-1',
     profile: 'default',
     // ...
   };
   ```

2. Deploy:
   ```bash
   npm run deploy
   ```

## Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `S3_BUCKET_NAME` | S3 bucket name for deployment | `your-bucket-name` |
| `REACT_APP_API_URL` | API Gateway endpoint URL | **Required** |
| `AWS_REGION` | AWS region | `us-east-1` |
| `AWS_PROFILE` | AWS CLI profile to use | `default` |
| `CLOUDFRONT_DISTRIBUTION_ID` | CloudFront distribution ID (optional) | `null` |

## S3 Bucket Setup

### 1. Create S3 Bucket

```bash
# Create bucket
aws s3 mb s3://your-bucket-name

# Enable static website hosting
aws s3 website s3://your-bucket-name --index-document index.html --error-document index.html
```

### 2. Set Bucket Policy (for public access)

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadGetObject",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::your-bucket-name/*"
    }
  ]
}
```

Apply the policy:
```bash
aws s3api put-bucket-policy --bucket your-bucket-name --policy file://bucket-policy.json
```

### 3. Disable Block Public Access (if needed)

```bash
aws s3api put-public-access-block --bucket your-bucket-name --public-access-block-configuration "BlockPublicAcls=false,IgnorePublicAcls=false,BlockPublicPolicy=false,RestrictPublicBuckets=false"
```

## CloudFront Setup (Optional)

For better performance and HTTPS support:

1. Create a CloudFront distribution pointing to your S3 bucket
2. Set the distribution ID in the `CLOUDFRONT_DISTRIBUTION_ID` environment variable
3. The deployment script will automatically invalidate the cache

## Manual Deployment

If you prefer manual deployment:

```bash
# Build the project
npm run build

# Upload to S3
aws s3 sync ./dist s3://your-bucket-name --delete

# Set proper content types
aws s3 cp s3://your-bucket-name/ s3://your-bucket-name/ --exclude "*" --include "*.html" --content-type "text/html" --metadata-directive REPLACE --recursive
aws s3 cp s3://your-bucket-name/ s3://your-bucket-name/ --exclude "*" --include "*.css" --content-type "text/css" --metadata-directive REPLACE --recursive
aws s3 cp s3://your-bucket-name/ s3://your-bucket-name/ --exclude "*" --include "*.js" --content-type "application/javascript" --metadata-directive REPLACE --recursive
```

## Troubleshooting

### Common Issues

1. **Permission Denied**: Ensure your AWS credentials have permissions to write to S3
2. **Bucket Not Found**: Verify the bucket name and region are correct
3. **Build Fails**: Run `npm run build` separately to debug build issues

### Required AWS Permissions

Your AWS user/role needs these permissions:
- `s3:ListBucket`
- `s3:GetObject`
- `s3:PutObject`
- `s3:DeleteObject`
- `cloudfront:CreateInvalidation` (if using CloudFront)

## Development

```bash
# Install dependencies
npm install

# Start development server
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview

# Lint code
npm run lint

# Format code
npm run format
```

## Website Access

After deployment, your website will be available at:
- **S3 Website Endpoint**: `http://your-bucket-name.s3-website-region.amazonaws.com`
- **CloudFront** (if configured): `https://your-distribution-id.cloudfront.net`