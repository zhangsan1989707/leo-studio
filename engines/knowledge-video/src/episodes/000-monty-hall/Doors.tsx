// 三扇门（纯代码绘制）：可以高亮、打开露出羊或车
import React from "react";
import { useTheme } from "../../styles";

export type DoorState = { glow?: number; open?: number; reveal?: "goat" | "car"; label?: string; dim?: number };

const W = 220;
const H = 380;

const Goat: React.FC<{ color: string }> = ({ color }) => (
  <g stroke={color} strokeWidth={4} fill="none" strokeLinecap="round" strokeLinejoin="round">
    <path d="M-50 20 Q -20 -10 30 0 L 55 -20 L 62 -8 L 48 8 Q 40 30 20 32 L -40 34 Z" />
    <path d="M-35 34 L -35 70 M -15 34 L -15 70 M 10 32 L 10 70 M 28 30 L 28 70" />
    <path d="M55 -20 L 48 -42 M 60 -18 L 68 -38" />
  </g>
);
const Car: React.FC<{ color: string }> = ({ color }) => (
  <g stroke={color} strokeWidth={4} fill="none" strokeLinecap="round" strokeLinejoin="round">
    <path d="M-80 30 L -80 5 L -50 0 L -25 -28 L 30 -28 L 55 0 L 80 8 L 80 30 Z" />
    <circle cx={-45} cy={34} r={14} />
    <circle cx={48} cy={34} r={14} />
  </g>
);

export const Doors: React.FC<{ doors: DoorState[]; y?: number; opacity?: number }> = ({ doors, y = 360, opacity = 1 }) => {
  const { COLORS, FONTS, glow } = useTheme();
  const gap = 90;
  const x0 = 960 - (3 * W + 2 * gap) / 2;
  return (
    <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity }}>
      {doors.map((d, i) => {
        const x = x0 + i * (W + gap);
        const g = d.glow ?? 0;
        const o = d.open ?? 0;
        const dim = d.dim ?? 0;
        return (
          <g key={i} opacity={1 - dim * 0.7}>
            {/* 门洞里的东西 */}
            <rect x={x} y={y} width={W} height={H} fill="#000" opacity={0.5} />
            {o > 0 && d.reveal ? (
              <g transform={`translate(${x + W / 2} ${y + H * 0.62})`} opacity={o} style={{ filter: glow(d.reveal === "car" ? COLORS.gold : COLORS.text, 0.5) }}>
                {d.reveal === "car" ? <Car color={COLORS.gold} /> : <Goat color={COLORS.text} />}
              </g>
            ) : null}
            {/* 门板：打开时向左压扁 */}
            <g transform={`translate(${x} ${y}) scale(${1 - 0.85 * o} 1)`}>
              <rect width={W} height={H} rx={6} fill={COLORS.bg} stroke={g > 0 ? COLORS.gold : COLORS.muted} strokeWidth={g > 0 ? 3 : 2} style={g > 0 ? { filter: glow(COLORS.gold, 0.6 * g) } : undefined} />
              <rect x={22} y={24} width={W - 44} height={H * 0.38} rx={4} fill="none" stroke={COLORS.muted} strokeOpacity={0.6} />
              <rect x={22} y={H * 0.5} width={W - 44} height={H * 0.42} rx={4} fill="none" stroke={COLORS.muted} strokeOpacity={0.6} />
              <circle cx={W - 34} cy={H * 0.52} r={7} fill={COLORS.gold} opacity={0.8} />
            </g>
            <text x={x + W / 2} y={y + H + 54} fill={g > 0 ? COLORS.gold : COLORS.muted} fontFamily={FONTS.mono} fontSize={36} textAnchor="middle">{i + 1}</text>
            {d.label ? <text x={x + W / 2} y={y - 24} fill={COLORS.gold} fontFamily={FONTS.serifSC} fontSize={34} textAnchor="middle">{d.label}</text> : null}
          </g>
        );
      })}
    </svg>
  );
};
