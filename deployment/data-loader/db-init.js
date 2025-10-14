const { Client } = require('pg');
const AWS = require('aws-sdk');

class DatabaseInitializer {
  constructor() {
    this.secretsManager = new AWS.SecretsManager();
    this.ssm = new AWS.SSM();
  }

  async getDbCredentials() {
    const secretArn = process.env.DB_SECRET_ARN;
    if (!secretArn) {
      throw new Error('DB_SECRET_ARN environment variable not set');
    }

    const secret = await this.secretsManager.getSecretValue({ SecretId: secretArn }).promise();
    return JSON.parse(secret.SecretString);
  }

  async initializeDatabase() {
    try {
      console.log('Starting database initialization...');
      
      const credentials = await this.getDbCredentials();
      const dbName = process.env.DB_NAME || 'vectors';
      
      const client = new Client({
        host: credentials.host,
        port: credentials.port || 5432,
        database: dbName,
        user: credentials.username,
        password: credentials.password,
        connectionTimeoutMillis: 10000,
      });

      await client.connect();
      console.log('Connected to PostgreSQL database');

      // Check if pgvector extension exists
      const extensionCheck = await client.query(`
        SELECT EXISTS (
          SELECT 1 FROM pg_extension WHERE extname = 'vector'
        ) as extension_exists
      `);

      if (!extensionCheck.rows[0].extension_exists) {
        console.log('Installing pgvector extension...');
        await client.query('CREATE EXTENSION IF NOT EXISTS vector');
        console.log('pgvector extension installed');
      } else {
        console.log('pgvector extension already exists');
      }

      // Check if vectors table exists
      const tableCheck = await client.query(`
        SELECT EXISTS (
          SELECT FROM information_schema.tables 
          WHERE table_name = 'vectors'
        ) as table_exists
      `);

      if (!tableCheck.rows[0].table_exists) {
        console.log('Creating vectors table...');
        
        await client.query(`
          CREATE TABLE vectors (
            id SERIAL PRIMARY KEY,
            text TEXT NOT NULL,
            embedding vector(1024),
            summary_embedding vector(1024),
            metadata JSONB,
            source_bucket TEXT,
            source_key TEXT,
            file_name TEXT,
            file_summary TEXT,
            file_type TEXT,
            file_size BIGINT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        `);
        
        console.log('Vectors table created');

        // Create indexes for performance
        console.log('Creating indexes...');
        
        // HNSW index for vector similarity search (cosine distance)
        await client.query(`
          CREATE INDEX IF NOT EXISTS vectors_embedding_hnsw_idx 
          ON vectors 
          USING hnsw (embedding vector_cosine_ops)
          WITH (m = 16, ef_construction = 64)
        `);
        
        // Additional IVFFlat index as backup (faster build, slower query)
        await client.query(`
          CREATE INDEX IF NOT EXISTS vectors_embedding_ivfflat_idx 
          ON vectors 
          USING ivfflat (embedding vector_cosine_ops)
          WITH (lists = 100)
        `);

        // HNSW index for summary embedding similarity search
        await client.query(`
          CREATE INDEX IF NOT EXISTS vectors_summary_embedding_hnsw_idx 
          ON vectors 
          USING hnsw (summary_embedding vector_cosine_ops)
          WITH (m = 16, ef_construction = 64)
        `);

        // IVFFlat index for summary embeddings as backup
        await client.query(`
          CREATE INDEX IF NOT EXISTS vectors_summary_embedding_ivfflat_idx 
          ON vectors 
          USING ivfflat (summary_embedding vector_cosine_ops)
          WITH (lists = 100)
        `);

        // GIN index for metadata queries
        await client.query(`
          CREATE INDEX IF NOT EXISTS vectors_metadata_idx 
          ON vectors 
          USING gin (metadata)
        `);

        // GIN index for full-text search on text and summary
        await client.query(`
          CREATE INDEX IF NOT EXISTS vectors_text_search_idx 
          ON vectors 
          USING gin (to_tsvector('english', text || ' ' || COALESCE(file_summary, '')))
        `);

        // Index for file references
        await client.query(`
          CREATE INDEX IF NOT EXISTS vectors_source_idx 
          ON vectors (source_bucket, source_key)
        `);

        // Index for file name searches
        await client.query(`
          CREATE INDEX IF NOT EXISTS vectors_filename_idx 
          ON vectors (file_name)
        `);

        // Create chat sessions table
        await client.query(`
          CREATE TABLE IF NOT EXISTS chat_sessions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id TEXT,
            title TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            is_active BOOLEAN DEFAULT true
          )
        `);

        // Create chat messages table
        await client.query(`
          CREATE TABLE IF NOT EXISTS chat_messages (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID REFERENCES chat_sessions(id) ON DELETE CASCADE,
            role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
            content TEXT NOT NULL,
            metadata JSONB,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
          )
        `);

        // Create indexes for chat performance
        await client.query(`
          CREATE INDEX IF NOT EXISTS idx_sessions_user 
          ON chat_sessions(user_id, created_at DESC)
        `);

        await client.query(`
          CREATE INDEX IF NOT EXISTS idx_messages_session 
          ON chat_messages(session_id, created_at)
        `);

        console.log('Indexes and chat tables created');
      } else {
        console.log('Vectors table already exists');
        
        // Check if indexes exist and create if missing
        const indexCheck = await client.query(`
          SELECT indexname 
          FROM pg_indexes 
          WHERE tablename = 'vectors'
        `);
        
        const existingIndexes = indexCheck.rows.map(row => row.indexname);
        
        if (!existingIndexes.includes('vectors_embedding_hnsw_idx')) {
          console.log('Creating missing HNSW index...');
          await client.query(`
            CREATE INDEX IF NOT EXISTS vectors_embedding_hnsw_idx 
            ON vectors 
            USING hnsw (embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
          `);
        }
        
        if (!existingIndexes.includes('vectors_embedding_ivfflat_idx')) {
          console.log('Creating missing IVFFlat index...');
          await client.query(`
            CREATE INDEX IF NOT EXISTS vectors_embedding_ivfflat_idx 
            ON vectors 
            USING ivfflat (embedding vector_cosine_ops)
            WITH (lists = 100)
          `);
        }

        if (!existingIndexes.includes('vectors_metadata_idx')) {
          console.log('Creating missing metadata index...');
          await client.query(`
            CREATE INDEX IF NOT EXISTS vectors_metadata_idx 
            ON vectors 
            USING gin (metadata)
          `);
        }

        if (!existingIndexes.includes('vectors_text_search_idx')) {
          console.log('Creating missing text search index...');
          await client.query(`
            CREATE INDEX IF NOT EXISTS vectors_text_search_idx 
            ON vectors 
            USING gin (to_tsvector('english', text || ' ' || COALESCE(file_summary, '')))
          `);
        }

        if (!existingIndexes.includes('vectors_summary_embedding_hnsw_idx')) {
          console.log('Creating missing summary embedding HNSW index...');
          await client.query(`
            CREATE INDEX IF NOT EXISTS vectors_summary_embedding_hnsw_idx 
            ON vectors 
            USING hnsw (summary_embedding vector_cosine_ops)
            WITH (m = 16, ef_construction = 64)
          `);
        }

        if (!existingIndexes.includes('vectors_summary_embedding_ivfflat_idx')) {
          console.log('Creating missing summary embedding IVFFlat index...');
          await client.query(`
            CREATE INDEX IF NOT EXISTS vectors_summary_embedding_ivfflat_idx 
            ON vectors 
            USING ivfflat (summary_embedding vector_cosine_ops)
            WITH (lists = 100)
          `);
        }

        if (!existingIndexes.includes('vectors_source_idx')) {
          console.log('Creating missing source index...');
          await client.query(`
            CREATE INDEX IF NOT EXISTS vectors_source_idx 
            ON vectors (source_bucket, source_key)
          `);
        }

        if (!existingIndexes.includes('vectors_filename_idx')) {
          console.log('Creating missing filename index...');
          await client.query(`
            CREATE INDEX IF NOT EXISTS vectors_filename_idx 
            ON vectors (file_name)
          `);
        }

        // Check and create chat tables if missing
        const chatSessionsCheck = await client.query(`
          SELECT EXISTS (
            SELECT FROM information_schema.tables 
            WHERE table_name = 'chat_sessions'
          ) as table_exists
        `);

        if (!chatSessionsCheck.rows[0].table_exists) {
          console.log('Creating chat sessions table...');
          await client.query(`
            CREATE TABLE chat_sessions (
              id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
              user_id TEXT,
              title TEXT,
              created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
              updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
              is_active BOOLEAN DEFAULT true
            )
          `);

          await client.query(`
            CREATE TABLE chat_messages (
              id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
              session_id UUID REFERENCES chat_sessions(id) ON DELETE CASCADE,
              role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
              content TEXT NOT NULL,
              metadata JSONB,
              created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
          `);

          await client.query(`
            CREATE INDEX idx_sessions_user 
            ON chat_sessions(user_id, created_at DESC)
          `);

          await client.query(`
            CREATE INDEX idx_messages_session 
            ON chat_messages(session_id, created_at)
          `);

          console.log('Chat tables and indexes created');
        }
      }

      // Get table stats
      const stats = await client.query(`
        SELECT 
          COUNT(*) as record_count,
          pg_size_pretty(pg_total_relation_size('vectors')) as total_size
        FROM vectors
      `);

      await client.end();
      
      console.log('Database initialization completed successfully');
      console.log(`Current records: ${stats.rows[0].record_count}`);
      console.log(`Total size: ${stats.rows[0].total_size}`);
      
      return {
        success: true,
        recordCount: stats.rows[0].record_count,
        totalSize: stats.rows[0].total_size
      };

    } catch (error) {
      console.error('Database initialization failed:', error);
      throw error;
    }
  }

  async checkDatabaseStatus() {
    try {
      const credentials = await this.getDbCredentials();
      const dbName = process.env.DB_NAME || 'vectors';
      
      const client = new Client({
        host: credentials.host,
        port: credentials.port || 5432,
        database: dbName,
        user: credentials.username,
        password: credentials.password,
        connectionTimeoutMillis: 5000,
      });

      await client.connect();

      const result = await client.query(`
        SELECT EXISTS (
          SELECT FROM information_schema.tables 
          WHERE table_name = 'vectors'
        ) as table_exists
      `);

      let recordCount = 0;
      if (result.rows[0].table_exists) {
        const countResult = await client.query('SELECT COUNT(*) as count FROM vectors');
        recordCount = parseInt(countResult.rows[0].count);
      }

      await client.end();

      return {
        connected: true,
        tableExists: result.rows[0].table_exists,
        recordCount: recordCount
      };

    } catch (error) {
      console.error('Database status check failed:', error);
      return {
        connected: false,
        error: error.message
      };
    }
  }
}

module.exports = DatabaseInitializer;