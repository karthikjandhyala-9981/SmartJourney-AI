import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  HelpCircle,
  MessageSquare,
  BookOpen,
  ChevronDown,
  ChevronUp,
  Send,
  Sparkles,
  Mail,
  Compass,
  CheckCircle,
} from 'lucide-react';
import '../styles/theme.css';

const FAQS = [
  {
    q: 'How does SmartJourney AI generate personalized travel itineraries?',
    a: 'SmartJourney AI combines historical destination telemetry, opening hours, local transit timings, and your personal travel preferences (such as travel style, daily budget, and category interests) to calculate an optimal day-by-day itinerary without route backtracking.',
  },
  {
    q: 'Can I customize an AI-generated itinerary after creation?',
    a: 'Yes! From the "My Trips" page, you can open any trip, click "Edit Details", update budget and dates, or click "Re-AI" to regenerate optimal attractions tailored to revised requirements.',
  },
  {
    q: 'How do I download my trip itinerary for offline use?',
    a: 'On both the Trips page and Trip Details view, click the "PDF" or "Download PDF" button to immediately generate a printable, formatted itinerary.',
  },
  {
    q: 'What if the Google Maps key is not configured?',
    a: 'The Interactive Map page gracefully runs in preview mode with built-in coordinates and curated landmark listings for popular travel hubs like Kyoto, Paris, and Goa.',
  },
  {
    q: 'How do I manage my hotel and flight bookings?',
    a: 'Head to the "Bookings" tab where you can log hotel confirmation codes, flight e-ticket numbers, and dining reservations with live status badges.',
  },
];

const ARTICLES = [
  {
    title: 'Top 10 Packing Hacks for Solo Travelers',
    category: 'Travel Tips',
    readTime: '4 min read',
    snippet: 'Master light packing and essential multi-use items for seamless European train journeys.',
  },
  {
    title: 'How to Navigate Japans Bullet Train System with JR Pass',
    category: 'Transit Guide',
    readTime: '6 min read',
    snippet: 'Step-by-step instructions on reserving Shinkansen seats and luggage compartments.',
  },
  {
    title: 'Budget Calibration: Staying Under ₹5,000/Day with Style',
    category: 'Budgeting',
    readTime: '5 min read',
    snippet: 'Optimize dining and attractions without sacrificing comfort or boutique ryokan experiences.',
  },
];

