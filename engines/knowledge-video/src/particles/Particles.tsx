import React, { useLayoutEffect, useRef } from "react";
import { useVideoConfig } from "remotion";
import { MAX_PARTICLES, COLORS, glow as glowFilter } from "../theme";
import type { Pt } from "./geometry";
import { rand01 } from "../lib/random";

type Props = {
  points: Pt[];
  color?: string;
  // 按粒子取颜色（返回 undefined 则用 color）
  colorOf?: (i: number) => string | undefined;
  // 按粒子取透明度倍数
  alphaOf?: (i: number) => number;
  radius?: number;
  opacity?: number;
  glow?: boolean | string;
  // 每个粒子的大小随机浮动幅度（0–1）
  sizeJitter?: number;
  seed?: number;
  width?: number;
  height?: number;
  style?: React.CSSProperties;
};

// 用 canvas 画点阵粒子。整个画布叠加两层 drop-shadow 作为辉光。
export const Particles: React.FC<Props> = ({
  points,
  color = COLORS.text,
  colorOf,
  alphaOf,
  radius = 2.2,
  opacity = 1,
  glow,
  sizeJitter = 0.45,
  seed = 5,
  width,
  height,
  style,
}) => {
  const cfg = useVideoConfig();
  width = width ?? cfg.width;
  height = height ?? cfg.height;
  const ref = useRef<HTMLCanvasElement>(null);

  if (points.length > MAX_PARTICLES) {
    throw new Error(`单个画面粒子数 ${points.length} 超过上限 ${MAX_PARTICLES}`);
  }

  useLayoutEffect(() => {
    const c = ref.current;
    if (!c) return;
    const ctx = c.getContext("2d")!;
    ctx.clearRect(0, 0, width, height);
    let current = "";
    for (let i = 0; i < points.length; i++) {
      const p = points[i];
      const a = alphaOf ? alphaOf(i) : 1;
      if (a <= 0.01) continue;
      const col = (colorOf && colorOf(i)) || color;
      if (col !== current) {
        ctx.fillStyle = col;
        current = col;
      }
      const j = rand01(seed, i);
      ctx.globalAlpha = Math.min(1, a * (0.55 + 0.45 * j));
      const r = radius * (1 - sizeJitter / 2 + sizeJitter * rand01(seed + 1, i));
      ctx.beginPath();
      ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  });

  const filter = glow ? glowFilter(typeof glow === "string" ? glow : color, 0.8) : undefined;

  return (
    <canvas
      ref={ref}
      width={width}
      height={height}
      style={{ position: "absolute", left: 0, top: 0, width, height, opacity, filter, ...style }}
    />
  );
};
