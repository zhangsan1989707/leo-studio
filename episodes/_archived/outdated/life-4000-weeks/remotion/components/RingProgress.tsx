import React from 'react';
import { COLORS, WANDERING_PERCENT } from '../timeline';

interface RingProgressProps {
  /** Animation progress 0..1 */
  progress: number;
  /** Container opacity 0..1 */
  opacity: number;
}

const FONT_ZH =
  '"Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';

/**
 * 46.9% circular progress ring with legend (亮=心在眼前 / 暗=心不在焉).
 */
export const RingProgress: React.FC<RingProgressProps> = ({
  progress,
  opacity,
}) => {
  if (opacity <= 0.01) return null;

  const clamped = Math.max(0, Math.min(1, progress));
  const currentPct = WANDERING_PERCENT * clamped;

  const size = 188;
  const stroke = 14;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const dashOffset = circumference * (1 - currentPct / 100);

  return (
    <div
      style={{
        position: 'absolute',
        right: 68,
        top: 215,
        width: 240,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        padding: '20px 18px',
        borderRadius: 20,
        background: 'rgba(18, 14, 44, 0.84)',
        border: '1px solid rgba(140, 160, 240, 0.32)',
        boxShadow: '0 14px 40px rgba(5, 4, 20, 0.65)',
        opacity,
        pointerEvents: 'none',
        zIndex: 32,
      }}
    >
      <div style={{ position: 'relative', width: size, height: size }}>
        <svg width={size} height={size} style={{ transform: 'rotate(-90deg)' }}>
          <defs>
            <linearGradient id="ringGoldGrad" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#FFF0A8" />
              <stop offset="55%" stopColor="#FFD76A" />
              <stop offset="100%" stopColor="#F09448" />
            </linearGradient>
          </defs>
          {/* Background track */}
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="rgba(126, 147, 232, 0.22)"
            strokeWidth={stroke}
          />
          {/* Animated 46.9% arc */}
          <circle
            cx={size / 2}
            cy={size / 2}
            r={radius}
            fill="none"
            stroke="url(#ringGoldGrad)"
            strokeWidth={stroke}
            strokeLinecap="round"
            strokeDasharray={circumference}
            strokeDashoffset={dashOffset}
            style={{
              filter: 'drop-shadow(0 0 10px rgba(255, 215, 106, 0.55))',
            }}
          />
        </svg>

        {/* Center numeric readout */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <div
            style={{
              fontFamily: FONT_ZH,
              fontSize: 38,
              fontWeight: 900,
              color: COLORS.presentGoldBright,
              lineHeight: 1.05,
              textShadow: '0 0 16px rgba(255, 215, 106, 0.45)',
            }}
          >
            {currentPct.toFixed(1)}%
          </div>
          <div
            style={{
              fontFamily: FONT_ZH,
              fontSize: 13,
              fontWeight: 600,
              color: COLORS.textSub,
              marginTop: 4,
            }}
          >
            清醒时在走神
          </div>
        </div>
      </div>

      {/* Legend */}
      <div
        style={{
          marginTop: 18,
          width: '100%',
          display: 'flex',
          flexDirection: 'column',
          gap: 9,
          fontFamily: FONT_ZH,
          fontSize: 14,
          fontWeight: 600,
          color: '#E6ECFF',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span
            style={{
              width: 14,
              height: 14,
              borderRadius: 3,
              background: COLORS.futureCell,
              boxShadow: '0 0 8px rgba(126, 147, 232, 0.85)',
              display: 'inline-block',
              flexShrink: 0,
            }}
          />
          <span>亮 = 心在眼前（53.1%）</span>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span
            style={{
              width: 14,
              height: 14,
              borderRadius: 3,
              background: COLORS.dimCell,
              border: '1px solid rgba(126, 147, 232, 0.3)',
              display: 'inline-block',
              flexShrink: 0,
            }}
          />
          <span>暗 = 心不在焉（46.9%）</span>
        </div>
      </div>
    </div>
  );
};
