import React from "react";
import { useTheme } from "../styles";

export type CurveSeries = {
  points: [number, number][]; // 数据坐标
  color?: string;
  // 画出的比例（0–1，按横轴推进）
  progress?: number;
  width?: number;
  dashed?: boolean;
  opacity?: number;
  glowing?: boolean;
};

export type CurveMark = {
  x: number;
  y: number;
  label?: string;
  sub?: string;
  color?: string;
  // 0–1 的出现程度
  show?: number;
  labelSide?: "top" | "topLeft" | "bottom" | "left" | "right";
  big?: boolean;
};

type Props = {
  x: number;
  y: number;
  width: number;
  height: number;
  xDomain: [number, number];
  yDomain: [number, number];
  series: CurveSeries[];
  marks?: CurveMark[];
  xTicks?: { v: number; label: string }[];
  yTicks?: { v: number; label: string }[];
  xLabel?: string;
  yLabel?: string;
  // 示意图：右上角显示“示意图”
  schematic?: boolean;
  axisOpacity?: number;
  // 坐标轴与标签是否显示（0–1）
  frameOpacity?: number;
  // 竖直标记线（如“停止喂食”）
  vlines?: { x: number; label?: string; show?: number; color?: string }[];
};

// 带辉光的曲线：可逐渐画出、标注点位、加“示意图”角标
export const GlowCurve: React.FC<Props> = ({
  x,
  y,
  width,
  height,
  xDomain,
  yDomain,
  series,
  marks = [],
  xTicks = [],
  yTicks = [],
  xLabel,
  yLabel,
  schematic,
  frameOpacity = 1,
  vlines = [],
}) => {
  const { COLORS, FONTS, glow } = useTheme();
  const sx = (v: number) => ((v - xDomain[0]) / (xDomain[1] - xDomain[0])) * width;
  const sy = (v: number) => height - ((v - yDomain[0]) / (yDomain[1] - yDomain[0])) * height;

  const pathOf = (s: CurveSeries) => {
    const p = s.progress ?? 1;
    const xEnd = xDomain[0] + (xDomain[1] - xDomain[0]) * p;
    const pts: [number, number][] = [];
    for (let i = 0; i < s.points.length; i++) {
      const [px, py] = s.points[i];
      if (px <= xEnd) pts.push([px, py]);
      else {
        const [qx, qy] = s.points[i - 1] ?? [px, py];
        const t = (xEnd - qx) / (px - qx || 1);
        pts.push([xEnd, qy + (py - qy) * t]);
        break;
      }
    }
    if (pts.length < 2) return "";
    return pts.map(([a, b], i) => `${i ? "L" : "M"}${sx(a).toFixed(2)},${sy(b).toFixed(2)}`).join(" ");
  };

  return (
    <div style={{ position: "absolute", left: x, top: y, width, height }}>
      <svg width={width} height={height} style={{ overflow: "visible", position: "absolute", inset: 0 }}>
        <g opacity={frameOpacity}>
          <line x1={0} y1={height} x2={width} y2={height} stroke={COLORS.muted} strokeWidth={1.5} />
          <line x1={0} y1={0} x2={0} y2={height} stroke={COLORS.muted} strokeWidth={1.5} />
          {xTicks.map((t) => (
            <g key={`x${t.v}`}>
              <line x1={sx(t.v)} y1={height} x2={sx(t.v)} y2={height + 8} stroke={COLORS.muted} />
              <text x={sx(t.v)} y={height + 36} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="middle">
                {t.label}
              </text>
            </g>
          ))}
          {yTicks.map((t) => (
            <g key={`y${t.v}`}>
              <line x1={-8} y1={sy(t.v)} x2={0} y2={sy(t.v)} stroke={COLORS.muted} />
              <text x={-16} y={sy(t.v) + 7} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="end">
                {t.label}
              </text>
            </g>
          ))}
          {xLabel ? (
            <text x={width} y={height + 72} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={26} textAnchor="end">
              {xLabel}
            </text>
          ) : null}
          {yLabel ? (
            <text x={0} y={-24} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={26} textAnchor="start">
              {yLabel}
            </text>
          ) : null}
        </g>
        {vlines.map((v, i) => (
          <g key={`v${i}`} opacity={v.show ?? 1}>
            <line x1={sx(v.x)} y1={-10} x2={sx(v.x)} y2={height} stroke={v.color ?? COLORS.red} strokeWidth={2} strokeDasharray="6 8" />
            {v.label ? (
              <text x={sx(v.x) + 12} y={14} fill={v.color ?? COLORS.red} fontFamily={FONTS.serifSC} fontSize={24}>
                {v.label}
              </text>
            ) : null}
          </g>
        ))}
        {series.map((s, i) => (
          <path
            key={i}
            d={pathOf(s)}
            fill="none"
            stroke={s.color ?? COLORS.gold}
            strokeWidth={s.width ?? 4}
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeDasharray={s.dashed ? "10 10" : undefined}
            opacity={s.opacity ?? 1}
            style={{ filter: s.glowing === false ? undefined : glow(s.color ?? COLORS.gold, 0.7) }}
          />
        ))}
        {marks.map((m, i) => {
          const show = m.show ?? 1;
          if (show <= 0) return null;
          const c = m.color ?? COLORS.gold;
          const px = sx(m.x);
          const py = sy(m.y);
          const side = m.labelSide ?? "top";
          const lx = side === "left" || side === "topLeft" ? px - 22 : side === "right" ? px + 22 : px;
          const ly = side === "top" || side === "topLeft" ? py - (m.big ? 40 : 28) : side === "bottom" ? py + 50 : py + 8;
          const anchor = side === "left" || side === "topLeft" ? "end" : side === "right" ? "start" : "middle";
          return (
            <g key={i} opacity={show}>
              <line x1={px} y1={py} x2={px} y2={height} stroke={c} strokeOpacity={0.35} strokeDasharray="4 6" />
              <circle cx={px} cy={py} r={(m.big ? 11 : 8) * (0.6 + 0.4 * show)} fill={c} style={{ filter: glow(c, 0.8) }} />
              {m.label ? (
                <text x={lx} y={ly} fill={c} fontFamily={FONTS.mono} fontWeight={500} fontSize={m.big ? 44 : 30} textAnchor={anchor} style={{ filter: glow(c, 0.5) }}>
                  {m.label}
                </text>
              ) : null}
              {m.sub ? (
                <text x={lx} y={ly - (m.big ? 52 : 38)} fill={COLORS.text} fontFamily={FONTS.serifSC} fontSize={24} textAnchor={anchor} opacity={0.8}>
                  {m.sub}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
      {schematic ? (
        <div
          style={{
            position: "absolute",
            right: 0,
            top: -44,
            fontFamily: FONTS.serifSC,
            fontSize: 24,
            color: COLORS.muted,
            border: `1px solid ${COLORS.muted}`,
            padding: "2px 12px",
            borderRadius: 4,
          }}
        >
          示意图
        </div>
      ) : null}
    </div>
  );
};
