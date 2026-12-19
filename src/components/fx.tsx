import React, { createContext, useContext } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { BeatGridMeta, WordTiming } from '../types';
import { FONT, MONO, SERIF_FONT, STROKE, useTheme } from './Theme';
import { GsapEaseName, gsapEase } from './gsapMotion';

/* ---------------- BGM 节拍同步上下文 ---------------- */

export const BeatCtx = createContext<{ beatGrid?: BeatGridMeta; sceneStartFrame: number }>({
  beatGrid: undefined,
  sceneStartFrame: 0,
});

/** 二分查找 <= target 的最近节拍帧（O(log N)），返回与该节拍的距离帧数 */
const distSinceLastBeat = (beats: number[], target: number): number => {
  if (!beats || beats.length === 0) return Infinity;
  let lo = 0;
  let hi = beats.length - 1;
  let ans = -1;
  while (lo <= hi) {
    const mid = (lo + hi) >> 1;
    if (beats[mid] <= target) {
      ans = mid;
      lo = mid + 1;
    } else {
      hi = mid - 1;
    }
  }
  if (ans < 0) return Infinity;
  return target - beats[ans];
};

/** 将局部帧号微吸附到 ±maxDelta 帧内的真实 BGM 节拍点，避免音效与鼓点错位打架 */
export const snapFrameToBeat = (
  localFrame: number,
  sceneStartFrame: number,
  beatGrid?: BeatGridMeta,
  maxDelta = 3
): number => {
  if (!beatGrid || beatGrid.enabled === false) return localFrame;
  const beats = beatGrid.beatFrames;
  if (!beats || beats.length === 0) return localFrame;
  const targetGlobal = sceneStartFrame + localFrame;
  let lo = 0;
  let hi = beats.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (beats[mid] < targetGlobal) lo = mid + 1;
    else hi = mid;
  }
  let bestGlobal = targetGlobal;
  let bestAbs = maxDelta + 1;
  for (const idx of [lo - 1, lo, lo + 1]) {
    if (idx >= 0 && idx < beats.length) {
      const d = Math.abs(beats[idx] - targetGlobal);
      if (d <= maxDelta && d < bestAbs) {
        bestAbs = d;
        bestGlobal = beats[idx];
      }
    }
  }
  return Math.max(0, bestGlobal - sceneStartFrame);
};

/** 返回当前帧对应的真实 BGM 节拍脉冲强度 (0..1)，精准锁定真实起音/重拍相位。 */
export const useBeatPulse = (opts: { downbeatOnly?: boolean; decayFrames?: number } = {}): number => {
  const frame = useCurrentFrame();
  const { beatGrid, sceneStartFrame } = useContext(BeatCtx);
  if (!beatGrid || !beatGrid.beatIntervalFrames || beatGrid.beatIntervalFrames <= 0) return 0;
  const globalFrame = sceneStartFrame + frame;
  const decay = opts.decayFrames ?? 8;

  const list = opts.downbeatOnly
    ? (beatGrid.downbeatFrames?.length ? beatGrid.downbeatFrames : beatGrid.beatFrames)
    : beatGrid.beatFrames;

  let dist: number;
  if (list && list.length > 0) {
    dist = distSinceLastBeat(list, globalFrame);
  } else {
    const interval = opts.downbeatOnly
      ? beatGrid.beatIntervalFrames * (beatGrid.beatsPerBar ?? 4)
      : beatGrid.beatIntervalFrames;
    const offset = beatGrid.beatOffsetFrames ?? 0;
    const shifted = globalFrame - offset;
    dist = shifted < 0 ? Infinity : shifted % interval;
  }

  if (dist < 0 || dist >= decay) return 0;
  return Math.pow(1 - dist / decay, 2.2);
};

/* ---------------- 音画同步：关键词 → 帧 ---------------- */

export const SceneCtx = createContext<{ words: WordTiming[]; duration: number }>({
  words: [],
  duration: 150,
});

