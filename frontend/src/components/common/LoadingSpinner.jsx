import React from 'react';
import { Loader2 } from 'lucide-react';

export const LoadingSpinner = ({
  size = 'default', // 'small' | 'default' | 'large'
  message = 'Loading...',
  fullScreen = false,
  color = '#6366f1'
}) => {
  const pixelSizes = {
    small: 20,
    default: 36,
    large: 54
  };

  const spinnerSize = pixelSizes[size] || pixelSizes.default;

  const content = (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: '12px',
        padding: '24px'
      }}
    >
      <Loader2
        size={spinnerSize}
        color={color}
        style={{
          animation: 'spin 1s linear infinite'
        }}
      />
      {message && (
        <p
          style={{
            margin: 0,
            fontSize: size === 'small' ? '0.8125rem' : '0.9375rem',
            fontWeight: 500,
            color: '#64748b'
          }}
        >
          {message}
        </p>
      )}
    </div>
  );

  if (fullScreen) {
    return (
      <div
        style={{
          position: 'fixed',
          inset: 0,
          backgroundColor: 'rgba(245, 247, 250, 0.9)',
          backdropFilter: 'blur(4px)',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 9999
        }}
      >
        {content}
      </div>
    );
  }

  return content;
};

export default LoadingSpinner;
