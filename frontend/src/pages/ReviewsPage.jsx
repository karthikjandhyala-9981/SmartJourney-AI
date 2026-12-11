import React, { useState, useEffect } from 'react';
import { Star, ThumbsUp, MessageSquare } from 'lucide-react';
import { reviewService } from '../services/reviewService';

export const ReviewsPage = () => {
  const [reviews,setReviews] = useState([]);
  useEffect(()=>{reviewService.getReviews().then(setReviews).catch(()=>{});},[]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      <div>
        <h2 style={{ fontSize: '1.5rem', fontWeight: 700, margin: 0, color: '#1e293b' }}>Traveler Reviews</h2>
        <p style={{ margin: '4px 0 0 0', color: '#64748b', fontSize: '0.875rem' }}>
          Verified traveler insights, tips, and culinary highlights
        </p>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
        {reviews.map((r) => (
          <div key={r.id} className="card" style={{ padding: '20px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '8px' }}>
              <h4 style={{ margin: 0, fontSize: '1rem' }}>{r.placeName}</h4>
              <div style={{ display: 'flex', alignItems: 'center', gap: '2px', color: '#f59e0b' }}>
                {Array.from({ length: r.rating }).map((_, i) => (
                  <Star key={i} size={15} fill="#f59e0b" />
                ))}
              </div>
            </div>
            <p style={{ margin: '0 0 12px 0', fontSize: '0.875rem', color: '#475569' }}>
              "{r.comment}"
            </p>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: '#94a3b8' }}>
              <span>Reviewed by {r.author}</span>
              <span>{r.date}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default ReviewsPage;
