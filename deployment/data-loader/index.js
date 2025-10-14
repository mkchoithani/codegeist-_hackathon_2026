const express = require('express');
const DatabaseInitializer = require('./db-init');
const SQSProcessor = require('./sqs-processor');

const app = express();
const port = process.env.PORT || 3000;
const dbInit = new DatabaseInitializer();
const sqsProcessor = new SQSProcessor();

let dbStatus = { initialized: false, error: null };
let processingStatus = { active: false, error: null };

// Initialize database on startup
async function initializeDatabase() {
  try {
    console.log('Initializing database...');
    const result = await dbInit.initializeDatabase();
    dbStatus = { initialized: true, error: null, ...result };
    console.log('Database initialization completed');
  } catch (error) {
    console.error('Database initialization failed:', error);
    dbStatus = { initialized: false, error: error.message };
  }
}

// Start SQS processing after database initialization
async function startMainLoop() {
  try {
    // Wait for database to be initialized
    if (!dbStatus.initialized) {
      console.log('Waiting for database initialization...');
      await initializeDatabase();
    }

    if (!dbStatus.initialized) {
      throw new Error('Database initialization failed - cannot start processing');
    }

    console.log('Starting SQS message processing...');
    processingStatus = { active: true, error: null, startedAt: new Date().toISOString() };
    
    // Start the main processing loop
    sqsProcessor.startProcessing().catch(error => {
      console.error('SQS processing error:', error);
      processingStatus = { active: false, error: error.message, stoppedAt: new Date().toISOString() };
    });

  } catch (error) {
    console.error('Failed to start main processing loop:', error);
    processingStatus = { active: false, error: error.message };
  }
}

app.get('/', (req, res) => {
  res.json({
    message: 'Primer AI Platform ECS Service',
    timestamp: new Date().toISOString(),
    environment: process.env.NODE_ENV || 'development',
    database: dbStatus,
    processing: processingStatus
  });
});

app.get('/health', async (req, res) => {
  try {
    const status = await dbInit.checkDatabaseStatus();
    
    if (status.connected && status.tableExists && processingStatus.active) {
      res.status(200).json({ 
        status: 'healthy',
        database: status,
        processing: processingStatus
      });
    } else {
      res.status(503).json({ 
        status: 'unhealthy',
        database: status,
        processing: processingStatus
      });
    }
  } catch (error) {
    res.status(503).json({ 
      status: 'unhealthy',
      error: error.message,
      processing: processingStatus
    });
  }
});

app.get('/db/status', async (req, res) => {
  try {
    const status = await dbInit.checkDatabaseStatus();
    res.json(status);
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.post('/db/initialize', async (req, res) => {
  try {
    const result = await dbInit.initializeDatabase();
    dbStatus = { initialized: true, error: null, ...result };
    res.json({ message: 'Database initialized successfully', ...result });
  } catch (error) {
    dbStatus = { initialized: false, error: error.message };
    res.status(500).json({ error: error.message });
  }
});

// Add new endpoints for processing control
app.get('/processing/status', (req, res) => {
  res.json(processingStatus);
});

app.post('/processing/start', async (req, res) => {
  try {
    if (processingStatus.active) {
      return res.status(400).json({ error: 'Processing is already active' });
    }
    
    await startMainLoop();
    res.json({ message: 'Processing started successfully', status: processingStatus });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

app.post('/processing/stop', async (req, res) => {
  try {
    if (!processingStatus.active) {
      return res.status(400).json({ error: 'Processing is not active' });
    }
    
    await sqsProcessor.stopProcessing();
    processingStatus = { active: false, error: null, stoppedAt: new Date().toISOString() };
    res.json({ message: 'Processing stopped successfully', status: processingStatus });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// Initialize database and start main loop when server starts
initializeDatabase().then(() => {
  // Start SQS processing only if SQS_QUEUE_URL is provided
  if (process.env.SQS_QUEUE_URL) {
    startMainLoop();
  } else {
    console.log('SQS_QUEUE_URL not provided - SQS processing disabled');
  }
});

// Graceful shutdown
process.on('SIGTERM', async () => {
  console.log('Received SIGTERM, shutting down gracefully...');
  if (processingStatus.active) {
    await sqsProcessor.stopProcessing();
  }
  process.exit(0);
});

app.listen(port, '0.0.0.0', () => {
  console.log(`Server running on port ${port}`);
});