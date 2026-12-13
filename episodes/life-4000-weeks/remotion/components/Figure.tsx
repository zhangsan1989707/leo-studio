import React from 'react';
import { COLORS } from '../timeline';

interface FigureProps {
  /** Center-bottom X position in px */
  x: number;
  /** Foot-base Y position in px */
  y: number;
  /** Scale multiplier (1 = ~145px tall) */
  scale?: number;
  /** Opacity 0..1 */
  opacity?: number;
  /** Warm golden glow intensity underfoot (0..1) */
  haloIntensity?: number;
  /** Subtle breathing/glide phase in radians */
  phase?: number;
}

/**
 * Minimalist white vector figure (round head + rounded block torso/legs),
 * facing away toward the horizon with a soft golden underfoot halo.
 */
export const Figure: React.FC<FigureProps> = ({
  x,
  y,
  scale = 1,
  opacity = 1,
  haloIntensity = 0.85,
  phase = 0,
}) => {
  if (opacity <= 0.01) return null;

  const breatheY = Math.sin(phase) * 2.2;
  const swayDeg = Math.sin(phase * 0.6) * 0.8;

  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        transform: `translate(-50%, -100%) scale(${scale})`,
        transformOrigin: '50% 100%',
        opacity,
        pointerEvents: 'none',
      }}
    >
      {/* Underfoot golden glow */}
      {haloIntensity > 0.01 && (
        <div
          style={{
            position: 'absolute',
            left: '50%',
            bottom: -14,
            width: 150,
            height: 44,
            transform: 'translateX(-50%)',
            borderRadius: '50%',
            background: `radial-gradient(ellipse at center, rgba(255, 224, 130, ${
              0.78 * haloIntensity
            }) 0%, rgba(255, 195, 92, ${0.32 * haloIntensity}) 48%, rgba(255, 195, 92, 0) 76%)`,
            filter: 'blur(4px)',
          }}
        />
      )}

      {/* Minimalist white figure SVG */}
      <svg
        width={96}
        height={162}
        viewBox="0 0 96 162"
        style={{
          display: 'block',
          overflow: 'visible',
          transform: `translateY(${breatheY}px) rotate(${swayDeg}deg)`,
          transformOrigin: '48px 150px',
          filter: `drop-shadow(0 0 12px rgba(255, 232, 168, ${0.42 * haloIntensity})) drop-shadow(0 6px 14px rgba(10, 8, 28, 0.55))`,
        }}
      >
        <defs>
          <linearGradient id="figureBodyGrad" x1="0" y1="0" x2="0.8" y2="1">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="58%" stopColor="#EEF2FF" />
            <stop offset="100%" stopColor="#C9D3F5" />
          </linearGradient>
          <radialGradient id="figureHeadGrad" cx="38%" cy="32%" r="68%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="70%" stopColor="#EEF2FF" />
            <stop offset="100%" stopColor="#C4CEF0" />
          </radialGradient>
        </defs>

        {/* Ground contact shadow */}
        <ellipse cx="48" cy="153" rx="22" ry="5.5" fill="rgba(16, 12, 38, 0.45)" />

        {/* Left & right legs (soft rounded silhouette) */}
        <rect x="34" y="106" width="12.5" height="45" rx="6.25" fill="url(#figureBodyGrad)" />
        <rect x="49.5" y="106" width="12.5" height="45" rx="6.25" fill="url(#figureBodyGrad)" />

        {/* Rounded torso */}
        <rect x="28" y="54" width="40" height="62" rx="18" fill="url(#figureBodyGrad)" />

        {/* Subtle warm rim light from the sunrise horizon */}
        <path
          d="M 48 55 C 61 55 67 62 67 74 L 67 104"
          fill="none"
          stroke={COLORS.presentGoldBright}
          strokeWidth="1.8"
          strokeLinecap="round"
          opacity={0.45 * haloIntensity + 0.15}
        />

        {/* Circular featureless head */}
        <circle cx="48" cy="30" r="18.5" fill="url(#figureHeadGrad)" />
        <circle
          cx="53"
          cy="25"
          r="15"
          fill="none"
          stroke={COLORS.presentGoldBright}
          strokeWidth="1.2"
          opacity={0.35 * haloIntensity}
        />
      </svg>
    </div>
  );
};
