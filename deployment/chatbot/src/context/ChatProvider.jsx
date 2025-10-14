import React, { createContext, useContext, useState, useEffect } from 'react';
import { useAuth } from './AuthProvider';

const ChatContext = createContext(null);

export const ChatProvider = ({ children }) => {
  const { token } = useAuth();
  const [messages, setMessages] = useState([]);
  const [currentSessionId, setCurrentSessionId] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(false);

  // Create new session
  const createNewSession = async () => {
    if (!token) return;
    
    try {
      const response = await fetch('/api/chat/sessions', {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ title: 'New Conversation' })
      });
      
      if (response.ok) {
        const session = await response.json();
        setCurrentSessionId(session.id);
        setMessages([]);
        loadSessions();
        return session.id;
      }
    } catch (error) {
      console.error('Failed to create session:', error);
    }
  };

  // Load session history
  const loadSession = async (sessionId) => {
    if (!sessionId || !token) return;
    
    try {
      setLoading(true);
      const response = await fetch(`/api/chat/sessions/${sessionId}/messages`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      
      if (response.ok) {
        const sessionMessages = await response.json();
        setMessages(sessionMessages);
        setCurrentSessionId(sessionId);
      }
    } catch (error) {
      console.error('Failed to load session:', error);
    } finally {
      setLoading(false);
    }
  };

  // Load all sessions
  const loadSessions = async () => {
    if (!token) return;
    
    try {
      const response = await fetch('/api/chat/sessions', {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (response.ok) {
        const sessionList = await response.json();
        setSessions(sessionList);
      }
    } catch (error) {
      console.error('Failed to load sessions:', error);
    }
  };

  // Initialize with a new session on first load
  useEffect(() => {
    if (token && !currentSessionId) {
      createNewSession();
    }
    if (token) {
      loadSessions();
    }
  }, [token]);

  const addMessages = (msgs) => setMessages((prev) => [...prev, ...msgs]);
  const clear = () => {
    setMessages([]);
    createNewSession();
  };

  return (
    <ChatContext.Provider value={{ 
      messages, 
      addMessages, 
      clear,
      currentSessionId,
      sessions,
      loading,
      createNewSession,
      loadSession,
      loadSessions
    }}>
      {children}
    </ChatContext.Provider>
  );
};

export function useChatContext() {
  const ctx = useContext(ChatContext);
  if (!ctx) {
    throw new Error('useChatContext must be used within ChatProvider');
  }
  return ctx;
}
