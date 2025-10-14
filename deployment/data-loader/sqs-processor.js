const AWS = require('aws-sdk');
const S3Downloader = require('./s3-downloader');
const FileProcessor = require('./file-processor');

class SQSProcessor {
  constructor() {
    this.sqs = new AWS.SQS();
    this.s3Downloader = new S3Downloader();
    this.fileProcessor = new FileProcessor();
    this.queueUrl = process.env.SQS_QUEUE_URL;
    this.isProcessing = false;
    this.lastMessageTime = null;
    this.idleTimeoutMinutes = parseInt(process.env.IDLE_TIMEOUT_MINUTES) || 5;
    this.idleTimeoutMs = this.idleTimeoutMinutes * 60 * 1000;
  }

  async startProcessing() {
    if (!this.queueUrl) {
      throw new Error('SQS_QUEUE_URL environment variable not set');
    }

    console.log(`Starting SQS message processing from queue: ${this.queueUrl}`);
    console.log(`Idle timeout: ${this.idleTimeoutMinutes} minutes`);
    this.isProcessing = true;
    this.lastMessageTime = Date.now();

    while (this.isProcessing) {
      try {
        const hasMessages = await this.pollMessages();
        
        // Check if we should exit due to idle timeout
        if (!hasMessages && this.shouldExitDueToIdle()) {
          console.log(`No messages received for ${this.idleTimeoutMinutes} minutes. Exiting...`);
          this.exitGracefully();
          break;
        }
        
        await new Promise(resolve => setTimeout(resolve, 1000)); // 1 second delay between polls
      } catch (error) {
        console.error('Error in message processing loop:', error);
        await new Promise(resolve => setTimeout(resolve, 5000)); // 5 second delay on error
      }
    }
  }

  async stopProcessing() {
    console.log('Stopping SQS message processing...');
    this.isProcessing = false;
  }

  async pollMessages() {
    const params = {
      QueueUrl: this.queueUrl,
      MaxNumberOfMessages: 1,
      WaitTimeSeconds: 20, // Long polling
      VisibilityTimeout: 300 // 5 minutes to process
    };

    const result = await this.sqs.receiveMessage(params).promise();
    
    if (result.Messages && result.Messages.length > 0) {
      this.lastMessageTime = Date.now();
      for (const message of result.Messages) {
        await this.processMessage(message);
      }
      return true; // Messages were received
    }
    
    return false; // No messages received
  }

  async processMessage(message) {
    try {
      console.log('Processing message:', message.MessageId);
      
      const messageBody = JSON.parse(message.Body);
      await this.handleFileMessage(messageBody);
      
      // Delete message after successful processing
      await this.deleteMessage(message.ReceiptHandle);
      console.log('Message processed successfully:', message.MessageId);
      
    } catch (error) {
      console.error('Error processing message:', message.MessageId, error);
      // Message will become visible again after visibility timeout
    }
  }

  async handleFileMessage(messageBody) {
    const { bucket, key, fileName } = messageBody;
    
    if (!bucket || !key) {
      throw new Error('Invalid message format: missing bucket or key');
    }

    console.log(`Processing file: ${fileName || key} from bucket: ${bucket}`);
    
    // Download file from S3
    const fileData = await this.s3Downloader.downloadFile(bucket, key);
    
    // Add S3 reference to file data
    fileData.bucket = bucket;
    fileData.key = key;
    
    // Process the file
    const result = await this.fileProcessor.processFile(fileData, fileName || key);
    
    console.log('File processing completed:', result);
    return result;
  }

  async deleteMessage(receiptHandle) {
    const params = {
      QueueUrl: this.queueUrl,
      ReceiptHandle: receiptHandle
    };

    await this.sqs.deleteMessage(params).promise();
  }

  shouldExitDueToIdle() {
    if (!this.lastMessageTime) {
      return false;
    }
    
    const timeSinceLastMessage = Date.now() - this.lastMessageTime;
    return timeSinceLastMessage >= this.idleTimeoutMs;
  }

  exitGracefully() {
    console.log('Initiating graceful shutdown due to idle timeout...');
    this.isProcessing = false;
    
    // Exit the process after a short delay to allow cleanup
    setTimeout(() => {
      console.log('Exiting process due to idle timeout');
      process.exit(0);
    }, 1000);
  }
}

module.exports = SQSProcessor;