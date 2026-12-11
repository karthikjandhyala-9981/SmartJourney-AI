import React, { useState, useEffect } from 'react';
import { CloudSun, Droplets, Wind, Search } from 'lucide-react';
import { weatherService } from '../../services/weatherService';

export const WeatherWidget = ({ defaultCity = '', compact = false }) => {
  const [cityInput, setCityInput] = useState(defaultCity);
  const [weather, setWeather] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const fetchCityWeather = async (targetCity) => {
    const clean = String(targetCity || '').trim();
    if (!clean) return;
    setLoading(true);
    setError('');
    try {
      const data = await weatherService.getWeather(clean);
      setWeather(data);
    } catch {
      setError('Could not load weather for this destination.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (defaultCity && defaultCity.trim()) {
      setCityInput(defaultCity);
      fetchCityWeather(defaultCity);
    }
  }, [defaultCity]);

  const tempVal = weather?.temperature ?? weather?.temp;

  return (
    <div className="sj-panel" style={{ padding: compact ? 16 : 20 }}>
      <div className="sj-heading" style={{ marginBottom: 12 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <div style={{ padding: 9, borderRadius: 12, backgroundColor: '#e0f2fe', color: '#0284c7', display: 'flex' }}>
            <CloudSun size={20} />
          </div>
          <div>
            <h2 style={{ margin: 0, fontSize: compact ? 17 : 20 }}>Destination Weather &amp; Forecast</h2>
            <p style={{ margin: '2px 0 0 0', fontSize: 12.5 }}>
              Live conditions and 5-day outlook for planning rides, flights, and sightseeing.
            </p>
          </div>
        </div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            fetchCityWeather(cityInput);
          }}
          style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}
        >
          <input
            aria-label="Weather city"
            className="input"
            style={{ width: 200 }}
            value={cityInput}
            onChange={(e) => setCityInput(e.target.value)}
            placeholder="Check city weather..."
          />
          <button type="submit" className="btn btn-secondary btn-sm" disabled={loading || !cityInput.trim()}>
            <Search size={14} /> {loading ? 'Loading…' : 'Check'}
          </button>
        </form>
      </div>

      {error && <p className="sj-error" style={{ marginBottom: 10 }}>{error}</p>}

      {weather && tempVal != null && (
        <div style={{ display: 'grid', gap: 12 }}>
          <div
            style={{
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: 12,
              padding: 14,
              borderRadius: 14,
              backgroundColor: '#f8fafc',
              border: '1px solid #e2e8f0',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              {weather.icon_url && (
                <img src={weather.icon_url} alt={weather.description || 'Weather'} style={{ width: 48, height: 48 }} />
              )}
              <div>
                <strong style={{ fontSize: 22, color: '#1e293b' }}>{tempVal} °C</strong>
                <div style={{ fontSize: 13.5, fontWeight: 600, color: '#334155' }}>
                  {weather.city}{weather.country ? `, ${weather.country}` : ''} · {weather.description}
                </div>
                {weather.is_mock && (
                  <span style={{ fontSize: 11.5, color: '#b45309' }}>Fallback estimate (live weather offline)</span>
                )}
              </div>
            </div>
            <div style={{ display: 'flex', gap: 16, fontSize: 13, color: '#475569' }}>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                <Droplets size={15} color="#0284c7" /> Humidity: {weather.humidity ?? 0}%
              </span>
              <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                <Wind size={15} color="#0284c7" /> Wind: {weather.wind_speed ?? 0} m/s
              </span>
            </div>
          </div>

          {Array.isArray(weather.forecast) && weather.forecast.length > 0 && (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(120px, 1fr))', gap: 10 }}>
              {weather.forecast.slice(0, 5).map((day) => (
                <div
                  key={day.date}
                  style={{
                    padding: 10,
                    borderRadius: 12,
                    backgroundColor: '#ffffff',
                    border: '1px solid #e2e8f0',
                    textAlign: 'center',
                  }}
                >
                  <div style={{ fontSize: 12, fontWeight: 700, color: '#475569' }}>{day.day_name}</div>
                  <div style={{ fontSize: 11, color: '#94a3b8' }}>{day.date}</div>
                  {day.icon_url && (
                    <img src={day.icon_url} alt={day.description} style={{ width: 36, height: 36, margin: '2px auto' }} />
                  )}
                  <div style={{ fontSize: 14, fontWeight: 700, color: '#1e293b' }}>
                    {day.temp_max ?? day.temp}° / {day.temp_min ?? day.temp}°
                  </div>
                  <div style={{ fontSize: 11, color: '#64748b' }}>{day.description}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default WeatherWidget;
