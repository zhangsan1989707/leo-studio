import React, { useMemo } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { mulberry32, noise1 } from "../lib/random";
import { PUSH_IN_PER_10S } from "../theme";
import { useTheme } from "../styles";

type Props = {
  children?: React.ReactNode;
  starCount?: number;
  seed?: number;
  // 星点整体推近（每 10 秒 3%）；内容层的推近由 Scene 各自负责
  pushIn?: boolean;
};

// 底色 + 噪点 + 暗角 + 缓慢漂浮的稀疏星点 + 整体慢推近
export const Background: React.FC<Props> = ({ children, starCount: starProp, seed = 2024, pushIn = true }) => {
  const theme = useTheme();
  const { COLORS, Backdrop } = theme;
  // classic 风格沿用传入的星点数；其他风格由风格自己决定（通常用会动的背景代替星点）
  const starCount = theme.id === "classic" ? (starProp ?? 110) : theme.starCount;
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();

  const stars = useMemo(() => {
    const r = mulberry32(seed);
    return Array.from({ length: starCount }, (_, i) => ({
      x: r() * width,
      y: r() * height,
      size: 0.6 + r() * 1.6,
      base: 0.15 + r() * 0.45,
      vx: (r() - 0.5) * 0.12,
      vy: -0.04 - r() * 0.1,
      gold: r() < 0.12,
      i,
    }));
  }, [seed, starCount, width, height]);

  const scale = pushIn ? 1 + (PUSH_IN_PER_10S * frame) / (10 * fps) : 1;
  // 星点的推近按 30 秒周期循环，避免长视频后期放大过多
  const starScale = 1 + ((scale - 1) % 0.09);

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <svg width={width} height={height} style={{ position: "absolute", inset: 0 }}>
        <g transform={`translate(${width / 2} ${height / 2}) scale(${starScale}) translate(${-width / 2} ${-height / 2})`}>
          {stars.map((s) => {
            const x = (((s.x + s.vx * frame) % width) + width) % width;
            const y = (((s.y + s.vy * frame) % height) + height) % height;
            const tw = 0.6 + 0.4 * noise1(seed + s.i, frame * 0.03);
            return (
              <circle
                key={s.i}
                cx={x}
                cy={y}
                r={s.size}
                fill={s.gold ? COLORS.gold : COLORS.text}
                opacity={s.base * tw}
              />
            );
          })}
        </g>
      </svg>
      <AbsoluteFill>{children}</AbsoluteFill>
      {/* 噪点颗粒：固定种子的 feTurbulence，每 2 帧换一次种子形成胶片颗粒感 */}
      <svg width={width} height={height} style={{ position: "absolute", inset: 0, opacity: 0.07, mixBlendMode: "screen", pointerEvents: "none" }}>
        <filter id="grain">
          <feTurbulence type="fractalNoise" baseFrequency="0.9" numOctaves="2" seed={Math.floor(frame / 2) % 50} stitchTiles="stitch" />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter="url(#grain)" />
      </svg>
      {/* 暗角 */}
      <AbsoluteFill
        style={{
          background: "radial-gradient(ellipse at center, rgba(0,0,0,0) 50%, rgba(0,0,0,0.55) 85%, rgba(0,0,0,0.8) 100%)",
          pointerEvents: "none",
        }}
      />
    </AbsoluteFill>
  );
};
