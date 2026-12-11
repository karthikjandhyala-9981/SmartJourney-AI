import React, { useState } from 'react';
import {
  ExternalLink,
  Plus,
  Search,
  Star,
  MapPin,
  Clock,
  Info,
  AlertCircle,
  Navigation,
  Car,
  Bus,
} from 'lucide-react';
import { placesService } from '../../services/placesService';
import {
  CATEGORY_MAP,
  buildProviderLinks,
  formatINR,
} from './bookingConfig';

const EXPERIENCE_TYPES = [
  'Attractions',
  'Museums',
  'Heritage Sites',
  'Temples & Visitor Experiences',
  'Parks',
  'Sightseeing Tours',
  'Cultural Events',
  'Local Experiences',
];

const mapsApiKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY || '';

export const CategoryWorkspace = ({
  category,
  searchState,
  onUpdateCategoryField,
  onRecordReservation,
  selectedTrip,
}) => {
  const [formError, setFormError] = useState('');
  const [searchValidated, setSearchValidated] = useState(false);
  const [placesResults, setPlacesResults] = useState([]);
  const [placesLoading, setPlacesLoading] = useState(false);
  const [placesWarning, setPlacesWarning] = useState('');
  const [selectedPlaceDetails, setSelectedPlaceDetails] = useState({});

  const [cabRoute, setCabRoute] = useState(null);
  const [cabLoading, setCabLoading] = useState(false);
  const [busRoute, setBusRoute] = useState(null);
  const [busLoading, setBusLoading] = useState(false);
  const [gpsBusy, setGpsBusy] = useState(false);

  const catInfo = CATEGORY_MAP[category];
  const state = searchState[category] || {};
  const providerLinks = buildProviderLinks(category, state);

  const handleField = (field, value) => {
    setFormError('');
    onUpdateCategoryField(category, field, value);
  };

  const handleUseCurrentGps = () => {
    if (!navigator.geolocation) {
      setFormError('Browser geolocation is unavailable. Enter your pickup address manually.');
      return;
    }
    setGpsBusy(true);
    setFormError('');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const coords = `${pos.coords.latitude.toFixed(5)}, ${pos.coords.longitude.toFixed(5)}`;
        handleField('pickup', coords);
        setGpsBusy(false);
      },
      () => {
        setFormError('Location permission denied. Enter pickup address or use "Current Location".');
        setGpsBusy(false);
      },
      { timeout: 8000 }
    );
  };

  const validateAndSearch = async (e) => {
    e.preventDefault();
    setFormError('');
    setSearchValidated(false);
    setPlacesWarning('');

    if (category === 'flight') {
      if (!state.origin?.trim() || !state.destination?.trim()) {
        setFormError('Enter both departure and arrival cities.');
        return;
      }
      if (!state.departureDate) {
        setFormError('Select a departure date.');
        return;
      }
      if (state.tripType === 'round_trip' && state.returnDate && state.returnDate < state.departureDate) {
        setFormError('Return date must be on or after departure date.');
        return;
      }
    } else if (category === 'train') {
      if (!state.origin?.trim() || !state.destination?.trim()) {
        setFormError('Enter both origin and destination.');
        return;
      }
      if (!state.journeyDate) {
        setFormError('Select a journey date.');
        return;
      }
    } else if (category === 'bus') {
      if (!state.origin?.trim() || !state.destination?.trim()) {
        setFormError('Enter both starting location and destination.');
        return;
      }
      if (!state.journeyDate) {
        setFormError('Select a journey date.');
        return;
      }
      setBusLoading(true);
      setBusRoute(null);
      try {
        const preparedBus = await placesService.prepareRedbusLink({
          origin: state.origin.trim(),
          destination: state.destination.trim(),
          journey_date: state.journeyDate,
          bus_preference: state.busPreference || 'Any',
          passengers: Number(state.passengers || 1),
        });
        setBusRoute(preparedBus);
      } catch {
        setFormError('Could not compute route preview; you can still open the redBus or APSRTC links below.');
      } finally {
        setBusLoading(false);
      }
    } else if (category === 'hotel') {
      if (!state.destination?.trim()) {
        setFormError('Enter a destination to search hotels.');
        return;
      }
      if (state.checkIn && state.checkOut && state.checkOut <= state.checkIn) {
        setFormError('Check-out date must be after check-in date.');
        return;
      }
    } else if (category === 'cab') {
      if (!state.dropoff?.trim()) {
        setFormError('Enter a drop-off location for your cab or Uber ride.');
        return;
      }
      setCabLoading(true);
      setCabRoute(null);
      try {
        const prepared = await placesService.prepareUberLink({
          pickup: state.pickup?.trim() || 'my_location',
          dropoff: state.dropoff.trim(),
        });
        setCabRoute(prepared);
      } catch {
        setFormError('Could not compute route preview; you can still open Uber or Google Maps links below.');
      } finally {
        setCabLoading(false);
      }
    } else if (category === 'experience') {
      if (!state.destination?.trim()) {
        setFormError('Enter a destination to discover attractions and experiences.');
        return;
      }
    }

    setSearchValidated(true);

    if (category === 'hotel' || category === 'experience') {
      setPlacesLoading(true);
      setPlacesResults([]);
      try {
        const query =
          category === 'hotel'
            ? `${state.preference || 'hotels'} in ${state.destination}`
            : `${state.category || 'tourist attractions'} in ${state.destination}`;
        const placeType = category === 'hotel' ? 'lodging' : 'tourist_attraction';
        const res = await placesService.searchPlaces(query, { type: placeType });
        const list = Array.isArray(res?.results) ? res.results : [];
        setPlacesResults(list);
        if (res?.warning) {
          setPlacesWarning(res.warning);
        } else if (list.length === 0) {
          setPlacesWarning('No places returned for this query. Try a broader city name or use the external links below.');
        }
      } catch {
        setPlacesWarning('Places discovery is currently unavailable. Use the external search links below.');
      } finally {
        setPlacesLoading(false);
      }
    }
  };

  const handleLoadPlaceDetails = async (placeId) => {
    if (!placeId || String(placeId).startsWith('osm_') || selectedPlaceDetails[placeId]) return;
    try {
      const res = await placesService.getPlaceDetails(placeId);
      if (res?.result) {
        setSelectedPlaceDetails((prev) => ({ ...prev, [placeId]: res.result }));
      }
    } catch {
      // External links remain available
    }
  };

  const previewCoord =
    category === 'bus'
      ? (busRoute?.destination_coords || busRoute?.origin_coords)
      : (cabRoute?.dropoff_coords || cabRoute?.pickup_coords);

  return (
    <div className="sj-panel" style={{ borderTop: `3px solid ${catInfo.color}` }}>
      <div className="sj-heading" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div
            style={{
              padding: 10,
              borderRadius: 12,
              backgroundColor: catInfo.bg,
              color: catInfo.color,
              display: 'flex',
            }}
          >
            <catInfo.icon size={22} />
          </div>
          <div>
            <h2 style={{ margin: 0 }}>{catInfo.label} Search &amp; Reservation Workspace</h2>
            <p style={{ margin: '2px 0 0 0', fontSize: 13 }}>{catInfo.description}</p>
          </div>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => onRecordReservation(category)}
        >
          <Plus size={16} /> Record {catInfo.shortLabel} Reservation
        </button>
      </div>

      {formError && (
        <div role="alert" className="sj-error" style={{ marginBottom: 14, display: 'flex', alignItems: 'center', gap: 8 }}>
          <AlertCircle size={16} />
          <span>{formError}</span>
        </div>
      )}

      <form className="sj-form" onSubmit={validateAndSearch}>
        {category === 'flight' && (
          <>
            <div className="sj-chips" style={{ marginBottom: 0 }}>
              {[
                { id: 'one_way', label: 'One-way' },
                { id: 'round_trip', label: 'Round-trip' },
              ].map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  className={state.tripType === opt.id ? 'selected' : ''}
                  onClick={() => handleField('tripType', opt.id)}
                >
                  {opt.label}
                </button>
              ))}
            </div>
            <div className="bk-form-grid">
              <label>
                Departure City
                <input
                  value={state.origin || ''}
                  onChange={(e) => handleField('origin', e.target.value)}
                  placeholder="e.g. Hyderabad (HYD)"
                />
              </label>
              <label>
                Arrival City
                <input
                  value={state.destination || ''}
                  onChange={(e) => handleField('destination', e.target.value)}
                  placeholder="e.g. Visakhapatnam (VTZ)"
                />
              </label>
              <label>
                Departure Date
                <input
                  type="date"
                  value={state.departureDate || ''}
                  onChange={(e) => handleField('departureDate', e.target.value)}
                />
              </label>
              {state.tripType === 'round_trip' && (
                <label>
                  Return Date
                  <input
                    type="date"
                    min={state.departureDate || ''}
                    value={state.returnDate || ''}
                    onChange={(e) => handleField('returnDate', e.target.value)}
                  />
                </label>
              )}
              <label>
                Passengers
                <input
                  type="number"
                  min="1"
                  max="20"
                  value={state.passengers || 1}
                  onChange={(e) => handleField('passengers', Number(e.target.value))}
                />
              </label>
              <label>
                Travel Class
                <select
                  value={state.travelClass || 'Economy'}
                  onChange={(e) => handleField('travelClass', e.target.value)}
                >
                  {['Economy', 'Premium Economy', 'Business', 'First'].map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </label>
            </div>
          </>
        )}

        {category === 'train' && (
          <div className="bk-form-grid">
            <label>
              Source Station
              <input
                value={state.origin || ''}
                onChange={(e) => handleField('origin', e.target.value)}
                placeholder="e.g. Vijayawada Jn (BZA)"
              />
            </label>
            <label>
              Destination Station
              <input
                value={state.destination || ''}
                onChange={(e) => handleField('destination', e.target.value)}
                placeholder="e.g. Visakhapatnam (VSKP)"
              />
            </label>
            <label>
              Journey Date
              <input
                type="date"
                value={state.journeyDate || ''}
                onChange={(e) => handleField('journeyDate', e.target.value)}
              />
            </label>
            <label>
              Travel Class
              <select
                value={state.travelClass || '3A'}
                onChange={(e) => handleField('travelClass', e.target.value)}
              >
                {['SL (Sleeper)', '3A (AC 3 Tier)', '3E (AC 3 Economy)', '2A (AC 2 Tier)', '1A (First AC)', 'CC (Chair Car)', 'EC (Exec. Chair)', '2S (Second Sitting)'].map((c) => (
                  <option key={c} value={c.split(' ')[0]}>{c}</option>
                ))}
              </select>
            </label>
            <label>
              Passenger Count
              <input
                type="number"
                min="1"
                max="12"
                value={state.passengers || 1}
                onChange={(e) => handleField('passengers', Number(e.target.value))}
              />
            </label>
          </div>
        )}

        {category === 'bus' && (
          <div className="bk-form-grid">
            <label>
              Starting Location
              <input
                value={state.origin || ''}
                onChange={(e) => handleField('origin', e.target.value)}
                placeholder="e.g. Vijayawada"
              />
            </label>
            <label>
              Destination
              <input
                value={state.destination || ''}
                onChange={(e) => handleField('destination', e.target.value)}
                placeholder="e.g. Tirupati"
              />
            </label>
            <label>
              Journey Date
              <input
                type="date"
                value={state.journeyDate || ''}
                onChange={(e) => handleField('journeyDate', e.target.value)}
              />
            </label>
            <label>
              Passenger Count
              <input
                type="number"
                min="1"
                max="20"
                value={state.passengers || 1}
                onChange={(e) => handleField('passengers', Number(e.target.value))}
              />
            </label>
            <label>
              Bus Preference
              <select
                value={state.busPreference || 'AC Sleeper'}
                onChange={(e) => handleField('busPreference', e.target.value)}
              >
                {['AC Sleeper', 'AC Seater', 'Non-AC Seater', 'Volvo / Multi-Axle', 'State RTC (APSRTC/TSRTC)'].map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </label>
          </div>
        )}

        {category === 'hotel' && (
          <div className="bk-form-grid">
            <label>
              Destination
              <input
                value={state.destination || ''}
                onChange={(e) => handleField('destination', e.target.value)}
                placeholder="e.g. Visakhapatnam"
              />
            </label>
            <label>
              Check-in Date
              <input
                type="date"
                value={state.checkIn || ''}
                onChange={(e) => handleField('checkIn', e.target.value)}
              />
            </label>
            <label>
              Check-out Date
              <input
                type="date"
                min={state.checkIn || ''}
                value={state.checkOut || ''}
                onChange={(e) => handleField('checkOut', e.target.value)}
              />
            </label>
            <label>
              Guests
              <input
                type="number"
                min="1"
                max="20"
                value={state.guests || 1}
                onChange={(e) => handleField('guests', Number(e.target.value))}
              />
            </label>
            <label>
              Rooms
              <input
                type="number"
                min="1"
                max="10"
                value={state.rooms || 1}
                onChange={(e) => handleField('rooms', Number(e.target.value))}
              />
            </label>
            <label>
              Target Budget / Night (₹ Estimate)
              <input
                type="number"
                min="0"
                value={state.budgetPerNight || 0}
                onChange={(e) => handleField('budgetPerNight', Number(e.target.value))}
              />
            </label>
            <label>
              Accommodation Preference
              <select
                value={state.preference || 'Hotel'}
                onChange={(e) => handleField('preference', e.target.value)}
              >
                {['Hotel', 'Resort', 'Homestay', 'Hostel', 'Boutique Stay'].map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </label>
          </div>
        )}

        {category === 'cab' && (
          <>
            <div className="bk-form-grid">
              <label>
                Pickup Location
                <div style={{ display: 'flex', gap: 6 }}>
                  <input
                    value={state.pickup || ''}
                    onChange={(e) => handleField('pickup', e.target.value)}
                    placeholder="Address or Current Location"
                  />
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={handleUseCurrentGps}
                    disabled={gpsBusy}
                    title="Use current GPS coordinates"
                  >
                    <Navigation size={14} /> {gpsBusy ? '...' : 'GPS'}
                  </button>
                </div>
              </label>
              <label>
                Drop-off Location *
                <input
                  value={state.dropoff || ''}
                  onChange={(e) => handleField('dropoff', e.target.value)}
                  placeholder="e.g. RK Beach, Visakhapatnam"
                />
              </label>
              <label>
                Journey Date
                <input
                  type="date"
                  value={state.journeyDate || ''}
                  onChange={(e) => handleField('journeyDate', e.target.value)}
                />
              </label>
              <label>
                Pickup Time
                <input
                  type="time"
                  value={state.pickupTime || '09:00'}
                  onChange={(e) => handleField('pickupTime', e.target.value)}
                />
              </label>
              <label>
                Passengers
                <input
                  type="number"
                  min="1"
                  max="15"
                  value={state.passengers || 1}
                  onChange={(e) => handleField('passengers', Number(e.target.value))}
                />
              </label>
              <label>
                Vehicle Preference
                <select
                  value={state.vehiclePreference || 'Sedan'}
                  onChange={(e) => handleField('vehiclePreference', e.target.value)}
                >
                  {['Hatchback', 'Sedan', 'SUV', 'Tempo Traveller', 'Auto / Bike'].map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </label>
            </div>
          </>
        )}

        {category === 'experience' && (
          <>
            <div className="bk-form-grid">
              <label>
                Destination
                <input
                  value={state.destination || ''}
                  onChange={(e) => handleField('destination', e.target.value)}
                  placeholder="e.g. Visakhapatnam"
                />
              </label>
              <label>
                Visit Date
                <input
                  type="date"
                  value={state.visitDate || ''}
                  onChange={(e) => handleField('visitDate', e.target.value)}
                />
              </label>
              <label>
                Experience Category
                <select
                  value={state.category || 'Attractions'}
                  onChange={(e) => handleField('category', e.target.value)}
                >
                  {EXPERIENCE_TYPES.map((c) => (
                    <option key={c} value={c}>{c}</option>
                  ))}
                </select>
              </label>
              <label>
                Visitors / Tickets
                <input
                  type="number"
                  min="1"
                  max="20"
                  value={state.guests || 1}
                  onChange={(e) => handleField('guests', Number(e.target.value))}
                />
              </label>
            </div>
            {selectedTrip?.interests?.length > 0 && (
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
                <span style={{ fontSize: 12, color: '#64748b', fontWeight: 600 }}>Planner Interests:</span>
                {selectedTrip.interests.map((interest) => (
                  <button
                    key={interest}
                    type="button"
                    className={`badge ${state.category === interest ? 'badge-primary' : 'badge-neutral'}`}
                    style={{ cursor: 'pointer', border: 'none' }}
                    onClick={() => handleField('category', interest)}
                  >
                    {interest}
                  </button>
                ))}
              </div>
            )}
          </>
        )}

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <button type="submit" className="btn btn-primary" disabled={placesLoading || cabLoading || busLoading}>
            {category === 'cab' ? <Car size={16} /> : category === 'bus' ? <Bus size={16} /> : <Search size={16} />}
            {placesLoading
              ? 'Searching places…'
              : cabLoading
                ? 'Preparing Uber & Route…'
                : busLoading
                  ? 'Preparing redBus & Route…'
                  : category === 'cab'
                    ? 'Prepare Uber Ride & Google Maps Route'
                    : category === 'bus'
                      ? 'Prepare redBus & Route'
                      : category === 'hotel' || category === 'experience'
                        ? 'Discover & Prepare External Links'
                        : 'Validate & Open Official Booking Links'}
          </button>

          {providerLinks.map((lnk) => (
            <a
              key={lnk.label}
              href={lnk.url}
              target="_blank"
              rel="noreferrer"
              className="btn btn-secondary"
              style={{ textDecoration: 'none' }}
            >
              {lnk.label} <ExternalLink size={14} />
            </a>
          ))}
        </div>
      </form>

      {/* Bus Route Preview & Direct redBus Handoff */}
      {category === 'bus' && busRoute && (
        <div
          style={{
            marginTop: 16,
            padding: 16,
            borderRadius: 14,
            backgroundColor: '#fff5f5',
            border: '1px solid #fecaca',
            display: 'grid',
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
            <div>
              <h3 style={{ margin: 0, fontSize: 16 }}>Ready for redBus &amp; State RTC Booking</h3>
              <p style={{ margin: '2px 0 0 0', fontSize: 13 }}>
                <strong>Route:</strong> {busRoute.origin} → {busRoute.destination}
                {busRoute.journey_date ? ` · ${busRoute.journey_date}` : ''}
                {busRoute.distance_text ? ` · ${busRoute.distance_text} (${busRoute.duration_text})` : ''}
              </p>
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <a
                href={busRoute.redbus_url}
                target="_blank"
                rel="noreferrer"
                className="btn btn-primary"
                style={{ backgroundColor: '#d84e55', color: '#ffffff', textDecoration: 'none' }}
              >
                <Bus size={16} /> Book Bus on redBus <ExternalLink size={14} />
              </a>
              <a
                href={busRoute.apsrtc_url}
                target="_blank"
                rel="noreferrer"
                className="btn btn-secondary"
                style={{ textDecoration: 'none' }}
              >
                APSRTC <ExternalLink size={14} />
              </a>
              <a
                href={busRoute.google_maps_url}
                target="_blank"
                rel="noreferrer"
                className="btn btn-secondary"
                style={{ textDecoration: 'none' }}
              >
                Google Maps Route <ExternalLink size={14} />
              </a>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() =>
                  onRecordReservation('bus', {
                    title: `Bus: ${state.origin} → ${state.destination}`,
                    provider_name: 'redBus',
                    external_url: busRoute.redbus_url,
                  })
                }
              >
                <Plus size={15} /> Save Bus Ticket
              </button>
            </div>
          </div>

          {previewCoord?.lat != null && previewCoord?.lng != null && (
            <iframe
              title="Bus destination map preview"
              loading="lazy"
              style={{ width: '100%', height: 220, border: 0, borderRadius: 12 }}
              src={`https://www.openstreetmap.org/export/embed.html?bbox=${previewCoord.lng - 0.04}%2C${previewCoord.lat - 0.03}%2C${previewCoord.lng + 0.04}%2C${previewCoord.lat + 0.03}&layer=mapnik&marker=${previewCoord.lat}%2C${previewCoord.lng}`}
            />
          )}
        </div>
      )}

      {/* Cab Route Preview & Direct Uber App Handoff */}
      {category === 'cab' && cabRoute && (
        <div
          style={{
            marginTop: 16,
            padding: 16,
            borderRadius: 14,
            backgroundColor: '#f8fafc',
            border: '1px solid #cbd5e1',
            display: 'grid',
            gap: 12,
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
            <div>
              <h3 style={{ margin: 0, fontSize: 16 }}>Ready for Uber &amp; Google Maps</h3>
              <p style={{ margin: '2px 0 0 0', fontSize: 13 }}>
                <strong>Pickup:</strong> {cabRoute.pickup} → <strong>Drop-off:</strong> {cabRoute.dropoff}
                {cabRoute.distance_text ? ` · ${cabRoute.distance_text} (${cabRoute.duration_text})` : ''}
              </p>
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <a
                href={cabRoute.uber_url}
                target="_blank"
                rel="noreferrer"
                className="btn btn-primary"
                style={{ backgroundColor: '#000000', color: '#ffffff', textDecoration: 'none' }}
              >
                <Car size={16} /> Book Ride in Uber App / Web <ExternalLink size={14} />
              </a>
              <a
                href={cabRoute.google_maps_url}
                target="_blank"
                rel="noreferrer"
                className="btn btn-secondary"
                style={{ textDecoration: 'none' }}
              >
                Google Maps Directions <ExternalLink size={14} />
              </a>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() =>
                  onRecordReservation('cab', {
                    title: `Uber Ride: ${state.pickup || 'Pickup'} → ${state.dropoff}`,
                    provider_name: 'Uber',
                    external_url: cabRoute.uber_url,
                  })
                }
              >
                <Plus size={15} /> Save Uber Ride
              </button>
            </div>
          </div>

          {previewCoord?.lat != null && previewCoord?.lng != null && (
            <iframe
              title="Cab destination map preview"
              loading="lazy"
              style={{ width: '100%', height: 220, border: 0, borderRadius: 12 }}
              src={`https://www.openstreetmap.org/export/embed.html?bbox=${previewCoord.lng - 0.03}%2C${previewCoord.lat - 0.02}%2C${previewCoord.lng + 0.03}%2C${previewCoord.lat + 0.02}&layer=mapnik&marker=${previewCoord.lat}%2C${previewCoord.lng}`}
            />
          )}
        </div>
      )}

      {/* Honest Disclaimer Banner */}
      <div
        style={{
          marginTop: 14,
          padding: '10px 14px',
          borderRadius: 12,
          backgroundColor: '#f8fafc',
          border: '1px solid #e2e8f0',
          display: 'flex',
          alignItems: 'flex-start',
          gap: 8,
          fontSize: 12.5,
          color: '#475569',
        }}
      >
        <Info size={16} color="#5145cd" style={{ flexShrink: 0, marginTop: 1 }} />
        <span>
          {category === 'flight' &&
            'Searching opens official airline or flight comparison platforms. SmartJourney AI does not fabricate flight schedules, live fares, or seat availability.'}
          {category === 'train' &&
            'Use the official IRCTC link to check live trains and book tickets. SmartJourney AI does not scrape railway portals or perform unauthorized live PNR verification.'}
          {category === 'bus' &&
            'Use APSRTC, TSRTC, or established bus platforms to complete your ticket purchase, then record your booking reference here.'}
          {category === 'hotel' &&
            `Target budget (${formatINR(state.budgetPerNight || 0)}/night) is an estimate only. Actual room rates and availability must be verified on the hotel or booking provider site.`}
          {category === 'cab' &&
            'Clicking "Book Ride in Uber App / Web" opens Uber with your pickup and drop-off pre-filled. Final fare, driver availability, and confirmation happen inside the Uber app/site; save your ride fare here afterwards.'}
          {category === 'experience' &&
            'Opening hours and entry fees are verified only when returned by Google Places API; OpenStreetMap results show verified locations while hours/fees should be checked on the official site.'}
        </span>
      </div>

      {/* Places API / OSM Results (Hotels & Experiences) */}
      {(category === 'hotel' || category === 'experience') && searchValidated && (
        <div style={{ marginTop: 16 }}>
          {placesWarning && (
            <p style={{ fontSize: 13, color: '#64748b', marginBottom: 10 }}>
              {placesWarning}
            </p>
          )}
          {placesResults.length > 0 && (
            <div className="bk-places-grid">
              {placesResults.slice(0, 6).map((place) => {
                const details = selectedPlaceDetails[place.place_id];
                const photoUrl =
                  mapsApiKey && place.photo_reference
                    ? `https://maps.googleapis.com/maps/api/place/photo?maxwidth=400&photoreference=${encodeURIComponent(place.photo_reference)}&key=${encodeURIComponent(mapsApiKey)}`
                    : null;
                const mapUrl =
                  place.google_maps_url ||
                  `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${place.name} ${place.address || state.destination}`)}`;
                const uberUrl =
                  place.uber_url ||
                  `https://m.uber.com/ul/?action=setPickup&pickup=my_location&dropoff[formatted_address]=${encodeURIComponent(place.address || place.name)}&dropoff[nickname]=${encodeURIComponent(place.name)}`;
                const isOsm = place.source === 'openstreetmap' || String(place.place_id || '').startsWith('osm_');

                return (
                  <article key={place.place_id || place.name} className="bk-place-card">
                    {photoUrl && (
                      <img
                        src={photoUrl}
                        alt={place.name}
                        style={{ width: '100%', height: 130, objectFit: 'cover', borderRadius: 10, marginBottom: 10 }}
                      />
                    )}
                    <h4 style={{ margin: '0 0 4px 0', fontSize: 15 }}>{place.name}</h4>
                    <p style={{ margin: '0 0 8px 0', fontSize: 12.5, color: '#64748b', display: 'flex', gap: 5 }}>
                      <MapPin size={14} style={{ flexShrink: 0, marginTop: 2 }} />
                      <span>{place.address || 'Address unavailable'}</span>
                    </p>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 10, fontSize: 12 }}>
                      {place.rating != null && (
                        <span className="badge badge-warning">
                          <Star size={12} /> {place.rating} ({place.user_ratings_total || 0} reviews)
                        </span>
                      )}
                      <span className="badge badge-neutral">
                        <Clock size={12} />{' '}
                        {details?.opening_hours?.length
                          ? 'Hours verified'
                          : place.open_now === true
                            ? 'Open now (Places API)'
                            : place.open_now === false
                              ? 'Closed now (Places API)'
                              : isOsm
                                ? 'Location via OpenStreetMap'
                                : 'Hours/fees: verify externally'}
                      </span>
                    </div>
                    {details?.opening_hours?.length > 0 && (
                      <p style={{ fontSize: 11.5, color: '#475569', marginBottom: 8 }}>
                        {details.opening_hours[0]}
                      </p>
                    )}
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                      <a
                        href={details?.website || mapUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="btn btn-secondary btn-sm"
                        style={{ textDecoration: 'none' }}
                      >
                        {details?.website ? 'Official Site' : 'Google Maps'} <ExternalLink size={12} />
                      </a>
                      <a
                        href={uberUrl}
                        target="_blank"
                        rel="noreferrer"
                        className="btn btn-secondary btn-sm"
                        style={{ textDecoration: 'none' }}
                        title="Book Uber ride to this location"
                      >
                        <Car size={12} /> Uber
                      </a>
                      {!isOsm && !details && place.place_id && (
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleLoadPlaceDetails(place.place_id)}
                        >
                          Details
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={() =>
                          onRecordReservation(category, {
                            title: place.name,
                            provider_name: place.name,
                            hotel_name: place.name,
                            venue_name: place.name,
                            address: place.address || '',
                            external_url: details?.website || mapUrl,
                            opening_hours_note: details?.opening_hours?.join(' | ') || 'Verify entry fees & hours with official provider',
                          })
                        }
                      >
                        Record
                      </button>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default CategoryWorkspace;
