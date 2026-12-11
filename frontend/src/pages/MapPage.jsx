import React, { useState } from 'react';
import {
  MapPin,
  Search,
  Navigation,
  ExternalLink,
  Car,
  Route,
} from 'lucide-react';
import { GoogleMap, LoadScript, Marker } from '@react-google-maps/api';
import { placesService } from '../services/placesService';
import WeatherWidget from '../components/common/WeatherWidget';

const key = import.meta.env.VITE_GOOGLE_MAPS_API_KEY || '';

export default function MapPage() {
  const [q, setQ] = useState('');
  const [category, setCategory] = useState('Attractions');
  const [results, setResults] = useState([]);
  const [error, setError] = useState('');
  const [searching, setSearching] = useState(false);
  const [center, setCenter] = useState({ lat: 17.6868, lng: 83.2185 });
  const [hasSearched, setHasSearched] = useState(false);

  // Route & Uber Ride planner state
  const [origin, setOrigin] = useState('');
  const [destination, setDestination] = useState('');
  const [travelMode, setTravelMode] = useState('driving');
  const [routeResult, setRouteResult] = useState(null);
  const [routeLoading, setRouteLoading] = useState(false);

  async function search(e) {
    e.preventDefault();
    if (!q.trim()) return;
    setError('');
    setResults([]);
    setSearching(true);
    try {
      const r = await placesService.searchPlaces(`${category} in ${q.trim()}`);
      if (r?.warning) setError(r.warning);
      let list = Array.isArray(r) ? r : r?.places || r?.results || [];
      list = list
        .map((p) => ({
          ...p,
          lat: p.location?.lat ?? p.lat,
          lng: p.location?.lng ?? p.lng,
        }))
        .filter((x) => !x.is_mock && !String(x.id || x.place_id || '').startsWith('mock'));
      setResults(list);
      setHasSearched(true);
      const first = list[0];
      if (first && Number.isFinite(Number(first.lat)) && Number.isFinite(Number(first.lng))) {
        setCenter({ lat: Number(first.lat), lng: Number(first.lng) });
      }
    } catch {
      setError('Places search unavailable right now.');
    } finally {
      setSearching(false);
    }
  }

  async function handleCalculateRoute(e) {
    e.preventDefault();
    if (!destination.trim()) return;
    setError('');
    setRouteLoading(true);
    try {
      const data = await placesService.calculateRoute({
        origin: origin.trim() || 'my_location',
        destination: destination.trim(),
        mode: travelMode,
      });
      setRouteResult(data);
      const target = data?.destination_coords || data?.origin_coords;
      if (target && Number.isFinite(Number(target.lat)) && Number.isFinite(Number(target.lng))) {
        setCenter({ lat: Number(target.lat), lng: Number(target.lng) });
        setHasSearched(true);
      }
    } catch {
      setError('Route calculation unavailable right now.');
    } finally {
      setRouteLoading(false);
    }
  }

  const osmSrc = hasSearched
    ? `https://www.openstreetmap.org/export/embed.html?bbox=${center.lng - 0.06}%2C${center.lat - 0.04}%2C${center.lng + 0.06}%2C${center.lat + 0.04}&layer=mapnik&marker=${center.lat}%2C${center.lng}`
    : 'https://www.openstreetmap.org/export/embed.html?bbox=67%2C7%2C98%2C36&layer=mapnik';

  return (
    <section className="sj-page">
      <header className="sj-heading">
        <div>
          <span className="sj-eyebrow">MAPS, ROUTES &amp; WEATHER</span>
          <h1>Map &amp; Explore</h1>
          <p>Explore destinations, calculate routes, book Uber rides, and inspect live weather.</p>
        </div>
      </header>

      <div className="sj-panel">
        <form className="sj-map-search" onSubmit={search}>
          <input
            required
            placeholder="Search a city or destination (e.g. Visakhapatnam, Hyderabad)"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <button className="btn btn-primary" disabled={searching}>
            <Search size={17} /> {searching ? 'Searching…' : 'Search'}
          </button>
        </form>

        <div className="sj-chips">
          {['Attractions', 'Hotels', 'Restaurants', 'Transport', 'Hospitals', 'ATMs'].map((c) => (
            <button
              type="button"
              className={c === category ? 'selected' : ''}
              key={c}
              onClick={() => setCategory(c)}
            >
              {c}
            </button>
          ))}
        </div>

        {error && <p className="sj-error">{error}</p>}

        {key ? (
          <LoadScript googleMapsApiKey={key}>
            <GoogleMap
              mapContainerStyle={{ height: 460, width: '100%', borderRadius: 14 }}
              center={center}
              zoom={results.length || hasSearched ? 12 : 5}
            >
              {results.map((p, i) =>
                Number.isFinite(Number(p.lat)) && Number.isFinite(Number(p.lng)) ? (
                  <Marker key={i} position={{ lat: Number(p.lat), lng: Number(p.lng) }} title={p.name} />
                ) : null
              )}
            </GoogleMap>
          </LoadScript>
        ) : (
          <iframe
            title="Interactive OpenStreetMap"
            loading="lazy"
            className="sj-map"
            src={osmSrc}
          />
        )}

        <p style={{ marginTop: 10 }}>
          <a
            target="_blank"
            rel="noreferrer"
            href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${category} ${q || 'India'}`)}`}
          >
            Open search in Google Maps <ExternalLink size={13} />
          </a>
        </p>

        {results.map((p, i) => {
          const gUrl =
            p.google_maps_url ||
            `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${p.name} ${p.address || p.formatted_address || ''}`)}`;
          const uberUrl =
            p.uber_url ||
            `https://m.uber.com/ul/?action=setPickup&pickup=my_location&dropoff[latitude]=${p.lat}&dropoff[longitude]=${p.lng}&dropoff[nickname]=${encodeURIComponent(p.name)}&dropoff[formatted_address]=${encodeURIComponent(p.address || p.name)}`;
          return (
            <article className="sj-day" key={i}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
                <div>
                  <h3 style={{ margin: '0 0 4px 0' }}>
                    <MapPin size={16} /> {p.name}
                  </h3>
                  <p style={{ margin: 0 }}>{p.address || p.formatted_address}</p>
                </div>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  <a href={gUrl} target="_blank" rel="noreferrer" className="btn btn-secondary btn-sm" style={{ textDecoration: 'none' }}>
                    Google Maps <ExternalLink size={12} />
                  </a>
                  <a href={uberUrl} target="_blank" rel="noreferrer" className="btn btn-primary btn-sm" style={{ backgroundColor: '#000000', textDecoration: 'none' }}>
                    <Car size={12} /> Book Uber
                  </a>
                </div>
              </div>
            </article>
          );
        })}
      </div>

      {/* Route & Direct Uber Ride Section */}
      <div className="sj-panel">
        <h2 style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <Route size={20} color="#5145cd" /> Route Directions &amp; Uber Ride Launcher
        </h2>
        <form className="sj-form" onSubmit={handleCalculateRoute}>
          <div className="bk-form-grid">
            <label>
              Origin / Pickup
              <input
                value={origin}
                onChange={(e) => setOrigin(e.target.value)}
                placeholder="Leave blank for Current Location"
              />
            </label>
            <label>
              Destination / Drop-off *
              <input
                required
                value={destination}
                onChange={(e) => setDestination(e.target.value)}
                placeholder="e.g. RK Beach, Visakhapatnam"
              />
            </label>
            <label>
              Travel Mode
              <select value={travelMode} onChange={(e) => setTravelMode(e.target.value)}>
                <option value="driving">Driving / Cab</option>
                <option value="walking">Walking</option>
                <option value="transit">Transit</option>
                <option value="bicycling">Bicycling</option>
              </select>
            </label>
          </div>
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <button type="submit" className="btn btn-primary" disabled={routeLoading}>
              <Navigation size={16} /> {routeLoading ? 'Calculating…' : 'Calculate Route & Prepare Uber'}
            </button>
          </div>
        </form>

        {routeResult && (
          <div style={{ marginTop: 14, padding: 14, borderRadius: 14, backgroundColor: '#f8fafc', border: '1px solid #e2e8f0' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
              <div>
                <strong>{routeResult.distance_text} · {routeResult.duration_text}</strong>
                <p style={{ margin: '2px 0 0 0', fontSize: 13 }}>
                  {routeResult.origin} → {routeResult.destination}
                </p>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <a
                  href={routeResult.uber_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-primary btn-sm"
                  style={{ backgroundColor: '#000000', textDecoration: 'none' }}
                >
                  <Car size={14} /> Book Ride in Uber App <ExternalLink size={12} />
                </a>
                <a
                  href={routeResult.google_maps_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-secondary btn-sm"
                  style={{ textDecoration: 'none' }}
                >
                  Google Maps Directions <ExternalLink size={12} />
                </a>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Live Weather for Searched Destination */}
      <WeatherWidget defaultCity={q.trim() || 'Visakhapatnam'} />
    </section>
  );
}
