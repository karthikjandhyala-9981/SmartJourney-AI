import React, { useState, useEffect, useCallback, useMemo } from 'react';
import { useLocation, useSearchParams, useNavigate } from 'react-router-dom';
import {
  CalendarCheck,
  Clock,
  CheckCircle2,
  Wallet,
  Plus,
  Search,
  Eye,
  Edit3,
  Download,
  ExternalLink,
  Trash2,
  Loader2,
  Compass,
  Filter,
  Sparkles,
} from 'lucide-react';
import useAuth from '../hooks/useAuth';
import { bookingService } from '../services/bookingService';
import { tripService } from '../services/tripService';
import EmptyState from '../components/common/EmptyState';
import WeatherWidget from '../components/common/WeatherWidget';
import CategoryWorkspace from '../components/bookings/CategoryWorkspace';
import { BookingFormModal, BookingDetailsModal } from '../components/bookings/BookingModal';
import BookingAssistantPanel from '../components/bookings/BookingAssistantPanel';
import {
  BOOKING_CATEGORIES,
  CATEGORY_MAP,
  CONFIRMATION_SOURCE_LABELS,
  STATUS_MAP,
  STATUS_OPTIONS,
  buildInitialSearchState,
  buildReservationPrefill,
  formatINR,
  getRecommendedCategoriesForTrip,
} from '../components/bookings/bookingConfig';

