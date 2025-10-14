// lib/chat-ui-react/src/components/chat/CustomImageMessage.jsx

import React from "react";

export default function CustomImageMessage({ url, name }) {
  const handleOpenImage = async () => {
    try {
      const response = await fetch(url);
      const blob = await response.blob();
      const blobUrl = window.URL.createObjectURL(blob);
      window.open(blobUrl, "_blank");
    } catch (err) {
      console.error("Failed to open image in new tab:", err);
    }
  };

  return (
    <div
      style={{
        display: "inline-block",
        maxWidth: "300px",
        borderRadius: "10px",
        overflow: "hidden",
        border: "1px solid #d0d7de",
        boxShadow: "0 2px 4px rgba(0, 0, 0, 0.04)",
        cursor: "pointer",
        backgroundColor: "#ffffff"
      }}
      onClick={handleOpenImage}
      title="Click to view image"
    >
      <img
        src={url}
        alt={name || "Image"}
        style={{ display: "block", width: "100%", height: "auto" }}
      />
    </div>
  );
}
