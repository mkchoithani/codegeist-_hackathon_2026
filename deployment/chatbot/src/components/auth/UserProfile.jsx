import React, { useState } from 'react';
import { useAuth } from '../../context/AuthProvider';

const UserProfile = () => {
  const { user, logout } = useAuth();
  const [showDropdown, setShowDropdown] = useState(false);

  const handleLogout = async () => {
    await logout();
    setShowDropdown(false);
  };

  return (
    <div className="user-profile">
      <button 
        className="user-profile-button"
        onClick={() => setShowDropdown(!showDropdown)}
      >
        <div className="user-avatar">
          {user?.name?.charAt(0) || user?.email?.charAt(0) || '?'}
        </div>
        <span className="user-name">{user?.name || user?.email}</span>
        <svg 
          className={`dropdown-arrow ${showDropdown ? 'rotated' : ''}`} 
          width="12" 
          height="12" 
          viewBox="0 0 12 12"
        >
          <path d="M2 4l4 4 4-4" stroke="currentColor" strokeWidth="2" fill="none"/>
        </svg>
      </button>

      {showDropdown && (
        <div className="user-dropdown">
          <div className="dropdown-header">
            <div className="user-info">
              <div className="user-name">{user?.name}</div>
              <div className="user-email">{user?.email}</div>
              <div className="user-role">{user?.role}</div>
            </div>
          </div>
          <div className="dropdown-divider"></div>
          <button 
            className="dropdown-item logout-button"
            onClick={handleLogout}
          >
            <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
              <path d="M3 1a1 1 0 011-1h8a1 1 0 011 1v5a1 1 0 01-2 0V2H5v12h6v-4a1 1 0 112 0v5a1 1 0 01-1 1H4a1 1 0 01-1-1V1z"/>
              <path d="M6 8a1 1 0 011-1h4.586l-1.293-1.293a1 1 0 111.414-1.414l3 3a1 1 0 010 1.414l-3 3a1 1 0 01-1.414-1.414L11.586 9H7a1 1 0 01-1-1z"/>
            </svg>
            Sign Out
          </button>
        </div>
      )}
      
      {showDropdown && (
        <div 
          className="dropdown-overlay"
          onClick={() => setShowDropdown(false)}
        ></div>
      )}
    </div>
  );
};

export default UserProfile;