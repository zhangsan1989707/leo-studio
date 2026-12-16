// 各风格背景共用的小件：固定种子的随机点、光斑、星点
import React, { useMemo } from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { mulberry32, noise1 } from "../lib/random";

export const makeGlow = (fallback: string) => (color: string = fallback, strength = 1) =>
  `drop-shadow(0 0 ${4 * strength}px ${color}) drop-shadow(0 0 ${22 * strength}px ${color}88)`;

export const useSeeded = <T,>(seed: number, n: number, make: (r: () => number, i: number) => T) =>
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useMemo(() => {
    const r = mulberry32(seed);
    return Array.from({ length: n }, (_, i) => make(r, i));
  }, [seed, n]);

// 缓慢漂浮的大光斑（失焦灯光）
export const Bokeh: React.FC<{ colors: string[]; count?: number; seed?: number; maxR?: number; opacity?: number }> = ({ colors, count = 16, seed = 7, maxR = 90, opacity = 0.35 }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const orbs = useSeeded(seed, count, (r) => ({ x: r() * width, y: r() * height, rr: 20 + r() * maxR, c: colors[Math.floor(r() * colors.length)], vx: (r() - 0.5) * 0.25, vy: -0.05 - r() * 0.15, ph: r() * 10, o: 0.3 + r() * 0.7 }));
  return (
    <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
      <defs>
        <filter id={`bk${seed}`} x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14" /></filter>
      </defs>
      <g filter={`url(#bk${seed})`}>
        {orbs.map((b, i) => {
          const x = (((b.x + b.vx * frame) % width) + width) % width;
          const y = (((b.y + b.vy * frame) % height) + height) % height;
          return <circle key={i} cx={x} cy={y} r={b.rr} fill={b.c} opacity={opacity * b.o * (0.7 + 0.3 * Math.sin(frame / 40 + b.ph))} />;
        })}
      </g>
    </svg>
  );
};

// 闪烁星点
export const Stars: React.FC<{ count?: number; color?: string; accent?: string; seed?: number; topOnly?: number }> = ({ count = 140, color = "#ffffff", accent, seed = 11, topOnly = 1 }) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const stars = useSeeded(seed, count, (r, i) => ({ x: r() * width, y: r() * height * topOnly, s: 0.5 + r() * 1.8, b: 0.2 + r() * 0.6, a: accent && r() < 0.1, i }));
  return (
    <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
      {stars.map((s) => (
        <circle key={s.i} cx={s.x} cy={s.y} r={s.s} fill={s.a ? accent : color} opacity={s.b * (0.5 + 0.5 * noise1(seed + s.i, frame * 0.05))} />
      ))}
    </svg>
  );
};
