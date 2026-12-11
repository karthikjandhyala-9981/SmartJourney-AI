import React, { useState } from 'react';
import useAuth from '../hooks/useAuth';
import {
  User,
  Mail,
  MapPin,
  Heart,
  Save,
  CheckCircle,
  Globe2,
  Calendar,
  Compass,
  Award,
} from 'lucide-react';
import '../styles/theme.css';

const CATEGORIES_LIST = [
  'Historical',
  'Nature',
  'Beaches',
  'Adventure',
  'Temples',
  'Shopping',
  'Food',
  'Entertainment',
  'Wildlife',
  'Museums',
];

export const ProfilePage = () => {
  const { user, updateUserProfile } = useAuth();

  const [formData, setFormData] = useState({
    name: user?.name || 'Alex Johnson',
    email: user?.email || 'alex.johnson@traveler.com',
    homeCity: user?.homeCity || 'Hyderabad, India',
    travelBudget: user?.travelBudget || '₹25,000',
    budgetNumeric: 25000,
    travelStyle: user?.travelStyle || 'Adventure & Culture',
    favoriteCategories: user?.favoriteCategories || ['Historical', 'Nature', 'Food', 'Beaches'],
  });

  const [notification, setNotification] = useState(null);
  const [isSaving, setIsSaving] = useState(false);

  const showToast = (msg) => {
    setNotification(msg);
    setTimeout(() => setNotification(null), 3000);
  };

  const handleCategoryToggle = (cat) => {
    setFormData((prev) => {
      const exists = prev.favoriteCategories.includes(cat);
      const updated = exists
        ? prev.favoriteCategories.filter((c) => c !== cat)
        : [...prev.favoriteCategories, cat];
      return { ...prev, favoriteCategories: updated };
    });
  };

  const handleSave = (e) => {
    e.preventDefault();
    setIsSaving(true);
    if (updateUserProfile) {
      updateUserProfile({
        name: formData.name,
        homeCity: formData.homeCity,
        travelBudget: `₹${formData.budgetNumeric.toLocaleString('en-IN')}`,
        travelStyle: formData.travelStyle,
        favoriteCategories: formData.favoriteCategories,
      });
    }
    setTimeout(() => {
      setIsSaving(false);
      showToast('Profile and travel preferences updated successfully!');
    }, 400);
  };

  return (
    <div className="page-container" style={{ maxWidth: '980px' }}>
      {/* Toast */}
      {notification && (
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
          {notification}
        </div>
      )}

      {/* Header */}
      <div className="page-header">
        <div>
          <h1 className="page-title">
            <User size={28} color="#6366f1" /> Traveler Profile
          </h1>
          <p className="page-subtitle">
            Manage your personal travel identity, home base, and AI recommendation tuning.
          </p>
        </div>
      </div>

      {/* Profile Overview Card (Google Account info) */}
      <div
        className="sjai-card"
        style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
          padding: '36px 24px',
          marginBottom: '28px',
          position: 'relative',
          background: 'linear-gradient(180deg, #f8fafc 0%, #ffffff 100%)',
        }}
      >
        <div style={{ position: 'relative', marginBottom: '16px' }}>
          <img
            src={user?.photoURL || 'https://images.unsplash.com/photo-1534528741775-53994a69daeb?w=200'}
            alt={formData.name}
            style={{
              width: '110px',
              height: '110px',
              borderRadius: '50%',
              objectFit: 'cover',
              border: '4px solid #ffffff',
              boxShadow: '0 8px 24px rgba(99, 102, 241, 0.25)',
            }}
          />
          <div
            title="Authenticated with Google"
            style={{
              position: 'absolute',
              bottom: '4px',
              right: '4px',
              background: '#ffffff',
              borderRadius: '50%',
              padding: '4px',
              boxShadow: '0 2px 6px rgba(0,0,0,0.15)',
            }}
          >
            <svg width="18" height="18" viewBox="0 0 24 24">
              <path fill="#4285F4" d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.8-2.4 3.65v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.14z"/>
              <path fill="#34A853" d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.1-6.72-4.93H1.25v3.13C3.26 21.36 7.33 24 12 24z"/>
              <path fill="#FBBC05" d="M5.28 14.27c-.25-.72-.38-1.49-.38-2.27s.13-1.55.38-2.27V6.6H1.25C.45 8.19 0 9.99 0 12s.45 3.81 1.25 5.4l4.03-3.13z"/>
              <path fill="#EA4335" d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.33 0 3.26 2.64 1.25 6.6l4.03 3.13c.95-2.83 3.6-4.98 6.72-4.98z"/>
            </svg>
          </div>
        </div>

        <h2 style={{ fontSize: '24px', fontWeight: '800', color: '#1e293b', marginBottom: '4px' }}>
          {formData.name}
        </h2>
        <p style={{ fontSize: '14px', color: '#64748b', display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '20px' }}>
          <Mail size={14} /> {formData.email}
        </p>

        {/* Travel History Summary Chips */}
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(3, 1fr)',
            gap: '16px',
            width: '100%',
            maxWidth: '560px',
            background: '#ffffff',
            padding: '16px',
            borderRadius: '16px',
            border: '1px solid #e2e8f0',
          }}
        >
          <div>
            <div style={{ fontSize: '22px', fontWeight: '800', color: '#6366f1' }}>12</div>
            <div style={{ fontSize: '12px', color: '#64748b', fontWeight: '600' }}>Trips Planned</div>
          </div>
          <div>
            <div style={{ fontSize: '22px', fontWeight: '800', color: '#0ea5e9' }}>8</div>
            <div style={{ fontSize: '12px', color: '#64748b', fontWeight: '600' }}>Countries Visited</div>
          </div>
          <div>
            <div style={{ fontSize: '22px', fontWeight: '800', color: '#10b981' }}>Top 5%</div>
            <div style={{ fontSize: '12px', color: '#64748b', fontWeight: '600' }}>Explorer Tier</div>
          </div>
        </div>
      </div>

      {/* Editable Travel Preferences Form */}
      <form onSubmit={handleSave}>
        <div className="sjai-card" style={{ marginBottom: '28px' }}>
          <h3 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Compass size={20} color="#6366f1" /> Travel Preferences & Home Base
          </h3>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '16px', marginBottom: '16px' }}>
            <div className="form-group">
              <label className="form-label">Full Name</label>
              <input
                className="form-input"
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">Home City (Departure Hub)</label>
              <input
                className="form-input"
                value={formData.homeCity}
                onChange={(e) => setFormData({ ...formData, homeCity: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="form-group" style={{ marginBottom: '20px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
              <label className="form-label" style={{ marginBottom: 0 }}>Target Vacation Budget Preference</label>
              <span style={{ fontSize: '14px', fontWeight: '800', color: '#6366f1' }}>
                ₹{formData.budgetNumeric.toLocaleString('en-IN')}
              </span>
            </div>
            <input
              type="range"
              min="2000"
              max="200000"
              step="1000"
              value={formData.budgetNumeric}
              onChange={(e) => setFormData({ ...formData, budgetNumeric: Number(e.target.value) })}
              style={{ width: '100%', accentColor: '#6366f1', cursor: 'pointer' }}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', color: '#94a3b8', marginTop: '4px' }}>
              <span>₹2,000 (Budget Backpacker)</span>
              <span>₹50,000 (Standard)</span>
              <span>₹2,00,000+ (Ultra Luxury)</span>
            </div>
          </div>

          {/* Favorite Categories Checkboxes */}
          <div className="form-group">
            <label className="form-label" style={{ marginBottom: '10px' }}>
              Favorite Travel Interests & Categories
            </label>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))', gap: '10px' }}>
              {CATEGORIES_LIST.map((cat) => {
                const isSelected = formData.favoriteCategories.includes(cat);
                return (
                  <label
                    key={cat}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '8px',
                      padding: '10px 12px',
                      borderRadius: '10px',
                      border: isSelected ? '1.5px solid #6366f1' : '1px solid #e2e8f0',
                      background: isSelected ? '#f5f3ff' : '#ffffff',
                      cursor: 'pointer',
                      fontSize: '13px',
                      fontWeight: isSelected ? '700' : '500',
                      color: isSelected ? '#4338ca' : '#1e293b',
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={isSelected}
                      onChange={() => handleCategoryToggle(cat)}
                      style={{ accentColor: '#6366f1' }}
                    />
                    <span>{cat}</span>
                  </label>
                );
              })}
            </div>
          </div>
        </div>

        {/* Submit */}
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '12px' }}>
          <button
            type="submit"
            className="btn-primary"
            disabled={isSaving}
            style={{ padding: '12px 32px', fontSize: '15px' }}
          >
            <Save size={18} />
            {isSaving ? 'Saving Changes...' : 'Save Changes'}
          </button>
        </div>
      </form>
    </div>
  );
};

export default ProfilePage;
