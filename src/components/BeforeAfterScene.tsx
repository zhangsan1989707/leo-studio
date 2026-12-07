import React, { useContext } from 'react';
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { SceneItem } from '../types';
import { FONT, MONO, useTheme } from './Theme';
import { BorderBeam, SceneCtx, useCue } from './fx';
import { Sfx } from './Sfx';
import { CARD_PRESETS, getCardVariant } from '../theme/presets';

const resolveImgSrc = (src: string) => (/^https?:\/\//i.test(src) ? src : staticFile(src));

export const BeforeAfterScene: React.FC<{ scene: SceneItem }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { duration } = useContext(SceneCtx);
  const theme = useTheme();
  const ba = scene.visual.beforeAfter;
  const revealFrame = useCue(ba?.revealAt, 38);
  if (!ba) return null;

  const p = CARD_PRESETS[getCardVariant(theme.id)];
  const sceneDuration = Math.max(1, duration || scene.durationInFrames || 150);
  const kenBurnsScale = interpolate(frame, [0, sceneDuration], [1.0, 1.06], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const sweepProgress = spring({ frame: Math.max(0, frame - revealFrame), fps, config: { damping: 14, stiffness: 108, mass: 0.9 } });
  const splitPct = interpolate(sweepProgress, [0, 1], [78, 16]);
  const afterChipsPop = spring({ frame: Math.max(0, frame - (revealFrame + 6)), fps, config: { damping: 12, stiffness: 200, mass: 0.7 } });
  const statPop = spring({ frame: Math.max(0, frame - (revealFrame + 4)), fps, config: { damping: 12, stiffness: 210, mass: 0.65 } });

  const beforePoints = (ba.beforePoints ?? []).slice(0, 4);
  const afterPoints = (ba.afterPoints ?? []).slice(0, 3);
  const hasStats = Boolean(ba.beforeStat || ba.afterStat);

  return (
    <div style={{ position: 'absolute', top: 150, bottom: 430, left: 48, right: 48, paddingTop: 80, display: 'flex', flexDirection: 'column', alignItems: 'center', fontFamily: FONT }}>
      {/* 1. Top Row: Optional Badge Pill + Bold Hook Title */}
      <div style={{ width: 960, display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 12 }}>
        {ba.badge && (
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 8, padding: '7px 22px', borderRadius: 999, fontSize: 25, fontWeight: 900, letterSpacing: 1, ...p.badgePill }}>
            {ba.badge}
          </div>
        )}
        <div style={{ width: '100%', color: p.titleColor, fontSize: 58, fontWeight: 900, lineHeight: 1.15, letterSpacing: 0.5, textShadow: p.titleShadow, display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
          {ba.title}
        </div>
      </div>

      {/* 2. Center Hero Curtain Frame */}
      <div style={{ position: 'relative', width: 960, height: ba.macosChrome ? 580 : 640, marginTop: 18, borderRadius: 24, overflow: 'hidden', flexShrink: 0, display: 'flex', flexDirection: 'column', ...p.heroFrameBeforeAfter }}>
        {ba.macosChrome && (
          <div style={{ height: 44, flexShrink: 0, background: p.chromeBarBg, borderBottom: p.chromeBarBorder, display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0 20px', position: 'relative', zIndex: 20 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span style={{ width: 14, height: 14, borderRadius: '50%', background: '#FF5F56', boxShadow: '0 0 8px rgba(255,95,86,0.6)' }} />
              <span style={{ width: 14, height: 14, borderRadius: '50%', background: '#FFBD2E', boxShadow: '0 0 8px rgba(255,189,46,0.6)' }} />
              <span style={{ width: 14, height: 14, borderRadius: '50%', background: '#27C93F', boxShadow: '0 0 8px rgba(39,201,63,0.6)' }} />
            </div>
            <div style={{ fontFamily: MONO, fontSize: 20, fontWeight: 700, color: p.chromeTitleColor, letterSpacing: 0.6, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 680 }}>
              {ba.windowTitle ?? 'screenpipe/screenpipe — macOS / Windows / Linux'}
            </div>
            <div style={{ width: 62 }} />
          </div>
        )}

        <div style={{ position: 'relative', flex: 1, width: '100%', overflow: 'hidden' }}>
          {/* Bottom Layer: AFTER */}
          <AbsoluteFill>
            <Img src={resolveImgSrc(ba.afterImage)} style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${kenBurnsScale})`, transformOrigin: 'center center' }} />
            <div style={{ position: 'absolute', inset: 0, background: p.isLight ? 'linear-gradient(180deg, rgba(15, 23, 42, 0.14) 0%, rgba(15, 23, 42, 0) 30%, rgba(15, 23, 42, 0.22) 100%)' : 'linear-gradient(180deg, rgba(6, 10, 16, 0.36) 0%, rgba(6, 10, 16, 0) 32%, rgba(6, 10, 16, 0.16) 65%, rgba(6, 10, 16, 0.84) 100%)', pointerEvents: 'none' }} />
            <div style={{ position: 'absolute', top: 22, right: 24, display: 'inline-flex', alignItems: 'center', gap: 8, padding: '10px 24px', borderRadius: 999, fontSize: 28, fontWeight: 900, zIndex: 4, ...p.afterPill }}>
              {ba.afterLabel}
            </div>
            {afterPoints.length > 0 && (
              <div style={{ position: 'absolute', bottom: 24, right: 24, left: 190, display: 'flex', flexWrap: 'wrap', justifyContent: 'flex-end', gap: 12, zIndex: 4, opacity: frame >= revealFrame ? Math.min(1, afterChipsPop * 1.35) : 0, transform: `translateY(${interpolate(afterChipsPop, [0, 1], [18, 0])}px)` }}>
                {afterPoints.map((pt, idx) => (
                  <div key={idx} style={{ padding: '10px 20px', borderRadius: 999, color: p.afterChipColor, fontSize: 26, fontWeight: 800, whiteSpace: 'nowrap', ...p.afterChip }}>
                    {pt}
                  </div>
                ))}
              </div>
            )}
          </AbsoluteFill>

          {/* Top Layer: BEFORE */}
          <AbsoluteFill style={{ clipPath: `inset(0 ${100 - splitPct}% 0 0)`, zIndex: 6 }}>
            {ba.beforeImage ? (
              <>
                <Img src={resolveImgSrc(ba.beforeImage)} style={{ width: '100%', height: '100%', objectFit: 'cover', filter: 'saturate(0.45) brightness(0.42) contrast(1.12)' }} />
                <div style={{ position: 'absolute', inset: 0, background: 'linear-gradient(135deg, rgba(127, 29, 29, 0.44) 0%, rgba(26, 13, 16, 0.62) 100%)' }} />
              </>
            ) : (
              <div style={{ position: 'absolute', inset: 0, background: p.beforeEmptyBg }}>
                <svg width="960" height="640" viewBox="0 0 960 640" style={{ position: 'absolute', inset: 0, opacity: p.isLight ? 0.14 : 0.2 }}>
                  <defs>
                    <pattern id="beforeWarnGrid" width="48" height="48" patternUnits="userSpaceOnUse">
                      <path d="M 48 0 L 0 0 0 48" fill="none" stroke={p.beforeGridStroke} strokeWidth="1" />
                      <path d="M 0 48 L 48 0" fill="none" stroke={p.beforeGridDiagStroke} strokeWidth="1" />
                    </pattern>
                  </defs>
                  <rect width="960" height="640" fill="url(#beforeWarnGrid)" />
                </svg>
                <div style={{ position: 'absolute', top: 112, left: 36, display: 'flex', alignItems: 'center', gap: 16 }}>
                  <div style={{ width: 68, height: 68, borderRadius: 18, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 36, ...p.beforeLockCard }}>🔒</div>
                  <div style={{ color: p.isLight ? p.dangerColor : '#FCA5A5', fontSize: 28, fontWeight: 900, letterSpacing: 1 }}>传统收费方案痛点</div>
                </div>
              </div>
            )}

            {beforePoints.length > 0 && (
              <div style={{ position: 'absolute', top: ba.beforeImage ? 106 : 206, left: 34, width: 610, display: 'flex', flexDirection: 'column', gap: 16 }}>
                {beforePoints.map((pt, idx) => {
                  const useLightCard = p.isLight && !ba.beforeImage;
                  const cardStyle = useLightCard
                    ? p.beforePointLight
                    : { background: 'rgba(30, 12, 16, 0.90)', border: '2.5px solid rgba(251, 113, 133, 0.8)', boxShadow: '0 10px 24px rgba(0, 0, 0, 0.52), 0 0 18px rgba(239, 68, 68, 0.22)' };
                  return (
                    <div key={idx} style={{ display: 'flex', alignItems: 'center', gap: 14, padding: '16px 22px', borderRadius: 16, ...cardStyle }}>
                      <span style={{ fontSize: 28, lineHeight: 1, flexShrink: 0 }}>⚠️</span>
                      <span style={{ color: useLightCard ? p.beforePointLightColor : '#FFE4E6', fontSize: 30, fontWeight: 900, lineHeight: 1.25 }}>{pt}</span>
                    </div>
                  );
                })}
              </div>
            )}

            <div style={{ position: 'absolute', top: 22, left: 24, display: 'inline-flex', alignItems: 'center', gap: 8, padding: '10px 24px', borderRadius: 999, fontSize: 28, fontWeight: 900, ...p.beforePill }}>
              {ba.beforeLabel}
            </div>
          </AbsoluteFill>

          {/* Curtain Handle */}
          <div style={{ position: 'absolute', top: 0, bottom: 0, left: `${splitPct}%`, width: 5, transform: 'translateX(-50%)', background: p.handleColor, boxShadow: p.handleLineShadow, zIndex: 12, pointerEvents: 'none' }}>
            <div style={{ position: 'absolute', top: '50%', left: '50%', transform: 'translate(-50%, -50%)', width: 66, height: 66, borderRadius: '50%', background: p.handleColor, border: p.handleBorder, color: p.handleText, fontSize: 22, fontWeight: 900, display: 'flex', alignItems: 'center', justifyContent: 'center', letterSpacing: 1, boxShadow: p.handleKnobShadow, whiteSpace: 'nowrap' }}>
              ◀ ▶
            </div>
          </div>

          {!p.isLight && <BorderBeam color={theme.accent} secondaryColor="#38BDF8" borderRadius={24} strokeWidth={2.5} durationFrames={105} />}
        </div>
      </div>
      <Sfx kind="whoosh" at={revealFrame} volume={0.55} />

      {/* 2.5 Optional Stars + Series Banner */}
      {(ba.starsBadge || ba.seriesBanner) && (
        <div style={{ width: 960, marginTop: 14, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 14, background: 'linear-gradient(90deg, rgba(255, 230, 0, 0.16) 0%, rgba(15, 23, 42, 0.92) 42%, rgba(255, 46, 76, 0.16) 100%)', border: '2px solid rgba(255, 230, 0, 0.55)', borderRadius: 16, padding: '10px 20px', boxShadow: '0 10px 24px rgba(0, 0, 0, 0.45)' }}>
          {ba.starsBadge && (
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 8, background: '#FFE600', color: '#090D16', fontSize: 24, fontWeight: 900, padding: '4px 16px', borderRadius: 999, whiteSpace: 'nowrap', flexShrink: 0 }}>
              {ba.starsBadge}
            </div>
          )}
          {ba.seriesBanner && (
            <div style={{ flex: 1, minWidth: 0, color: '#F8FAFC', fontSize: 24, fontWeight: 800, letterSpacing: 0.6, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', textAlign: 'right' }}>
              {ba.seriesBanner}
            </div>
          )}
        </div>
      )}

      {/* 3. Bottom Impact Strip */}
      {hasStats && (
        <div style={{ width: 960, marginTop: ba.seriesBanner ? 14 : 22, padding: '18px 28px', borderRadius: 20, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 24, boxSizing: 'border-box', ...p.statStrip }}>
          {ba.beforeStat && (
            <div style={{ color: p.dangerColor, fontSize: 30, fontWeight: 800, textDecoration: 'line-through', textDecorationThickness: 3.5, textDecorationColor: p.dangerLineColor, whiteSpace: 'nowrap' }}>
              {ba.beforeStat}
            </div>
          )}
          {ba.beforeStat && ba.afterStat && <div style={{ color: p.arrowColor, fontSize: 32, fontWeight: 900, flexShrink: 0 }}>→</div>}
          {ba.afterStat && (
            <div style={{ color: p.afterStatColor, fontSize: 33, fontWeight: 900, textShadow: p.isLight ? 'none' : '0 0 20px rgba(74, 222, 128, 0.45)', whiteSpace: 'nowrap', transform: `scale(${frame >= revealFrame ? interpolate(statPop, [0, 1], [0.85, 1]) : 0.92})`, opacity: frame >= revealFrame ? Math.min(1, 0.35 + statPop * 0.65) : p.isLight ? 0.65 : 0.45 }}>
              {ba.afterStat}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