const norm = (s: string) => s.replace(/[\s，。！？、；：,.!?;:“”"'‘’（）()《》【】\-—…·]/g, '').toLowerCase();

/** 纯函数：根据逐词时间戳将 keyword 映射到帧号（提前 3 帧出现，可在循环中安全调用）。 */
export const resolveCue = (
  words: WordTiming[],
  fps: number,
  at: string | undefined,
  fallback: number
): number => {
  if (!at || typeof at !== 'string' || words.length === 0) return fallback;
  const key = norm(at);
  if (!key) return fallback;
  let joined = '';
  const owner: number[] = [];
  words.forEach((w, i) => {
    const t = norm(w.text);
    for (let k = 0; k < t.length; k++) owner.push(i);
    joined += t;
  });
  const idx = joined.indexOf(key);
  if (idx < 0) return fallback;
  return Math.max(0, Math.round((words[owner[idx]].startMs / 1000) * fps) - 3);
};

/** 返回配音念到 keyword 时的帧号（提前 3 帧出现，视觉略领先于声音更"跟手"）。 */
export const useCue = (at: string | undefined, fallback: number): number => {
  const { words } = useContext(SceneCtx);
  const { fps } = useVideoConfig();
  return resolveCue(words, fps, at, fallback);
};

/* ---------------- 基础动效 ---------------- */

export const usePop = (start: number, opts: { damping?: number; stiffness?: number; mass?: number } = {}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({
    frame: frame - start,
    fps,
    config: { damping: opts.damping ?? 11, stiffness: opts.stiffness ?? 180, mass: opts.mass ?? 0.7 },
  });
};

/** 大字砸屏：从 2.6 倍缩放 + 模糊砸下来 */
export const Slam: React.FC<{
  start: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ start, children, style }) => {
  const frame = useCurrentFrame();
  const p = usePop(start, { damping: 13, stiffness: 260, mass: 0.6 });
  if (frame < start) return null;
  const scale = interpolate(p, [0, 1], [2.6, 1]);
  const blur = interpolate(p, [0, 0.7, 1], [18, 2, 0], { extrapolateRight: 'clamp' });
  const op = interpolate(frame - start, [0, 3], [0, 1], { extrapolateRight: 'clamp' });
  return (
    <div style={{ transform: `scale(${scale})`, filter: `blur(${blur}px)`, opacity: op, ...style }}>
      {children}
    </div>
  );
};

/** 弹出（overshoot spring） */
export const Pop: React.FC<{
  start: number;
  children: React.ReactNode;
  from?: 'scale' | 'up' | 'left' | 'right';
  style?: React.CSSProperties;
}> = ({ start, children, from = 'scale', style }) => {
  const frame = useCurrentFrame();
  const p = usePop(start);
  if (frame < start) return <div style={{ ...style, opacity: 0 }}>{children}</div>;
  const op = interpolate(frame - start, [0, 4], [0, 1], { extrapolateRight: 'clamp' });
  let transform = '';
  if (from === 'scale') transform = `scale(${interpolate(p, [0, 1], [0.4, 1])})`;
  if (from === 'up') transform = `translateY(${interpolate(p, [0, 1], [90, 0])}px)`;
  if (from === 'left') transform = `translateX(${interpolate(p, [0, 1], [-260, 0])}px)`;
  if (from === 'right') transform = `translateX(${interpolate(p, [0, 1], [260, 0])}px)`;
  return <div style={{ transform, opacity: op, ...style }}>{children}</div>;
};

/** 数字滚动计数（GSAP 缓动驱动，默认 expo.out 更有爆发收敛感） */
export const CountUp: React.FC<{
  start: number;
  value: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  duration?: number;
  ease?: GsapEaseName;
  style?: React.CSSProperties;
}> = ({ start, value, decimals = 0, prefix = '', suffix = '', duration = 28, ease = 'expo.out', style }) => {
  const frame = useCurrentFrame();
  const t = interpolate(frame - start, [0, duration], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const eased = gsapEase(ease, t);
  const v = value * eased;
  const txt = v.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  return (
    <span style={{ fontVariantNumeric: 'tabular-nums', ...style }}>
      {prefix}
      {txt}
      {suffix}
    </span>
  );
};

/** 扫光：一道高光斜扫过卡片 */
export const LightSweep: React.FC<{ start: number; every?: number }> = ({ start, every = 75 }) => {
  const frame = useCurrentFrame();
  const t = frame - start;
  if (t < 0) return null;
  const local = t % every;
  const x = interpolate(local, [0, 22], [-140, 240], { extrapolateRight: 'clamp' });
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        overflow: 'hidden',
        borderRadius: 'inherit',
        pointerEvents: 'none',
      }}
    >
      <div
        style={{
          position: 'absolute',
          top: '-50%',
          left: `${x}%`,
          width: '35%',
          height: '200%',
          transform: 'rotate(18deg)',
          background: 'linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.22) 50%, rgba(255,255,255,0) 100%)',
        }}
      />
    </div>
  );
};

