// lib/chat-ui-react/src/components/chat/MessageListView.jsx
import React, { useEffect, useRef } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { MessageBox } from "react-chat-elements";
import "react-chat-elements/dist/main.css";
import { useChatContext } from "../../context/ChatProvider";
import CustomFileMessage from "./CustomFileMessage";
import CustomImageMessage from "./CustomImageMessage";
import CustomSignedUrlMessage from "./CustomSignedUrlMessage";
import QuoteTable from "./QuoteTable";

export default function MessageListView() {
  const { messages } = useChatContext();
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Function to detect and extract CSV data from text
  const extractCSVData = (text) => {
    if (!text) return null;
    
    // Look for CSV blocks in code blocks or between CSV indicators
    const csvBlockRegex = /```(?:csv)?\s*((?:[^\n]*,.*\n)+.*)\s*```/i;
    const csvMatch = text.match(csvBlockRegex);
    
    if (csvMatch) {
      return csvMatch[1].trim();
    }
    
    // Look for quote-related CSV data (contains typical quote columns)
    const quoteColumns = ['Part Number', 'Description', 'Quote', 'Price', 'Cost', 'Margin', 'Material Type', 'Press', 'Tool Process'];
    const lines = text.split('\n');
    
    // Find lines that look like CSV headers with quote-related columns
    const headerLineIndex = lines.findIndex(line => {
      const columns = line.split(',').map(col => col.trim().replace(/"/g, ''));
      return columns.length >= 5 && quoteColumns.some(qCol => 
        columns.some(col => col.toLowerCase().includes(qCol.toLowerCase()))
      );
    });
    
    if (headerLineIndex !== -1) {
      // Extract CSV starting from header line
      const csvLines = [];
      for (let i = headerLineIndex; i < lines.length; i++) {
        const line = lines[i].trim();
        if (line && line.includes(',')) {
          csvLines.push(line);
        } else if (csvLines.length > 1) {
          // Stop if we've collected header + data and hit a non-CSV line
          break;
        }
      }
      
      if (csvLines.length >= 2) {
        return csvLines.join('\n');
      }
    }
    
    return null;
  };

  // Function to remove CSV data from text for clean display
  const removeCSVFromText = (text, csvData) => {
    if (!csvData) return text;
    
    // Remove the CSV block
    const csvBlockRegex = /```(?:csv)?\s*((?:[^\n]*,.*\n)+.*)\s*```/i;
    let cleanText = text.replace(csvBlockRegex, '');
    
    // Also remove the raw CSV lines if found
    const csvLines = csvData.split('\n');
    csvLines.forEach(line => {
      cleanText = cleanText.replace(line, '');
    });
    
    return cleanText.trim();
  };

  return (
    <div
      className="message-list"
      style={{
        display: "flex",
        flexDirection: "column",
        gap: "12px",
        padding: "16px",
        backgroundColor: "#f9f9f9",
        fontFamily: "Segoe UI, Roboto, sans-serif",
        overflowY: "auto",
        height: "100%",
      }}
    >
      {messages.map((m) => {
        const isUser = m.role === "user";
        const containerStyle = {
          display: "flex",
          flexDirection: "column",
          alignItems: isUser ? "flex-end" : "flex-start",
        };

        /* ---- Special message types (file / image / signed URL) ---- */
        if (m.type === "file" && m.file) {
          return (
            <div key={m.id} style={containerStyle}>
              <div style={{ fontSize: "12px", color: "#6b7280", marginBottom: 4 }}>
                {isUser ? "You" : "Assistant"}
              </div>
              <CustomFileMessage name={m.file.name} url={m.file.url} />
            </div>
          );
        }

        if (m.type === "image" && m.imageUrl) {
          return (
            <div key={m.id} style={containerStyle}>
              <div style={{ fontSize: "12px", color: "#6b7280", marginBottom: 4 }}>
                {isUser ? "You" : "Assistant"}
              </div>
              <CustomImageMessage url={m.imageUrl} name="preview" />
            </div>
          );
        }

        if (m.type === "signedUrl" && m.signedUrl) {
          return (
            <div key={m.id} style={containerStyle}>
              <div style={{ fontSize: "12px", color: "#6b7280", marginBottom: 4 }}>
                {isUser ? "You" : "Assistant"}
              </div>
              <CustomSignedUrlMessage name={m.signedUrl.name} url={m.signedUrl.url} />
            </div>
          );
        }

        /* ---- Standard text message with Markdown support ---- */
        const timestamp = new Date(m.createdAt).toLocaleTimeString([], {
          hour: "2-digit",
          minute: "2-digit",
        });

        // Check for CSV data in assistant messages
        const csvData = !isUser ? extractCSVData(m.text) : null;
        const cleanText = csvData ? removeCSVFromText(m.text, csvData) : m.text;

        return (
          <div key={m.id} style={containerStyle}>
            <div style={{ fontSize: "12px", color: "#6b7280", marginBottom: 4 }}>
              {isUser ? "You" : "Assistant"}
            </div>
            
            {/* Main text content */}
            {cleanText && cleanText.trim() && (
              <div
                style={{
                  borderRadius: 12,
                  backgroundColor: isUser ? "#dbeafe" : "#f3f4f6",
                  border: "1px solid #d1d5db",
                  boxShadow: "0 2px 4px rgba(0,0,0,0.06)",
                  padding: "12px 16px",
                  maxWidth: csvData ? "95%" : "80%",
                  wordWrap: "break-word",
                  marginBottom: csvData ? "8px" : "0"
                }}
              >
                <ReactMarkdown
                  remarkPlugins={[remarkGfm]}
                  components={{
                    // Enhanced heading styles with colors and borders
                    h1: ({ node, ...props }) => (
                      <h1 style={{ fontSize: "1.75em", fontWeight: "600", margin: "0.5em 0", color: "#1976d2" }} {...props} />
                    ),
                    h2: ({ node, ...props }) => (
                      <h2 style={{ fontSize: "1.5em", fontWeight: "600", margin: "0.5em 0", color: "#1976d2" }} {...props} />
                    ),
                    h3: ({ node, ...props }) => (
                      <h3 style={{ fontSize: "1.25em", fontWeight: "600", margin: "0.75em 0 0.5em 0", color: "#1976d2", borderBottom: "2px solid #e3f2fd", paddingBottom: "0.25em" }} {...props} />
                    ),
                    // Enhanced list styles
                    ul: ({ node, ...props }) => <ul style={{ margin: "0.5em 0", paddingLeft: "1.5em" }} {...props} />,
                    ol: ({ node, ...props }) => <ol style={{ margin: "0.5em 0", paddingLeft: "1.5em" }} {...props} />,
                    li: ({ node, ...props }) => <li style={{ marginBottom: "0.25em", lineHeight: "1.6" }} {...props} />,
                    // Enhanced code blocks
                    code: ({ node, inline, ...props }) =>
                      inline ? (
                        <code style={{ backgroundColor: "#e5e7eb", padding: "2px 6px", borderRadius: "4px", fontSize: "0.9em" }} {...props} />
                      ) : (
                        <code style={{ display: "block", backgroundColor: "#1f2937", color: "#f3f4f6", padding: "12px", borderRadius: "6px", overflowX: "auto", fontSize: "0.9em", lineHeight: "1.5" }} {...props} />
                      ),
                    // Enhanced blockquotes with green styling
                    blockquote: ({ node, ...props }) => (
                      <blockquote style={{ borderLeft: "4px solid #4caf50", margin: "1em 0", padding: "0.5em 1em", backgroundColor: "#f1f8e9", borderRadius: "4px" }} {...props} />
                    ),
                    // Enhanced paragraphs
                    p: ({ node, ...props }) => <p style={{ marginBottom: "0.75em", lineHeight: "1.6" }} {...props} />,
                    // Enhanced strong/bold with red color for numbers
                    strong: ({ node, ...props }) => <strong style={{ fontWeight: "600", color: "#d32f2f" }} {...props} />,
                    // Horizontal rules
                    hr: ({ node, ...props }) => <hr style={{ border: "none", borderTop: "2px solid #e0e0e0", margin: "1.5em 0" }} {...props} />,
                  }}
                >
                  {cleanText ?? ""}
                </ReactMarkdown>
              </div>
            )}

            {/* Quote table if CSV data is detected */}
            {csvData && (
              <div style={{ maxWidth: "95%" }}>
                <QuoteTable 
                  csvData={csvData} 
                  title="Manufacturing Quote Details"
                />
              </div>
            )}

            {/* External timestamp below content */}
            <div style={{ fontSize: "11px", color: "#9ca3af", marginTop: 4 }}>{timestamp}</div>
          </div>
        );
      })}
      <div ref={endRef} />
    </div>
  );
}