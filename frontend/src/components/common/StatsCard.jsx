import React from 'react';
import { ArrowUpRight, ArrowDownRight, Minus } from 'lucide-react';

export const StatsCard = ({
  icon: Icon,
  title,
  value,
  trend,
  trendLabel = 'vs last period',
  description,
  color = '#6366f1',
  bgColor = '#eef2ff',
  className = '',
  onClick
}) => {
  const isClickable = Boolean(onClick);

  // Determine trend indicators
  const renderTrend = () => {
    if (!trend && trend !== 0) return null;

    let isPositive = false;
    let isNegative = false;
    let formattedTrend = trend;

    if (typeof trend === 'number') {
      isPositive = trend > 0;
      isNegative = trend < 0;
      formattedTrend = `${trend > 0 ? '+' : ''}${trend}%`;
    } else if (typeof trend === 'string') {
      isPositive = trend.startsWith('+');
      isNegative = trend.startsWith('-');
    }

    return (
      <div style={{ display: 'flex', alignItems: 'center', gap: '4px', marginTop: '8px', fontSize: '0.8125rem' }}>
        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '2px',
            fontWeight: 600,
            color: isPositive ? '#10b981' : isNegative ? '#ef4444' : '#64748b',
            backgroundColor: isPositive ? '#ecfdf5' : isNegative ? '#fef2f2' : '#f1f5f9',
            padding: '2px 6px',
            borderRadius: '9999px'
          }}
        >
          {isPositive && <ArrowUpRight size={14} />}
          {isNegative && <ArrowDownRight size={14} />}
          {!isPositive && !isNegative && <Minus size={14} />}
          {formattedTrend}
        </span>
        {trendLabel && (
          <span style={{ color: '#94a3b8', fontSize: '0.75rem' }}>{trendLabel}</span>
        )}
      </div>
    );
  };

  return (
    <div
      onClick={onClick}
      role={isClickable ? 'button' : undefined}
      tabIndex={isClickable ? 0 : undefined}
      style={{
        backgroundColor: '#ffffff',
        borderRadius: '14px',
        padding: '20px',
        border: '1px solid #e2e8f0',
        boxShadow: '0 1px 3px rgba(0, 0, 0, 0.06), 0 1px 2px rgba(0, 0, 0, 0.04)',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        cursor: isClickable ? 'pointer' : 'default',
        transition: 'transform 0.2s ease, box-shadow 0.2s ease, border-color 0.2s ease'
      }}
      className={`stats-card ${className}`}
      onMouseEnter={(e) => {
        if (isClickable) {
          e.currentTarget.style.transform = 'translateY(-2px)';
          e.currentTarget.style.boxShadow = '0 6px 14px rgba(0, 0, 0, 0.08)';
          e.currentTarget.style.borderColor = '#cbd5e1';
        }
      }}
      onMouseLeave={(e) => {
        if (isClickable) {
          e.currentTarget.style.transform = 'translateY(0)';
          e.currentTarget.style.boxShadow = '0 1px 3px rgba(0, 0, 0, 0.06), 0 1px 2px rgba(0, 0, 0, 0.04)';
          e.currentTarget.style.borderColor = '#e2e8f0';
        }
      }}
    >
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '12px' }}>
        <div>
          <span style={{ color: '#64748b', fontSize: '0.875rem', fontWeight: 500, letterSpacing: '0.01em' }}>
            {title}
          </span>
          <div style={{ fontSize: '1.75rem', fontWeight: 700, color: '#1e293b', marginTop: '6px', lineHeight: 1.1 }}>
            {value}
          </div>
        </div>
        {Icon && (
          <div
            style={{
              width: '46px',
              height: '46px',
              borderRadius: '12px',
              backgroundColor: bgColor,
              color: color,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              flexShrink: 0
            }}
          >
            <Icon size={22} strokeWidth={2} />
          </div>
        )}
      </div>

      <div>
        {renderTrend()}
        {description && (
          <p style={{ margin: '8px 0 0 0', fontSize: '0.8125rem', color: '#64748b' }}>
            {description}
          </p>
        )}
      </div>
    </div>
  );
};

export default StatsCard;
