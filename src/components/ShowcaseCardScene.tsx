import React, { useContext } from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { SceneItem } from '../types';
import { FONT, MONO, useTheme } from './Theme';
import { BorderBeam, LightSweep, SceneCtx, SpotlightOverlay, resolveCue, useCue } from './fx';
import { Sfx } from './Sfx';
import { CARD_PRESETS, HIGHLIGHT_TONES, getCardVariant } from '../theme/presets';

const resolveImgSrc = (src: string) => (/^https?:\/\//i.test(src) ? src : staticFile(src));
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

  const variant = getCardVariant(theme.id);
  const p = CARD_PRESETS[variant];
  const sceneDuration = Math.max(1, duration || scene.durationInFrames || 150);
  const kenBurnsScale = interpolate(frame, [0, sceneDuration], [1.0, 1.07], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const totalCount = Math.max(0, showcase.totalCount ?? 0);
  const currentIndex = Math.max(1, showcase.currentIndex ?? 1);
  const starsText = /[★⭐]/.test(showcase.stars) ? showcase.stars.trim() : `★ ${showcase.stars.trim()}`;
  const highlights = (showcase.highlights ?? []).slice(0, 3);

  const conVisible = frame >= conStart;
  const conPop = conVisible ? spring({ frame: frame - conStart, fps, config: { damping: 12, stiffness: 210, mass: 0.65 } }) : 0;
  const danmaku = showcase.danmaku;
  const danmakuVisible = Boolean(danmaku && frame >= danmakuStart);
  const danmakuPop = danmakuVisible ? spring({ frame: frame - danmakuStart, fps, config: { damping: 11, stiffness: 240, mass: 0.58 } }) : 0;
  const showChrome = showcase.macosChrome !== false;
  const pulseGlow = 0.55 + Math.sin((frame / 75) * Math.PI * 2) * 0.25;

  return (
    <div style={{ position: 'absolute', top: 150, bottom: 430, left: 48, right: 48, paddingTop: 80, display: 'flex', flexDirection: 'column', alignItems: 'center', fontFamily: FONT }}>
      {/* 1. Top Row: Progress pill + segmented dots + replacement badge */}
      <div style={{ width: 960, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 16 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexShrink: 0 }}>
          <div style={{ fontFamily: MONO, fontSize: 28, fontWeight: 900, padding: '6px 18px', borderRadius: 999, letterSpacing: 1.5, whiteSpace: 'nowrap', ...p.indexPill }}>
            {showcase.indexLabel}
          </div>
          {totalCount > 0 && (
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              {Array.from({ length: totalCount }).map((_, idx) => {
                const step = idx + 1;
                const isCurrent = step === currentIndex;
                const isDone = step < currentIndex;
                return (
                  <div
                    key={idx}
                    style={{
                      width: isCurrent ? 34 : 14,
                      height: 12,
                      borderRadius: 999,
                      background: isCurrent ? p.dotActiveBg : isDone ? p.dotDoneBg : p.dotPendingBg,
                      boxShadow: isCurrent ? p.dotActiveShadow : 'none',
                    }}
                  />
                );
              })}
            </div>
          )}
        </div>

        <div style={{ display: 'inline-flex', alignItems: 'center', gap: 12, borderRadius: 999, padding: '7px 20px', maxWidth: 540, ...p.replacePill }}>
          <span style={{ color: p.replaceTextColor, fontSize: 25, fontWeight: 800, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {showcase.replaces}
          </span>
          {(showcase.priceBefore || showcase.priceAfter) && (
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
              {showcase.priceBefore && (
                <span style={{ color: p.mutedColor, fontSize: 23, fontWeight: 700, textDecoration: 'line-through', textDecorationThickness: 3, textDecorationColor: p.dangerColor }}>
                  {showcase.priceBefore}
                </span>
              )}
              {showcase.priceBefore && showcase.priceAfter && <span style={{ color: p.arrowColor, fontSize: 22, fontWeight: 900 }}>→</span>}
              {showcase.priceAfter && (
                <span style={{ color: p.greenColor, fontSize: 25, fontWeight: 900, textShadow: p.isLight ? 'none' : '0 0 14px rgba(74, 222, 128, 0.45)' }}>
                  {showcase.priceAfter}
                </span>
              )}
            </span>
          )}
        </div>
      </div>

      {/* 2. Project Title Row */}
      <div style={{ width: 960, marginTop: 18, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 18 }}>
        <div style={{ flex: 1, minWidth: 0, color: p.titleColor, fontSize: 64, fontWeight: 900, lineHeight: 1.08, letterSpacing: 0.5, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', textShadow: p.titleShadow }}>
          {showcase.name}
        </div>
        <div style={{ flexShrink: 0, display: 'inline-flex', alignItems: 'center', gap: 8, padding: '10px 24px', borderRadius: 999, fontSize: 32, fontWeight: 900, whiteSpace: 'nowrap', ...p.starPill }}>
          {starsText}
        </div>
      </div>

      {/* 3. Hero UI Showcase Card (960 x 490) + macOS 3-dot header + 2.5s sweep pulse */}
      <div style={{ position: 'relative', width: 960, height: showcase.seriesBanner ? 468 : 490, marginTop: 14, borderRadius: 24, overflow: 'hidden', flexShrink: 0, display: 'flex', flexDirection: 'column', ...p.heroFrameShowcase }}>
        {showChrome && (
          <div style={{ height: 34, flexShrink: 0, background: p.chromeBarBg, borderBottom: p.chromeBarBorder, display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0 16px', position: 'relative', zIndex: 12 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={{ width: 12, height: 12, borderRadius: '50%', background: '#FF5F56' }} />
              <span style={{ width: 12, height: 12, borderRadius: '50%', background: '#FFBD2E' }} />
              <span style={{ width: 12, height: 12, borderRadius: '50%', background: '#27C93F' }} />
            </div>
            <div style={{ fontFamily: MONO, fontSize: 18, fontWeight: 700, color: p.chromeTitleColor, letterSpacing: 0.4, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 680 }}>
              {showcase.windowTitle ?? `github.com / ${showcase.name}`}
            </div>
            <div style={{ width: 52 }} />
          </div>
        )}

        <div style={{ position: 'relative', flex: 1, width: '100%', overflow: 'hidden' }}>
          <Img src={resolveImgSrc(showcase.uiImage)} style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${kenBurnsScale})`, transformOrigin: 'center center' }} />
          <div style={{ position: 'absolute', inset: 0, background: p.isLight ? 'linear-gradient(180deg, rgba(0, 0, 0, 0) 70%, rgba(15, 23, 42, 0.18) 100%)' : 'linear-gradient(180deg, rgba(6, 8, 14, 0.08) 0%, rgba(6, 8, 14, 0) 45%, rgba(6, 8, 14, 0.84) 100%)', pointerEvents: 'none' }} />
          <LightSweep start={0} every={75} />
          <SpotlightOverlay color={theme.cyan} opacity={p.isLight ? 0.08 : 0.14 * pulseGlow} radius={380} />

          {!p.isLight && (
            <>
              <div style={{ position: 'absolute', top: 0, left: 32, right: 32, height: 3, borderRadius: 999, opacity: pulseGlow, background: 'linear-gradient(90deg, transparent 0%, rgba(56, 189, 248, 0.9) 35%, rgba(255, 230, 0, 0.9) 65%, transparent 100%)', boxShadow: '0 0 16px rgba(56, 189, 248, 0.7)', pointerEvents: 'none' }} />
              <BorderBeam color={theme.cyan} secondaryColor="#FFE600" borderRadius={24} strokeWidth={2.5} durationFrames={75} />
            </>
          )}

          {danmaku && danmakuVisible && (
            <div style={{ position: 'absolute', top: 20, right: 24, maxWidth: 640, display: 'inline-flex', alignItems: 'center', gap: 10, padding: '12px 24px', borderRadius: 999, ...p.danmakuPill, transform: `rotate(-2deg) scale(${interpolate(danmakuPop, [0, 1], [0.55, 1])}) translateY(${interpolate(danmakuPop, [0, 1], [-18, 0])}px)`, opacity: Math.min(1, danmakuPop * 1.4), zIndex: 10 }}>
              {danmaku.emoji && <span style={{ fontSize: 30, lineHeight: 1 }}>{danmaku.emoji}</span>}
              <span style={{ color: p.danmakuTextColor, fontSize: 28, fontWeight: 900, textShadow: p.isLight ? 'none' : '0 2px 8px rgba(0, 0, 0, 0.85)', letterSpacing: 0.4 }}>
                {danmaku.text}
              </span>
            </div>
          )}
        </div>
      </div>
      {danmaku && <Sfx kind="pop" at={danmakuStart} volume={0.42} />}

      {/* 3.5 Optional Series Banner */}
      {showcase.seriesBanner && (
        <div style={{ width: 960, marginTop: 12, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 14, background: 'linear-gradient(90deg, rgba(255, 230, 0, 0.16) 0%, rgba(15, 23, 42, 0.92) 42%, rgba(255, 46, 76, 0.16) 100%)', border: '2px solid rgba(255, 230, 0, 0.55)', borderRadius: 16, padding: '10px 20px', boxShadow: '0 10px 24px rgba(0, 0, 0, 0.45)' }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 8, background: '#FFE600', color: '#090D16', fontSize: 24, fontWeight: 900, padding: '4px 16px', borderRadius: 999, whiteSpace: 'nowrap', flexShrink: 0 }}>
            {starsText}
          </div>
          <div style={{ flex: 1, minWidth: 0, color: '#F8FAFC', fontSize: 24, fontWeight: 800, letterSpacing: 0.6, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', textAlign: 'right' }}>
            {showcase.seriesBanner}
          </div>
        </div>
      )}

      {/* 4. Highlight Chips Row */}
      {highlights.length > 0 && (
        <div style={{ width: 960, marginTop: showcase.seriesBanner ? 12 : 20, display: 'flex', alignItems: 'center', justifyContent: 'center', flexWrap: 'wrap', gap: 14 }}>
          {highlights.map((item, idx) => {
            const start = resolveCue(words, fps, item.at, [6, 18, 30][idx] ?? 6 + idx * 12);
            const visible = frame >= start;
            const pop = visible ? spring({ frame: frame - start, fps, config: { damping: 11, stiffness: 220, mass: 0.62 } }) : 0;
            const toneKey = item.tone ?? DEFAULT_HIGHLIGHT_ORDER[idx % DEFAULT_HIGHLIGHT_ORDER.length];
            const pal = HIGHLIGHT_TONES[toneKey];
            const dotColor = variant === 'editorial' ? pal.editorialDot : variant === 'apple' ? pal.appleDot : pal.color;
            const chipThemeStyle = p.isLight
              ? p.chipBase
              : { background: pal.bg, border: `2px solid ${pal.border}`, boxShadow: `0 8px 22px rgba(0, 0, 0, 0.42), 0 0 18px ${pal.glow}` };

            return (
              <div key={idx} style={{ display: 'inline-flex', alignItems: 'center', gap: 10, padding: '11px 22px', borderRadius: 999, ...chipThemeStyle, transform: `scale(${visible ? interpolate(pop, [0, 1], [0.6, 1]) : 0.6}) translateY(${visible ? interpolate(pop, [0, 1], [20, 0]) : 20}px)`, opacity: visible ? Math.min(1, pop * 1.4) : 0 }}>
                <span style={{ width: 10, height: 10, borderRadius: '50%', background: dotColor, boxShadow: p.isLight ? 'none' : `0 0 10px ${dotColor}`, flexShrink: 0 }} />
                <span style={{ color: p.chipTextColor, fontSize: 27, fontWeight: 800, letterSpacing: 0.3, whiteSpace: 'nowrap' }}>{item.text}</span>
              </div>
            );
          })}
        </div>
      )}

      {/* 5. Honest Review Strip: Left Pro + Right Con */}
      <div style={{ width: 960, marginTop: showcase.seriesBanner ? 12 : 20, display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 18 }}>
        <div style={{ borderRadius: 22, padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: 10, ...p.proCard }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 8, color: p.greenColor, fontSize: 25, fontWeight: 900, letterSpacing: 0.6 }}>✅ 真实爽点</div>
          <div style={{ color: p.chipTextColor, fontSize: 30, fontWeight: 800, lineHeight: 1.38 }}>{showcase.pro}</div>
        </div>
        <div style={{ borderRadius: 22, padding: '20px 24px', display: 'flex', flexDirection: 'column', gap: 10, ...p.conCard, transform: `scale(${conVisible ? interpolate(conPop, [0, 1], [0.76, 1]) : 0.76}) translateY(${conVisible ? interpolate(conPop, [0, 1], [26, 0]) : 26}px)`, opacity: conVisible ? Math.min(1, conPop * 1.4) : 0 }}>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 8, color: p.conTitleColor, fontSize: 25, fontWeight: 900, letterSpacing: 0.6 }}>⚠️ 坦白槽点</div>
          <div style={{ color: p.chipTextColor, fontSize: 30, fontWeight: 800, lineHeight: 1.38 }}>{showcase.con}</div>
        </div>
      </div>
      <Sfx kind="ding" at={conStart} volume={0.38} />
    </div>
  );
};
