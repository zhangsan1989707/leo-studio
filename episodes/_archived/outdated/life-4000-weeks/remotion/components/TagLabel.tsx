import React from 'react';
import { COLORS } from '../timeline';

const FONT_ZH =
  '"Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';

interface CalloutTagProps {
  /** Target anchor point X (where the dot sits) */
  anchorX: number;
  /** Target anchor point Y (where the dot sits) */
  anchorY: number;
  /** Label box center/start offset from anchor */
  dx?: number;
  dy?: number;
  text: string;
  subtext?: string;
  accentColor?: string;
  opacity?: number;
}

/**
 * Leader-line callout tag (e.g. "你在这里 · 30岁") pointing cleanly to a target coordinate.
 */
export const CalloutTag: React.FC<CalloutTagProps> = ({
  anchorX,
  anchorY,
  dx = 46,
  dy = -48,
  text,
  subtext,
  accentColor = COLORS.presentGold,
  opacity = 1,
}) => {
  if (opacity <= 0.01) return null;

  const endX = anchorX + dx;
  const endY = anchorY + dy;

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
        opacity,
        zIndex: 30,
      }}
    >
      <svg
        width={1280}
        height={720}
        style={{ position: 'absolute', inset: 0, overflow: 'visible' }}
      >
        <defs>
          <filter id="tagGlow" x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="3" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>
        <polyline
          points={`${anchorX},${anchorY} ${anchorX + dx * 0.45},${endY} ${endX},${endY}`}
          fill="none"
          stroke={accentColor}
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          filter="url(#tagGlow)"
        />
        <circle cx={anchorX} cy={anchorY} r={5} fill={accentColor} filter="url(#tagGlow)" />
        <circle
          cx={anchorX}
          cy={anchorY}
          r={10}
          fill="none"
          stroke={accentColor}
          strokeWidth={1.5}
          opacity={0.55}
        />
      </svg>

      <div
        style={{
          position: 'absolute',
          left: dx >= 0 ? endX + 8 : endX - 8,
          top: endY,
          transform: dx >= 0 ? 'translate(0, -50%)' : 'translate(-100%, -50%)',
          background: 'rgba(18, 14, 42, 0.86)',
          border: `1.5px solid ${accentColor}`,
          borderRadius: 10,
          padding: '7px 14px',
          boxShadow: `0 4px 20px rgba(0,0,0,0.45), 0 0 14px ${accentColor}44`,
          whiteSpace: 'nowrap',
        }}
      >
        <div
          style={{
            fontFamily: FONT_ZH,
            fontSize: 18,
            fontWeight: 800,
            color: accentColor,
            letterSpacing: '0.04em',
          }}
        >
          {text}
        </div>
        {subtext && (
          <div
            style={{
              fontFamily: FONT_ZH,
              fontSize: 13,
              fontWeight: 500,
              color: COLORS.textSub,
              marginTop: 2,
            }}
          >
            {subtext}
          </div>
        )}
      </div>
    </div>
  );
};

interface FloatingPillTagProps {
  x: number;
  y: number;
  text: string;
  opacity?: number;
  scale?: number;
  gold?: boolean;
}

/**
 * Floating pill label for "以后 →" and "等项目忙完 / 等房贷还完..." life-postponement tags.
 */
export const FloatingPillTag: React.FC<FloatingPillTagProps> = ({
  x,
  y,
  text,
  opacity = 1,
  scale = 1,
  gold = false,
}) => {
  if (opacity <= 0.01) return null;

  return (
    <div
      style={{
        position: 'absolute',
        left: x,
        top: y,
        transform: `translate(-50%, -50%) scale(${scale})`,
        opacity,
        background: gold
          ? 'rgba(42, 30, 14, 0.82)'
          : 'rgba(24, 20, 56, 0.82)',
        border: gold
          ? '1.5px solid rgba(255, 215, 106, 0.85)'
          : '1.5px solid rgba(154, 174, 245, 0.58)',
        borderRadius: 999,
        padding: '9px 22px',
        boxShadow: gold
          ? '0 6px 24px rgba(255, 205, 80, 0.32)'
          : '0 6px 22px rgba(8, 6, 24, 0.55)',
        fontFamily: FONT_ZH,
        fontSize: gold ? 22 : 20,
        fontWeight: 700,
        color: gold ? COLORS.presentGoldBright : '#EEF2FF',
        letterSpacing: '0.04em',
        whiteSpace: 'nowrap',
        pointerEvents: 'none',
        zIndex: 28,
      }}
    >
      {text}
    </div>
  );
};

interface PhonePromptCardProps {
  opacity: number;
  scale?: number;
  highlightSecond?: number; // 0..1
}

/**
 * Mobile experience-sampling prompt card from Killingsworth & Gilbert (Science 2010):
 * "此刻，你在想什么？" with two response buttons.
 */
export const PhonePromptCard: React.FC<PhonePromptCardProps> = ({
  opacity,
  scale = 1,
  highlightSecond = 0,
}) => {
  if (opacity <= 0.01) return null;

  return (
    <div
      style={{
        position: 'absolute',
        left: '50%',
        top: '55%',
        transform: `translate(-50%, -50%) scale(${scale})`,
        opacity,
        width: 348,
        borderRadius: 28,
        background: 'linear-gradient(160deg, rgba(28, 24, 64, 0.94), rgba(16, 13, 40, 0.96))',
        border: '1.5px solid rgba(154, 174, 245, 0.45)',
        boxShadow:
          '0 24px 60px rgba(4, 3, 18, 0.78), 0 0 36px rgba(126, 147, 232, 0.25)',
        padding: '22px 24px 26px',
        zIndex: 35,
        pointerEvents: 'none',
      }}
    >
      {/* Subtle phone top notch & status */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          marginBottom: 16,
          color: COLORS.textMuted,
          fontFamily: FONT_ZH,
          fontSize: 12,
        }}
      >
        <span>体验抽样 · 2,250人</span>
        <div
          style={{
            width: 54,
            height: 5,
            borderRadius: 99,
            background: 'rgba(255,255,255,0.22)',
          }}
        />
        <span>Science 2010</span>
      </div>

      <div
        style={{
          fontFamily: FONT_ZH,
          fontSize: 25,
          fontWeight: 800,
          color: '#FFFFFF',
          textAlign: 'center',
          marginBottom: 20,
          letterSpacing: '0.03em',
        }}
      >
        此刻，你在想什么？
      </div>

      <div style={{ display: 'flex', flexDirection: 'column', gap: 11 }}>
        <div
          style={{
            borderRadius: 14,
            padding: '12px 16px',
            background: 'rgba(126, 147, 232, 0.16)',
            border: '1px solid rgba(126, 147, 232, 0.45)',
            fontFamily: FONT_ZH,
            fontSize: 17,
            fontWeight: 700,
            color: '#DCE4FF',
            textAlign: 'center',
          }}
        >
          正在做的事（心在眼前）
        </div>
        <div
          style={{
            borderRadius: 14,
            padding: '12px 16px',
            background: `rgba(255, 215, 106, ${0.14 + 0.24 * highlightSecond})`,
            border: `1.5px solid rgba(255, 215, 106, ${0.42 + 0.52 * highlightSecond})`,
            boxShadow:
              highlightSecond > 0.2
                ? `0 0 22px rgba(255, 215, 106, ${0.35 * highlightSecond})`
                : 'none',
            fontFamily: FONT_ZH,
            fontSize: 17,
            fontWeight: 800,
            color: COLORS.presentGoldBright,
            textAlign: 'center',
          }}
        >
          其他事情（走神了）
        </div>
      </div>
    </div>
  );
};
