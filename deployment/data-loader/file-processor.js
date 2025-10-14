const fs = require('fs');
const path = require('path');
const AWS = require('aws-sdk');
const XLSX = require('xlsx');
const pdfParse = require('pdf-parse');
const mammoth = require('mammoth');
const yaml = require('js-yaml');
const DatabaseInitializer = require('./db-init');

class FileProcessor {
  constructor() {
    // Load manufacturing templates configuration
    this.loadManufacturingConfig();
    
    this.supportedTypes = {
      'text/plain': this.processTextFile.bind(this),
      'application/json': this.processJsonFile.bind(this),
      'text/csv': this.processCsvFile.bind(this),
      'application/csv': this.processCsvFile.bind(this),
      'text/xml': this.processXmlFile.bind(this),
      'application/xml': this.processXmlFile.bind(this),
      'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': this.processExcelFile.bind(this),
      'application/vnd.ms-excel': this.processExcelFile.bind(this),
      'application/vnd.ms-excel.sheet.macroEnabled.12': this.processExcelFile.bind(this),
      'application/excel': this.processExcelFile.bind(this),
      'application/pdf': this.processPdfFile.bind(this)
    };
    
    this.bedrock = new AWS.BedrockRuntime({ region: process.env.AWS_REGION || 'us-east-1' });
    this.dbInit = new DatabaseInitializer();
    this.embeddingModel = process.env.EMBEDDING_MODEL || 'cohere.embed-english-v3';
    this.embeddingDimension = parseInt(process.env.EMBEDDING_DIMENSION) || 1024;
    this.summaryModel = process.env.SUMMARY_MODEL || 'anthropic.claude-3-haiku-20240307-v1:0';
  }
  
  loadManufacturingConfig() {
    try {
      const configPath = path.join(__dirname, 'manufacturing-templates.yaml');
      if (fs.existsSync(configPath)) {
        const configFile = fs.readFileSync(configPath, 'utf8');
        this.manufacturingConfig = yaml.load(configFile);
        console.log('Loaded manufacturing templates configuration');
      } else {
        console.log('Manufacturing templates config not found, using basic enrichment');
        this.manufacturingConfig = null;
      }
    } catch (error) {
      console.error('Error loading manufacturing config:', error);
      this.manufacturingConfig = null;
    }
  }

