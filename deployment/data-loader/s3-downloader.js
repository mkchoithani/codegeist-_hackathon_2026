const AWS = require('aws-sdk');
const fs = require('fs');
const path = require('path');

class S3Downloader {
  constructor() {
    this.s3 = new AWS.S3();
    this.downloadDir = process.env.DOWNLOAD_DIR || '/tmp/downloads';
    
    // Ensure download directory exists
    if (!fs.existsSync(this.downloadDir)) {
      fs.mkdirSync(this.downloadDir, { recursive: true });
    }
  }

  async downloadFile(bucket, key) {
    try {
      console.log(`Downloading file from S3: s3://${bucket}/${key}`);
      
      const params = {
        Bucket: bucket,
        Key: key
      };

      // Get file metadata first
      const headResult = await this.s3.headObject(params).promise();
      const fileSize = headResult.ContentLength;
      console.log(`File size: ${fileSize} bytes`);

      // Download file
      const result = await this.s3.getObject(params).promise();
      
      // Save to local file system
      const fileName = path.basename(key);
      const localPath = path.join(this.downloadDir, fileName);
      
      fs.writeFileSync(localPath, result.Body);
      console.log(`File downloaded to: ${localPath}`);
      
      return {
        localPath,
        fileName,
        fileSize,
        contentType: headResult.ContentType,
        lastModified: headResult.LastModified,
        buffer: result.Body,
        metadata: headResult.Metadata
      };
      
    } catch (error) {
      console.error(`Error downloading file from S3: s3://${bucket}/${key}`, error);
      throw error;
    }
  }

  async downloadFileStream(bucket, key, localPath) {
    try {
      console.log(`Streaming download from S3: s3://${bucket}/${key} to ${localPath}`);
      
      const params = {
        Bucket: bucket,
        Key: key
      };

      return new Promise((resolve, reject) => {
        const writeStream = fs.createWriteStream(localPath);
        const readStream = this.s3.getObject(params).createReadStream();
        
        readStream.pipe(writeStream);
        
        writeStream.on('finish', () => {
          console.log(`File streamed successfully to: ${localPath}`);
          resolve(localPath);
        });
        
        writeStream.on('error', reject);
        readStream.on('error', reject);
      });
      
    } catch (error) {
      console.error(`Error streaming file from S3: s3://${bucket}/${key}`, error);
      throw error;
    }
  }

  async checkFileExists(bucket, key) {
    try {
      await this.s3.headObject({ Bucket: bucket, Key: key }).promise();
      return true;
    } catch (error) {
      if (error.code === 'NotFound') {
        return false;
      }
      throw error;
    }
  }

  async getFileInfo(bucket, key) {
    try {
      const result = await this.s3.headObject({ Bucket: bucket, Key: key }).promise();
      return {
        size: result.ContentLength,
        contentType: result.ContentType,
        lastModified: result.LastModified,
        etag: result.ETag,
        metadata: result.Metadata
      };
    } catch (error) {
      console.error(`Error getting file info from S3: s3://${bucket}/${key}`, error);
      throw error;
    }
  }

  cleanupLocalFile(filePath) {
    try {
      if (fs.existsSync(filePath)) {
        fs.unlinkSync(filePath);
        console.log(`Cleaned up local file: ${filePath}`);
      }
    } catch (error) {
      console.error(`Error cleaning up local file: ${filePath}`, error);
    }
  }
}

module.exports = S3Downloader;