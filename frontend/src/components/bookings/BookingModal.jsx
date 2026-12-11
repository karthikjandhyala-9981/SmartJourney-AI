import React, { useState, useEffect } from 'react';
import {
  X,
  Save,
  AlertTriangle,
  ExternalLink,
  Download,
  Eye,
  EyeOff,
  Edit3,
} from 'lucide-react';
import {
  BOOKING_CATEGORIES,
  CATEGORY_MAP,
  CONFIRMATION_SOURCE_LABELS,
  STATUS_MAP,
  STATUS_OPTIONS,
  formatINR,
} from './bookingConfig';

export const BookingFormModal = ({
  isOpen,
  initialData,
  trips,
  isEditing,
  busy,
  onClose,
  onSubmit,
}) => {
  const [form, setForm] = useState(initialData || {});
  const [formError, setFormError] = useState('');

  useEffect(() => {
    if (initialData) {
      setForm({
        ...initialData,
        details: { ...(initialData.details || {}) },
      });
      setFormError('');
    }
  }, [initialData, isOpen]);

  if (!isOpen) return null;

  const updateField = (key, val) => setForm((prev) => ({ ...prev, [key]: val }));
  const updateDetail = (key, val) =>
    setForm((prev) => ({
      ...prev,
      details: { ...(prev.details || {}), [key]: val },
    }));

  const handleSubmit = (e) => {
    e.preventDefault();
    setFormError('');

    if (!String(form.title || '').trim()) {
      setFormError('Reservation title is required.');
      return;
    }
    if (form.start_date && form.end_date && form.end_date < form.start_date) {
      setFormError('End/check-out date must be on or after start/check-in date.');
      return;
    }
    if (Number(form.amount || 0) < 0) {
      setFormError('Booking amount cannot be negative.');
      return;
    }
    if (form.status === 'cancelled' && Number(form.non_refundable_cost || 0) < 0) {
      setFormError('Non-refundable cost cannot be negative.');
      return;
    }

    onSubmit(form);
  };

  const bType = form.booking_type || 'flight';
  const details = form.details || {};

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-label={isEditing ? 'Edit Reservation' : 'Add Reservation'}>
      <div className="modal-content" style={{ maxWidth: 680 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
          <div>
            <h2 style={{ margin: 0 }}>{isEditing ? 'Edit Reservation' : 'Record New Reservation'}</h2>
            <p style={{ margin: '2px 0 0 0', fontSize: 13, color: '#64748b' }}>
              Store your reservation reference and expense in Indian Rupees (₹).
            </p>
          </div>
          <button type="button" onClick={onClose} className="btn btn-secondary btn-sm" aria-label="Close modal">
            <X size={16} />
          </button>
        </div>

        {formError && (
          <div role="alert" className="sj-error" style={{ marginBottom: 14 }}>
            {formError}
          </div>
        )}

        <form className="sj-form" onSubmit={handleSubmit}>
          <div className="bk-form-grid">
            <label>
              Category
              <select
                value={bType}
                onChange={(e) => updateField('booking_type', e.target.value)}
              >
                {BOOKING_CATEGORIES.map((c) => (
                  <option key={c.id} value={c.id}>{c.label}</option>
                ))}
              </select>
            </label>

            <label>
              Associate with Trip (Optional)
              <select
                value={form.trip_id || ''}
                onChange={(e) => updateField('trip_id', e.target.value)}
              >
                <option value="">No trip linked</option>
                {trips.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title || t.destination} ({t.start_date || 'TBD'})
                  </option>
                ))}
              </select>
            </label>

            <label>
              Reservation Title *
              <input
                required
                value={form.title || ''}
                onChange={(e) => updateField('title', e.target.value)}
                placeholder="e.g. Vande Bharat Express / Hotel Novotel"
              />
            </label>

            <label>
              Provider / Operator Name
              <input
                value={form.provider_name || ''}
                onChange={(e) => updateField('provider_name', e.target.value)}
                placeholder="e.g. IRCTC, IndiGo, APSRTC, Novotel"
              />
            </label>

            <label>
              Booking Reference / PNR
              <input
                value={form.booking_reference || ''}
                onChange={(e) => updateField('booking_reference', e.target.value)}
                placeholder="Enter confirmation code or PNR"
              />
            </label>

            <label>
              Status
              <select
                value={form.status || 'planned'}
                onChange={(e) => {
                  const nextStatus = e.target.value;
                  updateField('status', nextStatus);
                  if (nextStatus === 'planned') {
                    updateField('confirmation_source', 'not_verified');
                  } else if (form.confirmation_source === 'not_verified') {
                    updateField('confirmation_source', 'user_recorded');
                  }
                }}
              >
                {STATUS_OPTIONS.map((s) => (
                  <option key={s.value} value={s.value}>{s.label}</option>
                ))}
              </select>
            </label>

            <label>
              Origin / Boarding / Pickup
              <input
                value={form.origin || ''}
                onChange={(e) => updateField('origin', e.target.value)}
                placeholder="Optional starting point"
              />
            </label>

            <label>
              Destination / Stay City / Drop-off
              <input
                value={form.destination || ''}
                onChange={(e) => updateField('destination', e.target.value)}
                placeholder="Destination city or venue"
              />
            </label>

            <label>
              Start / Journey / Check-in Date
              <input
                type="date"
                value={form.start_date || ''}
                onChange={(e) => updateField('start_date', e.target.value)}
              />
            </label>

            <label>
              Return / Check-out Date (Optional)
              <input
                type="date"
                min={form.start_date || ''}
                value={form.end_date || ''}
                onChange={(e) => updateField('end_date', e.target.value)}
              />
            </label>

            <label>
              Passengers / Guests
              <input
                type="number"
                min="1"
                max="50"
                value={form.passenger_count || 1}
                onChange={(e) => updateField('passenger_count', Number(e.target.value))}
              />
            </label>

            <label>
              Amount (₹ INR)
              <input
                type="number"
                min="0"
                step="0.01"
                value={form.amount ?? 0}
                onChange={(e) => updateField('amount', Number(e.target.value))}
              />
            </label>

            <label>
              Confirmation Source
              <select
                value={form.confirmation_source === 'provider_verified' ? 'user_recorded' : (form.confirmation_source || 'user_recorded')}
                onChange={(e) => updateField('confirmation_source', e.target.value)}
              >
                <option value="user_recorded">User recorded</option>
                <option value="not_verified">Not verified (Estimate / Planned)</option>
              </select>
            </label>

            <label>
              External Provider URL (Optional)
              <input
                type="url"
                value={form.external_url || ''}
                onChange={(e) => updateField('external_url', e.target.value)}
                placeholder="https://..."
              />
            </label>
          </div>

          {/* Cancellation warning + non-refundable fee */}
          {form.status === 'cancelled' && (
            <div
              style={{
                padding: 14,
                borderRadius: 12,
                backgroundColor: '#fef2f2',
                border: '1px solid #fecaca',
                display: 'grid',
                gap: 10,
              }}
            >
              <div style={{ display: 'flex', gap: 8, alignItems: 'flex-start', color: '#991b1b', fontSize: 13 }}>
                <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 1 }} />
                <span>
                  <strong>Important:</strong> Recording a cancellation in SmartJourney AI does <strong>not</strong> cancel your reservation with the external provider. Please complete any actual cancellation directly with the provider.
                </span>
              </div>
              <label style={{ color: '#7f1d1d' }}>
                Non-refundable Cancellation Fee / Cost Retained (₹ INR)
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={form.non_refundable_cost ?? 0}
                  onChange={(e) => updateField('non_refundable_cost', Number(e.target.value))}
                />
              </label>
            </div>
          )}

          {/* Category-specific fields */}
          <div style={{ padding: 14, borderRadius: 12, backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: 12.5, fontWeight: 700, color: '#475569', marginBottom: 10, textTransform: 'uppercase' }}>
              {CATEGORY_MAP[bType]?.shortLabel || 'Category'} Specific Details
            </div>

            {bType === 'flight' && (
              <div className="bk-form-grid">
                <label>Airline Name<input value={details.airline_name || ''} onChange={(e) => updateDetail('airline_name', e.target.value)} placeholder="e.g. IndiGo" /></label>
                <label>Flight Number<input value={details.flight_number || ''} onChange={(e) => updateDetail('flight_number', e.target.value)} placeholder="e.g. 6E 512" /></label>
                <label>Travel Class<input value={details.travel_class || ''} onChange={(e) => updateDetail('travel_class', e.target.value)} placeholder="Economy" /></label>
                <label>Departure / Arrival Time<input value={details.departure_time || ''} onChange={(e) => updateDetail('departure_time', e.target.value)} placeholder="e.g. 07:30 AM - 09:00 AM" /></label>
              </div>
            )}

            {bType === 'train' && (
              <div className="bk-form-grid">
                <label>Train Name<input value={details.train_name || ''} onChange={(e) => updateDetail('train_name', e.target.value)} placeholder="e.g. Vande Bharat Express" /></label>
                <label>Train Number<input value={details.train_number || ''} onChange={(e) => updateDetail('train_number', e.target.value)} placeholder="e.g. 20707" /></label>
                <label>Boarding Station<input value={details.boarding_station || ''} onChange={(e) => updateDetail('boarding_station', e.target.value)} placeholder="e.g. Vijayawada Jn" /></label>
                <label>Destination Station<input value={details.destination_station || ''} onChange={(e) => updateDetail('destination_station', e.target.value)} placeholder="e.g. Visakhapatnam" /></label>
                <label>Coach & Seat Details<input value={details.coach_seat || ''} onChange={(e) => updateDetail('coach_seat', e.target.value)} placeholder="e.g. C4 / 21, 22" /></label>
                <label>Class<input value={details.travel_class || ''} onChange={(e) => updateDetail('travel_class', e.target.value)} placeholder="3A / CC" /></label>
              </div>
            )}

            {bType === 'bus' && (
              <div className="bk-form-grid">
                <label>Bus Operator<input value={details.bus_operator || ''} onChange={(e) => updateDetail('bus_operator', e.target.value)} placeholder="e.g. APSRTC Garuda Plus" /></label>
                <label>Boarding Location<input value={details.boarding_location || ''} onChange={(e) => updateDetail('boarding_location', e.target.value)} placeholder="Boarding point" /></label>
                <label>Dropping Location<input value={details.dropping_location || ''} onChange={(e) => updateDetail('dropping_location', e.target.value)} placeholder="Dropping point" /></label>
                <label>Departure Time<input value={details.departure_time || ''} onChange={(e) => updateDetail('departure_time', e.target.value)} placeholder="e.g. 10:15 PM" /></label>
                <label>Arrival Time<input value={details.arrival_time || ''} onChange={(e) => updateDetail('arrival_time', e.target.value)} placeholder="e.g. 05:45 AM" /></label>
                <label>Seat Details<input value={details.seat_details || ''} onChange={(e) => updateDetail('seat_details', e.target.value)} placeholder="e.g. U4, U5" /></label>
              </div>
            )}

            {bType === 'hotel' && (
              <div className="bk-form-grid">
                <label>Hotel / Property Name<input value={details.hotel_name || ''} onChange={(e) => updateDetail('hotel_name', e.target.value)} placeholder="Property name" /></label>
                <label>Address<input value={details.address || ''} onChange={(e) => updateDetail('address', e.target.value)} placeholder="Property address" /></label>
                <label>Rooms<input type="number" min="1" value={details.rooms || 1} onChange={(e) => updateDetail('rooms', Number(e.target.value))} /></label>
                <label>Accommodation Type<input value={details.accommodation_type || ''} onChange={(e) => updateDetail('accommodation_type', e.target.value)} placeholder="Hotel / Resort / Homestay" /></label>
              </div>
            )}

            {bType === 'cab' && (
              <div className="bk-form-grid">
                <label>Pickup Location<input value={details.pickup_location || ''} onChange={(e) => updateDetail('pickup_location', e.target.value)} placeholder="Pickup address" /></label>
                <label>Drop-off Location<input value={details.drop_location || ''} onChange={(e) => updateDetail('drop_location', e.target.value)} placeholder="Drop-off address" /></label>
                <label>Pickup Time<input value={details.pickup_time || ''} onChange={(e) => updateDetail('pickup_time', e.target.value)} placeholder="09:00 AM" /></label>
                <label>Vehicle Preference<input value={details.vehicle_preference || ''} onChange={(e) => updateDetail('vehicle_preference', e.target.value)} placeholder="Sedan / SUV" /></label>
              </div>
            )}

            {bType === 'experience' && (
              <div className="bk-form-grid">
                <label>Experience Type<input value={details.experience_category || ''} onChange={(e) => updateDetail('experience_category', e.target.value)} placeholder="Museum / Heritage / Temple / Tour" /></label>
                <label>Venue / Attraction Name<input value={details.venue_name || ''} onChange={(e) => updateDetail('venue_name', e.target.value)} placeholder="Attraction name" /></label>
                <label>Entry / Slot Time<input value={details.entry_time || ''} onChange={(e) => updateDetail('entry_time', e.target.value)} placeholder="e.g. 10:30 AM" /></label>
                <label>Hours / Fee Verification Note<input value={details.opening_hours_note || ''} onChange={(e) => updateDetail('opening_hours_note', e.target.value)} placeholder="Verify on official site" /></label>
              </div>
            )}
          </div>

          <label>
            Notes
            <textarea
              className="textarea"
              rows={2}
              value={form.notes || ''}
              onChange={(e) => updateField('notes', e.target.value)}
              placeholder="Terminal info, luggage allowance, or cancellation deadline..."
            />
          </label>

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
            <button type="button" className="btn btn-secondary" onClick={onClose} disabled={busy}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              <Save size={16} />
              {busy ? 'Saving…' : isEditing ? 'Update Reservation' : 'Save Reservation'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

export const BookingDetailsModal = ({
  booking,
  tripName,
  onClose,
  onEdit,
  onDownloadPdf,
}) => {
  const [revealRef, setRevealRef] = useState(false);

  if (!booking) return null;

  const cat = CATEGORY_MAP[booking.booking_type] || CATEGORY_MAP.experience;
  const statusObj = STATUS_MAP[booking.status] || STATUS_MAP.planned;
  const sourceLabel = CONFIRMATION_SOURCE_LABELS[booking.confirmation_source] || 'User recorded';
  const detailsEntries = Object.entries(booking.details || {}).filter(([, v]) => v !== '' && v !== null && v !== undefined);

  return (
    <div className="modal-overlay" role="dialog" aria-modal="true" aria-label="Reservation Details">
      <div className="modal-content" style={{ maxWidth: 600 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12, marginBottom: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            <div style={{ padding: 10, borderRadius: 12, backgroundColor: cat.bg, color: cat.color }}>
              <cat.icon size={22} />
            </div>
            <div>
              <h2 style={{ margin: 0 }}>{booking.title}</h2>
              <p style={{ margin: '2px 0 0 0', fontSize: 13, color: '#64748b' }}>
                {cat.label} · {booking.provider_name || 'Provider not specified'}
              </p>
            </div>
          </div>
          <button type="button" onClick={onClose} className="btn btn-secondary btn-sm" aria-label="Close details">
            <X size={16} />
          </button>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 16 }}>
          <span className={`badge ${statusObj.badgeClass}`}>{statusObj.label}</span>
          <span className="badge badge-info">{sourceLabel}</span>
          {tripName && <span className="badge badge-primary">Trip: {tripName}</span>}
        </div>

        <div className="bk-details-grid">
          <div><small>Route / Location</small><strong>{[booking.origin, booking.destination].filter(Boolean).join(' → ') || 'Not specified'}</strong></div>
          <div><small>Dates</small><strong>{booking.start_date || 'TBD'}{booking.end_date ? ` → ${booking.end_date}` : ''}</strong></div>
          <div>
            <small>Reference / PNR</small>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <strong>{booking.booking_reference ? (revealRef ? booking.booking_reference : (booking.masked_reference || '••••')) : 'Not recorded'}</strong>
              {booking.booking_reference && (
                <button
                  type="button"
                  onClick={() => setRevealRef((v) => !v)}
                  className="btn btn-secondary btn-sm"
                  style={{ padding: '2px 8px', fontSize: 11 }}
                >
                  {revealRef ? <><EyeOff size={12} /> Hide</> : <><Eye size={12} /> Show</>}
                </button>
              )}
            </div>
          </div>
          <div><small>Passengers / Guests</small><strong>{booking.passenger_count || 1}</strong></div>
          <div><small>Booking Amount</small><strong>{formatINR(booking.amount)}</strong></div>
          {booking.status === 'cancelled' && (
            <div><small>Non-refundable Cost</small><strong>{formatINR(booking.non_refundable_cost)}</strong></div>
          )}
        </div>

        {detailsEntries.length > 0 && (
          <div style={{ marginTop: 14, padding: 12, borderRadius: 12, backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: 12, fontWeight: 700, color: '#475569', marginBottom: 8 }}>CATEGORY DETAILS</div>
            <div className="bk-details-grid">
              {detailsEntries.map(([k, v]) => (
                <div key={k}>
                  <small>{k.replace(/_/g, ' ')}</small>
                  <strong>{String(v)}</strong>
                </div>
              ))}
            </div>
          </div>
        )}

        {booking.notes && (
          <div style={{ marginTop: 14 }}>
            <small style={{ color: '#64748b', display: 'block', marginBottom: 4 }}>Notes</small>
            <p style={{ margin: 0, fontSize: 13.5, color: '#1e293b' }}>{booking.notes}</p>
          </div>
        )}

        {booking.status === 'cancelled' && (
          <div style={{ marginTop: 14, padding: 10, borderRadius: 10, backgroundColor: '#fef2f2', color: '#991b1b', fontSize: 12.5 }}>
            Recording a cancellation in SmartJourney AI does not cancel your reservation with the external provider.
          </div>
        )}

        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 8, marginTop: 20 }}>
          {booking.external_url && (
            <a
              href={booking.external_url}
              target="_blank"
              rel="noreferrer"
              className="btn btn-secondary btn-sm"
              style={{ textDecoration: 'none' }}
            >
              Open Provider <ExternalLink size={14} />
            </a>
          )}
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => onDownloadPdf(booking.id)}>
            <Download size={14} /> Download PDF
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => onEdit(booking)}>
            <Edit3 size={14} /> Edit
          </button>
        </div>
      </div>
    </div>
  );
};
