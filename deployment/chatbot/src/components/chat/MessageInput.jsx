// lib/chat-ui-react/src/components/chat/MessageInput.jsx
import React, { useState } from "react";
import { Input, Button } from "react-chat-elements";

export default function MessageInput({ onSend, disabled }) {
  const [value, setValue] = useState("");

  const handleSend = () => {
    const v = value.trim();
    if (!v) return;
    onSend(v);
    setValue("");
  };

  const handleKeyPress = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault(); // prevent newline
      handleSend();
    }
  };

  return (
    <div
      style={{
        display: "flex",
        gap: 8,
        padding: "12px 16px",
        background: "#ffffff",
        borderTop: "1px solid #e5e7eb",
        alignItems: "center",
      }}
    >
      {/* text box grows to fill available width */}
      <div style={{ flex: 1 }}>
        <Input
          placeholder="Type a message..."
          value={value}
          onChange={(e) => setValue(e.target.value)}
          onKeyPress={handleKeyPress}
          multiline={false}
          disabled={disabled}
          style={{ width: "100%" }}
        />
      </div>
      <Button
        text="Send"
        onClick={handleSend}
        disabled={disabled || !value.trim()}
      />
    </div>
  );
}