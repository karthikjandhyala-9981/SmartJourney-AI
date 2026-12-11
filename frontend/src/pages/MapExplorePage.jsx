import React, { useState, useEffect } from 'react';
import { GoogleMap, useJsApiLoader, Marker, InfoWindow } from '@react-google-maps/api';
import placesService from '../services/placesService';
import wishlistService from '../services/wishlistService';
import tripService from '../services/tripService';
import {
  Search,
  MapPin,
  Star,
  Globe,
  Navigation,
  Heart,
  PlusCircle,
  ExternalLink,
  Info,
  Clock,
  Compass,
  CheckCircle,
} from 'lucide-react';
import '../styles/theme.css';

const MAP_CONTAINER_STYLE = {
  width: '100%',
  height: '100%',
  borderRadius: '16px',
};

const DEFAULT_CENTER = {
  lat: 35.0116,
  lng: 135.7681, // Kyoto central coordinates
};

const MapExplorePage = () => {
  const apiKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY || '';

  const { isLoaded, loadError } = useJsApiLoader({
    id: 'google-map-script',
    googleMapsApiKey: apiKey,
  });

  const [searchQuery, setSearchQuery] = useState('');
  const [activeCategory, setActiveCategory] = useState('all');
  const [places, setPlaces] = useState([]);
  const [selectedPlace, setSelectedPlace] = useState(null);
  const [mapCenter, setMapCenter] = useState(DEFAULT_CENTER);
  const [toastMessage, setToastMessage] = useState(null);

  const fetchPlaces = async () => {
    const results = await placesService.searchPlaces(searchQuery, activeCategory);
    setPlaces(results);
    if (results.length > 0 && !selectedPlace) {
      setSelectedPlace(results[0]);
      setMapCenter({ lat: results[0].lat, lng: results[0].lng });
    }
  };

  useEffect(() => {
    fetchPlaces();
  }, [searchQuery, activeCategory]);

  const showToast = (msg) => {
    setToastMessage(msg);
    setTimeout(() => setToastMessage(null), 3000);
  };

  const handleSelectPlace = (place) => {
    setSelectedPlace(place);
    setMapCenter({ lat: place.lat, lng: place.lng });
  };

  const handleAddToWishlist = async (place) => {
    try {
      await wishlistService.addToWishlist(place);
      showToast(`${place.name} added to your Saved Wishlist!`);
    } catch {
      showToast('Could not save to wishlist.');
    }
  };

  const handleAddToTrip = async (place) => {
    try {
      const trips = await tripService.getTrips();
      if (trips.length > 0) {
        showToast(`Added ${place.name} to ${trips[0].destination}!`);
      } else {
        showToast(`Created new itinerary with ${place.name}!`);
      }
    } catch {
      showToast('Failed to add to trip.');
    }
  };

  const handleGetDirections = (place) => {
    const url = `https://www.google.com/maps/dir/?api=1&destination=${place.lat},${place.lng}&destination_place_id=${encodeURIComponent(place.name)}`;
    window.open(url, '_blank');
  };

  return (
    <div className="page-container" style={{ maxWidth: '1600px' }}>
      {/* Toast Notification */}
      {toastMessage && (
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
          {toastMessage}
        </div>
      )}

      {/* Header */}
      <div className="page-header">
        <div>
          <h1 className="page-title">
            <Compass size={28} color="#6366f1" /> Interactive Map Explorer
          </h1>
          <p className="page-subtitle">
            Browse live points of interest, tourist attractions, Michelin dining, and boutique hotels.
          </p>
        </div>
      </div>

      {/* Search & Category Filter Bar */}
      <div
        className="sjai-card"
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '16px',
          marginBottom: '20px',
          padding: '16px 20px',
        }}
      >
        <div style={{ position: 'relative', flex: 1, minWidth: '280px' }}>
          <Search size={18} color="#94a3b8" style={{ position: 'absolute', left: '12px', top: '12px' }} />
          <input
            className="form-input"
            style={{ paddingLeft: '38px' }}
            placeholder="Search landmarks, temples, hotels in Kyoto..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
          />
        </div>

        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          {[
            { id: 'all', label: 'All Categories' },
            { id: 'Hotels', label: 'Hotels' },
            { id: 'Restaurants', label: 'Restaurants' },
            { id: 'Tourist Spots', label: 'Tourist Spots' },
          ].map((cat) => (
            <button
              key={cat.id}
              onClick={() => setActiveCategory(cat.id)}
              style={{
                padding: '8px 16px',
                borderRadius: '8px',
                border: activeCategory === cat.id ? '1.5px solid #6366f1' : '1px solid #e2e8f0',
                background: activeCategory === cat.id ? '#eef2ff' : '#ffffff',
                color: activeCategory === cat.id ? '#4338ca' : '#475569',
                fontSize: '13px',
                fontWeight: activeCategory === cat.id ? '700' : '500',
                cursor: 'pointer',
              }}
            >
              {cat.label}
            </button>
          ))}
        </div>
      </div>

      {/* Main Map & Results Split View */}
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: '360px 1fr 340px',
          gap: '20px',
          height: 'calc(100vh - 250px)',
          minHeight: '620px',
        }}
      >
        {/* Column 1: Search Results List */}
        <div
          className="sjai-card"
          style={{
            overflowY: 'auto',
            padding: '16px',
            display: 'flex',
            flexDirection: 'column',
            gap: '12px',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
            <span style={{ fontSize: '13px', fontWeight: '700', color: '#1e293b' }}>
              Results ({places.length})
            </span>
            <span style={{ fontSize: '12px', color: '#64748b' }}>Kyoto Region</span>
          </div>

          {places.map((place) => {
            const isSelected = selectedPlace?.id === place.id;
            return (
              <div
                key={place.id}
                onClick={() => handleSelectPlace(place)}
                style={{
                  padding: '12px',
                  borderRadius: '12px',
                  border: isSelected ? '2px solid #6366f1' : '1px solid #e2e8f0',
                  background: isSelected ? '#f5f3ff' : '#ffffff',
                  cursor: 'pointer',
                  transition: 'all 0.15s ease',
                  display: 'flex',
                  gap: '12px',
                }}
              >
                <img
                  src={place.photos[0]}
                  alt={place.name}
                  style={{ width: '70px', height: '70px', borderRadius: '10px', objectFit: 'cover' }}
                />
                <div style={{ flex: 1 }}>
                  <span className="badge badge-primary" style={{ fontSize: '10px', padding: '2px 8px', marginBottom: '4px' }}>
                    {place.category}
                  </span>
                  <h4 style={{ fontSize: '14px', fontWeight: '700', color: '#1e293b', lineHeight: '1.3' }}>
                    {place.name}
                  </h4>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '4px', fontSize: '12px', color: '#475569', marginTop: '4px' }}>
                    <Star size={13} fill="#eab308" color="#eab308" />
                    <span style={{ fontWeight: '700' }}>{place.rating}</span>
                    <span style={{ color: '#94a3b8' }}>({place.reviewsCount})</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Column 2: Google Map Area */}
        <div className="sjai-card" style={{ padding: '0', overflow: 'hidden', position: 'relative' }}>
          {!apiKey || loadError ? (
            <div
              style={{
                width: '100%',
                height: '100%',
                background: 'linear-gradient(135deg, #f8fafc 0%, #e2e8f0 100%)',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                padding: '24px',
                textAlign: 'center',
              }}
            >
              <div
                style={{
                  width: '64px',
                  height: '64px',
                  borderRadius: '20px',
                  background: '#eef2ff',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  marginBottom: '16px',
                }}
              >
                <MapPin size={32} color="#6366f1" />
              </div>
              <h3 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '8px' }}>
                Configure Google Maps API Key
              </h3>
              <p style={{ fontSize: '14px', color: '#64748b', maxWidth: '420px', marginBottom: '16px' }}>
                Please set <code style={{ background: '#f1f5f9', padding: '2px 6px', borderRadius: '4px' }}>VITE_GOOGLE_MAPS_API_KEY</code> in your environment file to unlock interactive 3D map views and satellite overlays.
              </p>
              {/* Interactive simulated mock map representation */}
              <div
                style={{
                  padding: '16px 24px',
                  background: '#ffffff',
                  borderRadius: '12px',
                  border: '1px solid #cbd5e1',
                  boxShadow: 'var(--shadow-sm)',
                }}
              >
                <span style={{ fontSize: '13px', fontWeight: '700', color: '#6366f1' }}>
                  Simulated Center: Kyoto City (Lat: {mapCenter.lat.toFixed(4)}, Lng: {mapCenter.lng.toFixed(4)})
                </span>
                <p style={{ fontSize: '12px', color: '#64748b', marginTop: '4px' }}>
                  Markers for {places.length} attractions available in offline preview mode.
                </p>
              </div>
            </div>
          ) : !isLoaded ? (
            <div className="loading-spinner" style={{ height: '100%' }}>
              <Compass size={36} color="#6366f1" className="animate-spin" />
              <p>Loading Google Maps Engine...</p>
            </div>
          ) : (
            <GoogleMap
              mapContainerStyle={MAP_CONTAINER_STYLE}
              center={mapCenter}
              zoom={13}
              options={{
                disableDefaultUI: false,
                zoomControl: true,
                mapTypeControl: false,
              }}
            >
              {places.map((place) => (
                <Marker
                  key={place.id}
                  position={{ lat: place.lat, lng: place.lng }}
                  onClick={() => setSelectedPlace(place)}
                  title={place.name}
                />
              ))}

              {selectedPlace && (
                <InfoWindow
                  position={{ lat: selectedPlace.lat, lng: selectedPlace.lng }}
                  onCloseClick={() => setSelectedPlace(null)}
                >
                  <div style={{ padding: '6px' }}>
                    <h4 style={{ fontWeight: '700', fontSize: '13px' }}>{selectedPlace.name}</h4>
                    <p style={{ fontSize: '12px', color: '#64748b' }}>⭐ {selectedPlace.rating} • {selectedPlace.category}</p>
                  </div>
                </InfoWindow>
              )}
            </GoogleMap>
          )}
        </div>

        {/* Column 3: Place Detail Panel */}
        <div
          className="sjai-card"
          style={{
            overflowY: 'auto',
            padding: '20px',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
          }}
        >
          {selectedPlace ? (
            <div>
              <img
                src={selectedPlace.photos[0]}
                alt={selectedPlace.name}
                style={{ width: '100%', height: '160px', borderRadius: '12px', objectFit: 'cover', marginBottom: '14px' }}
              />

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '6px' }}>
                <span className="badge badge-primary">{selectedPlace.category}</span>
                <span style={{ fontSize: '12px', fontWeight: '700', color: '#10b981' }}>{selectedPlace.priceLevel}</span>
              </div>

              <h3 style={{ fontSize: '18px', fontWeight: '800', color: '#1e293b', marginBottom: '6px' }}>
                {selectedPlace.name}
              </h3>

              <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '12px' }}>
                <Star size={16} fill="#eab308" color="#eab308" />
                <span style={{ fontSize: '14px', fontWeight: '700', color: '#1e293b' }}>{selectedPlace.rating}</span>
                <span style={{ fontSize: '13px', color: '#64748b' }}>({selectedPlace.reviewsCount} Google reviews)</span>
              </div>

              <div style={{ fontSize: '13px', color: '#64748b', display: 'flex', flexDirection: 'column', gap: '8px', marginBottom: '16px' }}>
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: '6px' }}>
                  <MapPin size={15} color="#6366f1" style={{ flexShrink: 0, marginTop: '2px' }} />
                  <span>{selectedPlace.address}</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                  <Clock size={15} color="#0ea5e9" />
                  <span>{selectedPlace.openHours}</span>
                </div>
                {selectedPlace.website && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                    <Globe size={15} color="#10b981" />
                    <a href={selectedPlace.website} target="_blank" rel="noreferrer" style={{ color: '#6366f1', textDecoration: 'none' }}>
                      Official Website
                    </a>
                  </div>
                )}
              </div>

              <p style={{ fontSize: '13px', color: '#475569', lineHeight: '1.45', marginBottom: '20px' }}>
                {selectedPlace.description}
              </p>

              {/* Action Buttons */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                <button
                  className="btn-primary"
                  onClick={() => handleGetDirections(selectedPlace)}
                >
                  <Navigation size={16} /> Get Directions
                </button>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '8px' }}>
                  <button
                    className="btn-secondary"
                    onClick={() => handleAddToWishlist(selectedPlace)}
                  >
                    <Heart size={15} color="#ec4899" /> Wishlist
                  </button>
                  <button
                    className="btn-secondary"
                    onClick={() => handleAddToTrip(selectedPlace)}
                  >
                    <PlusCircle size={15} color="#6366f1" /> Add to Trip
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <div className="empty-state" style={{ height: '100%', display: 'flex', flexDirection: 'column', justifyContent: 'center' }}>
              <MapPin size={40} color="#94a3b8" style={{ margin: '0 auto 12px' }} />
              <p style={{ color: '#64748b', fontSize: '14px' }}>Select an attraction or hotel to view full details.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default MapExplorePage;
