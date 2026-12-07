import React, { useContext } from 'react';
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { SceneItem } from '../types';
import { FONT, useTheme } from './Theme';
import { BorderBeam, SceneCtx, useCue } from './fx';
import { Sfx } from './Sfx';

const resolveImgSrc = (src: string) => (/^https?:\/\//i.test(src) ? src : staticFile(src));

export const BeforeAfterScene: React.FC<{ scene: SceneItem }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { duration } = useContext(SceneCtx);
  const theme = useTheme();
  const ba = scene.visual.beforeAfter;

  const revealFrame = useCue(ba?.revealAt, 38);

  if (!ba) return null;

  const isEditorial = theme.id === 'claude';
  const isApple = theme.id === 'apple';
  const isLight = theme.isLight;

  const sceneDuration = Math.max(1, duration || scene.durationInFrames || 150);
  const kenBurnsScale = interpolate(frame, [0, sceneDuration], [1.0, 1.06], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const sweepProgress = spring({
    frame: Math.max(0, frame - revealFrame),
    fps,
    config: { damping: 14, stiffness: 108, mass: 0.9 },
  });
  const splitPct = interpolate(sweepProgress, [0, 1], [78, 16]);

  const afterChipsPop = spring({
    frame: Math.max(0, frame - (revealFrame + 6)),
    fps,
    config: { damping: 12, stiffness: 200, mass: 0.7 },
  });

  const statPop = spring({
    frame: Math.max(0, frame - (revealFrame + 4)),
    fps,
    config: { damping: 12, stiffness: 210, mass: 0.65 },
  });

  const beforePoints = (ba.beforePoints ?? []).slice(0, 4);
  const afterPoints = (ba.afterPoints ?? []).slice(0, 3);
  const hasStats = Boolean(ba.beforeStat || ba.afterStat);

  const badgeStyle: React.CSSProperties = isEditorial
    ? {
        background: '#FFFDF9',
        border: '2.5px solid #1E2229',
        color: '#F25C2A',
        boxShadow: '4px 4px 0 #F25C2A',
      }
    : isApple
      ? {
          background: '#EFF6FF',
          border: '1.5px solid rgba(0, 113, 227, 0.28)',
          color: '#0071E3',
          boxShadow: '0 6px 18px rgba(0, 113, 227, 0.12)',
        }
      : {
          background: 'linear-gradient(135deg, rgba(242, 92, 42, 0.24) 0%, rgba(229, 72, 38, 0.16) 100%)',
          border: '2px solid #F25C2A',
          color: '#FF8A65',
          boxShadow: '0 0 22px rgba(242, 92, 42, 0.34)',
        };

  const heroFrameStyle: React.CSSProperties = isEditorial
    ? {
        background: '#FFFDF9',
        border: '3px solid #1E2229',
        boxShadow: '8px 8px 0 #1E2229',
      }
    : isApple
      ? {
          background: '#FFFFFF',
          border: '1.5px solid rgba(15, 23, 42, 0.10)',
          boxShadow: '0 20px 50px rgba(15, 23, 42, 0.10)',
        }
      : {
          background: '#090D16',
          border: '2.5px solid rgba(255, 230, 0, 0.45)',
          boxShadow: '0 24px 64px rgba(0, 0, 0, 0.68), 0 0 38px rgba(56, 189, 248, 0.18)',
        };

  const handleColor = isEditorial ? '#F25C2A' : isApple ? '#0071E3' : '#FFE600';
  const handleBorder = isEditorial ? '4px solid #1E2229' : '4px solid #FFFFFF';
  const handleText = isEditorial ? '#FFFDF9' : isApple ? '#FFFFFF' : '#090D16';

  return (
    <div
      style={{
        position: 'absolute',
        top: 150,
        bottom: 430,
        left: 48,
        right: 48,
        paddingTop: 80,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        fontFamily: FONT,
      }}
    >
      {/* 1. Top Row: Optional Badge Pill + Bold Hook Title */}
      <div
        style={{
          width: 960,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'flex-start',
          gap: 12,
        }}
      >
        {ba.badge && (
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              padding: '7px 22px',
              borderRadius: 999,
              fontSize: 25,
              fontWeight: 900,
              letterSpacing: 1,
              ...badgeStyle,
            }}
          >
            {ba.badge}
          </div>
        )}

        <div
          style={{
            width: '100%',
            color: isEditorial ? '#1E2229' : isApple ? '#111827' : '#FFFFFF',
            fontSize: 58,
            fontWeight: 900,
            lineHeight: 1.15,
            letterSpacing: 0.5,
            textShadow: isEditorial
              ? 'none'
              : isApple
                ? '0 2px 12px rgba(15, 23, 42, 0.08)'
                : '0 8px 26px rgba(0, 0, 0, 0.78)',
            display: '-webkit-box',
            WebkitLineClamp: 2,
            WebkitBoxOrient: 'vertical',
            overflow: 'hidden',
          }}
        >
          {ba.title}
        </div>
      </div>

      {/* 2. Center Hero Curtain Frame (960 x 640) */}
      <div
        style={{
          position: 'relative',
          width: 960,
          height: 640,
          marginTop: 20,
          borderRadius: 24,
          overflow: 'hidden',
          flexShrink: 0,
          ...heroFrameStyle,
        }}
      >
        {/* Bottom Layer: AFTER (crisp open-source UI) */}
        <AbsoluteFill>
          <Img
            src={resolveImgSrc(ba.afterImage)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              transform: `scale(${kenBurnsScale})`,
              transformOrigin: 'center center',
            }}
          />
          <div
            style={{
              position: 'absolute',
              inset: 0,
              background: isLight
                ? 'linear-gradient(180deg, rgba(15, 23, 42, 0.14) 0%, rgba(15, 23, 42, 0) 30%, rgba(15, 23, 42, 0.22) 100%)'
                : 'linear-gradient(180deg, rgba(6, 10, 16, 0.36) 0%, rgba(6, 10, 16, 0) 32%, rgba(6, 10, 16, 0.16) 65%, rgba(6, 10, 16, 0.84) 100%)',
              pointerEvents: 'none',
            }}
          />

          {/* Top-right bright green pill: afterLabel */}
          <div
            style={{
              position: 'absolute',
              top: 22,
              right: 24,
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              padding: '10px 24px',
              borderRadius: 999,
              background: isEditorial
                ? '#ECFDF5'
                : isApple
                  ? 'rgba(255, 255, 255, 0.94)'
                  : 'rgba(10, 28, 22, 0.92)',
              border: isEditorial
                ? '2.5px solid #1E2229'
                : isApple
                  ? '1.5px solid rgba(22, 163, 74, 0.4)'
                  : '2.5px solid #4ADE80',
              color: isLight ? '#15803D' : '#4ADE80',
              fontSize: 28,
              fontWeight: 900,
              boxShadow: isEditorial
                ? '4px 4px 0 #1E2229'
                : isApple
                  ? '0 8px 22px rgba(15, 23, 42, 0.14)'
                  : '0 8px 26px rgba(0, 0, 0, 0.55), 0 0 22px rgba(74, 222, 128, 0.36)',
              zIndex: 4,
            }}
          >
            {ba.afterLabel}
          </div>

          {/* Optional bottom-right green highlight chips */}
          {afterPoints.length > 0 && (
            <div
              style={{
                position: 'absolute',
                bottom: 24,
                right: 24,
                left: 190,
                display: 'flex',
                flexWrap: 'wrap',
                justifyContent: 'flex-end',
                gap: 12,
                zIndex: 4,
                opacity: frame >= revealFrame ? Math.min(1, afterChipsPop * 1.35) : 0,
                transform: `translateY(${interpolate(afterChipsPop, [0, 1], [18, 0])}px)`,
              }}
            >
              {afterPoints.map((pt, idx) => (
                <div
                  key={idx}
                  style={{
                    padding: '10px 20px',
                    borderRadius: 999,
                    background: isEditorial
                      ? '#FFFDF9'
                      : isApple
                        ? 'rgba(255, 255, 255, 0.95)'
                        : 'rgba(10, 32, 24, 0.92)',
                    border: isEditorial
                      ? '2.5px solid #1E2229'
                      : isApple
                        ? '1.5px solid rgba(22, 163, 74, 0.35)'
                        : '2px solid rgba(74, 222, 128, 0.85)',
                    color: isEditorial ? '#15803D' : isApple ? '#111827' : '#ECFDF5',
                    fontSize: 26,
                    fontWeight: 800,
                    boxShadow: isEditorial
                      ? '4px 4px 0 #1E2229'
                      : isApple
                        ? '0 8px 20px rgba(15, 23, 42, 0.12)'
                        : '0 8px 20px rgba(0, 0, 0, 0.5), 0 0 16px rgba(34, 197, 94, 0.28)',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {pt}
                </div>
              ))}
            </div>
          )}
        </AbsoluteFill>

        {/* Top Layer: BEFORE (horizontally clipped by splitPct) */}
        <AbsoluteFill
          style={{
            clipPath: `inset(0 ${100 - splitPct}% 0 0)`,
            zIndex: 6,
          }}
        >
          {ba.beforeImage ? (
            <>
              <Img
                src={resolveImgSrc(ba.beforeImage)}
                style={{
                  width: '100%',
                  height: '100%',
                  objectFit: 'cover',
                  filter: 'saturate(0.45) brightness(0.42) contrast(1.12)',
                }}
              />
              <div
                style={{
                  position: 'absolute',
                  inset: 0,
                  background: 'linear-gradient(135deg, rgba(127, 29, 29, 0.44) 0%, rgba(26, 13, 16, 0.62) 100%)',
                }}
              />
            </>
          ) : (
            <div
              style={{
                position: 'absolute',
                inset: 0,
                background: isEditorial
                  ? '#FFF0EC'
                  : isApple
                    ? '#FEF2F2'
                    : 'linear-gradient(145deg, #220D12 0%, #1A0D10 55%, #12090B 100%)',
              }}
            >
              {/* Warning diagonal grid */}
              <svg
                width="960"
                height="640"
                viewBox="0 0 960 640"
                style={{ position: 'absolute', inset: 0, opacity: isLight ? 0.14 : 0.2 }}
              >
                <defs>
                  <pattern id="beforeWarnGrid" width="48" height="48" patternUnits="userSpaceOnUse">
                    <path
                      d="M 48 0 L 0 0 0 48"
                      fill="none"
                      stroke={isEditorial ? '#D9381E' : isApple ? '#DC2626' : '#FB7185'}
                      strokeWidth="1"
                    />
                    <path
                      d="M 0 48 L 48 0"
                      fill="none"
                      stroke={isEditorial ? 'rgba(217, 56, 30, 0.45)' : isApple ? 'rgba(220, 38, 38, 0.35)' : 'rgba(251, 113, 133, 0.45)'}
                      strokeWidth="1"
                    />
                  </pattern>
                </defs>
                <rect width="960" height="640" fill="url(#beforeWarnGrid)" />
              </svg>

              {/* Center-left red lock / alert emblem */}
              <div
                style={{
                  position: 'absolute',
                  top: 112,
                  left: 36,
                  display: 'flex',
                  alignItems: 'center',
                  gap: 16,
                }}
              >
                <div
                  style={{
                    width: 68,
                    height: 68,
                    borderRadius: 18,
                    background: isEditorial
                      ? '#FFFDF9'
                      : isApple
                        ? '#FFFFFF'
                        : 'rgba(255, 59, 48, 0.18)',
                    border: isEditorial
                      ? '2.5px solid #D9381E'
                      : isApple
                        ? '1.5px solid rgba(220, 38, 38, 0.35)'
                        : '2.5px solid rgba(255, 59, 48, 0.8)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 36,
                    boxShadow: isEditorial
                      ? '4px 4px 0 rgba(217, 56, 30, 0.22)'
                      : isApple
                        ? '0 8px 20px rgba(220, 38, 38, 0.10)'
                        : '0 0 24px rgba(255, 59, 48, 0.35)',
                  }}
                >
                  🔒
                </div>
                <div
                  style={{
                    color: isEditorial ? '#D9381E' : isApple ? '#DC2626' : '#FCA5A5',
                    fontSize: 28,
                    fontWeight: 900,
                    letterSpacing: 1,
                  }}
                >
                  传统收费方案痛点
                </div>
              </div>
            </div>
          )}

          {/* Painful Before Points (shown in both no-beforeImage panel and as overlay chips) */}
          {beforePoints.length > 0 && (
            <div
              style={{
                position: 'absolute',
                top: ba.beforeImage ? 106 : 206,
                left: 34,
                width: 610,
                display: 'flex',
                flexDirection: 'column',
                gap: 16,
              }}
            >
              {beforePoints.map((pt, idx) => {
                const useLightCard = isLight && !ba.beforeImage;
                return (
                  <div
                    key={idx}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 14,
                      padding: '16px 22px',
                      borderRadius: 16,
                      background: useLightCard
                        ? isEditorial
                          ? '#FFFDF9'
                          : '#FFFFFF'
                        : 'rgba(30, 12, 16, 0.90)',
                      border: useLightCard
                        ? isEditorial
                          ? '2.5px solid #D9381E'
                          : '1.5px solid rgba(220, 38, 38, 0.35)'
                        : '2.5px solid rgba(251, 113, 133, 0.8)',
                      boxShadow: useLightCard
                        ? isEditorial
                          ? '4px 4px 0 rgba(217, 56, 30, 0.28)'
                          : '0 10px 24px rgba(15, 23, 42, 0.06)'
                        : '0 10px 24px rgba(0, 0, 0, 0.52), 0 0 18px rgba(239, 68, 68, 0.22)',
                    }}
                  >
                    <span style={{ fontSize: 28, lineHeight: 1, flexShrink: 0 }}>⚠️</span>
                    <span
                      style={{
                        color: useLightCard ? (isEditorial ? '#1E2229' : '#111827') : '#FFE4E6',
                        fontSize: 30,
                        fontWeight: 900,
                        lineHeight: 1.25,
                      }}
                    >
                      {pt}
                    </span>
                  </div>
                );
              })}
            </div>
          )}

          {/* Top-left red pill: beforeLabel */}
          <div
            style={{
              position: 'absolute',
              top: 22,
              left: 24,
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              padding: '10px 24px',
              borderRadius: 999,
              background: isEditorial
                ? '#FFFDF9'
                : isApple
                  ? 'rgba(255, 255, 255, 0.94)'
                  : 'rgba(38, 12, 16, 0.94)',
              border: isEditorial
                ? '2.5px solid #D9381E'
                : isApple
                  ? '1.5px solid rgba(220, 38, 38, 0.45)'
                  : '2.5px solid #FF3B30',
              color: isEditorial ? '#D9381E' : isApple ? '#DC2626' : '#FF8A80',
              fontSize: 28,
              fontWeight: 900,
              boxShadow: isEditorial
                ? '4px 4px 0 #1E2229'
                : isApple
                  ? '0 8px 22px rgba(15, 23, 42, 0.14)'
                  : '0 8px 26px rgba(0, 0, 0, 0.55), 0 0 22px rgba(255, 59, 48, 0.36)',
            }}
          >
            {ba.beforeLabel}
          </div>
        </AbsoluteFill>

        {/* Glowing Vertical Curtain Handle */}
        <div
          style={{
            position: 'absolute',
            top: 0,
            bottom: 0,
            left: `${splitPct}%`,
            width: 5,
            transform: 'translateX(-50%)',
            background: handleColor,
            boxShadow: isEditorial
              ? '2px 0 0 #1E2229'
              : isApple
                ? '0 0 18px rgba(0, 113, 227, 0.55)'
                : '0 0 24px rgba(255, 230, 0, 0.95), 0 0 10px #FFFFFF',
            zIndex: 12,
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              position: 'absolute',
              top: '50%',
              left: '50%',
              transform: 'translate(-50%, -50%)',
              width: 66,
              height: 66,
              borderRadius: '50%',
              background: handleColor,
              border: handleBorder,
              color: handleText,
              fontSize: 22,
              fontWeight: 900,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              letterSpacing: 1,
              boxShadow: isEditorial
                ? '4px 4px 0 #1E2229'
                : isApple
                  ? '0 10px 26px rgba(0, 113, 227, 0.36)'
                  : '0 10px 28px rgba(0, 0, 0, 0.65), 0 0 26px rgba(255, 230, 0, 0.85)',
              whiteSpace: 'nowrap',
            }}
          >
            ◀ ▶
          </div>
        </div>

        {!isLight && (
          <BorderBeam color={theme.accent} secondaryColor="#38BDF8" borderRadius={24} strokeWidth={2.5} durationFrames={105} />
        )}
      </div>
      <Sfx kind="whoosh" at={revealFrame} volume={0.55} />

      {/* 3. Bottom Impact Strip */}
      {hasStats && (
        <div
          style={{
            width: 960,
            marginTop: 22,
            padding: '18px 28px',
            borderRadius: 20,
            background: isEditorial
              ? '#FFFDF9'
              : isApple
                ? '#FFFFFF'
                : 'rgba(11, 16, 28, 0.92)',
            border: isEditorial
              ? '3px solid #1E2229'
              : isApple
                ? '1.5px solid rgba(15, 23, 42, 0.10)'
                : '2px solid rgba(255, 255, 255, 0.16)',
            boxShadow: isEditorial
              ? '6px 6px 0 #1E2229'
              : isApple
                ? '0 16px 40px rgba(15, 23, 42, 0.08)'
                : '0 14px 34px rgba(0, 0, 0, 0.56)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 24,
            boxSizing: 'border-box',
          }}
        >
          {ba.beforeStat && (
            <div
              style={{
                color: isEditorial ? '#D9381E' : isApple ? '#DC2626' : '#FB7185',
                fontSize: 30,
                fontWeight: 800,
                textDecoration: 'line-through',
                textDecorationThickness: 3.5,
                textDecorationColor: isEditorial ? '#D9381E' : isApple ? '#DC2626' : '#FF3B30',
                whiteSpace: 'nowrap',
              }}
            >
              {ba.beforeStat}
            </div>
          )}

          {ba.beforeStat && ba.afterStat && (
            <div
              style={{
                color: isEditorial ? '#5A534A' : isApple ? '#9CA3AF' : '#94A3B8',
                fontSize: 32,
                fontWeight: 900,
                flexShrink: 0,
              }}
            >
              →
            </div>
          )}

          {ba.afterStat && (
            <div
              style={{
                color: isEditorial ? '#15803D' : isApple ? '#0071E3' : '#FFE600',
                fontSize: 33,
                fontWeight: 900,
                textShadow: isLight ? 'none' : '0 0 20px rgba(74, 222, 128, 0.45)',
                whiteSpace: 'nowrap',
                transform: `scale(${frame >= revealFrame ? interpolate(statPop, [0, 1], [0.85, 1]) : 0.92})`,
                opacity: frame >= revealFrame ? Math.min(1, 0.35 + statPop * 0.65) : isLight ? 0.65 : 0.45,
              }}
            >
              {ba.afterStat}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
