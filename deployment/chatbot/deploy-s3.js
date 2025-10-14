#!/usr/bin/env node

const { execSync } = require('child_process');
const fs = require('fs');
const path = require('path');

// Configuration - update these values for your deployment
const config = {
  bucketName: process.env.S3_BUCKET_NAME || 'your-bucket-name',
  region: process.env.AWS_REGION || 'us-east-1',
  profile: process.env.AWS_PROFILE || 'default',
  distDir: './dist',
  cloudfront: process.env.CLOUDFRONT_DISTRIBUTION_ID || null,
  apiUrl: process.env.REACT_APP_API_URL
};

console.log('🚀 Starting S3 deployment...');

// Check if dist directory exists
if (!fs.existsSync(config.distDir)) {
  console.error('❌ Dist directory not found. Run "npm run build" first.');
  process.exit(1);
}

// Check if AWS CLI is installed
try {
  execSync('aws --version', { stdio: 'pipe' });
} catch (error) {
  console.error('❌ AWS CLI not found. Please install AWS CLI first.');
  process.exit(1);
}

// Check if bucket name is configured
if (config.bucketName === 'your-bucket-name') {
  console.error('❌ Please configure S3_BUCKET_NAME environment variable or update deploy-s3.js');
  console.log('Example: S3_BUCKET_NAME=my-bucket npm run deploy');
  process.exit(1);
}

// Check if API URL is configured
if (!config.apiUrl) {
  console.error('❌ Please configure REACT_APP_API_URL environment variable');
  console.log('Example: REACT_APP_API_URL=https://your-api.execute-api.region.amazonaws.com/prod/chat npm run deploy');
  process.exit(1);
}

try {
  console.log('🔧 Creating config.js file...');
  
  // Create config.js file in dist directory
  const configJsContent = `// API Configuration for React Frontend
// Generated during deployment
window.REACT_APP_API_URL = '${config.apiUrl}';
`;
  
  const configJsPath = path.join(config.distDir, 'config.js');
  fs.writeFileSync(configJsPath, configJsContent);
  console.log(`✅ Created config.js with API URL: ${config.apiUrl}`);
  
  console.log(`📦 Uploading files to S3 bucket: ${config.bucketName}`);
  
  // Sync files to S3
  const syncCommand = `aws s3 sync ${config.distDir} s3://${config.bucketName} --delete --profile ${config.profile}`;
  execSync(syncCommand, { stdio: 'inherit' });
  
  // Set proper content types for common file types
  console.log('🔧 Setting content types...');
  
  const contentTypeCommands = [
    `aws s3 cp s3://${config.bucketName}/ s3://${config.bucketName}/ --exclude "*" --include "*.html" --content-type "text/html" --metadata-directive REPLACE --recursive --profile ${config.profile}`,
    `aws s3 cp s3://${config.bucketName}/ s3://${config.bucketName}/ --exclude "*" --include "*.css" --content-type "text/css" --metadata-directive REPLACE --recursive --profile ${config.profile}`,
    `aws s3 cp s3://${config.bucketName}/ s3://${config.bucketName}/ --exclude "*" --include "*.js" --content-type "application/javascript" --metadata-directive REPLACE --recursive --profile ${config.profile}`,
    `aws s3 cp s3://${config.bucketName}/ s3://${config.bucketName}/ --exclude "*" --include "*.json" --content-type "application/json" --metadata-directive REPLACE --recursive --profile ${config.profile}`
  ];
  
  contentTypeCommands.forEach(command => {
    try {
      execSync(command, { stdio: 'pipe' });
    } catch (error) {
      // Ignore errors for content type setting (files might not exist)
    }
  });
  
  // Invalidate CloudFront if distribution ID is provided
  if (config.cloudfront) {
    console.log(`☁️  Invalidating CloudFront distribution: ${config.cloudfront}`);
    const invalidateCommand = `aws cloudfront create-invalidation --distribution-id ${config.cloudfront} --paths "/*" --profile ${config.profile}`;
    execSync(invalidateCommand, { stdio: 'inherit' });
  }
  
  console.log('✅ Deployment completed successfully!');
  console.log(`🌐 S3 bucket: ${config.bucketName}`);
  if (config.cloudfront) {
    console.log(`☁️  CloudFront distribution: ${config.cloudfront}`);
  }
  
} catch (error) {
  console.error('❌ Deployment failed:', error.message);
  process.exit(1);
}