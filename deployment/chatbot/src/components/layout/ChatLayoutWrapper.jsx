// lib/chat-ui-react/src/components/layout/ChatLayoutWrapper.jsx
import React from "react";
import UserProfile from "../auth/UserProfile";

/*
 * Color tokens
 * You can tweak HEADER_BG / HEADER_TEXT to fine‑tune contrast for other tenant logos.
 */
const HEADER_BG = "#f0f9ff"; // light blue for good contrast with dark logos
const HEADER_TEXT = "#111827"; // slate‑900 for strong readability

export default function ChatLayoutWrapper({ children }) {
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        height: "100vh",
        backgroundColor: "#f9fafb",
        borderLeft: "1px solid #e5e7eb",
        borderRight: "1px solid #e5e7eb",
      }}
    >
      {/* Header */}
      <div
        style={{
          padding: "12px 24px",
          borderBottom: "1px solid #e5e7eb",
          backgroundColor: HEADER_BG,
          color: HEADER_TEXT,
          display: "grid",
          gridTemplateColumns: "1fr auto 1fr",
          alignItems: "center",
        }}
      >
        {/* Logo (left) */}
        <div style={{ display: "flex", alignItems: "center", gap: "8px", justifySelf: "start" }}>
          <img src="/logo.png" alt="Primer logo" style={{ height: "32px" }} />
        </div>

        {/* Centered title */}
        <span style={{ justifySelf: "center", fontSize: "20px", fontWeight: 600 }}>Primer AI Document Analysis</span>

        {/* User profile (right) */}
        <div style={{ justifySelf: "end" }}>
          <UserProfile />
        </div>
      </div>

      {/* Main content */}
      <div style={{ flex: 1, overflow: "hidden", display: "flex", flexDirection: "column" }}>{children}</div>

      {/* Footer */}
      <div
        style={{
          padding: "8px 16px",
          borderTop: "1px solid #e5e7eb",
          fontSize: "12px",
          color: "#9ca3af",
          backgroundColor: "#f1f3f5",
        }}
      >
        © {new Date().getFullYear()} North American Stamping Group. All rights reserved.
      </div>
    </div>
  );
}
