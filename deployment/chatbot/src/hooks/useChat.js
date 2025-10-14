import { useState } from 'react';
import { useChatContext } from '../context/ChatProvider';
import { useAuth } from '../context/AuthProvider';

export function useChat() {
  const { messages, addMessages, currentSessionId } = useChatContext();
  const { token } = useAuth();
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);

  async function send(prompt) {
    
    const userMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      type: 'text',
      text: prompt,
      createdAt: new Date().toISOString()
    };
    addMessages([userMessage]);

    setSending(true);
    setError(null);

    try {
      const apiUrl = window.REACT_APP_API_URL;

      const headers = {
        'Content-Type': 'application/json'
      };
      
      // Add Authorization header if token exists
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      const response = await fetch(apiUrl, {
        method: 'POST',
        headers,
        body: JSON.stringify({ 
          prompt,
          session_id: currentSessionId 
        })
      });

      if (!response.ok) {
        // Handle authentication failures
        if (response.status === 401 || response.status === 403) {
          throw new Error('AUTHENTICATION_FAILED');
        }
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();
      const messagesToAdd = [];

      if (data.text) {
        messagesToAdd.push({
          id: crypto.randomUUID(),
          role: 'assistant',
          type: 'text',
          text: data.text,
          createdAt: new Date().toISOString()
        });
      }

      if (Array.isArray(data.images)) {
        data.images.forEach((url) => {
          messagesToAdd.push({
            id: crypto.randomUUID(),
            role: 'assistant',
            type: 'image',
            imageUrl: url,
            createdAt: new Date().toISOString()
          });
        });
      }

      if (Array.isArray(data.links)) {
        const seen = new Set();

        const uniqueLinks = data.links.filter((link) => {
          if (!link.url || seen.has(link.url)) return false;
          seen.add(link.url);
          return true;
        });

        uniqueLinks.forEach((link) => {
          messagesToAdd.push({
            id: crypto.randomUUID(),
            role: 'assistant',
            type: 'signedUrl',
            signedUrl: {
              name: link.title || 'Download',
              url: link.url
            },
            createdAt: new Date().toISOString()
          });
        });
      }

      addMessages(messagesToAdd);
    } catch (e) {
      setError(e?.message ?? 'Unknown error');
    } finally {
      setSending(false);
    }
  }

  return { messages, sending, error, send };
}
