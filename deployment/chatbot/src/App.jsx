// lib/chat-ui-react/src/App.jsx

import React from 'react';
import { BrowserRouter as Router, Routes, Route } from 'react-router-dom';
import ChatPage from './pages/Chat/ChatPage';
import AuthPage from './components/auth/AuthPage';
import { ChatProvider } from './context/ChatProvider';
import { AuthProvider, useAuth } from './context/AuthProvider';
import ChatLayoutWrapper from './components/layout/ChatLayoutWrapper.jsx';

function AppContent() {
  const { isAuthenticated, loading } = useAuth();

  if (loading) {
    return (
      <div className="loading-screen">
        <div className="loading-spinner"></div>
        <p>Loading...</p>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <AuthPage />;
  }

  return (
    <ChatProvider>
      <Router>
        <ChatLayoutWrapper>
          <Routes>
            <Route path="/" element={<ChatPage />} />
          </Routes>
        </ChatLayoutWrapper>
      </Router>
    </ChatProvider>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <AppContent />
    </AuthProvider>
  );
}
