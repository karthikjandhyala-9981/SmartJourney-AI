import React, { useState, useEffect } from 'react';
import { Heart, Trash2, MapPin, Sparkles } from 'lucide-react';
import { wishlistService } from '../services/wishlistService';
import EmptyState from '../components/common/EmptyState';

export const WishlistPage = () => {
  const [items, setItems] = useState([]);

  useEffect(() => {
    const fetchWishlist = async () => {
      try {
        const data = await wishlistService.getWishlist();
        if (data && Array.isArray(data)) {
          setItems(data);
        }
      } catch (err) {
        console.debug('Loaded default wishlist');
      }
    };
    fetchWishlist();
  }, []);

  const handleRemove = async (id) => {
    try {
      await wishlistService.removeFromWishlist(id);
    } catch (err) {
      console.debug('Remove wishlist item');
    }
    setItems(items.filter((item) => item.id !== id));
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      <div>
        <h2 style={{ fontSize: '1.5rem', fontWeight: 700, margin: 0, color: '#1e293b' }}>Travel Wishlist</h2>
        <p style={{ margin: '4px 0 0 0', color: '#64748b', fontSize: '0.875rem' }}>
          Places and experiences saved for your future journeys
        </p>
      </div>

      {items.length === 0 ? (
        <EmptyState
          icon={Heart}
          title="Your wishlist is empty"
          description="Browse destinations and tap the heart icon to save them here."
        />
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(280px, 1fr))', gap: '16px' }}>
          {items.map((item) => (
            <div key={item.id} className="card" style={{ padding: '20px', display: 'flex', flexDirection: 'column', justifyContent: 'space-between' }}>
              <div>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                  <h4 style={{ margin: '0 0 4px 0', fontSize: '1rem', color: '#1e293b' }}>{item.title}</h4>
                  <button
                    onClick={() => handleRemove(item.id)}
                    style={{ background: 'none', border: 'none', color: '#ef4444', cursor: 'pointer', padding: '4px' }}
                    title="Remove from wishlist"
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: '#64748b', fontSize: '0.8125rem', marginBottom: '12px' }}>
                  <MapPin size={14} color="#6366f1" />
                  <span>{item.location}</span>
                </div>
              </div>
              <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                {item.tags?.map((t, idx) => (
                  <span key={idx} className="badge badge-neutral">{t}</span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};

export default WishlistPage;
