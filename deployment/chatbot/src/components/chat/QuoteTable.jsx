import React, { useState } from 'react';

const QuoteTable = ({ csvData, title = "Manufacturing Quote" }) => {
  const [sortColumn, setSortColumn] = useState(null);
  const [sortDirection, setSortDirection] = useState('asc');

  // Parse CSV data into array of objects
  const parseCSV = (csvText) => {
    if (!csvText || typeof csvText !== 'string') return [];
    
    const lines = csvText.trim().split('\n');
    if (lines.length < 2) return [];
    
    const headers = lines[0].split(',').map(h => h.trim().replace(/"/g, ''));
    const rows = lines.slice(1).map(line => {
      const values = line.split(',').map(v => v.trim().replace(/"/g, ''));
      const obj = {};
      headers.forEach((header, index) => {
        obj[header] = values[index] || '';
      });
      return obj;
    });
    
    return { headers, rows };
  };

  const { headers, rows } = parseCSV(csvData);

  if (!headers || !rows || rows.length === 0) {
    return (
      <div className="quote-table-error">
        <p style={{ color: '#dc2626', fontStyle: 'italic' }}>
          Unable to parse quote data. Please ensure the response contains valid CSV format.
        </p>
      </div>
    );
  }

  // Sort function
  const handleSort = (column) => {
    const newDirection = sortColumn === column && sortDirection === 'asc' ? 'desc' : 'asc';
    setSortColumn(column);
    setSortDirection(newDirection);
  };

  const sortedRows = [...rows].sort((a, b) => {
    if (!sortColumn) return 0;
    
    const aVal = a[sortColumn] || '';
    const bVal = b[sortColumn] || '';
    
    // Try to parse as numbers for better sorting
    const aNum = parseFloat(aVal.replace(/[$,]/g, ''));
    const bNum = parseFloat(bVal.replace(/[$,]/g, ''));
    
    if (!isNaN(aNum) && !isNaN(bNum)) {
      return sortDirection === 'asc' ? aNum - bNum : bNum - aNum;
    }
    
    // String comparison
    return sortDirection === 'asc' 
      ? aVal.localeCompare(bVal)
      : bVal.localeCompare(aVal);
  });

  // Format cell values for display
  const formatValue = (value, header) => {
    if (!value) return '-';
    
    // Format monetary values
    if (header.toLowerCase().includes('price') || 
        header.toLowerCase().includes('cost') || 
        header.toLowerCase().includes('$') ||
        header.toLowerCase().includes('margin')) {
      const num = parseFloat(value.replace(/[$,]/g, ''));
      if (!isNaN(num)) {
        return new Intl.NumberFormat('en-US', {
          style: 'currency',
          currency: 'USD',
          minimumFractionDigits: 2,
          maximumFractionDigits: 4
        }).format(num);
      }
    }
    
    // Format percentages
    if (header.toLowerCase().includes('%') || header.toLowerCase().includes('percent')) {
      const num = parseFloat(value);
      if (!isNaN(num)) {
        return `${(num * 100).toFixed(1)}%`;
      }
    }
    
    // Format large numbers with commas
    if (header.toLowerCase().includes('volume') || 
        header.toLowerCase().includes('weight') ||
        header.toLowerCase().includes('hours')) {
      const num = parseFloat(value.replace(/,/g, ''));
      if (!isNaN(num) && num >= 1000) {
        return new Intl.NumberFormat('en-US').format(num);
      }
    }
    
    return value;
  };

  // Export to CSV function
  const exportToCSV = () => {
    const csvContent = [
      headers.join(','),
      ...sortedRows.map(row => 
        headers.map(header => `"${row[header] || ''}"`).join(',')
      )
    ].join('\n');
    
    const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
    const link = document.createElement('a');
    link.href = URL.createObjectURL(blob);
    link.download = `${title.replace(/\s+/g, '_').toLowerCase()}_${new Date().toISOString().split('T')[0]}.csv`;
    link.click();
  };

  return (
    <div className="quote-table-container" style={{
      margin: '16px 0',
      border: '1px solid #d1d5db',
      borderRadius: '8px',
      backgroundColor: '#ffffff',
      boxShadow: '0 2px 4px rgba(0,0,0,0.06)',
      overflow: 'hidden'
    }}>
      {/* Header */}
      <div style={{
        backgroundColor: '#f8fafc',
        padding: '12px 16px',
        borderBottom: '1px solid #e5e7eb',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center'
      }}>
        <h3 style={{
          margin: 0,
          fontSize: '1.1em',
          fontWeight: '600',
          color: '#1f2937'
        }}>
          {title}
        </h3>
        <button
          onClick={exportToCSV}
          style={{
            backgroundColor: '#3b82f6',
            color: 'white',
            border: 'none',
            borderRadius: '4px',
            padding: '6px 12px',
            fontSize: '12px',
            cursor: 'pointer',
            fontWeight: '500'
          }}
          onMouseOver={(e) => e.target.style.backgroundColor = '#2563eb'}
          onMouseOut={(e) => e.target.style.backgroundColor = '#3b82f6'}
        >
          Export CSV
        </button>
      </div>

      {/* Table */}
      <div style={{ overflow: 'auto', maxHeight: '500px' }}>
        <table style={{
          width: '100%',
          borderCollapse: 'collapse',
          fontSize: '13px'
        }}>
          <thead style={{
            backgroundColor: '#f3f4f6',
            position: 'sticky',
            top: 0,
            zIndex: 1
          }}>
            <tr>
              {headers.map((header, index) => (
                <th
                  key={index}
                  onClick={() => handleSort(header)}
                  style={{
                    padding: '8px 12px',
                    textAlign: 'left',
                    fontWeight: '600',
                    color: '#374151',
                    borderBottom: '1px solid #d1d5db',
                    cursor: 'pointer',
                    userSelect: 'none',
                    whiteSpace: 'nowrap',
                    fontSize: '11px'
                  }}
                  onMouseOver={(e) => e.target.style.backgroundColor = '#e5e7eb'}
                  onMouseOut={(e) => e.target.style.backgroundColor = '#f3f4f6'}
                >
                  {header}
                  {sortColumn === header && (
                    <span style={{ marginLeft: '4px', color: '#6b7280' }}>
                      {sortDirection === 'asc' ? '↑' : '↓'}
                    </span>
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {sortedRows.map((row, rowIndex) => (
              <tr
                key={rowIndex}
                style={{
                  backgroundColor: rowIndex % 2 === 0 ? '#ffffff' : '#f9fafb'
                }}
                onMouseOver={(e) => e.target.parentElement.style.backgroundColor = '#f3f4f6'}
                onMouseOut={(e) => e.target.parentElement.style.backgroundColor = rowIndex % 2 === 0 ? '#ffffff' : '#f9fafb'}
              >
                {headers.map((header, colIndex) => (
                  <td
                    key={colIndex}
                    style={{
                      padding: '8px 12px',
                      borderBottom: '1px solid #e5e7eb',
                      color: '#374151',
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      maxWidth: '150px'
                    }}
                    title={row[header] || ''}
                  >
                    {formatValue(row[header], header)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Footer */}
      <div style={{
        backgroundColor: '#f8fafc',
        padding: '8px 16px',
        borderTop: '1px solid #e5e7eb',
        fontSize: '11px',
        color: '#6b7280',
        textAlign: 'center'
      }}>
        Showing {rows.length} quote{rows.length !== 1 ? 's' : ''} • Click column headers to sort
      </div>
    </div>
  );
};

export default QuoteTable;