import React, { useContext } from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { SceneItem, SceneVisual, CueText } from '../types';
import { FONT, MONO, SERIF_FONT, STROKE, toneColor, useCinematicPreset, useTheme } from './Theme';
import {
  BorderBeam,
  CountUp,
  FocusSpotlight,
  GsapReveal,
  Kicker,
  LightSweep,
  LottieBadge,
  Marker,
  MaskReveal,
  Pop,
  SceneCtx,
  Slam,
  SpotlightOverlay,
  Sticker,
  TitleReveal,
  gsapEase,
  resolveCue,
  useCue,
} from './fx';
import { Sfx } from './Sfx';
import { DiagramScene } from './DiagramScene';
import { CollageScene } from './CollageScene';
import { ShowcaseCardScene } from './ShowcaseCardScene';
import { BeforeAfterScene } from './BeforeAfterScene';
import { VideoScene } from './VideoScene';
import { PsychScene } from './PsychScene';
import { CurveScene } from './CurveScene';
import { HexMapScene } from './HexMapScene';
import { DramaStageScene } from './DramaStageScene';
import { adaptLegacyScene } from './legacyAdapter';

const shakeOf = (frame: number, start: number, strength = 16, n = 12) => {
  const t = frame - start;
  if (t < 0 || t > n) return { x: 0, y: 0 };
  const d = 1 - t / n;
  return { x: Math.sin(t * 2.7) * strength * d, y: Math.cos(t * 3.3) * strength * 0.7 * d };
};

const resolveAsset = (s: string) => (/^https?:\/\//i.test(s) ? s : staticFile(s));

const Box: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => {
  const { width, height } = useVideoConfig();
  const isLandscape = width > height;
  return (
    <div style={{ position: 'absolute', top: isLandscape ? 105 : 240, left: isLandscape ? 120 : 56, right: isLandscape ? 120 : 56, height: isLandscape ? 775 : 1000, fontFamily: FONT, display: 'flex', flexDirection: 'column', ...style }}>
      {children}
    </div>
  );
};

const Header: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const titleStart = useCue(v.titleAt, 4);
  return (
    <div style={{ marginBottom: 34 }}>
      {v.kicker && <Kicker text={v.kicker} start={0} />}
      {v.title && (
        <div style={{ marginTop: 22 }}>
          <TitleReveal text={v.title} start={titleStart} size={70} />
        </div>
      )}
    </div>
  );
};

const StickerLayer: React.FC<{ v: SceneVisual; fallback: number; style?: React.CSSProperties }> = ({ v, fallback, style }) => {
  const at = useCue(v.sticker?.at, fallback);
  if (!v.sticker) return null;
  return (
    <>
      <Sticker start={at} emoji={v.sticker.emoji} text={v.sticker.text} style={{ right: -10, top: -40, ...style }} />
      <Sfx kind="pop" at={at} volume={0.55} />
    </>
  );
};

/* ============ 1. HOOK ============ */
const HookLine: React.FC<{ line: CueText; start: number }> = ({ line, start }) => {
  const th = useTheme();
  return (
    <>
      <Slam start={start} style={{ textAlign: 'center' }}>
        <span
          style={{
            fontFamily: th.serifTitle ? SERIF_FONT : FONT,
            fontSize: line.tone === 'yellow' || line.tone === 'red' ? 114 : 92,
            fontWeight: 900,
            lineHeight: 1.15,
            color: toneColor(line.tone ?? 'white', th),
            ...(th.isLight ? {} : STROKE(10, th.captionStroke)),
            textShadow: th.isLight ? '0 8px 24px rgba(0,0,0,0.08)' : '0 12px 30px rgba(0,0,0,0.8)',
          }}
        >
          {line.text}
        </span>
      </Slam>
      <Sfx kind="hit" at={start} volume={0.6} />
    </>
  );
};

const HookScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const isTechDocu = useCinematicPreset() === 'tech_docu';
  const lines = v.lines ?? [];
  const starts = lines.map((l, i) => (i === 0 ? 0 : resolveCue(words, fps, l.at, 2 + i * 16)));
  const statStart = resolveCue(words, fps, v.stat?.at, 2 + lines.length * 16);
  const eStart = resolveCue(words, fps, v.explain?.at, Math.max(24, Math.round(duration * 0.45)));
  let sx = 0;
  let sy = 0;
  if (!isTechDocu) {
    [...starts, statStart].forEach((s) => {
      const k = shakeOf(frame, s);
      sx += k.x;
      sy += k.y;
    });
  }
  const bgScale = interpolate(frame, [0, Math.max(30, duration)], [1.03, 1.11], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const bgSrc = v.bgImage ? resolveAsset(v.bgImage) : null;

  if (isTechDocu) {
    return (
      <>
        {bgSrc && (
          <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none' }}>
            <Img src={bgSrc} style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${bgScale})`, opacity: 0.24, filter: 'saturate(0.9) contrast(1.06)' }} />
            <div style={{ position: 'absolute', inset: 0, background: 'linear-gradient(180deg, rgba(7,11,20,0.82) 0%, rgba(7,11,20,0.58) 48%, rgba(7,11,20,0.94) 100%)' }} />
          </div>
        )}
        <Box style={{ top: 205, height: 1120, justifyContent: 'center', alignItems: 'flex-start', gap: 28 }}>
          {v.kicker && (
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 12 }}>
              <div style={{ width: 24, height: 2, background: th.accent }} />
              <span style={{ color: '#E8C96D', fontSize: 24, fontWeight: 700, letterSpacing: 3 }}>{v.kicker}</span>
            </div>
          )}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14, width: '100%' }}>
            {lines.map((l, i) => (
              <MaskReveal key={i} start={starts[i]} durationFrames={15} direction="up">
                <div style={{ fontFamily: FONT, fontSize: l.tone === 'yellow' ? 76 : 64, fontWeight: l.tone === 'yellow' || i === 0 ? 900 : 700, lineHeight: 1.22, color: l.tone === 'yellow' ? '#E8C96D' : l.tone === 'red' ? '#F87171' : '#F8FAFC' }}>
                  {l.text}
                </div>
              </MaskReveal>
            ))}
          </div>
          {v.stat && frame >= statStart && (
            <MaskReveal start={statStart} durationFrames={16} direction="up" style={{ width: '100%', marginTop: 12 }}>
              <div style={{ background: 'rgba(13, 20, 36, 0.88)', border: '1px solid rgba(212, 175, 55, 0.28)', borderLeft: `4px solid ${th.accent}`, borderRadius: 18, padding: '32px 38px', boxShadow: th.cardShadow }}>
                <CountUp start={statStart} value={v.stat.value} decimals={v.stat.decimals} prefix={v.stat.prefix} suffix={v.stat.suffix} style={{ fontSize: 126, fontWeight: 900, lineHeight: 1.05, color: '#E8C96D' }} />
                <div style={{ fontSize: 32, fontWeight: 700, color: '#CBD5E1', marginTop: 12, letterSpacing: 0.8 }}>{v.stat.label}</div>
              </div>
            </MaskReveal>
          )}
          {v.explain && frame >= eStart && (
            <MaskReveal start={eStart} durationFrames={14} direction="up" style={{ width: '100%', marginTop: 6 }}>
              <div style={{ background: 'rgba(13, 20, 36, 0.84)', border: '1px solid rgba(255, 255, 255, 0.08)', borderLeft: `3px solid ${th.accent}`, borderRadius: 14, padding: '18px 24px', color: '#E2E8F0', fontSize: 32, fontWeight: 700, lineHeight: 1.45 }}>
                {v.explain.text}
              </div>
            </MaskReveal>
          )}
        </Box>
      </>
    );
  }

  return (
    <>
      {bgSrc && (
        <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none' }}>
          <Img src={bgSrc} style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${bgScale})`, opacity: th.isLight ? 0.22 : 0.30, filter: 'saturate(1.15)' }} />
          <div style={{ position: 'absolute', inset: 0, background: th.isLight ? `radial-gradient(circle at center, rgba(245,245,247,0.45) 0%, ${th.bg} 82%)` : `radial-gradient(circle at center, rgba(10,10,11,0.35) 0%, ${th.bg} 85%)` }} />
        </div>
      )}
      <Box style={{ justifyContent: 'center', alignItems: 'center', transform: `translate(${sx}px, ${sy}px)` }}>
        {v.kicker && (
          <div style={{ position: 'absolute', top: 10, left: 0 }}>
            <Kicker text={v.kicker} />
          </div>
        )}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18, alignItems: 'center' }}>
          {lines.map((l, i) => (
            <HookLine key={i} line={l} start={starts[i]} />
          ))}
        </div>
        {v.stat && frame >= statStart && (
          <Pop start={statStart} style={{ marginTop: 40, textAlign: 'center' }}>
            <div style={{ position: 'relative', background: th.accent, color: th.accentText, padding: '18px 46px 24px', borderRadius: th.radius, transform: th.skewKicker ? 'rotate(-2deg)' : 'none', boxShadow: `0 20px 60px ${th.accentGlow}`, overflow: 'hidden' }}>
              <CountUp start={statStart} value={v.stat.value} decimals={v.stat.decimals} prefix={v.stat.prefix} suffix={v.stat.suffix} style={{ fontSize: 146, fontWeight: 900, lineHeight: 1 }} />
              <div style={{ fontSize: 38, fontWeight: 900, marginTop: 6 }}>{v.stat.label}</div>
              <LightSweep start={statStart + 10} every={60} />
            </div>
            <Sfx kind="hit" at={statStart} volume={0.7} />
          </Pop>
        )}
        <StickerLayer v={v} fallback={30} style={{ top: 60 }} />
      </Box>
    </>
  );
};

