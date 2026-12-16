import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { easeMain, progress } from "../lib/easing";
import { useTheme } from "../styles";

type Props = {
  value: string;
  // 这个数字持续的帧数（来自 timing.json，固定 1 秒）
  duration: number;
  origin?: number;
  y?: number;
  size?: number;
};

// 谜题型 3、2、1 倒计时：数字从略大缩回、外圈在 1 秒内走完
export const Countdown: React.FC<Props> = ({ value, duration, origin = 0, y = 600, size = 260 }) => {
  const { COLORS, FONTS, glow } = useTheme();
  const cx = useVideoConfig().width / 2;
  const f = useCurrentFrame() - origin;
  const pin = easeMain(progress(f, 0, 8));
  const ring = progress(f, 0, duration);
  const r = size * 0.72;
  const circ = 2 * Math.PI * r;
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <svg
        width={r * 2 + 20}
        height={r * 2 + 20}
        style={{ position: "absolute", left: cx - r - 10, top: y - r - 10, overflow: "visible" }}
      >
        <circle cx={r + 10} cy={r + 10} r={r} fill="none" stroke={COLORS.muted} strokeOpacity={0.4} strokeWidth={2} />
        <circle
          cx={r + 10}
          cy={r + 10}
          r={r}
          fill="none"
          stroke={COLORS.gold}
          strokeWidth={4}
          strokeDasharray={circ}
          strokeDashoffset={circ * ring}
          transform={`rotate(-90 ${r + 10} ${r + 10})`}
          style={{ filter: glow(COLORS.gold, 0.6) }}
        />
      </svg>
      <div
        style={{
          position: "absolute",
          left: cx,
          top: y,
          transform: `translate(-50%, -50%) scale(${1.25 - 0.25 * pin})`,
          fontFamily: FONTS.mono,
          fontWeight: 500,
          fontSize: size,
          lineHeight: 1,
          color: COLORS.gold,
          opacity: pin,
          filter: glow(COLORS.gold, 1.4),
        }}
      >
        {value}
      </div>
    </AbsoluteFill>
  );
};
