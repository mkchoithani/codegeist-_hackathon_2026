import React, { useState } from 'react';
import { useAuth } from '../../context/AuthProvider';

const LoginForm = ({ onToggleMode }) => {
  const [formData, setFormData] = useState({
    email: '',
    password: ''
  });
  const [showDemo, setShowDemo] = useState(false);
  
  const { login, loading, error } = useAuth();

  const handleSubmit = async (e) => {
    e.preventDefault();
    const result = await login(formData.email, formData.password);
    if (!result.success) {
      console.error('Login failed:', result.error);
    }
  };

  const handleChange = (e) => {
    setFormData({
      ...formData,
      [e.target.name]: e.target.value
    });
  };

  const fillDemoCredentials = (type) => {
    if (type === 'admin') {
      setFormData({
        email: 'admin@primer.com',
        password: 'admin123'
      });
    } else {
      setFormData({
        email: 'user@primer.com',
        password: 'user123'
      });
    }
  };

  return (
    <div className="auth-form">
      <div className="auth-header">
        <h2>Sign In</h2>
        <p>Access your Primer AI Document Analysis Platform</p>
      </div>

      {error && (
        <div className="error-message">
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit}>
        <div className="form-group">
          <label htmlFor="email">Email Address</label>
          <input
            type="email"
            id="email"
            name="email"
            value={formData.email}
            onChange={handleChange}
            required
            disabled={loading}
          />
        </div>

        <div className="form-group">
          <label htmlFor="password">Password</label>
          <input
            type="password"
            id="password"
            name="password"
            value={formData.password}
            onChange={handleChange}
            required
            disabled={loading}
          />
        </div>

        <button 
          type="submit" 
          className="auth-button primary"
          disabled={loading}
        >
          {loading ? 'Signing In...' : 'Sign In'}
        </button>
      </form>

      <div className="demo-section">
        <button 
          type="button"
          onClick={() => setShowDemo(!showDemo)}
          className="demo-toggle"
        >
          {showDemo ? 'Hide' : 'Show'} Demo Credentials
        </button>
        
        {showDemo && (
          <div className="demo-credentials">
            <p>Demo accounts for testing:</p>
            <div className="demo-buttons">
              <button 
                onClick={() => fillDemoCredentials('admin')}
                className="demo-button"
                type="button"
              >
                Admin Account
                <small>admin@primer.com / admin123</small>
              </button>
              <button 
                onClick={() => fillDemoCredentials('user')}
                className="demo-button"
                type="button"
              >
                User Account
                <small>user@primer.com / user123</small>
              </button>
            </div>
          </div>
        )}
      </div>

      <div className="auth-footer">
        <p>
          Don't have an account?{' '}
          <button 
            type="button"
            onClick={onToggleMode}
            className="link-button"
            disabled={loading}
          >
            Sign up here
          </button>
        </p>
      </div>
    </div>
  );
};

export default LoginForm;