export const SupportPage = () => {
  const navigate = useNavigate();
  const [openFaq, setOpenFaq] = useState(0);
  const [contactForm, setContactForm] = useState({ name: '', email: '', subject: '', message: '' });
  const [notification, setNotification] = useState(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleToggleFaq = (idx) => {
    setOpenFaq(openFaq === idx ? null : idx);
  };

  const handleContactSubmit = (e) => {
    e.preventDefault();
    setIsSubmitting(true);
    setTimeout(() => {
      setIsSubmitting(false);
      setNotification('Thank you! Our support team has received your ticket.');
      setContactForm({ name: '', email: '', subject: '', message: '' });
      setTimeout(() => setNotification(null), 3500);
    }, 600);
  };

  return (
    <div className="page-container" style={{ maxWidth: '1100px' }}>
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
            <HelpCircle size={28} color="#6366f1" /> Help & Support Center
          </h1>
          <p className="page-subtitle">
            Find answers to common questions, read travel guides, or contact our dedicated concierge team.
          </p>
        </div>
        <button className="btn-primary" onClick={() => navigate('/chat')}>
          <Sparkles size={18} /> Chat with AI Assistant
        </button>
      </div>

      {/* AI Assistant Banner Card */}
      <div
        className="sjai-card"
        style={{
          background: 'linear-gradient(135deg, #4f46e5 0%, #6366f1 100%)',
          color: '#ffffff',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          flexWrap: 'wrap',
          gap: '16px',
          padding: '28px 32px',
          marginBottom: '32px',
        }}
      >
        <div>
          <span className="badge" style={{ background: 'rgba(255, 255, 255, 0.2)', color: '#ffffff', marginBottom: '8px' }}>
            Instant 24/7 Travel AI
          </span>
          <h2 style={{ fontSize: '22px', fontWeight: '800', marginBottom: '4px' }}>
            Need real-time advice or route assistance?
          </h2>
          <p style={{ fontSize: '14px', opacity: 0.9 }}>
            Our conversational AI assistant can answer hotel questions, suggest train routes, and update itineraries live.
          </p>
        </div>
        <button
          onClick={() => navigate('/chat')}
          className="btn-secondary"
          style={{ color: '#4338ca', fontWeight: '700', padding: '12px 24px', fontSize: '15px' }}
        >
          Launch AI Chat Now
        </button>
      </div>

      {/* Grid: FAQs & Contact Form */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: '1.2fr 1fr',
          gap: '28px',
          marginBottom: '36px',
        }}
      >
        {/* FAQs */}
        <div className="sjai-card">
          <h2 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '18px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <HelpCircle size={20} color="#6366f1" /> Frequently Asked Questions
          </h2>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
            {FAQS.map((faq, idx) => {
              const isOpen = openFaq === idx;
              return (
                <div
                  key={idx}
                  style={{
                    border: '1px solid #e2e8f0',
                    borderRadius: '12px',
                    overflow: 'hidden',
                    transition: 'all 0.2s ease',
                  }}
                >
                  <button
                    onClick={() => handleToggleFaq(idx)}
                    style={{
                      width: '100%',
                      padding: '14px 16px',
                      background: isOpen ? '#f8fafc' : '#ffffff',
                      border: 'none',
                      textAlign: 'left',
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      cursor: 'pointer',
                      fontSize: '14px',
                      fontWeight: '700',
                      color: '#1e293b',
                    }}
                  >
                    <span>{faq.q}</span>
                    {isOpen ? <ChevronUp size={18} color="#6366f1" /> : <ChevronDown size={18} color="#94a3b8" />}
                  </button>
                  {isOpen && (
                    <div style={{ padding: '14px 16px', fontSize: '13px', color: '#475569', lineHeight: '1.5', background: '#ffffff', borderTop: '1px solid #f1f5f9' }}>
                      {faq.a}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Contact Form */}
        <div className="sjai-card">
          <h2 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '18px', display: 'flex', alignItems: 'center', gap: '8px' }}>
            <Mail size={20} color="#0ea5e9" /> Contact Support Team
          </h2>

          <form onSubmit={handleContactSubmit}>
            <div className="form-group">
              <label className="form-label">Your Name</label>
              <input
                className="form-input"
                placeholder="Alex Johnson"
                value={contactForm.name}
                onChange={(e) => setContactForm({ ...contactForm, name: e.target.value })}
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label">Email Address</label>
              <input
                type="email"
                className="form-input"
                placeholder="alex@traveler.com"
                value={contactForm.email}
                onChange={(e) => setContactForm({ ...contactForm, email: e.target.value })}
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label">Subject</label>
              <input
                className="form-input"
                placeholder="Itinerary assistance or feedback..."
                value={contactForm.subject}
                onChange={(e) => setContactForm({ ...contactForm, subject: e.target.value })}
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label">Message</label>
              <textarea
                className="form-textarea"
                rows="4"
                placeholder="Describe how we can assist you..."
                value={contactForm.message}
                onChange={(e) => setContactForm({ ...contactForm, message: e.target.value })}
                required
              />
            </div>

            <button
              type="submit"
              className="btn-primary"
              disabled={isSubmitting}
              style={{ width: '100%', marginTop: '8px' }}
            >
              <Send size={16} /> {isSubmitting ? 'Sending...' : 'Send Message'}
            </button>
          </form>
        </div>
      </div>

      {/* Help Articles Section */}
      <div className="sjai-card">
        <h2 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '8px' }}>
          <BookOpen size={20} color="#6366f1" /> Travel Articles & Curated Guides
        </h2>

        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '16px' }}>
          {ARTICLES.map((art, idx) => (
            <div
              key={idx}
              style={{
                padding: '16px',
                borderRadius: '12px',
                border: '1px solid #e2e8f0',
                background: '#f8fafc',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
              }}
            >
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '6px' }}>
                  <span className="badge badge-primary">{art.category}</span>
                  <span style={{ fontSize: '12px', color: '#94a3b8' }}>{art.readTime}</span>
                </div>
                <h4 style={{ fontSize: '15px', fontWeight: '700', color: '#1e293b', marginBottom: '6px' }}>
                  {art.title}
                </h4>
                <p style={{ fontSize: '13px', color: '#64748b', lineHeight: '1.45' }}>
                  {art.snippet}
                </p>
              </div>

              <button
                onClick={() => alert(`Opening "${art.title}"`)}
                style={{
                  background: 'none',
                  border: 'none',
                  color: '#6366f1',
                  fontSize: '13px',
                  fontWeight: '700',
                  cursor: 'pointer',
                  textAlign: 'left',
                  marginTop: '12px',
                }}
              >
                Read Guide →
              </button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default SupportPage;
