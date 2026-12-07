import React, { useContext } from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { SceneItem } from '../types';
import { FONT, MONO, useTheme } from './Theme';
import { BorderBeam, SceneCtx, resolveCue, useCue } from './fx';
import { Sfx } from './Sfx';

const resolveImgSrc = (src: string) => (/^https?:\/\//i.test(src) ? src : staticFile(src));

const HIGHLIGHT_TONES = {
  yellow: {
    color: '#FFE600',
    bg: 'rgba(255, 230, 0, 0.14)',
    border: 'rgba(255, 230, 0, 0.68)',
    glow: 'rgba(255, 230, 0, 0.28)',
  },
  cyan: {
    color: '#38BDF8',
    bg: 'rgba(56, 189, 248, 0.14)',
    border: 'rgba(56, 189, 248, 0.68)',
    glow: 'rgba(56, 189, 248, 0.28)',
  },
  green: {
    color: '#4ADE80',
    bg: 'rgba(74, 222, 128, 0.14)',
    border: 'rgba(74, 222, 128, 0.68)',
    glow: 'rgba(74, 222, 128, 0.28)',
  },
  red: {
    color: '#FB7185',
    bg: 'rgba(251, 113, 133, 0.14)',
    border: 'rgba(251, 113, 133, 0.68)',
    glow: 'rgba(251, 113, 133, 0.28)',
  },
} as const;

const LIGHT_TONE_DOTS = {
  yellow: { editorial: '#F25C2A', apple: '#0071E3' },
  cyan: { editorial: '#0284C7', apple: '#2563EB' },
  green: { editorial: '#15803D', apple: '#16A34A' },
  red: { editorial: '#D9381E', apple: '#DC2626' },
} as const;

const DEFAULT_HIGHLIGHT_ORDER: Array<keyof typeof HIGHLIGHT_TONES> = ['cyan', 'yellow', 'green'];

export const ShowcaseCardScene: React.FC<{ scene: SceneItem }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words, duration } = useContext(SceneCtx);
  const theme = useTheme();
  const showcase = scene.visual.showcase;

  const conStart = useCue(showcase?.conAt, 45);
  const danmakuStart = useCue(showcase?.danmaku?.at, 24);

  if (!showcase) return null;

  const isEditorial = theme.id === 'claude';
  const isApple = theme.id === 'apple';
  const isLight = theme.isLight;

  const sceneDuration = Math.max(1, duration || scene.durationInFrames || 150);
  const kenBurnsScale = interpolate(frame, [0, sceneDuration], [1.0, 1.07], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const totalCount = Math.max(0, showcase.totalCount ?? 0);
  const currentIndex = Math.max(1, showcase.currentIndex ?? 1);
  const starsText = /[★⭐]/.test(showcase.stars) ? showcase.stars.trim() : `★ ${showcase.stars.trim()}`;
  const highlights = (showcase.highlights ?? []).slice(0, 3);

  const conVisible = frame >= conStart;
  const conPop = conVisible
    ? spring({
        frame: frame - conStart,
        fps,
        config: { damping: 12, stiffness: 210, mass: 0.65 },
      })
    : 0;

  const danmaku = showcase.danmaku;
  const danmakuVisible = Boolean(danmaku && frame >= danmakuStart);
  const danmakuPop = danmakuVisible
    ? spring({
        frame: frame - danmakuStart,
        fps,
        config: { damping: 11, stiffness: 240, mass: 0.58 },
      })
    : 0;

  const indexPillStyle: React.CSSProperties = isEditorial
    ? {
        background: '#F25C2A',
        border: '2.5px solid #1E2229',
        color: '#FFFDF9',
        boxShadow: '4px 4px 0 #1E2229',
      }
    : isApple
      ? {
          background: '#EFF6FF',
          border: '1.5px solid rgba(0, 113, 227, 0.28)',
          color: '#0071E3',
          boxShadow: '0 6px 18px rgba(0, 113, 227, 0.12)',
        }
      : {
          background: 'rgba(255, 230, 0, 0.16)',
          border: '2px solid rgba(255, 230, 0, 0.78)',
          color: '#FFE600',
          boxShadow: '0 0 20px rgba(255, 230, 0, 0.24)',
        };

  const replacePillStyle: React.CSSProperties = isEditorial
    ? {
        background: '#FFFDF9',
        border: '2.5px solid #1E2229',
        boxShadow: '4px 4px 0 #1E2229',
      }
    : isApple
      ? {
          background: '#FFFFFF',
          border: '1.5px solid rgba(15, 23, 42, 0.10)',
          boxShadow: '0 8px 24px rgba(15, 23, 42, 0.06)',
        }
      : {
          background: 'rgba(13, 19, 34, 0.86)',
          border: '2px solid rgba(56, 189, 248, 0.55)',
          boxShadow: '0 8px 24px rgba(0, 0, 0, 0.4)',
        };

  const starPillStyle: React.CSSProperties = isEditorial
    ? {
        background: '#F25C2A',
        border: '2.5px solid #1E2229',
        color: '#FFFDF9',
        boxShadow: '4px 4px 0 #1E2229',
      }
    : isApple
      ? {
          background: '#EFF6FF',
          border: '1.5px solid rgba(0, 113, 227, 0.28)',
          color: '#0071E3',
          boxShadow: '0 8px 22px rgba(0, 113, 227, 0.12)',
        }
      : {
          background: 'linear-gradient(135deg, rgba(255, 230, 0, 0.24) 0%, rgba(245, 158, 11, 0.16) 100%)',
          border: '2.5px solid rgba(255, 230, 0, 0.85)',
          color: '#FFE600',
          boxShadow: '0 0 26px rgba(255, 230, 0, 0.34), inset 0 1px 0 rgba(255, 255, 255, 0.25)',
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
          border: '2px solid rgba(255, 255, 255, 0.16)',
          boxShadow: '0 24px 60px rgba(0, 0, 0, 0.65), 0 0 36px rgba(56, 189, 248, 0.16)',
        };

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
      {/* 1. Top Row: Progress pill + segmented dots + replacement badge & price comparison */}
      <div
        style={{
          width: 960,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 16,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexShrink: 0 }}>
          <div
            style={{
              fontFamily: MONO,
              fontSize: 28,
              fontWeight: 900,
              padding: '6px 18px',
              borderRadius: 999,
              letterSpacing: 1.5,
              whiteSpace: 'nowrap',
              ...indexPillStyle,
            }}
          >
            {showcase.indexLabel}
          </div>

          {totalCount > 0 && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              {Array.from({ length: totalCount }).map((_, idx) => {
                const step = idx + 1;
                const isCurrent = step === currentIndex;
                const isDone = step < currentIndex;
                const activeBg = isEditorial ? '#F25C2A' : isApple ? '#0071E3' : '#FFE600';
                const doneBg = isEditorial
                  ? '#1E2229'
                  : isApple
                    ? 'rgba(0, 113, 227, 0.45)'
                    : 'rgba(56, 189, 248, 0.85)';
                const pendingBg = isLight ? 'rgba(15, 23, 42, 0.15)' : 'rgba(255, 255, 255, 0.22)';
                return (
                  <div
                    key={idx}
                    style={{
                      width: isCurrent ? 34 : 14,
                      height: 12,
                      borderRadius: 999,
                      background: isCurrent ? activeBg : isDone ? doneBg : pendingBg,
                      boxShadow: isCurrent
                        ? isEditorial
                          ? '2px 2px 0 #1E2229'
                          : isApple
                            ? '0 2px 10px rgba(0, 113, 227, 0.35)'
                            : '0 0 14px rgba(255, 230, 0, 0.75)'
                        : 'none',
                    }}
                  />
                );
              })}
            </div>
          )}
        </div>

        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 12,
            borderRadius: 999,
            padding: '7px 20px',
            maxWidth: 540,
            ...replacePillStyle,
          }}
        >
          <span
            style={{
              color: isEditorial ? '#1E2229' : isApple ? '#111827' : '#E2E8F0',
              fontSize: 25,
              fontWeight: 800,
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {showcase.replaces}
          </span>
          {(showcase.priceBefore || showcase.priceAfter) && (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
              {showcase.priceBefore && (
                <span
                  style={{
                    color: isEditorial ? '#5A534A' : isApple ? '#6B7280' : '#94A3B8',
                    fontSize: 23,
                    fontWeight: 700,
                    textDecoration: 'line-through',
                    textDecorationThickness: 3,
                    textDecorationColor: isEditorial ? '#D9381E' : isApple ? '#DC2626' : '#FB7185',
                  }}
                >
                  {showcase.priceBefore}
                </span>
              )}
              {showcase.priceBefore && showcase.priceAfter && (
                <span
                  style={{
                    color: isEditorial ? '#5A534A' : isApple ? '#9CA3AF' : '#64748B',
                    fontSize: 22,
                    fontWeight: 900,
                  }}
                >
                  →
                </span>
              )}
              {showcase.priceAfter && (
                <span
                  style={{
                    color: isLight ? '#15803D' : '#4ADE80',
                    fontSize: 25,
                    fontWeight: 900,
                    textShadow: isLight ? 'none' : '0 0 14px rgba(74, 222, 128, 0.45)',
                  }}
                >
                  {showcase.priceAfter}
                </span>
              )}
            </span>
          )}
        </div>
      </div>

      {/* 2. Project Title Row */}
      <div
        style={{
          width: 960,
          marginTop: 18,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 18,
        }}
      >
        <div
          style={{
            flex: 1,
            minWidth: 0,
            color: isEditorial ? '#1E2229' : isApple ? '#111827' : '#FFFFFF',
            fontSize: 64,
            fontWeight: 900,
            lineHeight: 1.08,
            letterSpacing: 0.5,
            whiteSpace: 'nowrap',
            overflow: 'hidden',
            textOverflow: 'ellipsis',
            textShadow: isEditorial
              ? 'none'
              : isApple
                ? '0 2px 12px rgba(15, 23, 42, 0.08)'
                : '0 8px 26px rgba(0, 0, 0, 0.72)',
          }}
        >
          {showcase.name}
        </div>

        <div
          style={{
            flexShrink: 0,
            display: 'inline-flex',
            alignItems: 'center',
            gap: 8,
            padding: '10px 24px',
            borderRadius: 999,
            fontSize: 32,
            fontWeight: 900,
            whiteSpace: 'nowrap',
            ...starPillStyle,
          }}
        >
          {starsText}
        </div>
      </div>

      {/* 3. Hero UI Showcase Card (960 x 490) + Optional Floating Danmaku */}
      <div
        style={{
          position: 'relative',
          width: 960,
          height: 490,
          marginTop: 18,
          borderRadius: 24,
          overflow: 'hidden',
          flexShrink: 0,
          ...heroFrameStyle,
        }}
      >
        <Img
          src={resolveImgSrc(showcase.uiImage)}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform: `scale(${kenBurnsScale})`,
            transformOrigin: 'center center',
          }}
        />

        {/* Bottom gradient (deep on dark themes, subtle on light themes) */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: isLight
              ? 'linear-gradient(180deg, rgba(0, 0, 0, 0) 70%, rgba(15, 23, 42, 0.18) 100%)'
              : 'linear-gradient(180deg, rgba(6, 8, 14, 0.08) 0%, rgba(6, 8, 14, 0) 45%, rgba(6, 8, 14, 0.84) 100%)',
            pointerEvents: 'none',
          }}
        />

        {!isLight && (
          <>
            {/* Subtle neon top highlight edge */}
            <div
              style={{
                position: 'absolute',
                top: 0,
                left: 32,
                right: 32,
                height: 3,
                borderRadius: 999,
                background:
                  'linear-gradient(90deg, transparent 0%, rgba(56, 189, 248, 0.9) 35%, rgba(255, 230, 0, 0.9) 65%, transparent 100%)',
                boxShadow: '0 0 16px rgba(56, 189, 248, 0.7)',
                pointerEvents: 'none',
              }}
            />
            <BorderBeam
              color={theme.cyan}
              secondaryColor="#FFE600"
              borderRadius={24}
              strokeWidth={2.5}
              durationFrames={110}
            />
          </>
        )}

        {/* Floating Danmaku Bubble */}
        {danmaku && danmakuVisible && (
          <div
            style={{
              position: 'absolute',
              top: 22,
              right: 24,
              maxWidth: 640,
              display: 'inline-flex',
              alignItems: 'center',
              gap: 10,
              padding: '12px 24px',
              borderRadius: 999,
              background: isEditorial
                ? '#FFFDF9'
                : isApple
                  ? 'rgba(255, 255, 255, 0.96)'
                  : 'rgba(9, 13, 24, 0.92)',
              border: isEditorial
                ? '3px solid #1E2229'
                : isApple
                  ? '1.5px solid rgba(0, 113, 227, 0.35)'
                  : '2.5px solid #FFE600',
              boxShadow: isEditorial
                ? '5px 5px 0 #F25C2A'
                : isApple
                  ? '0 12px 28px rgba(15, 23, 42, 0.16)'
                  : '0 12px 30px rgba(0, 0, 0, 0.65), 0 0 24px rgba(255, 230, 0, 0.38)',
              transform: `rotate(-2deg) scale(${interpolate(danmakuPop, [0, 1], [0.55, 1])}) translateY(${interpolate(danmakuPop, [0, 1], [-18, 0])}px)`,
              opacity: Math.min(1, danmakuPop * 1.4),
              zIndex: 10,
            }}
          >
            {danmaku.emoji && <span style={{ fontSize: 30, lineHeight: 1 }}>{danmaku.emoji}</span>}
            <span
              style={{
                color: isEditorial ? '#1E2229' : isApple ? '#0071E3' : '#FFE600',
                fontSize: 28,
                fontWeight: 900,
                textShadow: isLight ? 'none' : '0 2px 8px rgba(0, 0, 0, 0.85)',
                letterSpacing: 0.4,
              }}
            >
              {danmaku.text}
            </span>
          </div>
        )}
      </div>
      {danmaku && <Sfx kind="pop" at={danmakuStart} volume={0.42} />}

      {/* 4. Highlight Chips Row */}
      {highlights.length > 0 && (
        <div
          style={{
            width: 960,
            marginTop: 20,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            flexWrap: 'wrap',
            gap: 14,
          }}
        >
          {highlights.map((item, idx) => {
            const fallbackFrame = [6, 18, 30][idx] ?? 6 + idx * 12;
            const start = resolveCue(words, fps, item.at, fallbackFrame);
            const visible = frame >= start;
            const pop = visible
              ? spring({
                  frame: frame - start,
                  fps,
                  config: { damping: 11, stiffness: 220, mass: 0.62 },
                })
              : 0;
            const toneKey = item.tone ?? DEFAULT_HIGHLIGHT_ORDER[idx % DEFAULT_HIGHLIGHT_ORDER.length];
            const pal = HIGHLIGHT_TONES[toneKey];
            const dotColor = isEditorial
              ? LIGHT_TONE_DOTS[toneKey].editorial
              : isApple
                ? LIGHT_TONE_DOTS[toneKey].apple
                : pal.color;

            return (
              <div
                key={idx}
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 10,
                  padding: '11px 22px',
                  borderRadius: 999,
                  background: isEditorial ? '#FFFDF9' : isApple ? '#FFFFFF' : pal.bg,
                  border: isEditorial
                    ? '2.5px solid #1E2229'
                    : isApple
                      ? '1.5px solid rgba(15, 23, 42, 0.10)'
                      : `2px solid ${pal.border}`,
                  boxShadow: isEditorial
                    ? '4px 4px 0 #1E2229'
                    : isApple
                      ? '0 8px 20px rgba(15, 23, 42, 0.06)'
                      : `0 8px 22px rgba(0, 0, 0, 0.42), 0 0 18px ${pal.glow}`,
                  transform: `scale(${visible ? interpolate(pop, [0, 1], [0.6, 1]) : 0.6}) translateY(${visible ? interpolate(pop, [0, 1], [20, 0]) : 20}px)`,
                  opacity: visible ? Math.min(1, pop * 1.4) : 0,
                }}
              >
                <span
                  style={{
                    width: 10,
                    height: 10,
                    borderRadius: '50%',
                    background: dotColor,
                    boxShadow: isLight ? 'none' : `0 0 10px ${dotColor}`,
                    flexShrink: 0,
                  }}
                />
                <span
                  style={{
                    color: isEditorial ? '#1E2229' : isApple ? '#111827' : '#F8FAFC',
                    fontSize: 27,
                    fontWeight: 800,
                    letterSpacing: 0.3,
                    whiteSpace: 'nowrap',
                  }}
                >
                  {item.text}
                </span>
              </div>
            );
          })}
        </div>
      )}

      {/* 5. Honest Review Strip: Left Pro + Right Con */}
      <div
        style={{
          width: 960,
          marginTop: 20,
          display: 'grid',
          gridTemplateColumns: '1fr 1fr',
          gap: 20,
        }}
      >
        {/* Left Card: Pro */}
        <div
          style={{
            borderRadius: 22,
            padding: '20px 24px',
            background: isEditorial
              ? '#FFFDF9'
              : isApple
                ? '#FFFFFF'
                : 'linear-gradient(145deg, rgba(12, 38, 28, 0.92) 0%, rgba(10, 16, 22, 0.96) 100%)',
            border: isEditorial
              ? '3px solid #1E2229'
              : isApple
                ? '1.5px solid rgba(15, 23, 42, 0.10)'
                : '2.5px solid rgba(74, 222, 128, 0.76)',
            boxShadow: isEditorial
              ? '6px 6px 0 #1E2229'
              : isApple
                ? '0 16px 40px rgba(15, 23, 42, 0.08)'
                : '0 14px 34px rgba(0, 0, 0, 0.52), 0 0 26px rgba(34, 197, 94, 0.24)',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
          }}
        >
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              color: isLight ? '#15803D' : '#4ADE80',
              fontSize: 25,
              fontWeight: 900,
              letterSpacing: 0.6,
            }}
          >
            <span>✅ 真实爽点</span>
          </div>
          <div
            style={{
              color: isEditorial ? '#1E2229' : isApple ? '#111827' : '#F8FAFC',
              fontSize: 30,
              fontWeight: 800,
              lineHeight: 1.38,
            }}
          >
            {showcase.pro}
          </div>
        </div>

        {/* Right Card: Con */}
        <div
          style={{
            borderRadius: 22,
            padding: '20px 24px',
            background: isEditorial
              ? '#FFFDF9'
              : isApple
                ? '#FFFFFF'
                : 'linear-gradient(145deg, rgba(44, 20, 18, 0.92) 0%, rgba(16, 12, 16, 0.96) 100%)',
            border: isEditorial
              ? '3px solid #1E2229'
              : isApple
                ? '1.5px solid rgba(15, 23, 42, 0.10)'
                : '2.5px solid rgba(251, 146, 60, 0.82)',
            boxShadow: isEditorial
              ? '6px 6px 0 #1E2229'
              : isApple
                ? '0 16px 40px rgba(15, 23, 42, 0.08)'
                : '0 14px 34px rgba(0, 0, 0, 0.52), 0 0 26px rgba(245, 158, 11, 0.24)',
            display: 'flex',
            flexDirection: 'column',
            gap: 10,
            transform: `scale(${conVisible ? interpolate(conPop, [0, 1], [0.76, 1]) : 0.76}) translateY(${conVisible ? interpolate(conPop, [0, 1], [26, 0]) : 26}px)`,
            opacity: conVisible ? Math.min(1, conPop * 1.4) : 0,
          }}
        >
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 8,
              color: isEditorial ? '#D9381E' : isApple ? '#EA580C' : '#FBBF24',
              fontSize: 25,
              fontWeight: 900,
              letterSpacing: 0.6,
            }}
          >
            <span>⚠️ 坦白槽点</span>
          </div>
          <div
            style={{
              color: isEditorial ? '#1E2229' : isApple ? '#111827' : '#F8FAFC',
              fontSize: 30,
              fontWeight: 800,
              lineHeight: 1.38,
            }}
          >
            {showcase.con}
          </div>
        </div>
      </div>
      <Sfx kind="ding" at={conStart} volume={0.38} />
    </div>
  );
};
