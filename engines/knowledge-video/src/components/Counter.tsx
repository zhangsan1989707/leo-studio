import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { easeMain, progress } from "../lib/easing";
import { useTheme } from "../styles";

type Props = {
  from?: number;
  to: number;
  decimals?: number;
  unit?: string;
  // 相对 origin 的滚动起止帧
  start?: number;
  duration?: number;
  origin?: number;
  size?: number;
  color?: string;
  glowing?: boolean;
  x?: number;
  y?: number;
  align?: "left" | "center" | "right";
  label?: string;
};

export const formatNumber = (v: number, decimals: number) => v.toFixed(decimals);

// 数字滚动（等宽字体）。最终值必须由 src/lib 的函数算出后传进来。
export const Counter: React.FC<Props> = ({
  from = 0,
  to,
  decimals = 0,
  unit = "",
  start = 0,
  duration = 45,
  origin = 0,
  size = 160,
  color,
  glowing = true,
  x,
  y,
  align = "center",
  label,
}) => {
  const { COLORS, FONTS, glow } = useTheme();
  color = color ?? COLORS.gold;
  const { width, height } = useVideoConfig();
  x = x ?? width / 2;
  y = y ?? height / 2;
  const f = useCurrentFrame() - origin;
  const p = easeMain(progress(f, start, start + duration));
  const v = from + (to - from) * p;
  const shift = align === "center" ? "-50%" : align === "right" ? "-100%" : "0";
  return (
    <div style={{ position: "absolute", left: x, top: y, transform: `translate(${shift}, -50%)`, textAlign: align }}>
      <div
        style={{
          fontFamily: FONTS.mono,
          fontWeight: 500,
          fontSize: size,
          color,
          fontVariantNumeric: "tabular-nums",
          filter: glowing ? glow(color, size / 120) : undefined,
          whiteSpace: "nowrap",
          lineHeight: 1,
        }}
      >
        {formatNumber(v, decimals)}
        {unit ? <span style={{ fontSize: size * 0.55, marginLeft: size * 0.04 }}>{unit}</span> : null}
      </div>
      {label ? (
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.muted, marginTop: 14 }}>{label}</div>
      ) : null}
    </div>
  );
};
