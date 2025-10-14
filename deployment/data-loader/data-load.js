const DatabaseInitializer = require('./db-init');

console.log('Starting data load process...');

const loadData = async () => {
  try {
    const dbInit = new DatabaseInitializer();
    
    console.log('Checking database connection...');
    const status = await dbInit.checkDatabaseStatus();
    
    if (!status.connected) {
      throw new Error('Database connection failed');
    }
    
    if (!status.tableExists) {
      console.log('Database not initialized, initializing...');
      await dbInit.initializeDatabase();
    }
    
    console.log('Database ready for data loading');
    console.log(`Current record count: ${status.recordCount}`);
    
    // Simulate data loading process
    console.log('Connecting to data sources...');
    await new Promise(resolve => setTimeout(resolve, 2000));
    
    console.log('Loading sample data...');
    await new Promise(resolve => setTimeout(resolve, 3000));
    
    console.log('Processing data...');
    await new Promise(resolve => setTimeout(resolve, 2000));
    
    // Verify database status after load
    const finalStatus = await dbInit.checkDatabaseStatus();
    console.log(`Final record count: ${finalStatus.recordCount}`);
    
    console.log('Data load completed successfully');
    process.exit(0);
  } catch (error) {
    console.error('Data load failed:', error);
    process.exit(1);
  }
};

loadData();