import React, { useState } from 'react';
import { Sparkles, Send, Info, ChevronDown, ChevronUp } from 'lucide-react';
import { chatService } from '../../services/chatService';

const QUICK_BOOKING_PROMPTS = [
  'What accommodation options suit my trip budget?',
  'Which transportation method is more economical?',
  'What reservations should I prepare for my trip?',
  'How much of my budget remains after booking accommodation?',
  'Show my upcoming reservation records.',
];

export const BookingAssistantPanel = ({ selectedTripId, selectedTripLabel }) => {
  const [expanded, setExpanded] = useState(false);
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const askAssistant = async (promptText) => {
    const q = (promptText || input).trim();
    if (!q || busy) return;
    setExpanded(true);
    setInput('');
    setError('');
    setBusy(true);
    setMessages((prev) => [...prev, { role: 'user', content: q }]);

    try {
      const res = await chatService.sendMessage(q, sessionId, {
        mode: 'booking_assistant',
        trip_id: selectedTripId || null,
      });
      setSessionId(res?.sessionId || sessionId);
      const reply = res?.message || res?.reply || res?.response || 'No response received.';
      setMessages((prev) => [...prev, { role: 'assistant', content: reply }]);
    } catch {
      setError('AI booking assistant is temporarily unavailable. Check backend AI configuration or quota.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="sj-panel">
      <div className="sj-heading" style={{ marginBottom: expanded ? 12 : 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{ padding: 9, borderRadius: 12, backgroundColor: '#eef2ff', color: '#5145cd', display: 'flex' }}>
            <Sparkles size={20} />
          </div>
          <div>
            <h2 style={{ margin: 0 }}>AI Booking Assistant</h2>
            <p style={{ margin: '2px 0 0 0', fontSize: 13 }}>
              Ask budget, transport, accommodation, or reservation questions{selectedTripLabel ? ` for ${selectedTripLabel}` : ''}.
            </p>
          </div>
        </div>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => setExpanded((v) => !v)}
        >
          {expanded ? <>Hide Assistant <ChevronUp size={15} /></> : <>Ask AI Assistant <ChevronDown size={15} /></>}
        </button>
      </div>

      {expanded && (
        <div style={{ display: 'grid', gap: 12 }}>
          <div className="sj-chips" style={{ marginBottom: 0 }}>
            {QUICK_BOOKING_PROMPTS.map((q) => (
              <button key={q} type="button" disabled={busy} onClick={() => askAssistant(q)}>
                {q}
              </button>
            ))}
          </div>

          <div
            style={{
              padding: '8px 12px',
              borderRadius: 10,
              backgroundColor: '#f8fafc',
              border: '1px solid #e2e8f0',
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              fontSize: 12,
              color: '#64748b',
            }}
          >
            <Info size={14} color="#5145cd" />
            <span>
              Guidance uses only your authenticated trips and bookings. AI replies are not proof of live prices, availability, or confirmed bookings.
            </span>
          </div>

          {messages.length > 0 && (
            <div style={{ display: 'grid', gap: 8, maxHeight: 280, overflowY: 'auto' }}>
              {messages.map((m, idx) => (
                <article
                  key={idx}
                  className="sj-day"
                  style={{
                    margin: 0,
                    borderLeftColor: m.role === 'user' ? '#94a3b8' : '#5145cd',
                    backgroundColor: m.role === 'user' ? '#f8fafc' : '#eef2ff55',
                  }}
                >
                  <strong style={{ fontSize: 12, color: m.role === 'user' ? '#475569' : '#5145cd' }}>
                    {m.role === 'user' ? 'You' : 'SmartJourney AI Assistant'}
                  </strong>
                  <p style={{ margin: '4px 0 0 0', fontSize: 13.5, whiteSpace: 'pre-wrap', color: '#1e293b' }}>
                    {m.content}
                  </p>
                </article>
              ))}
            </div>
          )}

          {error && <div role="alert" className="sj-error">{error}</div>}

          <form
            className="sj-map-search"
            style={{ marginBottom: 0 }}
            onSubmit={(e) => {
              e.preventDefault();
              askAssistant();
            }}
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about accommodation budget, economical transport, or upcoming bookings..."
              disabled={busy}
            />
            <button type="submit" className="btn btn-primary" disabled={busy || !input.trim()}>
              <Send size={15} /> {busy ? 'Thinking…' : 'Ask'}
            </button>
          </form>
        </div>
      )}
    </div>
  );
};

export default BookingAssistantPanel;
