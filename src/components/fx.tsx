import React, { createContext, useContext } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { WordTiming } from '../types';
import { FONT, MONO, SERIF_FONT, STROKE, useTheme } from './Theme';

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
  if (!at || words.length === 0) return fallback;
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

/** 角标：「第1招」「真相」 */
export const Kicker: React.FC<{ text: string; start?: number }> = ({ text, start = 0 }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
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
      {th.skewKicker && (
        <div style={{ width: 14, height: 54, background: th.accent, transform: 'skewX(-12deg)' }} />
      )}
      <div
        style={{
          background: th.accent,
          color: th.accentText,
          fontFamily: FONT,
          fontWeight: 900,
          fontSize: 38,
          padding: th.skewKicker ? '6px 22px' : '8px 26px',
          borderRadius: th.skewKicker ? 4 : 999,
          transform: th.skewKicker ? 'skewX(-12deg)' : 'none',
          letterSpacing: 2,
          boxShadow: th.isLight ? `0 8px 20px ${th.accentGlow}` : 'none',
        }}
      >
        <span style={{ display: 'inline-block', transform: th.skewKicker ? 'skewX(12deg)' : 'none' }}>{text}</span>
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

export { FONT, MONO };