/** 荧光笔划重点：主题强调色块从左往右刷出来 */
export const Marker: React.FC<{ start: number; children: React.ReactNode; color?: string; textColor?: string }> = ({
  start,
  children,
  color,
  textColor,
}) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const bg = color ?? th.accent;
  const fg = textColor ?? th.accentText;
  const w = interpolate(frame - start, [0, 10], [0, 100], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  return (
    <span style={{ position: 'relative', display: 'inline-block', padding: '4px 16px' }}>
      <span
        style={{
          position: 'absolute',
          left: 0,
          top: '6%',
          height: '88%',
          width: `${w}%`,
          background: bg,
          transform: th.skewKicker ? 'skewX(-8deg)' : 'none',
          borderRadius: th.isLight ? 14 : 6,
        }}
      />
      <span style={{ position: 'relative', color: w > 40 ? fg : 'inherit' }}>{children}</span>
    </span>
  );
};

/** 表情贴纸：弹出后轻微摇摆 */
export const Sticker: React.FC<{ start: number; emoji: string; text?: string; style?: React.CSSProperties }> = ({
  start,
  emoji,
  text,
  style,
}) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const p = usePop(start, { damping: 8, stiffness: 200 });
  if (frame < start) return null;
  const rot = Math.sin((frame - start) / 6) * 8;
  return (
    <div
      style={{
        position: 'absolute',
        transform: `scale(${p}) rotate(${rot - 10}deg)`,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        filter: th.isLight ? 'drop-shadow(0 12px 20px rgba(0,0,0,0.16))' : 'drop-shadow(0 10px 18px rgba(0,0,0,0.6))',
        ...style,
      }}
    >
      <div style={{ fontSize: 150, lineHeight: 1 }}>{emoji}</div>
      {text && (
        <div
          style={{
            marginTop: 6,
            background: th.red,
            color: '#fff',
            fontFamily: FONT,
            fontWeight: 900,
            fontSize: 34,
            padding: '4px 16px',
            borderRadius: th.isLight ? 999 : 10,
            transform: 'rotate(4deg)',
          }}
        >
          {text}
        </div>
      )}
    </div>
  );
};

/** 角标：「第1招」「真相」— 强制单行防折行破相 */
export const Kicker: React.FC<{ text: string; start?: number }> = ({ text, start = 0 }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const p = usePop(start);
  const w = interpolate(frame - start, [0, 8], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const len = Array.from(text).length;
  const fontSize = len >= 15 ? 28 : len >= 11 ? 32 : 36;
  return (
    <div
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 12,
        maxWidth: '100%',
        transform: `translateX(${interpolate(p, [0, 1], [-60, 0])}px)`,
        opacity: w,
      }}
    >
      {th.skewKicker && (
        <div style={{ width: 12, height: 48, background: th.accent, transform: 'skewX(-12deg)', flexShrink: 0 }} />
      )}
      <div
        style={{
          background: th.accent,
          color: th.accentText,
          fontFamily: FONT,
          fontWeight: 900,
          fontSize,
          padding: th.skewKicker ? '6px 20px' : '7px 22px',
          borderRadius: th.skewKicker ? 4 : 999,
          transform: th.skewKicker ? 'skewX(-12deg)' : 'none',
          letterSpacing: 1.5,
          whiteSpace: 'nowrap',
          boxShadow: th.isLight ? `0 8px 20px ${th.accentGlow}` : 'none',
        }}
      >
        <span style={{ display: 'inline-block', transform: th.skewKicker ? 'skewX(12deg)' : 'none', whiteSpace: 'nowrap' }}>
          {text}
        </span>
      </div>
    </div>
  );
};