/* ============ 2. CODE ============ */
const CodeScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const lines = v.code ?? [];
  let remain = Math.max(0, (frame - 8) * 1.65);
  const eStart = useCue(v.explain?.at, 90);

  return (
    <Box>
      <Header v={v} />
      <Pop start={4} from="up">
        <div style={{ position: 'relative', background: 'linear-gradient(155deg, rgba(16, 20, 32, 0.96) 0%, rgba(9, 11, 18, 0.98) 100%)', border: `2.5px solid ${th.isLight ? 'rgba(0,0,0,0.16)' : 'rgba(255,255,255,0.14)'}`, borderRadius: th.radius, overflow: 'hidden', boxShadow: `0 24px 60px rgba(0,0,0,0.62), 0 0 36px ${th.accentGlow}` }}>
          <div style={{ position: 'absolute', top: 0, left: 36, right: 36, height: 2.5, background: `linear-gradient(90deg, transparent, ${th.accent}, transparent)`, opacity: 0.9, zIndex: 2 }} />
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '16px 24px', background: 'rgba(255, 255, 255, 0.04)', borderBottom: '1px solid rgba(255, 255, 255, 0.08)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              {['#FF5F57', '#FEBC2E', '#28C840'].map((c) => (
                <div key={c} style={{ width: 17, height: 17, borderRadius: '50%', background: c, boxShadow: `0 0 8px ${c}88` }} />
              ))}
              <span style={{ marginLeft: 14, color: '#CBD5E1', fontFamily: MONO, fontSize: 25, fontWeight: 700 }}>{v.file ?? 'terminal'}</span>
            </div>
            <div style={{ padding: '4px 14px', borderRadius: 999, background: 'rgba(74, 222, 128, 0.14)', border: '1.5px solid rgba(74, 222, 128, 0.5)', color: '#4ADE80', fontFamily: MONO, fontSize: 20, fontWeight: 900 }}>● LIVE</div>
          </div>
          <div style={{ position: 'relative', padding: '22px 24px 26px', fontFamily: MONO, fontSize: 31, lineHeight: 1.62, minHeight: 310 }}>
            {lines.map((ln, i) => {
              const show = Math.max(0, Math.min(ln.length, Math.floor(remain)));
              const isTyping = remain > 0 && remain < ln.length;
              const hasStarted = remain > 0;
              remain -= ln.length + 4;
              const trimmed = ln.trim();
              const isComment = trimmed.startsWith('#') || trimmed.startsWith('//');
              const isCmd = /^(?:\$|git |npx |npm |pip |curl |docker )/.test(trimmed);
              const lineColor = isComment ? '#64748B' : isCmd ? '#38BDF8' : ln.includes('=') ? th.accent : '#F1F5F9';
              return (
                <div key={i} style={{ display: 'flex', alignItems: 'flex-start', gap: 18, padding: '4px 12px', borderRadius: 10, background: isTyping ? 'rgba(255, 255, 255, 0.06)' : 'transparent', borderLeft: isTyping ? `4px solid ${th.accent}` : '4px solid transparent', minHeight: 50, opacity: hasStarted ? 1 : 0.18 }}>
                  <span style={{ color: isTyping ? th.accent : '#475569', fontSize: 24, fontWeight: 700, width: 34, textAlign: 'right', flexShrink: 0, userSelect: 'none', paddingTop: 4 }}>{i + 1}</span>
                  <div style={{ color: lineColor, whiteSpace: 'pre-wrap', flex: 1, wordBreak: 'break-word' }}>
                    {ln.slice(0, show)}
                    {isTyping && Math.floor(frame / 7) % 2 === 0 && (
                      <span style={{ display: 'inline-block', width: 14, height: 34, verticalAlign: 'middle', marginLeft: 3, background: th.accent, boxShadow: `0 0 12px ${th.accent}` }} />
                    )}
                  </div>
                </div>
              );
            })}
          </div>
          <SpotlightOverlay color={th.accent} opacity={0.14} radius={440} />
          <BorderBeam color={th.accent} borderRadius={th.radius} strokeWidth={3.5} durationFrames={90} />
        </div>
      </Pop>
      {v.explain && frame >= eStart && (
        <Pop start={eStart} from="up" style={{ marginTop: 34 }}>
          <div style={{ background: th.accent, color: th.accentText, borderRadius: th.radius, padding: '24px 30px', fontSize: 42, fontWeight: 900, lineHeight: 1.4, position: 'relative', overflow: 'hidden', boxShadow: `0 16px 40px ${th.accentGlow}` }}>
            💡 {v.explain.text}
            <LightSweep start={eStart + 6} every={70} />
          </div>
          <Sfx kind="ding" at={eStart} volume={0.5} />
        </Pop>
      )}
      <StickerLayer v={v} fallback={eStart} style={{ top: 120 }} />
    </Box>
  );
};

/* ============ 3. MEDIA ============ */
const sampleCameraKeyframes = (
  keyframes: Array<{ t: number; scale: number; focusX: number; focusY: number }>,
  prog: number
) => {
  const sorted = [...keyframes].sort((a, b) => a.t - b.t);
  if (sorted.length === 1) return sorted[0];
  if (prog <= sorted[0].t) return sorted[0];
  const last = sorted[sorted.length - 1];
  if (prog >= last.t) return last;
  for (let i = 0; i < sorted.length - 1; i++) {
    const a = sorted[i];
    const b = sorted[i + 1];
    if (prog >= a.t && prog <= b.t) {
      const span = Math.max(0.0001, b.t - a.t);
      const local = gsapEase('power2.inOut', (prog - a.t) / span);
      return {
        t: prog,
        scale: a.scale + (b.scale - a.scale) * local,
        focusX: a.focusX + (b.focusX - a.focusX) * local,
        focusY: a.focusY + (b.focusY - a.focusY) * local,
      };
    }
  }
  return last;
};

const MediaScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v, duration }) => {
  const frame = useCurrentFrame();
  const { fps, width: vw, height: vh } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const isTechDocu = useCinematicPreset() === 'tech_docu';
  const m = v.media;
  const focusStart = useCue(m?.spotlight?.at, Math.max(14, Math.round(duration * 0.25)));
  const eStart = useCue(v.explain?.at, Math.max(22, Math.round(duration * 0.38)));
  const titleStart = useCue(v.titleAt, 2);
  if (!m) return null;

  const isLandscape = vw > vh;
  const imgSrc = resolveAsset(m.src);
  const prog = interpolate(frame, [0, Math.max(30, duration)], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  if (isTechDocu) {
    const hasStatBar = Boolean(v.stat);
    const statStart = resolveCue(words, fps, v.stat?.at, 8);
    const ruleW = interpolate(frame, [0, 14], [0, 100], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
    const docuBoxHeight = isLandscape ? 490 : hasStatBar ? 700 : ({ '16:9': 830, '4:3': 860, '1:1': 900 } as const)[m.aspect ?? '16:9'];
    let docuTransform = `scale(${1 + prog * 0.04})`;
    if (m.cameraKeyframes && m.cameraKeyframes.length > 0) {
      const kf = sampleCameraKeyframes(m.cameraKeyframes, prog);
      const safeScale = Math.max(1, kf.scale);
      const maxTx = Math.max(0, 50 - 50 / safeScale);
      const maxTy = Math.max(0, 50 - 50 / safeScale);
      const tx = Math.max(-maxTx, Math.min(maxTx, 50 - kf.focusX));
      const ty = Math.max(-maxTy, Math.min(maxTy, 50 - kf.focusY));
      docuTransform = `scale(${safeScale.toFixed(4)}) translate(${tx.toFixed(2)}%, ${ty.toFixed(2)}%)`;
    } else if (m.zoom === false) {
      docuTransform = 'scale(1)';
    } else if (m.pan === 'zoom-out') {
      docuTransform = `scale(${(1.10 - prog * 0.08).toFixed(4)})`;
    }
    const spotColor = m.spotlight?.tone ? toneColor(m.spotlight.tone, th) : th.accent;
    const callouts = m.callouts ?? [];

    return (
      <Box style={{ top: isLandscape ? 92 : 156, left: isLandscape ? 110 : 44, right: isLandscape ? 110 : 44, height: isLandscape ? 820 : 1230 }}>
        {(v.kicker || v.title) && (
          <div style={{ marginBottom: 18 }}>
            {v.kicker && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 10 }}>
                <div style={{ width: 22, height: 2, background: th.accent, flexShrink: 0 }} />
                <span style={{ color: '#E8C96D', fontSize: 23, fontWeight: 700, letterSpacing: 2.5, whiteSpace: 'nowrap' }}>{v.kicker}</span>
                <div style={{ flex: 1, height: 1, background: 'rgba(212, 175, 55, 0.22)', overflow: 'hidden' }}>
                  <div style={{ width: `${ruleW}%`, height: '100%', background: 'linear-gradient(90deg, #D4AF37, transparent)' }} />
                </div>
              </div>
            )}
            {v.title && (
              <MaskReveal start={titleStart} durationFrames={14} direction="up">
                <div style={{ fontFamily: FONT, fontSize: isLandscape ? 46 : 52, fontWeight: 900, lineHeight: 1.2, color: '#F8FAFC', letterSpacing: 0.5 }}>
                  {v.title}
                </div>
              </MaskReveal>
            )}
          </div>
        )}

        <MaskReveal start={0} durationFrames={m.maskReveal === false ? 1 : 14} direction="up">
          <div style={{ position: 'relative', height: docuBoxHeight, borderRadius: 20, border: '1px solid rgba(212, 175, 55, 0.28)', background: 'linear-gradient(180deg, #0C1324 0%, #070C18 100%)', overflow: 'hidden', boxShadow: '0 28px 72px rgba(0, 0, 0, 0.72), 0 0 36px rgba(212, 175, 55, 0.06)' }}>
            <Img
              src={imgSrc}
              style={{
                width: '100%',
                height: '100%',
                objectFit: m.fit ?? 'contain',
                transformOrigin: 'center center',
                transform: docuTransform,
              }}
            />
            {m.spotlight && (
              <FocusSpotlight
                x={m.spotlight.x}
                y={m.spotlight.y}
                size={m.spotlight.size}
                width={m.spotlight.width}
                height={m.spotlight.height}
                shape={m.spotlight.shape ?? 'rect'}
                label={m.spotlight.label}
                start={focusStart}
                color={spotColor}
                cinematic
              />
            )}
            {callouts.map((c, idx) => {
              const cStart = resolveCue(words, fps, c.at, 14 + idx * 14);
              if (frame < cStart) return null;
              const cFade = interpolate(frame - cStart, [0, 10], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
              const cColor = c.tone === 'red' ? '#F87171' : c.tone === 'white' ? '#F8FAFC' : '#E8C96D';
              return (
                <div
                  key={idx}
                  style={{
                    position: 'absolute',
                    left: `${c.x}%`,
                    top: `${c.y}%`,
                    transform: `translate(-50%, calc(-50% + ${(1 - cFade) * 10}px))`,
                    opacity: cFade,
                    background: 'rgba(7, 11, 20, 0.90)',
                    border: `1.5px solid ${cColor}`,
                    borderRadius: 10,
                    padding: '8px 18px',
                    color: cColor,
                    fontSize: 24,
                    fontWeight: 800,
                    whiteSpace: 'nowrap',
                    boxShadow: '0 10px 26px rgba(0,0,0,0.6)',
                    backdropFilter: 'blur(8px)',
                  }}
                >
                  {c.text}
                </div>
              );
            })}
            {m.badge && (
              <div style={{ position: 'absolute', top: 16, right: 16, background: 'rgba(7, 11, 20, 0.84)', border: '1px solid rgba(212, 175, 55, 0.42)', color: '#E8C96D', fontSize: 21, fontWeight: 700, letterSpacing: 1.2, padding: '6px 15px', borderRadius: 999, backdropFilter: 'blur(8px)' }}>
                {m.badge}
              </div>
            )}
            {m.caption && (
              <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, padding: '26px 24px 16px', background: 'linear-gradient(to top, rgba(7,11,20,0.92), rgba(7,11,20,0))', color: '#CBD5E1', fontSize: 26, fontWeight: 700, lineHeight: 1.35 }}>
                {m.caption}
              </div>
            )}
          </div>
        </MaskReveal>

        {v.stat && frame >= statStart && (
          <MaskReveal start={statStart} durationFrames={14} direction="up" style={{ marginTop: 18 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', background: 'linear-gradient(135deg, rgba(16, 24, 44, 0.94) 0%, rgba(10, 15, 28, 0.96) 100%)', border: '1px solid rgba(212, 175, 55, 0.34)', borderLeft: `5px solid ${th.accent}`, borderRadius: 16, padding: '18px 28px', boxShadow: '0 16px 40px rgba(0,0,0,0.52)' }}>
              <div style={{ display: 'flex', alignItems: 'baseline', gap: 10 }}>
                <CountUp start={statStart} value={v.stat.value} decimals={v.stat.decimals} prefix={v.stat.prefix} suffix={v.stat.suffix} style={{ fontFamily: MONO, fontSize: 64, fontWeight: 900, lineHeight: 1, color: '#E8C96D' }} />
              </div>
              <div style={{ color: '#E2E8F0', fontSize: 30, fontWeight: 800, lineHeight: 1.3, textAlign: 'right', maxWidth: '58%' }}>
                {v.stat.label}
              </div>
            </div>
          </MaskReveal>
        )}

        {v.explain && frame >= eStart && (
          <MaskReveal start={eStart} durationFrames={14} direction="up" style={{ marginTop: 16 }}>
            <div style={{ background: 'rgba(13, 20, 36, 0.88)', border: '1px solid rgba(255, 255, 255, 0.08)', borderLeft: `4px solid ${th.accent}`, borderRadius: 14, padding: '16px 24px', color: '#E2E8F0', fontSize: isLandscape ? 28 : 31, fontWeight: 700, lineHeight: 1.42, boxShadow: th.cardShadow }}>
              {v.explain.text}
            </div>
          </MaskReveal>
        )}
      </Box>
    );
  }

  const boxHeight = isLandscape ? 465 : ({ '16:9': 560, '4:3': 660, '1:1': 740 } as const)[m.aspect ?? '16:9'];
  const focusSpring = spring({ frame: Math.max(0, frame - focusStart), fps, config: { damping: 18, stiffness: 90 } });
  const focusX = m.spotlight?.x ?? 52;
  const focusY = m.spotlight?.y ?? 44;
  const panMode = m.zoom === false ? 'none' : (m.pan ?? 'zoom-in');
  const imgTransform =
    panMode === 'zoom-in'
      ? `scale(${1 + prog * 0.08 + focusSpring * 0.14})`
      : panMode === 'zoom-out'
        ? `scale(${1.18 - prog * 0.14})`
        : panMode === 'pan-left'
          ? `scale(${1.14 + focusSpring * 0.08}) translateX(${24 - prog * 48}px)`
          : panMode === 'pan-right'
            ? `scale(${1.14 + focusSpring * 0.08}) translateX(${-24 + prog * 48}px)`
            : 'scale(1)';

  const showAutoReticle = !m.spotlight && m.zoom !== false && frame >= focusStart;
  const reticleScale = interpolate(focusSpring, [0, 1], [1.22, 1]);
  const reticleOpacity = interpolate(focusSpring, [0, 0.3, 1], [0, 1, 0.92]);
  const scanY = interpolate((frame - focusStart) % 48, [0, 48], [8, 92], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  return (
    <Box style={{ right: isLandscape ? 120 : 86 }}>
      <Header v={v} />
      <Pop start={0} from="up">
        <div style={{ position: 'relative', height: boxHeight, borderRadius: th.radius, border: `4px solid ${th.accent}`, background: th.card, overflow: 'hidden', boxShadow: `0 22px 58px ${th.accentGlow}, ${th.cardShadow}` }}>
          <Img src={imgSrc} style={{ width: '100%', height: '100%', objectFit: isLandscape ? 'contain' : 'cover', transformOrigin: `${focusX}% ${focusY}%`, transform: imgTransform }} />
          <LightSweep start={12} every={72} />
          <BorderBeam color={th.accent} borderRadius={th.radius} strokeWidth={3.5} durationFrames={90} delay={0} />
          {m.spotlight && <FocusSpotlight x={m.spotlight.x} y={m.spotlight.y} size={m.spotlight.size} label={m.spotlight.label} start={focusStart} color={th.accent} />}
          {showAutoReticle && (
            <div style={{ position: 'absolute', left: '14%', top: '16%', width: '72%', height: '58%', transform: `scale(${reticleScale})`, opacity: reticleOpacity, pointerEvents: 'none' }}>
              {([
                { top: 0, left: 0, borderTop: `5px solid ${th.accent}`, borderLeft: `5px solid ${th.accent}` },
                { top: 0, right: 0, borderTop: `5px solid ${th.accent}`, borderRight: `5px solid ${th.accent}` },
                { bottom: 0, left: 0, borderBottom: `5px solid ${th.accent}`, borderLeft: `5px solid ${th.accent}` },
                { bottom: 0, right: 0, borderBottom: `5px solid ${th.accent}`, borderRight: `5px solid ${th.accent}` },
              ] as React.CSSProperties[]).map((corner, idx) => (
                <div key={idx} style={{ position: 'absolute', width: 34, height: 34, borderRadius: 4, filter: `drop-shadow(0 0 10px ${th.accent})`, ...corner }} />
              ))}
              <div style={{ position: 'absolute', left: 12, right: 12, top: `${scanY}%`, height: 3, background: `linear-gradient(90deg, transparent, ${th.accent}, transparent)`, opacity: 0.72 }} />
              <div style={{ position: 'absolute', top: -36, right: 0, background: 'rgba(10, 12, 18, 0.86)', border: `2px solid ${th.accent}`, color: th.accent, fontSize: 22, fontWeight: 900, padding: '3px 12px', borderRadius: 8 }}>
                🔍 实拍特写
              </div>
            </div>
          )}
          {m.badge && (
            <div style={{ position: 'absolute', top: 18, left: 18, background: th.accent, color: th.accentText, fontSize: 28, fontWeight: 900, padding: '6px 18px', borderRadius: th.isLight ? 999 : 8, boxShadow: '0 8px 24px rgba(0,0,0,0.35)' }}>
              {m.badge}
            </div>
          )}
          {m.caption && (
            <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, padding: '28px 24px 16px', background: 'linear-gradient(to top, rgba(0,0,0,0.88), rgba(0,0,0,0))', color: '#FFFFFF', fontSize: 32, fontWeight: 800, lineHeight: 1.35 }}>
              {m.caption}
            </div>
          )}
        </div>
      </Pop>
      {v.explain && frame >= eStart && (
        <Pop start={eStart} from="up" style={{ marginTop: isLandscape ? 14 : 26 }}>
          <div style={{ position: 'relative', background: th.cardActive, borderLeft: `14px solid ${th.accent}`, borderRadius: th.radius, padding: isLandscape ? '14px 22px' : '20px 26px', color: th.text, fontSize: isLandscape ? 30 : 39, fontWeight: 900, lineHeight: 1.42, boxShadow: th.cardShadow, overflow: 'hidden' }}>
            <Marker start={eStart + 3}>{v.explain.text}</Marker>
          </div>
          <Sfx kind="ding" at={eStart} volume={0.5} />
        </Pop>
      )}
      <StickerLayer v={v} fallback={eStart} style={{ top: 120 }} />
    </Box>
  );
};

