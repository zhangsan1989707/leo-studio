import React from 'react';
import { interpolate, Easing } from 'remotion';
import { BEATS, COLORS } from '../timeline';

interface CaptionProps {
  frame: number;
}

const FONT_ZH =
  '"Noto Sans SC", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif';
const FONT_EN =
  '"Georgia", "Times New Roman", "PingFang SC", serif';

/**
 * Top-centered bilingual caption with bold white Chinese + gold gradient keywords
 * and italic English subtitle beneath. Kept strictly inside 1280x720 safe zone.
 */
export const Caption: React.FC<CaptionProps> = ({ frame }) => {
  const activeBeat = BEATS.find(
    (b) => frame >= b.startFrame && frame < b.endFrame
  );
  if (!activeBeat) return null;

  const local = frame - activeBeat.startFrame;
  const dur = activeBeat.endFrame - activeBeat.startFrame;

  const fadeIn = interpolate(local, [0, 12], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const fadeOut =
    activeBeat.id === BEATS.length
      ? 1
      : interpolate(local, [dur - 12, dur], [1, 0], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.in(Easing.cubic),
        });
  const opacity = Math.min(fadeIn, fadeOut);
  const translateY = interpolate(local, [0, 14], [10, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });

  // Slightly adapt font size for longer lines so every caption stays 1 clean line inside safe zone
  const charCount = activeBeat.segments.reduce((acc, s) => acc + s.text.length, 0);
  const fontSize = charCount > 19 ? 40 : charCount > 15 ? 44 : 48;

  return (
    <div
      style={{
        position: 'absolute',
        top: 38,
        left: 72,
        right: 72,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        textAlign: 'center',
        opacity,
        transform: `translateY(${translateY}px)`,
        pointerEvents: 'none',
        zIndex: 40,
      }}
    >
      {/* Main Chinese headline */}
      <div
        style={{
          fontFamily: FONT_ZH,
          fontSize,
          fontWeight: 900,
          lineHeight: 1.24,
          letterSpacing: '0.03em',
          color: COLORS.textWhite,
          textShadow:
            '0 3px 16px rgba(10, 8, 28, 0.92), 0 0 2px rgba(10, 8, 28, 0.95)',
          WebkitTextStroke: '1px rgba(14, 10, 34, 0.55)',
          paintOrder: 'stroke fill',
        }}
      >
        {activeBeat.segments.map((seg, i) =>
          seg.gold ? (
            <span
              key={i}
              style={{
                background:
                  'linear-gradient(180deg, #FFF5C0 0%, #FFD76A 48%, #F4A836 100%)',
                WebkitBackgroundClip: 'text',
                WebkitTextFillColor: 'transparent',
                filter: 'drop-shadow(0 2px 12px rgba(255, 200, 75, 0.55))',
                fontWeight: 900,
                padding: '0 2px',
              }}
            >
              {seg.text}
            </span>
          ) : (
            <span key={i}>{seg.text}</span>
          )
        )}
      </div>

      {/* English italic subtitle */}
      <div
        style={{
          marginTop: 7,
          fontFamily: FONT_EN,
          fontSize: 18,
          fontStyle: 'italic',
          fontWeight: 400,
          letterSpacing: '0.025em',
          color: COLORS.textSub,
          textShadow: '0 2px 10px rgba(10, 8, 28, 0.9)',
        }}
      >
        {activeBeat.en}
      </div>
    </div>
  );
};