export const BookingsPage = () => {
  const { currentUser } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const urlTripId = searchParams.get('tripId') || '';

  const [bookings, setBookings] = useState([]);
  const [trips, setTrips] = useState([]);
  const [summary, setSummary] = useState({
    total_bookings: 0,
    upcoming_reservations: 0,
    confirmed_bookings: 0,
    total_booking_expenses: 0,
    estimated_reservation_expenses: 0,
    actual_booking_expenses: 0,
    transportation_expenses: 0,
    accommodation_expenses: 0,
    experience_expenses: 0,
    original_trip_budget: 0,
    remaining_budget: 0,
    currency: 'INR',
    category_counts: {},
  });

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Active category workspace (null by default -> shown only when selected)
  const [activeCategory, setActiveCategory] = useState(null);
  const [selectedTripId, setSelectedTripId] = useState(urlTripId);
  const [searchState, setSearchState] = useState(() =>
    buildInitialSearchState(location.state?.trip || null)
  );

  // List filters
  const [queryText, setQueryText] = useState('');
  const [filterCategory, setFilterCategory] = useState('all');
  const [filterStatus, setFilterStatus] = useState('all');
  const [filterDateFrom, setFilterDateFrom] = useState('');
  const [filterDateTo, setFilterDateTo] = useState('');
  const [sortBy, setSortBy] = useState('journey_date_desc');

  // Modals
  const [formModalOpen, setFormModalOpen] = useState(false);
  const [editingBooking, setEditingBooking] = useState(null);
  const [modalInitialData, setModalInitialData] = useState(null);
  const [viewingBooking, setViewingBooking] = useState(null);

  const selectedTrip = useMemo(() => {
    const found = trips.find((t) => t.id === selectedTripId);
    if (found) return found;
    if (location.state?.trip && location.state.trip.id === selectedTripId) {
      return location.state.trip;
    }
    return null;
  }, [trips, selectedTripId, location.state]);

  const tripNameMap = useMemo(() => {
    const map = {};
    trips.forEach((t) => {
      map[t.id] = t.title || t.destination || 'Trip';
    });
    return map;
  }, [trips]);

  const loadData = useCallback(async () => {
    if (!currentUser) return;
    setLoading(true);
    setError('');
    try {
      const [tripsRes, bookingsRes, summaryRes] = await Promise.all([
        tripService.getTrips().catch(() => []),
        bookingService.getBookings(selectedTripId ? { trip_id: selectedTripId } : {}),
        bookingService.getBookingSummary(selectedTripId ? { trip_id: selectedTripId } : {}),
      ]);

      const tripList = Array.isArray(tripsRes) ? tripsRes : [];
      setTrips(tripList);
      setBookings(Array.isArray(bookingsRes) ? bookingsRes : []);
      if (summaryRes && typeof summaryRes === 'object') {
        setSummary((prev) => ({ ...prev, ...summaryRes }));
      }
    } catch (err) {
      setError(err.response?.data?.message || 'Unable to load bookings and reservation statistics.');
    } finally {
      setLoading(false);
    }
  }, [currentUser, selectedTripId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Pre-populate category forms when a trip is selected or navigated from Trips/Planner
  useEffect(() => {
    if (selectedTrip) {
      setSearchState(buildInitialSearchState(selectedTrip));
      if (!activeCategory) {
        const recs = getRecommendedCategoriesForTrip(selectedTrip);
        if (recs.length > 0) setActiveCategory(recs[0]);
      }
    }
  }, [selectedTrip]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleTripSelect = (nextTripId) => {
    setSelectedTripId(nextTripId);
    if (nextTripId) {
      setSearchParams({ tripId: nextTripId });
    } else {
      setSearchParams({});
    }
  };

  const handleUpdateCategoryField = (category, field, value) => {
    setSearchState((prev) => ({
      ...prev,
      [category]: {
        ...(prev[category] || {}),
        [field]: value,
      },
    }));
  };

  const openNewReservationModal = (category = 'flight', extra = {}) => {
    const prefill = buildReservationPrefill(category, searchState, selectedTripId, extra);
    setEditingBooking(null);
    setModalInitialData(prefill);
    setFormModalOpen(true);
  };

  const openEditReservationModal = (booking) => {
    setViewingBooking(null);
    setEditingBooking(booking);
    setModalInitialData(booking);
    setFormModalOpen(true);
  };

  const handleSaveBooking = async (formData) => {
    setSaving(true);
    setError('');
    setNotice('');
    try {
      if (editingBooking?.id) {
        await bookingService.updateBooking(editingBooking.id, formData);
        setNotice('Reservation updated successfully.');
      } else {
        await bookingService.createBooking(formData);
        setNotice('Reservation saved to your trip records.');
      }
      setFormModalOpen(false);
      setEditingBooking(null);
      await loadData();
    } catch (err) {
      setError(err.response?.data?.message || 'Failed to save reservation. Please verify your inputs.');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteBooking = async (booking) => {
    if (!window.confirm(`Delete "${booking.title}" from your SmartJourney AI records?`)) return;
    setError('');
    setNotice('');
    try {
      await bookingService.deleteBooking(booking.id);
      setNotice('Reservation deleted.');
      if (viewingBooking?.id === booking.id) setViewingBooking(null);
      await loadData();
    } catch (err) {
      setError(err.response?.data?.message || 'Failed to delete reservation.');
    }
  };

  const handleDownloadPdf = async (bookingId) => {
    setError('');
    try {
      await bookingService.downloadPdf(bookingId, `booking-${bookingId}.pdf`);
    } catch {
      setError('Failed to download reservation PDF.');
    }
  };

  const filteredBookings = useMemo(() => {
    const q = queryText.trim().toLowerCase();
    const list = bookings.filter((b) => {
      if (filterCategory !== 'all' && b.booking_type !== filterCategory) return false;
      if (filterStatus !== 'all' && b.status !== filterStatus) return false;
      const bDate = b.start_date || b.date || '';
      if (filterDateFrom && bDate && bDate < filterDateFrom) return false;
      if (filterDateTo && bDate && bDate > filterDateTo) return false;
      if (q) {
        const haystack = [
          b.title,
          b.provider_name,
          b.booking_reference,
          b.origin,
          b.destination,
          b.notes,
          tripNameMap[b.trip_id] || '',
        ]
          .join(' ')
          .toLowerCase();
        if (!haystack.includes(q)) return false;
      }
      return true;
    });

    list.sort((a, b) => {
      if (sortBy === 'journey_date_asc') {
        return (a.start_date || '9999-99-99').localeCompare(b.start_date || '9999-99-99');
      }
      if (sortBy === 'booking_date_desc') {
        return (b.created_at || '').localeCompare(a.created_at || '');
      }
      if (sortBy === 'booking_date_asc') {
        return (a.created_at || '').localeCompare(b.created_at || '');
      }
      return (b.start_date || b.created_at || '').localeCompare(a.start_date || a.created_at || '');
    });

    return list;
  }, [bookings, filterCategory, filterStatus, filterDateFrom, filterDateTo, queryText, sortBy, tripNameMap]);

  const recommendedCategories = useMemo(
    () => getRecommendedCategoriesForTrip(selectedTrip),
    [selectedTrip]
  );

  const summaryCards = [
    {
      label: 'Total Bookings',
      value: summary.total_bookings ?? 0,
      sub: 'Recorded reservations',
      icon: CalendarCheck,
      color: '#5145cd',
      bg: '#eef2ff',
    },
    {
      label: 'Upcoming Reservations',
      value: summary.upcoming_reservations ?? 0,
      sub: 'Active upcoming plans',
      icon: Clock,
      color: '#0284c7',
      bg: '#e0f2fe',
    },
    {
      label: 'Confirmed Bookings',
      value: summary.confirmed_bookings ?? 0,
      sub: 'User-confirmed entries',
      icon: CheckCircle2,
      color: '#059669',
      bg: '#d1fae5',
    },
    {
      label: 'Total Booking Expenses',
      value: formatINR(summary.total_booking_expenses ?? 0),
      sub: 'Active recorded spend',
      icon: Wallet,
      color: '#be185d',
      bg: '#fce7f3',
    },
  ];

  return (
    <section className="sj-page">
      {/* Page Header */}
      <header className="sj-heading">
        <div>
          <span className="sj-eyebrow">TRAVEL RESERVATIONS & BUDGET</span>
          <h1>Bookings &amp; Reservations</h1>
          <p>All your flights, trains, buses, hotels, cabs and experience tickets in one place.</p>
        </div>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <select
            aria-label="Filter by saved trip"
            className="select"
            style={{ width: 'auto', minWidth: 220 }}
            value={selectedTripId}
            onChange={(e) => handleTripSelect(e.target.value)}
          >
            <option value="">All Saved Trips</option>
            {trips.map((t) => (
              <option key={t.id} value={t.id}>
                {t.title || t.destination} ({t.start_date || 'TBD'})
              </option>
            ))}
          </select>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => openNewReservationModal(activeCategory || 'flight')}
          >
            <Plus size={18} /> Add Reservation
          </button>
        </div>
      </header>

      {error && (
        <div role="alert" className="sj-error">
          {error}
        </div>
      )}
      {notice && (
        <div
          role="status"
          style={{
            backgroundColor: '#ecfdf5',
            color: '#065f46',
            border: '1px solid #a7f3d0',
            borderRadius: 12,
            padding: '12px 16px',
            fontSize: 14,
            fontWeight: 500,
          }}
        >
          {notice}
        </div>
      )}

      {/* AI Trip Planner Integration Banner */}
      {selectedTrip && (
        <div
          className="sj-panel"
          style={{
            background: 'linear-gradient(135deg, #eef2ff 0%, #f5f3ff 100%)',
            borderColor: '#c7d2fe',
          }}
        >
          <div className="sj-heading" style={{ marginBottom: 10 }}>
            <div>
              <span className="sj-eyebrow">TRIP RESERVATION PLANNER</span>
              <h2 style={{ margin: '4px 0' }}>
                {selectedTrip.title || selectedTrip.destination}
              </h2>
              <p style={{ margin: 0, fontSize: 13.5 }}>
                {selectedTrip.origin ? `${selectedTrip.origin} → ` : ''}
                {selectedTrip.destination} · {selectedTrip.start_date || 'TBD'} to {selectedTrip.end_date || 'TBD'} ·{' '}
                {selectedTrip.travelers || 1} traveler(s) · Transport: {selectedTrip.transport || 'Flexible'} · Budget:{' '}
                {formatINR(selectedTrip.budget || 0)}
              </p>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => handleTripSelect('')}
            >
              Show All Trips
            </button>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
            <span style={{ fontSize: 12.5, fontWeight: 700, color: '#3730a3', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <Sparkles size={14} /> Suggested for your trip:
            </span>
            {recommendedCategories.map((catId) => {
              const cat = CATEGORY_MAP[catId];
              if (!cat) return null;
              return (
                <button
                  key={catId}
                  type="button"
                  className={`btn btn-sm ${activeCategory === catId ? 'btn-primary' : 'btn-secondary'}`}
                  onClick={() => setActiveCategory(catId)}
                >
                  <cat.icon size={14} /> {cat.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* 4 Summary Stat Cards */}
      <div className="sj-stats">
        {summaryCards.map((card) => (
          <div className="sj-panel sj-stat" key={card.label} style={{ cursor: 'default' }}>
            <span className="sj-stat-icon" style={{ color: card.color, backgroundColor: card.bg }}>
              <card.icon size={24} />
            </span>
            <span>
              <small>{card.label}</small>
              <strong>{loading ? '—' : card.value}</strong>
              <span style={{ color: card.color }}>{card.sub}</span>
            </span>
          </div>
        ))}
      </div>

      {/* Budget Integration Overview */}
      <div className="sj-panel">
        <div className="sj-heading" style={{ marginBottom: 14 }}>
          <div>
            <h2 style={{ margin: 0 }}>Trip &amp; Reservation Budget Overview</h2>
            <p style={{ margin: '2px 0 0 0', fontSize: 13 }}>
              Planned estimates are tracked separately from user-recorded actual booking expenses. Cancelled bookings are excluded unless a non-refundable fee is recorded.
            </p>
          </div>
          {trips.length === 0 && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => navigate('/planner')}>
              Create AI Trip Plan
            </button>
          )}
        </div>

        <div className="bk-budget-grid">
          <div className="bk-budget-tile">
            <small>Original Trip Budget</small>
            <strong>{formatINR(summary.original_trip_budget)}</strong>
          </div>
          <div className="bk-budget-tile">
            <small>Estimated Planned Expenses</small>
            <strong style={{ color: '#d97706' }}>{formatINR(summary.estimated_reservation_expenses)}</strong>
          </div>
          <div className="bk-budget-tile">
            <small>User-Recorded Actual Expenses</small>
            <strong style={{ color: '#5145cd' }}>{formatINR(summary.actual_booking_expenses)}</strong>
          </div>
          <div className="bk-budget-tile">
            <small>Remaining Budget</small>
            <strong style={{ color: (summary.remaining_budget ?? 0) < 0 ? '#dc2626' : '#059669' }}>
              {formatINR(summary.remaining_budget)}
            </strong>
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 16, marginTop: 14, paddingTop: 12, borderTop: '1px solid #e2e8f0', fontSize: 13 }}>
          <span><strong>Transportation:</strong> {formatINR(summary.transportation_expenses)}</span>
          <span><strong>Accommodation:</strong> {formatINR(summary.accommodation_expenses)}</span>
          <span><strong>Experiences:</strong> {formatINR(summary.experience_expenses)}</span>
        </div>
      </div>

      {/* 6 Primary Category Cards */}
      <div>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>Booking Categories</h2>
            <p style={{ margin: '2px 0 0 0', fontSize: 13 }}>
              Select a category to search official providers, discover options, and record reservations.
            </p>
          </div>
          {activeCategory && (
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setActiveCategory(null)}>
              Collapse Workspace
            </button>
          )}
        </div>

        <div className="bk-cat-grid">
          {BOOKING_CATEGORIES.map((cat) => {
            const isSelected = activeCategory === cat.id;
            const count = summary.category_counts?.[cat.id] || 0;
            const isRecommended = selectedTrip && recommendedCategories.includes(cat.id);
            return (
              <button
                key={cat.id}
                type="button"
                onClick={() => setActiveCategory(isSelected ? null : cat.id)}
                className="sj-panel sj-card-hover"
                style={{
                  textAlign: 'left',
                  padding: 18,
                  borderRadius: 18,
                  borderColor: isSelected ? cat.color : '#e1e6ed',
                  borderWidth: isSelected ? 2 : 1,
                  backgroundColor: isSelected ? '#fafbff' : '#ffffff',
                  display: 'grid',
                  gap: 10,
                  cursor: 'pointer',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%' }}>
                  <span style={{ padding: 10, borderRadius: 12, backgroundColor: cat.bg, color: cat.color, display: 'inline-flex' }}>
                    <cat.icon size={20} />
                  </span>
                  <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                    {isRecommended && <span className="badge badge-primary">Suggested</span>}
                    <span className="badge badge-neutral">{count}</span>
                  </div>
                </div>
                <div>
                  <strong style={{ display: 'block', fontSize: 15, color: '#1e293b' }}>{cat.label}</strong>
                  <span style={{ fontSize: 12.5, color: '#64748b' }}>{cat.description}</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Category Search & Management Workspace (shown only when selected) */}
      {activeCategory && (
        <CategoryWorkspace
          category={activeCategory}
          searchState={searchState}
          onUpdateCategoryField={handleUpdateCategoryField}
          onRecordReservation={openNewReservationModal}
          selectedTrip={selectedTrip}
        />
      )}

      {/* AI Booking Assistant */}
      <BookingAssistantPanel
        selectedTripId={selectedTripId}
        selectedTripLabel={selectedTrip ? (selectedTrip.title || selectedTrip.destination) : ''}
      />

      {/* Destination Live Weather & Forecast */}
      <WeatherWidget
        defaultCity={selectedTrip?.destination || trips[0]?.destination || ''}
        compact
      />

      {/* Saved Reservations List, Search, Filters & Sort */}
      <div className="sj-panel">
        <div className="sj-heading" style={{ marginBottom: 16 }}>
          <div>
            <h2 style={{ margin: 0 }}>Your Reservations</h2>
            <p style={{ margin: '2px 0 0 0', fontSize: 13 }}>
              Manage saved PNRs, hotel confirmations, cancellations, and PDF summaries.
            </p>
          </div>
          <span className="badge badge-primary">{filteredBookings.length} showing</span>
        </div>

        {/* Search & Filters */}
        <div className="bk-filters-bar">
          <div style={{ position: 'relative', flex: '1 1 220px' }}>
            <Search size={16} color="#94a3b8" style={{ position: 'absolute', left: 12, top: '50%', transform: 'translateY(-50%)' }} />
            <input
              aria-label="Search reservations"
              className="input"
              style={{ paddingLeft: 36 }}
              placeholder="Search title, provider, PNR, city..."
              value={queryText}
              onChange={(e) => setQueryText(e.target.value)}
            />
          </div>

          <select
            aria-label="Filter by category"
            className="select"
            style={{ width: 'auto', minWidth: 150 }}
            value={filterCategory}
            onChange={(e) => setFilterCategory(e.target.value)}
          >
            <option value="all">All Categories</option>
            {BOOKING_CATEGORIES.map((c) => (
              <option key={c.id} value={c.id}>{c.label}</option>
            ))}
          </select>

          <select
            aria-label="Filter by status"
            className="select"
            style={{ width: 'auto', minWidth: 170 }}
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
          >
            <option value="all">All Statuses</option>
            {STATUS_OPTIONS.map((s) => (
              <option key={s.value} value={s.value}>{s.label}</option>
            ))}
          </select>

          <input
            aria-label="Filter from date"
            type="date"
            className="input"
            style={{ width: 'auto' }}
            value={filterDateFrom}
            onChange={(e) => setFilterDateFrom(e.target.value)}
            title="From date"
          />

          <input
            aria-label="Filter to date"
            type="date"
            className="input"
            style={{ width: 'auto' }}
            value={filterDateTo}
            onChange={(e) => setFilterDateTo(e.target.value)}
            title="To date"
          />

          <select
            aria-label="Sort reservations"
            className="select"
            style={{ width: 'auto', minWidth: 185 }}
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
          >
            <option value="journey_date_desc">Journey Date (Latest)</option>
            <option value="journey_date_asc">Journey Date (Earliest)</option>
            <option value="booking_date_desc">Created Date (Newest)</option>
            <option value="booking_date_asc">Created Date (Oldest)</option>
          </select>

          {(queryText || filterCategory !== 'all' || filterStatus !== 'all' || filterDateFrom || filterDateTo) && (
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => {
                setQueryText('');
                setFilterCategory('all');
                setFilterStatus('all');
                setFilterDateFrom('');
                setFilterDateTo('');
              }}
            >
              <Filter size={14} /> Clear
            </button>
          )}
        </div>

        {/* Loading / Empty / List */}
        {loading ? (
          <div className="loading-spinner">
            <Loader2 size={28} className="animate-spin" color="#5145cd" />
            <span>Loading your reservations from Firestore…</span>
          </div>
        ) : filteredBookings.length === 0 ? (
          <EmptyState
            icon={Compass}
            title={bookings.length === 0 ? 'No reservations recorded yet' : 'No matching reservations'}
            description={
              bookings.length === 0
                ? 'Choose any booking category above to search official providers and record your flight, train, bus, hotel, cab, or experience bookings.'
                : 'Try adjusting your search query, category, status, or date filters.'
            }
            actionLabel="Record First Reservation"
            actionIcon={Plus}
            onAction={() => openNewReservationModal(activeCategory || 'flight')}
          />
        ) : (
          <div className="bk-list-grid">
            {filteredBookings.map((b) => {
              const cat = CATEGORY_MAP[b.booking_type] || CATEGORY_MAP.experience;
              const statusObj = STATUS_MAP[b.status] || STATUS_MAP.planned;
              const sourceLabel = CONFIRMATION_SOURCE_LABELS[b.confirmation_source] || 'User recorded';
              const tripTitle = b.trip_id ? tripNameMap[b.trip_id] : '';

              return (
                <article
                  key={b.id}
                  className="card"
                  style={{
                    padding: 18,
                    borderRadius: 16,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    gap: 12,
                  }}
                >
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8, marginBottom: 10 }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                        <span style={{ padding: 9, borderRadius: 10, backgroundColor: cat.bg, color: cat.color, display: 'inline-flex' }}>
                          <cat.icon size={18} />
                        </span>
                        <div>
                          <span style={{ fontSize: 11.5, fontWeight: 700, color: cat.color, textTransform: 'uppercase' }}>
                            {cat.shortLabel}
                          </span>
                          <h3 style={{ margin: 0, fontSize: 16 }}>{b.title}</h3>
                        </div>
                      </div>
                      <span className={`badge ${statusObj.badgeClass}`}>{statusObj.label}</span>
                    </div>

                    <div style={{ display: 'grid', gap: 4, fontSize: 13, color: '#475569' }}>
                      <div>
                        <strong>Provider:</strong> {b.provider_name || 'Not specified'}
                      </div>
                      {(b.origin || b.destination) && (
                        <div>
                          <strong>Route:</strong> {[b.origin, b.destination].filter(Boolean).join(' → ')}
                        </div>
                      )}
                      <div>
                        <strong>Date:</strong> {b.start_date || 'TBD'}
                        {b.end_date ? ` → ${b.end_date}` : ''}
                      </div>
                      {tripTitle && (
                        <div>
                          <strong>Trip:</strong> {tripTitle}
                        </div>
                      )}
                      {b.masked_reference && (
                        <div>
                          <strong>Ref / PNR:</strong> {b.masked_reference}
                        </div>
                      )}
                    </div>
                  </div>

                  <div>
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        paddingTop: 10,
                        borderTop: '1px solid #f1f5f9',
                        marginBottom: 10,
                      }}
                    >
                      <div>
                        <strong style={{ fontSize: 16, color: '#1e293b' }}>{formatINR(b.amount)}</strong>
                        {b.status === 'cancelled' && Number(b.non_refundable_cost || 0) > 0 && (
                          <span style={{ display: 'block', fontSize: 11.5, color: '#b91c1c' }}>
                            Non-refundable: {formatINR(b.non_refundable_cost)}
                          </span>
                        )}
                      </div>
                      <span className="badge badge-info">{sourceLabel}</span>
                    </div>

                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => setViewingBooking(b)}
                      >
                        <Eye size={13} /> View
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => openEditReservationModal(b)}
                      >
                        <Edit3 size={13} /> Edit
                      </button>
                      <button
                        type="button"
                        className="btn btn-secondary btn-sm"
                        onClick={() => handleDownloadPdf(b.id)}
                      >
                        <Download size={13} /> PDF
                      </button>
                      {b.external_url && (
                        <a
                          href={b.external_url}
                          target="_blank"
                          rel="noreferrer"
                          className="btn btn-secondary btn-sm"
                          style={{ textDecoration: 'none' }}
                        >
                          <ExternalLink size={13} /> Provider
                        </a>
                      )}
                      <button
                        type="button"
                        className="btn btn-danger btn-sm"
                        onClick={() => handleDeleteBooking(b)}
                      >
                        <Trash2 size={13} /> Delete
                      </button>
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      {/* Add / Edit Modal */}
      <BookingFormModal
        isOpen={formModalOpen}
        initialData={modalInitialData}
        trips={trips}
        isEditing={Boolean(editingBooking)}
        busy={saving}
        onClose={() => {
          setFormModalOpen(false);
          setEditingBooking(null);
        }}
        onSubmit={handleSaveBooking}
      />

      {/* View Details Modal */}
      <BookingDetailsModal
        booking={viewingBooking}
        tripName={viewingBooking?.trip_id ? tripNameMap[viewingBooking.trip_id] : ''}
        onClose={() => setViewingBooking(null)}
        onEdit={openEditReservationModal}
        onDownloadPdf={handleDownloadPdf}
      />
    </section>
  );
};

export default BookingsPage;