/* ============ 4. OUTRO ============ */
const CheckItem: React.FC<{ item: CueText; fallback: number; idx: number }> = ({ item, fallback, idx }) => {
  const th = useTheme();
  const at = useCue(item.at, fallback);
  return (
    <GsapReveal start={at} preset="slideLeft" durationFrames={15} distance={36}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 16, background: th.card, borderRadius: th.radius, padding: '15px 22px', border: `2px solid ${th.cardBorder}`, boxShadow: th.cardShadow }}>
        <LottieBadge preset="check" size={44} start={at} loop={false} style={{ flexShrink: 0 }} />
        <span style={{ color: th.text, fontSize: 34, fontWeight: 900, lineHeight: 1.3 }}>
          <span style={{ color: th.accent }}>{idx + 1}.</span> {item.text}
        </span>
      </div>
    </GsapReveal>
  );
};

const OutroScene: React.FC<{ v: SceneVisual; accountName: string; duration: number; minimalChannelsMode?: boolean }> = ({
  v,
  accountName,
  duration,
  minimalChannelsMode = false,
}) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isLandscape = width > height;
  const th = useTheme();
  const isTechDocu = useCinematicPreset() === 'tech_docu';
  const items = (v.checklist ?? []).slice(0, 3);
  const summary = v.summaryCard;
  const qStart = summary ? 6 : 2;
  const ctaStart = summary ? 10 : 14;
  const pulse = 1 + Math.sin(frame / 4) * 0.035;
  const tap = spring({ frame: Math.max(0, (frame - ctaStart) % 24), fps, config: { damping: 10 } });
  const remainRatio = interpolate(frame, [0, Math.max(15, duration)], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const cardEnter = spring({ frame, fps, config: { damping: 16, stiffness: 120, mass: 0.9 } });

  if (isTechDocu) {
    return (
      <Box style={{ top: isLandscape ? 92 : 200, left: isLandscape ? 110 : 56, right: isLandscape ? 110 : 56, height: isLandscape ? 790 : 1140, justifyContent: 'center', gap: 26 }}>
        {(v.kicker || v.title) && (
          <div>
            {v.kicker && (
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: 12, marginBottom: 10 }}>
                <div style={{ width: 24, height: 2, background: th.accent }} />
                <span style={{ color: '#E8C96D', fontSize: 22, fontWeight: 700, letterSpacing: 3 }}>{v.kicker}</span>
              </div>
            )}
            {v.title && (
              <MaskReveal start={0} durationFrames={15} direction="up">
                <div style={{ fontFamily: FONT, fontSize: isLandscape ? 46 : 56, fontWeight: 900, color: '#F8FAFC', lineHeight: 1.24 }}>{v.title}</div>
              </MaskReveal>
            )}
          </div>
        )}
        {items.length > 0 && (
          <div style={{ background: 'rgba(13, 20, 36, 0.86)', border: '1px solid rgba(255, 255, 255, 0.08)', borderRadius: 18, padding: '12px 28px', boxShadow: th.cardShadow }}>
            {items.map((it, i) => (
              <MaskReveal key={i} start={6 + i * 8} durationFrames={14} direction="up">
                <div style={{ display: 'flex', alignItems: 'center', gap: 20, padding: '22px 0', borderBottom: i < items.length - 1 ? '1px solid rgba(255, 255, 255, 0.08)' : 'none' }}>
                  <span style={{ fontFamily: MONO, color: '#E8C96D', fontSize: 28, fontWeight: 700, flexShrink: 0 }}>0{i + 1}</span>
                  <span style={{ color: '#F8FAFC', fontSize: 34, fontWeight: 700, lineHeight: 1.38 }}>{it.text}</span>
                </div>
              </MaskReveal>
            ))}
          </div>
        )}
        {v.question && (
          <MaskReveal start={20} durationFrames={14} direction="up">
            <div style={{ background: 'rgba(13, 20, 36, 0.90)', border: '1px solid rgba(212, 175, 55, 0.28)', borderLeft: `4px solid ${th.accent}`, borderRadius: 16, padding: '22px 28px', color: '#F8FAFC', fontSize: 34, fontWeight: 800, lineHeight: 1.42 }}>
              {v.question}
            </div>
          </MaskReveal>
        )}
        <MaskReveal start={26} durationFrames={14} direction="up">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', background: 'rgba(212, 175, 55, 0.12)', border: '1px solid rgba(212, 175, 55, 0.36)', borderRadius: 14, padding: '18px 26px' }}>
              <span style={{ color: '#E8C96D', fontSize: 30, fontWeight: 800, letterSpacing: 1 }}>{v.cta ?? `关注 ${accountName} · 深度拆解前沿 AI`}</span>
              <span style={{ fontFamily: MONO, color: '#94A3B8', fontSize: 22, fontWeight: 700 }}>END</span>
            </div>
            <div style={{ height: 3, borderRadius: 999, background: 'rgba(255,255,255,0.12)', overflow: 'hidden' }}>
              <div style={{ width: `${remainRatio * 100}%`, height: '100%', background: th.accent }} />
            </div>
          </div>
        </MaskReveal>
      </Box>
    );
  }

  return (
    <Box style={{ right: isLandscape ? 120 : 86, justifyContent: 'flex-start' }}>
      {(v.kicker || v.title) && <Header v={v} />}
      {summary && (
        <div
          style={{
            background: th.card,
            border: `2px solid ${th.cardBorder}`,
            borderRadius: th.radius,
            padding: isLandscape ? '16px 24px' : '22px 26px',
            boxShadow: th.cardShadow,
            marginBottom: isLandscape ? 14 : 20,
            transform: `translateY(${(1 - cardEnter) * 14}px)`,
            opacity: 0.4 + cardEnter * 0.6,
          }}
        >
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div
              style={{
                fontFamily: th.serifTitle ? SERIF_FONT : FONT,
                fontSize: isLandscape ? 34 : 44,
                fontWeight: 900,
                color: th.text,
                lineHeight: 1.2,
              }}
            >
              {summary.title}
            </div>
            {summary.subtitle && (
              <div style={{ fontSize: isLandscape ? 20 : 24, fontWeight: 700, color: th.muted }}>
                {summary.subtitle}
              </div>
            )}
          </div>
          <div style={{ height: 1, background: th.line, margin: isLandscape ? '10px 0 12px' : '14px 0 16px' }} />
          <div style={{ display: 'flex', flexDirection: 'column', gap: isLandscape ? 10 : 14 }}>
            {summary.items.map((item, i) => {
              const itemStart = 3 + i * 5;
              const itemRaw = Math.max(0, Math.min(1, (frame - itemStart) / 14));
              const itemP = frame < itemStart ? 0 : gsapEase('back.out(1.6)', itemRaw);
              const itemOp = frame < itemStart ? 0 : Math.min(1, (frame - itemStart) / 5);
              const badgeColor = toneColor(item.tone, th);
              const badgeText =
                item.tone === 'red'
                  ? '#FFFFFF'
                  : item.tone === 'white' || item.tone === 'cyan' || item.tone === 'green'
                    ? th.isLight
                      ? '#FFFFFF'
                      : '#050507'
                    : th.accentText;
              return (
                <div key={i} style={{ display: 'flex', alignItems: 'flex-start', gap: 14, opacity: itemOp, transform: `translateY(${(1 - itemP) * 18}px)` }}>
                  <div
                    style={{
                      width: isLandscape ? 34 : 40,
                      height: isLandscape ? 34 : 40,
                      borderRadius: 10,
                      background: badgeColor,
                      color: badgeText,
                      fontSize: isLandscape ? 20 : 24,
                      fontWeight: 900,
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      flexShrink: 0,
                      marginTop: 2,
                    }}
                  >
                    {i + 1}
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div
                      style={{
                        color: th.text,
                        fontSize: isLandscape ? 28 : 36,
                        fontWeight: 800,
                        lineHeight: 1.28,
                      }}
                    >
                      {item.label}
                    </div>
                    {item.desc && (
                      <div style={{ color: th.muted, fontSize: isLandscape ? 21 : 25, fontWeight: 600, lineHeight: 1.35, marginTop: 2 }}>
                        {item.desc}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
      {v.question && (
        <Pop start={qStart} from="up" style={{ marginBottom: isLandscape ? 14 : 22 }}>
          <div style={{ position: 'relative', background: th.isLight ? th.text : '#FFFFFF', color: th.isLight ? th.bg : '#000000', borderRadius: th.radius, padding: isLandscape ? '16px 24px' : '20px 26px', fontSize: isLandscape ? 32 : 40, fontWeight: 900, lineHeight: 1.32, boxShadow: `0 16px 44px ${th.accentGlow}, ${th.cardShadow}`, border: `4px solid ${th.accent}`, overflow: 'hidden' }}>
            💬 {v.question}
            <LightSweep start={qStart + 6} every={50} />
          </div>
          <Sfx kind="pop" at={qStart} volume={0.45} />
        </Pop>
      )}
      {items.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {items.map((it, i) => (
            <CheckItem key={i} item={it} fallback={6 + i * 5} idx={i} />
          ))}
        </div>
      )}
      <Pop start={ctaStart} from="up" style={{ marginTop: summary ? 16 : 26 }}>
        {minimalChannelsMode ? (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 14,
                background: th.accent,
                color: th.accentText,
                borderRadius: 999,
                padding: isLandscape ? '12px 36px' : '16px 46px',
                transform: `scale(${pulse * interpolate(tap, [0, 1], [1.04, 1])})`,
                position: 'relative',
                boxShadow: `0 14px 36px ${th.accentGlow}`,
                overflow: 'hidden',
              }}
            >
              <span style={{ fontSize: isLandscape ? 30 : 36, fontWeight: 900, letterSpacing: 1.5, lineHeight: 1.15 }}>
                {v.cta ?? '关注我'}
              </span>
              <LightSweep start={ctaStart + 4} every={45} />
            </div>
            <div style={{ width: '68%', marginTop: 14, height: 4, borderRadius: 999, background: 'rgba(255,255,255,0.14)', overflow: 'hidden' }}>
              <div style={{ width: `${remainRatio * 100}%`, height: '100%', background: th.accent, borderRadius: 999 }} />
            </div>
          </div>
        ) : (
          <>
            <div style={{ display: 'flex', alignItems: 'center', gap: 18, background: th.accent, borderRadius: 999, padding: '14px 18px', transform: `scale(${pulse})`, position: 'relative', boxShadow: `0 14px 36px ${th.accentGlow}`, overflow: 'hidden' }}>
              <div style={{ width: 78, height: 78, borderRadius: '50%', overflow: 'hidden', border: `4px solid ${th.accentText}`, flexShrink: 0 }}>
                <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
              </div>
              <div style={{ flex: 1, color: th.accentText, fontSize: 34, fontWeight: 900, lineHeight: 1.2 }}>
                {v.cta ?? `关注@${accountName} 每天扒 1 个免费开源神器`}
              </div>
              <div style={{ background: th.red, color: '#fff', fontSize: 34, fontWeight: 900, padding: '12px 24px', borderRadius: 999, flexShrink: 0, transform: `scale(${interpolate(tap, [0, 1], [1.08, 1])})` }}>
                +关注
              </div>
              <LightSweep start={ctaStart + 4} every={45} />
            </div>
            <div style={{ marginTop: 14, height: 6, borderRadius: 999, background: 'rgba(255,255,255,0.16)', overflow: 'hidden' }}>
              <div style={{ width: `${remainRatio * 100}%`, height: '100%', background: th.accent, borderRadius: 999 }} />
            </div>
          </>
        )}
        <Sfx kind="ding" at={ctaStart} volume={0.5} />
      </Pop>
    </Box>
  );
};

/* ============ 入口路由（10 大主力 + legacyAdapter 兼容全部 19 种分镜） ============ */
export const SceneRenderer: React.FC<{
  scene: SceneItem;
  accountName: string;
  duration: number;
  minimalChannelsMode?: boolean;
}> = ({ scene, accountName, duration, minimalChannelsMode }) => {
  const v = scene.visual;
  switch (scene.type) {
    case 'hook':
      return <HookScene v={v} duration={duration} />;
    case 'code':
      return <CodeScene v={v} />;
    case 'media':
      return <MediaScene v={v} duration={duration} />;
    case 'video':
      return <VideoScene v={v} duration={duration} />;
    case 'diagram':
      return <DiagramScene v={v} duration={duration} />;
    case 'collage':
      return <CollageScene v={v} duration={duration} />;
    case 'showcase':
      return <ShowcaseCardScene scene={scene} />;
    case 'beforeafter':
      return <BeforeAfterScene scene={scene} />;
    case 'psych':
      return <PsychScene v={v} duration={duration} />;
    case 'curve':
      return <CurveScene v={v} duration={duration} />;
    case 'hexmap':
      return <HexMapScene v={v} duration={duration} />;
    case 'dramastage':
      return <DramaStageScene v={v} duration={duration} />;
    case 'outro':
      return <OutroScene v={v} accountName={accountName} duration={duration} minimalChannelsMode={minimalChannelsMode} />;
    case 'flow':
    case 'versus':
    case 'bars':
    case 'timeline':
    case 'bignumber':
    case 'quote':
    case 'analogy':
    case 'stickman':
    case 'riemann': {
      const adapted = adaptLegacyScene(scene);
      return adapted.target === 'hook'
        ? <HookScene v={adapted.visual} duration={duration} />
        : <DiagramScene v={adapted.visual} duration={duration} />;
    }
    default:
      return null;
  }
};
