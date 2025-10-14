// lib/chat-ui-react/src/components/chat/CustomSignedUrlMessage.jsx

import React, { useEffect, useState } from "react";

export default function CustomSignedUrlMessage({ name, url }) {
  const [signedUrl, setSignedUrl] = useState(null);
  const pageMatch = url.match(/[#&?]page=(\d+(?:\.\d+)?)/i);
  const pageNumber = pageMatch ? parseInt(pageMatch[1], 10) : null;

  useEffect(() => {
    const resolveUrl = async () => {
      try {
        const res = await fetch(url);
        const data = await res.json();
        if (data.url) {
          setSignedUrl(data.url);
        }
      } catch (err) {
        console.error("Error fetching signed URL:", err);
      }
    };
    resolveUrl();
  }, [url]);

  return (
    <div
      style={{
        maxWidth: "80%",
        backgroundColor: "#f9fafb",
        border: "1px solid #d1d5db",
        borderRadius: 8,
        padding: "10px 14px",
        fontSize: "14px",
        color: "#374151",
        fontFamily: "Segoe UI, Roboto, sans-serif",
      }}
    >
      {signedUrl ? (
        <a
          href={signedUrl}
          target="_blank"
          rel="noopener noreferrer"
          style={{ color: "#2563eb", textDecoration: "underline" }}
        >
          View {name.replace(/ \(page .*\)/i, '')}{pageNumber ? ` — Page ${pageNumber}` : ''}
        </a>
      ) : (
        <span style={{ color: "#9ca3af" }}>[Loading PDF link...]</span>
      )}
    </div>
  );
}