/** 场景大标题：逐字弹入 */
export const TitleReveal: React.FC<{ text: string; start: number; size?: number; color?: string }> = ({
  text,
  start,
  size = 76,
  color,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const chars = Array.from(text);
  const fg = color ?? th.text;
  return (
    <div
      style={{
        fontFamily: th.serifTitle ? SERIF_FONT : FONT,
        fontWeight: 900,
        fontSize: size,
        lineHeight: 1.22,
        color: fg,
        letterSpacing: th.serifTitle ? 2 : 1,
      }}
    >
      {chars.map((ch, i) => {
        const s = spring({ frame: frame - start - i * 1.2, fps, config: { damping: 12, stiffness: 220, mass: 0.5 } });
        return (
          <span
            key={i}
            style={{
              display: 'inline-block',
              transform: `translateY(${interpolate(s, [0, 1], [50, 0])}px) scale(${interpolate(s, [0, 1], [0.6, 1])})`,
              opacity: s,
              whiteSpace: 'pre',
              ...(th.isLight ? {} : STROKE(4, th.captionStroke)),
            }}
          >
            {ch}
          </span>
        );
      })}
    </div>
  );
};

/** Magic UI 风格：沿圆角卡片边缘匀速巡航的霓虹流光边框（纯帧驱动 conic-gradient 蒙版，无 SVG 拉伸断节） */
export const BorderBeam: React.FC<{
  color?: string;
  secondaryColor?: string;
  borderRadius?: number;
  strokeWidth?: number;
  durationFrames?: number;
  delay?: number;
}> = ({
  color,
  secondaryColor = '#FFFFFF',
  borderRadius = 28,
  strokeWidth = 3.5,
  durationFrames = 96,
  delay = 0,
}) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const primary = color ?? th.accent;
  const progress = ((((frame - delay) % durationFrames) + durationFrames) % durationFrames) / durationFrames;
  const angle = progress * 360;

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        borderRadius,
        padding: strokeWidth,
        pointerEvents: 'none',
        background: `conic-gradient(from ${angle}deg at 50% 50%, transparent 0deg, transparent 275deg, ${primary} 330deg, ${secondaryColor} 355deg, transparent 360deg)`,
        WebkitMask: 'linear-gradient(#fff 0 0) content-box, linear-gradient(#fff 0 0)',
        WebkitMaskComposite: 'xor',
        maskComposite: 'exclude',
        filter: `drop-shadow(0 0 6px ${primary})`,
      }}
    />
  );
};

/** Vibe Motion 风格：动态巡航聚光灯柔光层（提升画面景深与视觉焦点） */
export const SpotlightOverlay: React.FC<{
  color?: string;
  opacity?: number;
  xPercent?: number;
  yPercent?: number;
  radius?: number;
  sweep?: boolean;
}> = ({ color, opacity = 0.22, xPercent = 50, yPercent = 28, radius = 420, sweep = true }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const c = color ?? th.accent;
  const cx = sweep ? xPercent + Math.sin(frame * 0.045) * 18 : xPercent;
  const cy = sweep ? yPercent + Math.cos(frame * 0.032) * 10 : yPercent;
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
        borderRadius: 'inherit',
        background: `radial-gradient(${radius}px circle at ${cx}% ${cy}%, ${c}, transparent 70%)`,
        opacity,
        mixBlendMode: th.isLight ? 'multiply' : 'screen',
      }}
    />
  );
};

