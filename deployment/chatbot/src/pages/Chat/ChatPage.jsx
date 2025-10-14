// lib/chat-ui-react/src/pages/Chat/ChatPage.jsx

import React, { useEffect } from 'react';
import MessageListView from '../../components/chat/MessageListView';
import MessageInput from '../../components/chat/MessageInput';
import { useChat } from '../../hooks/useChat';
import { useAuth } from '../../context/AuthProvider';

export default function ChatPage() {
  const { sending, send, error } = useChat();
  const { logout } = useAuth();

  // Handle authentication failures
  useEffect(() => {
    if (error === 'AUTHENTICATION_FAILED') {
      console.log('Authentication failed, logging out user');
      logout();
    }
  }, [error, logout]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      <div style={{ flex: 1, overflow: 'hidden' }}>
        <MessageListView />
      </div>
      <div style={{ borderTop: '1px solid #e0e0e0' }}>
        <MessageInput onSend={send} disabled={sending} />
      </div>
    </div>
  );
}