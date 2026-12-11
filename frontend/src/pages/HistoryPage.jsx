import React,{useEffect,useState} from 'react';
import api from '../services/api';
import { Clock, CheckCircle2, MapPin } from 'lucide-react';

export const HistoryPage = () => {
  const [pastTrips,setPastTrips]=useState([]);
  useEffect(()=>{api.get("/history").then(r=>{const d=r.data.data;setPastTrips(Array.isArray(d)?d:d?.trips||[]);}).catch(()=>{});},[]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      <div>
        <h2 style={{ fontSize: '1.5rem', fontWeight: 700, margin: 0, color: '#1e293b' }}>Trip History</h2>
        <p style={{ margin: '4px 0 0 0', color: '#64748b', fontSize: '0.875rem' }}>
          Archive of completed journeys and adventures
        </p>
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
        {pastTrips.map((trip) => (
          <div key={trip.id} className="card" style={{ padding: '20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '4px' }}>
                <CheckCircle2 size={16} color="#10b981" />
                <h4 style={{ margin: 0, fontSize: '1rem' }}>{trip.title}</h4>
              </div>
              <div style={{ display: 'flex', gap: '16px', color: '#64748b', fontSize: '0.8125rem' }}>
                <span>{trip.destination}</span>
                <span>•</span>
                <span>{trip.dates}</span>
                <span>•</span>
                <span>{trip.spotsVisited} sights visited</span>
              </div>
            </div>
            <span className="badge badge-success">Completed</span>
          </div>
        ))}
      </div>
    </div>
  );
};

export default HistoryPage;
