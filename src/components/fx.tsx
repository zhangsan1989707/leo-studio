import React, { createContext, useContext } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { WordTiming } from '../types';
import { C, FONT, MONO, STROKE } from './Theme';

/* ---------------- 音画同步：关键词 → 帧 ---------------- */

export const SceneCtx = createContext<{ words: WordTiming[]; duration: number }>({
  words: [],
  duration: 150,
});

const norm = (s: string) => s.replace(/[\s，。！？、；：,.!?;:“”"'‘’（）()《》【】\-—…·]/g, '').toLowerCase();

/** 返回配音念到 keyword 时的帧号（提前 3 帧出现，视觉略领先于声音更"跟手"）。 */
export const useCue = (at: string | undefined, fallback: number): number => {
  const { words } = useContext(SceneCtx);
  const { fps } = useVideoConfig();
  if (!at || words.length === 0) return fallback;
  const key = norm(at);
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

/** 冲击抖动：在 start 帧触发，持续 n 帧衰减 */
export const useShake = (start: number, strength = 14, n = 12) => {
  const frame = useCurrentFrame();
  const t = frame - start;
  if (t < 0 || t > n) return { x: 0, y: 0 };
  const decay = 1 - t / n;
  return {
    x: Math.sin(t * 2.7) * strength * decay,
    y: Math.cos(t * 3.3) * strength * 0.7 * decay,
  };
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

/** 数字滚动计数 */
export const CountUp: React.FC<{
  start: number;
  value: number;
  decimals?: number;
  prefix?: string;
  suffix?: string;
  duration?: number;
  style?: React.CSSProperties;
}> = ({ start, value, decimals = 0, prefix = '', suffix = '', duration = 28, style }) => {
  const frame = useCurrentFrame();
  const t = interpolate(frame - start, [0, duration], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const eased = 1 - Math.pow(1 - t, 3);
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

/** 荧光笔划重点：黄色色块从左往右刷出来 */
export const Marker: React.FC<{ start: number; children: React.ReactNode; color?: string; textColor?: string }> = ({
  start,
  children,
  color = C.yellow,
  textColor = '#000',
}) => {
  const frame = useCurrentFrame();
  const w = interpolate(frame - start, [0, 10], [0, 100], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  return (
    <span style={{ position: 'relative', display: 'inline-block', padding: '0 12px' }}>
      <span
        style={{
          position: 'absolute',
          left: 0,
          top: '8%',
          height: '84%',
          width: `${w}%`,
          background: color,
          transform: 'skewX(-8deg)',
          borderRadius: 6,
        }}
      />
      <span style={{ position: 'relative', color: w > 40 ? textColor : 'inherit' }}>{children}</span>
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
        filter: 'drop-shadow(0 10px 18px rgba(0,0,0,0.6))',
        ...style,
      }}
    >
      <div style={{ fontSize: 150, lineHeight: 1 }}>{emoji}</div>
      {text && (
        <div
          style={{
            marginTop: 6,
            background: C.red,
            color: '#fff',
            fontFamily: FONT,
            fontWeight: 900,
            fontSize: 34,
            padding: '4px 16px',
            borderRadius: 10,
            transform: 'rotate(4deg)',
          }}
        >
          {text}
        </div>
      )}
    </div>
  );
};

/** 角标：「第1招」「真相」 */
export const Kicker: React.FC<{ text: string; start?: number }> = ({ text, start = 0 }) => {
  const frame = useCurrentFrame();
  const p = usePop(start);
  const w = interpolate(frame - start, [0, 8], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  return (
    <div
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: 14,
        transform: `translateX(${interpolate(p, [0, 1], [-60, 0])}px)`,
        opacity: w,
      }}
    >
      <div style={{ width: 14, height: 54, background: C.yellow, transform: 'skewX(-12deg)' }} />
      <div
        style={{
          background: C.yellow,
          color: '#000',
          fontFamily: FONT,
          fontWeight: 900,
          fontSize: 40,
          padding: '6px 22px',
          transform: 'skewX(-12deg)',
          letterSpacing: 2,
        }}
      >
        <span style={{ display: 'inline-block', transform: 'skewX(12deg)' }}>{text}</span>
      </div>
    </div>
  );
};

/** 场景大标题：逐字弹入 */
export const TitleReveal: React.FC<{ text: string; start: number; size?: number; color?: string }> = ({
  text,
  start,
  size = 76,
  color = C.white,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const chars = Array.from(text);
  return (
    <div style={{ fontFamily: FONT, fontWeight: 900, fontSize: size, lineHeight: 1.22, color, letterSpacing: 1 }}>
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
              ...STROKE(4),
            }}
          >
            {ch}
          </span>
        );
      })}
    </div>
  );
};

export { C, FONT, MONO };
