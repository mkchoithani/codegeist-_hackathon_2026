// lib/chat-ui-react/src/components/chat/CustomFileMessage.jsx

import React from "react";

export default function CustomFileMessage({ name, url }) {
  const handleOpenFile = async () => {
    try {
      const response = await fetch(url);
      const data = await response.json();

      if (!data?.url) {
        throw new Error("No signed URL returned");
      }

      const signedUrl = data.url;
      window.open(signedUrl, "_blank");
    } catch (err) {
      console.error("Failed to open file:", err);
    }
  };

  return (
    <div
      onClick={handleOpenFile}
      style={{
        padding: "12px 16px",
        borderRadius: "10px",
        background: "#fefefe",
        color: "#2c3e50",
        cursor: "pointer",
        maxWidth: "340px",
        fontSize: "14px",
        fontWeight: 500,
        border: "1px solid #d0d7de",
        boxShadow: "0 2px 4px rgba(0, 0, 0, 0.04)"
      }}
      title="Click to view file"
    >
      {name || "File Attachment"}
    </div>
  );
}