  async processFile(fileData, fileName) {
    try {
      console.log(`Processing file: ${fileName}`);
      
      const fileExtension = path.extname(fileName).toLowerCase();
      const contentType = fileData.contentType || this.getContentTypeFromExtension(fileExtension);
      
      console.log(`File type: ${contentType}, Size: ${fileData.fileSize} bytes`);
      
      // Basic file validation
      this.validateFile(fileData, fileName);
      
      // Process based on content type to extract text
      const processor = this.supportedTypes[contentType] || this.processGenericFile.bind(this);
      const analysisResult = await processor(fileData, fileName);
      
      // Detect document type and extract manufacturing metadata
      const documentType = this.detectDocumentType({ fileName, contentType, fileSize: fileData.fileSize }, analysisResult);
      const manufacturingData = this.extractManufacturingMetadata(analysisResult, fileName);
      
      // Extract text content for embedding
      const textContent = this.extractTextForEmbedding(analysisResult, fileData, fileName);
      
      if (textContent && textContent.trim()) {
        // Enrich text for better embeddings
        const enrichedText = this.enrichTextForEmbeddings(textContent, {
          fileName,
          contentType,
          fileSize: fileData.fileSize,
          documentType,
          manufacturingData,
          ...analysisResult
        });
        
        console.log(`Generating embedding for enriched text (${enrichedText.length} chars)`);
        
        // Generate summary
        console.log('Generating file summary...');
        const fileSummary = await this.generateFileSummary(textContent, {
          fileName,
          contentType,
          documentType,
          analysis: analysisResult
        });
        
        // Generate embeddings for both content and summary
        console.log('Generating content embedding...');
        const embedding = await this.generateEmbedding(enrichedText);
        
        console.log('Generating summary embedding...');
        const summaryEmbedding = await this.generateEmbedding(fileSummary);
        
        // Store in pgvector database
        const dbResult = await this.storeInDatabase({
          text: enrichedText,
          embedding,
          summaryEmbedding,
          sourceBucket: fileData.bucket,
          sourceKey: fileData.key,
          fileName,
          fileSummary,
          fileType: contentType,
          fileSize: fileData.fileSize,
          metadata: {
            processedAt: new Date().toISOString(),
            originalPath: fileData.localPath,
            documentType,
            manufacturingData,
            analysis: analysisResult
          }
        });
        
        console.log(`Stored in database with ID: ${dbResult.id}`);
        
        // Cleanup local file after processing
        if (fileData.localPath) {
          this.cleanupFile(fileData.localPath);
        }
        
        return {
          fileName,
          contentType,
          fileSize: fileData.fileSize,
          processedAt: new Date().toISOString(),
          textLength: enrichedText.length,
          embeddingDimension: this.embeddingDimension,
          databaseId: dbResult.id,
          analysis: analysisResult
        };
      } else {
        console.log(`No text content extracted from ${fileName}, skipping embedding generation`);
        
        // Cleanup local file
        if (fileData.localPath) {
          this.cleanupFile(fileData.localPath);
        }
        
        return {
          fileName,
          contentType,
          fileSize: fileData.fileSize,
          processedAt: new Date().toISOString(),
          skipped: true,
          reason: 'No extractable text content',
          analysis: analysisResult
        };
      }
      
    } catch (error) {
      console.error(`Error processing file ${fileName}:`, error);
      
      // Handle unsupported file types with logging
      if (error.message.includes('Unsupported file type')) {
        console.log(`Skipping unsupported file: ${fileName} (${error.message})`);
        
        // Cleanup local file
        if (fileData.localPath) {
          this.cleanupFile(fileData.localPath);
        }
        
        return {
          fileName,
          contentType: fileData.contentType || this.getContentTypeFromExtension(path.extname(fileName).toLowerCase()),
          fileSize: fileData.fileSize,
          processedAt: new Date().toISOString(),
          skipped: true,
          reason: 'Unsupported file type',
          extension: path.extname(fileName).toLowerCase()
        };
      }
      
      // Cleanup local file on other errors
      if (fileData.localPath) {
        this.cleanupFile(fileData.localPath);
      }
      
      throw error;
    }
  }

  validateFile(fileData, fileName) {
    // Check file size (limit to 100MB)
    const maxSize = 100 * 1024 * 1024;
    if (fileData.fileSize > maxSize) {
      throw new Error(`File too large: ${fileData.fileSize} bytes (max: ${maxSize})`);
    }

    // Check for suspicious file types
    const dangerousExtensions = ['.exe', '.bat', '.sh', '.ps1', '.scr'];
    const extension = path.extname(fileName).toLowerCase();
    if (dangerousExtensions.includes(extension)) {
      throw new Error(`Unsafe file type: ${extension}`);
    }
    
    // Check for supported file types
    const supportedExtensions = ['.txt', '.json', '.csv', '.xml', '.xlsx', '.xls', '.xlsm', '.pdf', '.docx', '.doc'];
    if (!supportedExtensions.includes(extension)) {
      throw new Error(`Unsupported file type: ${extension}`);
    }
  }

  getContentTypeFromExtension(extension) {
    const typeMap = {
      '.txt': 'text/plain',
      '.json': 'application/json',
      '.csv': 'text/csv',
      '.xml': 'text/xml',
      '.html': 'text/html',
      '.md': 'text/markdown',
      '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      '.xls': 'application/vnd.ms-excel',
      '.xlsm': 'application/vnd.ms-excel.sheet.macroEnabled.12',
      '.pdf': 'application/pdf',
      '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      '.doc': 'application/msword'
    };
    return typeMap[extension] || 'application/octet-stream';
  }