/** 电影级遮罩揭示（clip-path 平滑扫出，适合科技纪录片标题/卡片/图表） */
export const MaskReveal: React.FC<{
  start?: number;
  durationFrames?: number;
  direction?: 'up' | 'left' | 'right';
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ start = 0, durationFrames = 16, direction = 'up', children, style }) => {
  const frame = useCurrentFrame();
  const raw = interpolate(frame - start, [0, durationFrames], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const p = gsapEase('power3.out', raw);
  const clipPath =
    direction === 'left'
      ? `inset(0 ${(1 - p) * 100}% 0 0)`
      : direction === 'right'
        ? `inset(0 0 0 ${(1 - p) * 100}%)`
        : `inset(0 0 ${(1 - p) * 100}% 0)`;
  const shift = direction === 'up' ? `translateY(${(1 - p) * 22}px)` : 'none';
  return (
    <div style={{ clipPath, WebkitClipPath: clipPath, transform: shift, opacity: Math.min(1, raw * 1.8), ...style }}>
      {children}
    </div>
  );
};

/** Vibe Motion 风格：截图/画面局部聚光灯聚焦框（支持圆形与电影级矩形聚焦） */
export const FocusSpotlight: React.FC<{
  x: number; // 百分比 0-100
  y: number; // 百分比 0-100
  size?: number; // 圆形直径 px
  width?: number; // 矩形宽度 px
  height?: number; // 矩形高度 px
  shape?: 'circle' | 'rect';
  label?: string;
  start?: number;
  color?: string;
  cinematic?: boolean;
}> = ({ x, y, size = 210, width, height, shape = 'circle', label, start = 14, color, cinematic = false }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const c = color ?? th.accent;
  if (frame < start) return null;
  const p = spring({ frame: frame - start, fps, config: cinematic ? { damping: 20, stiffness: 120, mass: 0.9 } : { damping: 12, stiffness: 200 } });
  const pulse = cinematic ? 1 + Math.sin((frame - start) * 0.08) * 0.012 : 1 + Math.sin((frame - start) * 0.16) * 0.04;
  const boxW = width ?? size;
  const boxH = height ?? (shape === 'rect' ? Math.round(boxW * 0.42) : size);
  const isRect = shape === 'rect';

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        pointerEvents: 'none',
      }}
    >
      {/* 柔和暗角压低周边，突出聚光点 */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: isRect
            ? `radial-gradient(ellipse ${Math.round(boxW * 0.72)}px ${Math.round(boxH * 0.85)}px at ${x}% ${y}%, transparent 52%, rgba(4, 7, 14, ${cinematic ? 0.68 : 0.58}) 100%)`
            : `radial-gradient(circle ${size * 0.62}px at ${x}% ${y}%, transparent 55%, rgba(0,0,0,${cinematic ? 0.65 : 0.58}) 100%)`,
          opacity: p,
        }}
      />
      {/* 定位框 */}
      <div
        style={{
          position: 'absolute',
          left: `${x}%`,
          top: `${y}%`,
          width: boxW,
          height: boxH,
          transform: `translate(-50%, -50%) scale(${interpolate(p, [0, 1], [cinematic ? 1.12 : 1.6, 1]) * pulse})`,
          borderRadius: isRect ? 14 : '50%',
          border: cinematic ? `2px solid ${c}` : `4px solid ${c}`,
          boxShadow: cinematic
            ? `0 0 24px ${c}44, inset 0 0 18px ${c}18`
            : `0 0 28px ${c}, inset 0 0 20px rgba(255,255,255,0.22)`,
          opacity: p,
        }}
      />
      {label && (
        <div
          style={{
            position: 'absolute',
            left: `${x}%`,
            top: `calc(${y}% + ${boxH / 2 + 16}px)`,
            transform: `translateX(-50%) scale(${interpolate(p, [0, 1], [0.92, 1])})`,
            background: cinematic ? 'rgba(7, 11, 20, 0.90)' : c,
            color: cinematic ? '#F8FAFC' : th.accentText,
            border: cinematic ? `1.5px solid ${c}` : 'none',
            fontFamily: FONT,
            fontWeight: cinematic ? 700 : 900,
            fontSize: cinematic ? 24 : 26,
            padding: cinematic ? '6px 18px' : '5px 16px',
            borderRadius: cinematic ? 10 : 999,
            whiteSpace: 'nowrap',
            boxShadow: '0 10px 26px rgba(0,0,0,0.55)',
            opacity: p,
          }}
        >
          {label}
        </div>
      )}
    </div>
  );
};

export { FONT, MONO };
export { GsapReveal, gsapEase, useGsapProgress, useGsapStagger, useGsapTimeline } from './gsapMotion';
export type { GsapEaseName, GsapRevealPreset } from './gsapMotion';
export { LottieBadge } from './LottieBadge';
export type { LottiePresetName } from './LottieBadge';
export {
  TextSoftGlow,
  VibeMotionCtx,
  VibeMotionReveal,
  resolveVibeMotionConfig,
  useVibeMotion,
  useVibeSpring,
  vibeDriftOffset,
  vibeMotionBlurPx,
} from './vibeMotion';
export type { ResolvedVibeMotionConfig } from './vibeMotion';
