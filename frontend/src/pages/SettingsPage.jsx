import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';
import {
  Settings,
  Bell,
  Shield,
  Compass,
  Database,
  LogOut,
  Moon,
  Mail,
  CheckCircle,
  Download,
  Trash2,
  Lock,
} from 'lucide-react';
import '../styles/theme.css';

export const SettingsPage = () => {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const [notifications, setNotifications] = useState({
    emailTripReminders: true,
    flightAlerts: true,
    weeklyDigest: false,
    aiSuggestions: true,
  });

  const [privacy, setPrivacy] = useState({
    profilePublic: false,
    shareReviews: true,
    analyticsSharing: false,
  });

  const [notificationMsg, setNotificationMsg] = useState(null);

  const showToast = (msg) => {
    setNotificationMsg(msg);
    setTimeout(() => setNotificationMsg(null), 3000);
  };

  const handleToggleNotification = (key) => {
    setNotifications((prev) => {
      const updated = { ...prev, [key]: !prev[key] };
      showToast('Notification preference saved');
      return updated;
    });
  };

  const handleTogglePrivacy = (key) => {
    setPrivacy((prev) => {
      const updated = { ...prev, [key]: !prev[key] };
      showToast('Privacy setting updated');
      return updated;
    });
  };

  const handleExportData = () => {
    const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(user, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute('href', dataStr);
    downloadAnchor.setAttribute('download', 'SmartJourney_UserData.json');
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
    showToast('Your travel data export started!');
  };

  const handleDeleteData = () => {
    if (window.confirm('WARNING: Are you sure you want to delete all cached travel data and reset to defaults?')) {
      localStorage.clear();
      showToast('Cached travel data cleared');
    }
  };

  const handleLogout = () => {
    if (logout) logout();
    navigate('/login');
  };

  return (
    <div className="page-container" style={{ maxWidth: '980px' }}>
      {/* Toast */}
      {notificationMsg && (
        <div
          style={{
            position: 'fixed',
            top: '24px',
            right: '24px',
            background: '#1e293b',
            color: '#ffffff',
            padding: '12px 20px',
            borderRadius: '12px',
            zIndex: 2000,
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            fontWeight: '600',
            boxShadow: 'var(--shadow-lg)',
          }}
        >
          <CheckCircle size={18} color="#10b981" />
          {notificationMsg}
        </div>
      )}

      {/* Header */}
      <div className="page-header">
        <div>
          <h1 className="page-title">
            <Settings size={28} color="#6366f1" /> Account & App Settings
          </h1>
          <p className="page-subtitle">
            Configure system notifications, security, privacy settings, and data exports.
          </p>
        </div>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '24px', marginBottom: '32px' }}>
        {/* Section 1: Account Info */}
        <div className="sjai-card">
          <h2 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Lock size={20} color="#6366f1" /> Google Account Synchronization
          </h2>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '12px', background: '#f8fafc', borderRadius: '12px' }}>
            <div>
              <div style={{ fontSize: '15px', fontWeight: '700', color: '#1e293b' }}>{user?.name || 'Alex Johnson'}</div>
              <div style={{ fontSize: '13px', color: '#64748b' }}>{user?.email || 'alex.johnson@traveler.com'}</div>
            </div>
            <span className="badge badge-success">Google OAuth Active</span>
          </div>
        </div>

        {/* Section 2: Notifications */}
        <div className="sjai-card">
          <h2 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Bell size={20} color="#0ea5e9" /> Notification Preferences
          </h2>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            {[
              { key: 'emailTripReminders', label: 'Trip Reminders & Itinerary Alerts', desc: 'Receive daily agenda reminders 24 hours prior to travel days.' },
              { key: 'flightAlerts', label: 'Flight Status & Gate Change Alerts', desc: 'Real-time push notifications for airline schedule modifications.' },
              { key: 'aiSuggestions', label: 'AI Weekend Getaway Suggestions', desc: 'Personalized Friday deals and destination recommendations based on your home city.' },
              { key: 'weeklyDigest', label: 'Weekly Travel Trends Newsletter', desc: 'Curated world discovery stories and new bucket-list places.' },
            ].map((item) => (
              <div
                key={item.key}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '12px 14px',
                  background: '#f8fafc',
                  borderRadius: '12px',
                }}
              >
                <div>
                  <div style={{ fontSize: '14px', fontWeight: '700', color: '#1e293b' }}>{item.label}</div>
                  <div style={{ fontSize: '12px', color: '#64748b' }}>{item.desc}</div>
                </div>
                <input
                  type="checkbox"
                  checked={notifications[item.key]}
                  onChange={() => handleToggleNotification(item.key)}
                  style={{ width: '20px', height: '20px', accentColor: '#6366f1', cursor: 'pointer' }}
                />
              </div>
            ))}
          </div>
        </div>

        {/* Section 3: Privacy Settings */}
        <div className="sjai-card">
          <h2 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Shield size={20} color="#10b981" /> Privacy & Security Controls
          </h2>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            {[
              { key: 'profilePublic', label: 'Public Profile Visibility', desc: 'Allow other SmartJourney travelers to see your public wishlist.' },
              { key: 'shareReviews', label: 'Public Review Display', desc: 'Display your verified traveler badge on place reviews.' },
              { key: 'analyticsSharing', label: 'Share Anonymous Analytics', desc: 'Help us calibrate AI recommendations with anonymous route usage.' },
            ].map((item) => (
              <div
                key={item.key}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '12px 14px',
                  background: '#f8fafc',
                  borderRadius: '12px',
                }}
              >
                <div>
                  <div style={{ fontSize: '14px', fontWeight: '700', color: '#1e293b' }}>{item.label}</div>
                  <div style={{ fontSize: '12px', color: '#64748b' }}>{item.desc}</div>
                </div>
                <input
                  type="checkbox"
                  checked={privacy[item.key]}
                  onChange={() => handleTogglePrivacy(item.key)}
                  style={{ width: '20px', height: '20px', accentColor: '#6366f1', cursor: 'pointer' }}
                />
              </div>
            ))}
          </div>
        </div>

        {/* Section 4: Data Management */}
        <div className="sjai-card">
          <h2 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Database size={20} color="#d97706" /> Data Management & Exports
          </h2>

          <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap' }}>
            <button
              onClick={handleExportData}
              className="btn-secondary"
            >
              <Download size={16} /> Export All My Data (JSON)
            </button>
            <button
              onClick={handleDeleteData}
              className="btn-danger"
            >
              <Trash2 size={16} /> Reset Local Travel Cache
            </button>
          </div>
        </div>

        {/* Section 5: Logout */}
        <div className="sjai-card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <div>
            <h3 style={{ fontSize: '16px', fontWeight: '700', color: '#1e293b' }}>Sign Out of SmartJourney AI</h3>
            <p style={{ fontSize: '13px', color: '#64748b' }}>Safely end your session on this device.</p>
          </div>
          <button
            onClick={handleLogout}
            className="btn-danger"
            style={{ padding: '10px 20px', fontSize: '14px' }}
          >
            <LogOut size={16} /> Logout
          </button>
        </div>
      </div>
    </div>
  );
};

export default SettingsPage;