  async processTextFile(fileData, fileName) {
    const content = fileData.buffer.toString('utf-8');
    const lines = content.split('\n');
    
    return {
      type: 'text',
      lineCount: lines.length,
      characterCount: content.length,
      wordCount: content.split(/\s+/).filter(word => word.length > 0).length,
      preview: content.substring(0, 500) + (content.length > 500 ? '...' : '')
    };
  }

  async processJsonFile(fileData, fileName) {
    try {
      const content = fileData.buffer.toString('utf-8');
      const jsonData = JSON.parse(content);
      
      return {
        type: 'json',
        isValid: true,
        objectCount: Array.isArray(jsonData) ? jsonData.length : 1,
        keys: typeof jsonData === 'object' ? Object.keys(jsonData) : [],
        structure: this.analyzeJsonStructure(jsonData)
      };
    } catch (error) {
      return {
        type: 'json',
        isValid: false,
        error: error.message
      };
    }
  }

  async processCsvFile(fileData, fileName) {
    const content = fileData.buffer.toString('utf-8');
    const lines = content.split('\n').filter(line => line.trim());
    
    if (lines.length === 0) {
      return { type: 'csv', rowCount: 0, columnCount: 0 };
    }

    const headers = lines[0].split(',').map(h => h.trim().replace(/"/g, ''));
    const dataRows = lines.slice(1);
    
    return {
      type: 'csv',
      rowCount: dataRows.length,
      columnCount: headers.length,
      headers,
      preview: lines.slice(0, 5)
    };
  }

  async processXmlFile(fileData, fileName) {
    const content = fileData.buffer.toString('utf-8');
    
    // Basic XML validation
    const isValid = content.trim().startsWith('<') && content.trim().endsWith('>');
    
    return {
      type: 'xml',
      isValid,
      size: content.length,
      rootElement: this.extractRootElement(content),
      preview: content.substring(0, 500) + (content.length > 500 ? '...' : '')
    };
  }

  async processExcelFile(fileData, fileName) {
    try {
      const workbook = XLSX.read(fileData.buffer, { type: 'buffer' });
      const sheets = [];
      let totalRows = 0;
      let totalCells = 0;
      
      for (const sheetName of workbook.SheetNames) {
        const worksheet = workbook.Sheets[sheetName];
        const jsonData = XLSX.utils.sheet_to_json(worksheet, { header: 1, defval: '' });
        
        // Filter out completely empty rows
        const nonEmptyRows = jsonData.filter(row => 
          row.some(cell => cell !== null && cell !== undefined && cell !== '')
        );
        
        const rowCount = nonEmptyRows.length;
        const maxCols = Math.max(...nonEmptyRows.map(row => row.length), 0);
        const cellCount = nonEmptyRows.reduce((sum, row) => 
          sum + row.filter(cell => cell !== null && cell !== undefined && cell !== '').length, 0
        );
        
        // Extract headers (first non-empty row)
        const headers = nonEmptyRows.length > 0 ? nonEmptyRows[0] : [];
        
        // Get preview data (first 5 rows)
        const preview = nonEmptyRows.slice(0, 5).map(row => 
          row.map(cell => String(cell).substring(0, 100)) // Truncate long cell values
        );
        
        sheets.push({
          name: sheetName,
          rowCount,
          columnCount: maxCols,
          cellCount,
          headers: headers.map(h => String(h)),
          preview,
          hasData: rowCount > 0
        });
        
        totalRows += rowCount;
        totalCells += cellCount;
      }
      
      return {
        type: 'excel',
        sheetCount: workbook.SheetNames.length,
        sheetNames: workbook.SheetNames,
        totalRows,
        totalCells,
        sheets,
        summary: {
          hasData: totalCells > 0,
          largestSheet: sheets.reduce((max, sheet) => 
            sheet.cellCount > max.cellCount ? sheet : max, { cellCount: 0 }
          )
        }
      };
    } catch (error) {
      return {
        type: 'excel',
        isValid: false,
        error: error.message,
        sheetCount: 0
      };
    }
  }

  async processPdfFile(fileData, fileName) {
    try {
      const pdfData = await pdfParse(fileData.buffer);
      
      // Analyze if this is likely an image-only/scanned PDF
      const textDensity = this.calculateTextDensity(pdfData);
      const isImageOnly = this.detectImageOnlyPdf(pdfData, textDensity);
      
      if (isImageOnly) {
        return {
          type: 'pdf',
          isImageOnly: true,
          pageCount: pdfData.numpages,
          textLength: pdfData.text.length,
          textDensity,
          warning: 'This appears to be a scanned/image-only PDF with minimal extractable text',
          extractedText: pdfData.text.trim() || null
        };
      }
      
      // Process text-based PDF
      const cleanedText = this.cleanPdfText(pdfData.text);
      const pages = this.splitPdfIntoPages(cleanedText, pdfData.numpages);
      
      // Extract metadata
      const wordCount = cleanedText.split(/\s+/).filter(word => word.length > 0).length;
      const lineCount = cleanedText.split('\n').length;
      
      return {
        type: 'pdf',
        isImageOnly: false,
        pageCount: pdfData.numpages,
        textLength: cleanedText.length,
        wordCount,
        lineCount,
        textDensity,
        hasText: cleanedText.length > 0,
        title: pdfData.info?.Title || null,
        author: pdfData.info?.Author || null,
        subject: pdfData.info?.Subject || null,
        creator: pdfData.info?.Creator || null,
        creationDate: pdfData.info?.CreationDate || null,
        pages: pages.length > 0 ? pages.slice(0, 3) : [], // First 3 pages as preview
        preview: cleanedText.substring(0, 1000) + (cleanedText.length > 1000 ? '...' : '')
      };
      
    } catch (error) {
      return {
        type: 'pdf',
        isValid: false,
        error: error.message,
        pageCount: 0
      };
    }
  }
  
  calculateTextDensity(pdfData) {
    if (!pdfData.text || pdfData.numpages === 0) return 0;
    
    // Calculate characters per page as a rough density measure
    const textLength = pdfData.text.replace(/\s+/g, '').length; // Remove whitespace
    return textLength / pdfData.numpages;
  }
  
  detectImageOnlyPdf(pdfData, textDensity) {
    // Heuristics to detect image-only/scanned PDFs:
    
    // 1. Very low text density (less than 50 characters per page)
    if (textDensity < 50) return true;
    
    // 2. Text is mostly whitespace or special characters
    const meaningfulText = pdfData.text.replace(/[\s\n\r\t\f\v]/g, '');
    if (meaningfulText.length < 10) return true;
    
    // 3. High ratio of non-alphabetic characters
    const alphabeticChars = (pdfData.text.match(/[a-zA-Z]/g) || []).length;
    const totalChars = pdfData.text.length;
    if (totalChars > 0 && alphabeticChars / totalChars < 0.3) return true;
    
    // 4. Text appears to be OCR artifacts (lots of single characters)
    const words = pdfData.text.split(/\s+/).filter(word => word.length > 0);
    const singleCharWords = words.filter(word => word.length === 1).length;
    if (words.length > 0 && singleCharWords / words.length > 0.5) return true;
    
    return false;
  }
  
  cleanPdfText(text) {
    if (!text) return '';
    
    return text
      // Remove excessive whitespace
      .replace(/\s+/g, ' ')
      // Remove page breaks and form feeds
      .replace(/[\f\v]/g, '')
      // Clean up line breaks
      .replace(/\r\n/g, '\n')
      .replace(/\r/g, '\n')
      // Remove excessive newlines
      .replace(/\n{3,}/g, '\n\n')
      // Trim whitespace
      .trim();
  }
  
  splitPdfIntoPages(text, pageCount) {
    if (!text || pageCount === 0) return [];
    
    // Simple page splitting - estimate based on text length
    const avgCharsPerPage = Math.ceil(text.length / pageCount);
    const pages = [];
    
    for (let i = 0; i < pageCount; i++) {
      const start = i * avgCharsPerPage;
      const end = Math.min((i + 1) * avgCharsPerPage, text.length);
      const pageText = text.substring(start, end).trim();
      
      if (pageText) {
        pages.push({
          pageNumber: i + 1,
          text: pageText,
          wordCount: pageText.split(/\s+/).filter(word => word.length > 0).length
        });
      }
    }
    
    return pages;
  }

  async processWordFile(fileData, fileName) {
    try {
      const result = await mammoth.extractRawText({ buffer: fileData.buffer });
      const text = result.value;
      const messages = result.messages;
      
      // Clean and analyze the extracted text
      const cleanedText = text.trim();
      const wordCount = cleanedText.split(/\s+/).filter(word => word.length > 0).length;
      const lineCount = cleanedText.split('\n').length;
      const paragraphCount = cleanedText.split(/\n\s*\n/).filter(p => p.trim().length > 0).length;
      
      // Check for extraction warnings/errors
      const warnings = messages.filter(m => m.type === 'warning');
      const errors = messages.filter(m => m.type === 'error');
      
      return {
        type: 'word',
        hasText: cleanedText.length > 0,
        textLength: cleanedText.length,
        wordCount,
        lineCount,
        paragraphCount,
        extractionWarnings: warnings.length,
        extractionErrors: errors.length,
        preview: cleanedText.substring(0, 1000) + (cleanedText.length > 1000 ? '...' : ''),
        messages: messages.slice(0, 5) // First 5 messages for debugging
      };
      
    } catch (error) {
      return {
        type: 'word',
        isValid: false,
        error: error.message,
        hasText: false
      };
    }
  }

  async processGenericFile(fileData, fileName) {
    return {
      type: 'generic',
      fileSize: fileData.fileSize,
      contentType: fileData.contentType,
      lastModified: fileData.lastModified,
      metadata: fileData.metadata || {}
    };
  }

  analyzeJsonStructure(data, depth = 0, maxDepth = 3) {
    if (depth > maxDepth) return 'max_depth_reached';
    
    if (Array.isArray(data)) {
      return {
        type: 'array',
        length: data.length,
        elementType: data.length > 0 ? this.analyzeJsonStructure(data[0], depth + 1, maxDepth) : 'empty'
      };
    } else if (typeof data === 'object' && data !== null) {
      const keys = Object.keys(data);
      return {
        type: 'object',
        keyCount: keys.length,
        keys: keys.slice(0, 10), // First 10 keys
        hasMore: keys.length > 10
      };
    } else {
      return typeof data;
    }
  }

  extractRootElement(xmlContent) {
    const match = xmlContent.match(/<([^>\s]+)/);
    return match ? match[1] : 'unknown';
  }

  extractTextForEmbedding(analysisResult, fileData, fileName) {
    switch (analysisResult.type) {
      case 'text':
        return analysisResult.preview || fileData.buffer.toString('utf-8');
      
      case 'json':
        if (analysisResult.isValid) {
          // For JSON, use the original content as text
          return fileData.buffer.toString('utf-8');
        }
        return null;
      
      case 'csv':
        // Extract headers and preview rows
        const csvText = fileData.buffer.toString('utf-8');
        const lines = csvText.split('\n').slice(0, 10); // First 10 lines
        return lines.join('\n');
      
      case 'xml':
        return analysisResult.preview || fileData.buffer.toString('utf-8');
      
      case 'excel':
        if (analysisResult.isValid !== false && analysisResult.sheets) {
          // Extract text from all sheets with meaningful data
          const textParts = [];
          
          for (const sheet of analysisResult.sheets) {
            if (sheet.hasData && sheet.preview.length > 0) {
              textParts.push(`Sheet: ${sheet.name}`);
              
              // Add headers if available
              if (sheet.headers && sheet.headers.length > 0) {
                textParts.push(`Headers: ${sheet.headers.join(', ')}`);
              }
              
              // Add preview data
              for (const row of sheet.preview) {
                if (row.some(cell => cell && cell.trim())) {
                  textParts.push(row.filter(cell => cell && cell.trim()).join(' | '));
                }
              }
              
              textParts.push(''); // Empty line between sheets
            }
          }
          
          return textParts.join('\n');
        }
        return null;
      
      case 'pdf':
        if (analysisResult.isValid !== false) {
          // Skip image-only PDFs
          if (analysisResult.isImageOnly) {
            console.log(`Skipping image-only PDF: ${fileName}`);
            return null;
          }
          
          // Use cleaned text from PDF
          if (analysisResult.hasText && analysisResult.preview) {
            return analysisResult.preview;
          }
        }
        return null;
      
      case 'word':
        if (analysisResult.isValid !== false && analysisResult.hasText) {
          return analysisResult.preview;
        }
        return null;
      
      default:
        // For binary/generic files, no text extraction
        return null;
    }
  }

  enrichTextForEmbeddings(text, metadata) {
    // Check if we have manufacturing templates and detected document type
    if (this.manufacturingConfig && metadata.documentType && metadata.documentType !== 'generic') {
      return this.applyManufacturingTemplate(text, metadata);
    }
    
    // Fallback to basic text enrichment
    let enrichedText = text;
    
    // Add file context
    enrichedText = `File: ${metadata.fileName}\n\n${enrichedText}`;
    
    // Add metadata context if available
    if (metadata.contentType) {
      enrichedText = `Content Type: ${metadata.contentType}\n${enrichedText}`;
    }
    
    // For structured data, add descriptive context
    if (metadata.type === 'csv' && metadata.headers) {
      const headerDesc = `This CSV file contains data with columns: ${metadata.headers.join(', ')}.`;
      enrichedText = `${headerDesc}\n\n${enrichedText}`;
    }
    
    if (metadata.type === 'json' && metadata.keys) {
      const keyDesc = `This JSON document contains the following keys: ${metadata.keys.slice(0, 10).join(', ')}.`;
      enrichedText = `${keyDesc}\n\n${enrichedText}`;
    }
    
    if (metadata.type === 'excel' && metadata.sheets) {
      const sheetNames = metadata.sheetNames || metadata.sheets.map(s => s.name);
      const totalRows = metadata.totalRows || 0;
      const excelDesc = `This Excel file contains ${metadata.sheetCount} sheet(s): ${sheetNames.join(', ')} with ${totalRows} total rows of data.`;
      enrichedText = `${excelDesc}\n\n${enrichedText}`;
    }
    
    if (metadata.type === 'pdf' && !metadata.isImageOnly) {
      const pdfDesc = `This PDF document contains ${metadata.pageCount} page(s) with ${metadata.wordCount || 0} words.`;
      if (metadata.title) {
        enrichedText = `Title: ${metadata.title}\n${pdfDesc}\n\n${enrichedText}`;
      } else {
        enrichedText = `${pdfDesc}\n\n${enrichedText}`;
      }
    }
    
    if (metadata.type === 'word') {
      const wordDesc = `This Word document contains ${metadata.wordCount || 0} words in ${metadata.paragraphCount || 0} paragraphs.`;
      enrichedText = `${wordDesc}\n\n${enrichedText}`;
    }
    
    // Truncate if too long (Cohere has token limits)
    const maxLength = 8000; // Conservative limit for embeddings
    if (enrichedText.length > maxLength) {
      enrichedText = enrichedText.substring(0, maxLength) + '...';
    }
    
    return enrichedText;
  }
  
  applyManufacturingTemplate(text, metadata) {
    const templates = this.manufacturingConfig.templates;
    const documentType = metadata.documentType;
    
    if (!templates[documentType]) {
      console.log(`No template found for document type: ${documentType}`);
      return text;
    }
    
    const template = templates[documentType].template;
    const manufacturingData = metadata.manufacturingData || {};
    
    // Apply template substitution
    let enrichedText = this.substituteTemplate(template, manufacturingData);
    
    // Add original text content
    enrichedText += `\n\nOriginal Content:\n${text}`;
    
    // Add file context
    enrichedText = `File: ${metadata.fileName}\nDocument Type: ${documentType}\n\n${enrichedText}`;
    
    // Truncate if too long
    const maxLength = 8000;
    if (enrichedText.length > maxLength) {
      enrichedText = enrichedText.substring(0, maxLength) + '...';
    }
    
    return enrichedText;
  }
  
  substituteTemplate(template, data) {
    let result = template;
    
    // Replace placeholders with actual data
    Object.keys(data).forEach(key => {
      const placeholder = `{${key}}`;
      const value = data[key] || 'N/A';
      result = result.replace(new RegExp(placeholder.replace(/[{}]/g, '\\$&'), 'g'), value);
    });
    
    // Clean up any remaining unreplaced placeholders
    result = result.replace(/{[^}]+}/g, 'N/A');
    
    return result;
  }

  async generateEmbedding(text) {
    try {
      const modelParams = {
        input_type: 'search_document',
        texts: [text]
      };

      const response = await this.bedrock.invokeModel({
        modelId: this.embeddingModel,
        contentType: 'application/json',
        body: JSON.stringify(modelParams)
      }).promise();

      const responseBody = JSON.parse(response.body);
      
      if (responseBody.embeddings && responseBody.embeddings.length > 0) {
        return responseBody.embeddings[0];
      } else {
        throw new Error('No embeddings returned from Bedrock');
      }
    } catch (error) {
      console.error('Error generating embedding:', error);
      throw new Error(`Failed to generate embedding: ${error.message}`);
    }
  }

  async storeInDatabase(data) {
    try {
      const credentials = await this.dbInit.getDbCredentials();
      const { Client } = require('pg');
      
      const client = new Client({
        host: credentials.host,
        port: credentials.port || 5432,
        database: process.env.DB_NAME || 'vectors',
        user: credentials.username,
        password: credentials.password,
        connectionTimeoutMillis: 10000,
      });

      await client.connect();

      // Insert into vectors table with new schema including summary embedding
      const insertQuery = `
        INSERT INTO vectors (text, embedding, summary_embedding, metadata, source_bucket, source_key, file_name, file_summary, file_type, file_size, created_at)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, CURRENT_TIMESTAMP)
        RETURNING id
      `;
      
      const values = [
        data.text,
        JSON.stringify(data.embedding), // PostgreSQL will cast to vector type
        JSON.stringify(data.summaryEmbedding), // Summary embedding
        JSON.stringify(data.metadata),
        data.sourceBucket,
        data.sourceKey,
        data.fileName,
        data.fileSummary,
        data.fileType,
        data.fileSize
      ];

      const result = await client.query(insertQuery, values);
      await client.end();

      return {
        id: result.rows[0].id,
        success: true
      };
    } catch (error) {
      console.error('Error storing in database:', error);
      throw new Error(`Failed to store in database: ${error.message}`);
    }
  }
  
  detectDocumentType(metadata, analysisResult) {
    if (!this.manufacturingConfig) {
      return 'generic';
    }
    
    const templates = this.manufacturingConfig.templates;
    const detection = this.manufacturingConfig.detection;
    const scores = {};
    
    // Initialize scores for each document type
    Object.keys(templates).forEach(type => {
      scores[type] = 0;
    });
    
    // Score based on filename patterns
    const fileName = (metadata.fileName || '').toLowerCase();
    Object.keys(templates).forEach(type => {
      const patterns = templates[type].detection_patterns.filename || [];
      patterns.forEach(pattern => {
        if (fileName.includes(pattern.toLowerCase())) {
          scores[type] += detection.weights.filename;
        }
      });
    });
    
    // Score based on headers (for structured documents)
    if (analysisResult.headers) {
      const headers = analysisResult.headers.map(h => h.toLowerCase());
      Object.keys(templates).forEach(type => {
        const patterns = templates[type].detection_patterns.headers || [];
        patterns.forEach(pattern => {
          if (headers.some(header => header.includes(pattern.toLowerCase()))) {
            scores[type] += detection.weights.headers;
          }
        });
      });
    }
    
    // Score based on content patterns
    if (analysisResult.preview) {
      const content = analysisResult.preview.toLowerCase();
      Object.keys(templates).forEach(type => {
        const patterns = templates[type].detection_patterns.content || [];
        patterns.forEach(pattern => {
          if (content.includes(pattern.toLowerCase())) {
            scores[type] += detection.weights.content;
          }
        });
      });
    }
    
    // Find the highest scoring document type
    const maxScore = Math.max(...Object.values(scores));
    const detectedType = Object.keys(scores).find(type => scores[type] === maxScore);
    
    // Return detected type if confidence threshold is met
    if (maxScore >= detection.confidence_threshold) {
      console.log(`Detected document type: ${detectedType} (confidence: ${maxScore})`);
      return detectedType;
    }
    
    console.log(`Document type detection below threshold (${maxScore}), using generic`);
    return 'generic';
  }
  
  extractManufacturingMetadata(analysisResult, fileName) {
    if (!this.manufacturingConfig) {
      return {};
    }
    
    const fieldMappings = this.manufacturingConfig.field_mappings;
    const extractedData = {};
    
    // Extract from structured data (Excel/CSV)
    if (analysisResult.type === 'excel' && analysisResult.sheets) {
      // Process each sheet
      analysisResult.sheets.forEach(sheet => {
        if (sheet.headers && sheet.preview && sheet.preview.length > 0) {
          const headers = sheet.headers.map(h => h.toLowerCase());
          
          // Map headers to manufacturing fields
          Object.keys(fieldMappings).forEach(fieldName => {
            const variations = fieldMappings[fieldName];
            const headerIndex = headers.findIndex(header => 
              variations.some(variation => 
                header.includes(variation.toLowerCase())
              )
            );
            
            if (headerIndex !== -1 && sheet.preview.length > 1) {
              // Get the first data row (skip header row)
              const value = sheet.preview[1][headerIndex];
              if (value && value.toString().trim()) {
                extractedData[fieldName] = value.toString().trim();
              }
            }
          });
        }
      });
    }
    
    // Extract from CSV data
    if (analysisResult.type === 'csv' && analysisResult.headers) {
      const headers = analysisResult.headers.map(h => h.toLowerCase());
      
      Object.keys(fieldMappings).forEach(fieldName => {
        const variations = fieldMappings[fieldName];
        const headerIndex = headers.findIndex(header => 
          variations.some(variation => 
            header.includes(variation.toLowerCase())
          )
        );
        
        if (headerIndex !== -1 && analysisResult.preview && analysisResult.preview.length > 1) {
          // Parse CSV preview to get first data row
          const firstDataRow = analysisResult.preview[1];
          if (firstDataRow) {
            const rowData = firstDataRow.split(',');
            if (rowData[headerIndex] && rowData[headerIndex].trim()) {
              extractedData[fieldName] = rowData[headerIndex].trim().replace(/"/g, '');
            }
          }
        }
      });
    }
    
    console.log(`Extracted manufacturing metadata:`, extractedData);
    return extractedData;
  }

  async generateFileSummary(text, metadata) {
    try {
      const prompt = `Please provide a concise 2-3 sentence summary of this ${metadata.contentType} file named "${metadata.fileName}". Focus on the main content, purpose, and key information.\n\nFile content:\n${text.substring(0, 3000)}${text.length > 3000 ? '...' : ''}`;

      const modelParams = {
        anthropic_version: "bedrock-2023-05-31",
        max_tokens: 200,
        messages: [
          {
            role: "user",
            content: prompt
          }
        ]
      };

      const response = await this.bedrock.invokeModel({
        modelId: this.summaryModel,
        contentType: 'application/json',
        body: JSON.stringify(modelParams)
      }).promise();

      const responseBody = JSON.parse(response.body);
      
      if (responseBody.content && responseBody.content.length > 0) {
        return responseBody.content[0].text.trim();
      } else {
        return `${metadata.documentType || 'File'} containing ${text.length} characters of content.`;
      }
    } catch (error) {
      console.error('Error generating summary:', error);
      return `${metadata.documentType || 'File'} containing ${text.length} characters of content.`;
    }
  }

  cleanupFile(filePath) {
    try {
      if (fs.existsSync(filePath)) {
        fs.unlinkSync(filePath);
        console.log(`Cleaned up processed file: ${filePath}`);
      }
    } catch (error) {
      console.error(`Error cleaning up file: ${filePath}`, error);
    }
  }
}

module.exports = FileProcessor;