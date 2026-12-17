// 006：伯克森悖论 200 人二维散点与斜线截断模型（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { simulateBerkson } from "../../lib/berkson-paradox";
import { useTheme } from "../../styles";

export const BerksonScatterModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const sim = useMemo(() => simulateBerkson(200, 115, 1946), []);

  const showAll = p("b11", 0, 0.55);
  const showCut = p("b15", 0.05, 0.75);
  const dimOut = p("b17", 0.05, 0.75);
  const showNegLine = p("b20", 0.05, 0.75);
  const showTop10 = p("b23", 0.05, 0.75);
  const showFormula = p("b26", 0.05, 0.55);

  const X0 = 460;
  const X1 = 1460;
  const Y0 = 720;
  const Y1 = 190;
  const px = (v: number) => X0 + (v / 100) * (X1 - X0);
  const py = (v: number) => Y0 - (v / 100) * (Y0 - Y1);

  const cutProg = lin("b15", 0.05, 0.85);
  // x + y = 115 => from (15, 100) to (100, 15)
  const cx1 = px(15);
  const cy1 = py(100);
  const cx2 = px(100);
  const cy2 = py(15);

  return (
    <AbsoluteFill style={{ opacity: showAll }}>
      <Tag text="模拟 · 200 人伯克森截断散点模型" opacity={showAll * (1 - showFormula * 0.7)} />

      {/* 左侧相关性读数 */}
      <div style={{ position: "absolute", left: 85, top: 180, opacity: showAll * (1 - showFormula * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted }}>
          {showNegLine > 0.2 ? "门槛筛选后相关性" : "全体人群相关性"}
        </div>
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 64,
            color: showNegLine > 0.2 ? COLORS.red : COLORS.blue,
            filter: showNegLine > 0.2 ? glow(COLORS.red, 0.65) : undefined,
            marginTop: 6,
          }}
        >
          {showNegLine > 0.2 ? `r = ${sim.selectedR.toFixed(2)}` : `r = +${sim.allR.toFixed(2)}`}
        </div>
        {showCut > 0.2 ? (
          <div style={{ marginTop: 18, fontFamily: FONTS.mono, fontSize: 24, color: COLORS.gold, opacity: showCut }}>
            入围样本：{sim.selectedCount} / 200
          </div>
        ) : null}
        {showTop10 > 0.2 ? (
          <div style={{ marginTop: 10, fontFamily: FONTS.mono, fontSize: 24, color: COLORS.text, opacity: showTop10 }}>
            双高(≥80)：仅 {sim.topBothCount} 人
          </div>
        ) : null}
      </div>

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.78 }}>
        {/* 坐标轴 */}
        <line x1={X0} x2={X1} y1={Y0} y2={Y0} stroke={COLORS.muted} strokeWidth={2} />
        <line x1={X0} x2={X0} y1={Y0} y2={Y1} stroke={COLORS.muted} strokeWidth={2} />
        <text x={X1} y={Y0 + 38} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={22} textAnchor="end">
          颜值 / 能力 →
        </text>
        <text x={X0 - 18} y={Y1 + 10} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={22} textAnchor="end">
          性格 / 人品 ↑
        </text>

        {/* 被遮挡的左下角阴影区 */}
        {dimOut > 0.02 ? (
          <polygon
            points={`${X0},${Y0} ${X0},${py(100)} ${cx1},${cy1} ${cx2},${cy2} ${X1},${Y0}`}
            fill={COLORS.bg}
            fillOpacity={0.72 * dimOut}
          />
        ) : null}

        {/* 200 个散点 */}
        {sim.points.map((pt, i) => {
          const isTopBoth = pt.looks >= 80 && pt.kindness >= 80;
          const faded = !pt.selected && dimOut > 0.05;
          const op = faded ? 1 - 0.86 * dimOut : 0.92;
          const fill = showTop10 > 0.2 && isTopBoth ? COLORS.gold : pt.selected && dimOut > 0.2 ? COLORS.text : COLORS.blue;
          return (
            <circle
              key={i}
              cx={px(pt.looks)}
              cy={py(pt.kindness)}
              r={showTop10 > 0.2 && isTopBoth ? 8 : 5.5}
              fill={fill}
              fillOpacity={op}
              style={showTop10 > 0.2 && isTopBoth ? { filter: glow(COLORS.gold, 0.8) } : undefined}
            />
          );
        })}

        {/* 门槛斜线 x + y = 115 */}
        {showCut > 0.02 ? (
          <g>
            <line
              x1={cx1}
              y1={cy1}
              x2={cx1 + (cx2 - cx1) * cutProg}
              y2={cy1 + (cy2 - cy1) * cutProg}
              stroke={COLORS.gold}
              strokeWidth={4}
              strokeDasharray="10 8"
              style={{ filter: glow(COLORS.gold, 0.7) }}
            />
            <text x={px(64)} y={py(56)} fill={COLORS.gold} fontFamily={FONTS.mono} fontSize={24} opacity={showCut}>
              总分 ≥ 115 门槛线
            </text>
          </g>
        ) : null}

        {/* 负相关趋势红线 */}
        {showNegLine > 0.02 ? (
          <line
            x1={px(30)}
            y1={py(95)}
            x2={px(30) + (px(95) - px(30)) * showNegLine}
            y2={py(95) + (py(30) - py(95)) * showNegLine}
            stroke={COLORS.red}
            strokeWidth={5}
            style={{ filter: glow(COLORS.red, 0.85) }}
          />
        ) : null}
      </svg>

      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 100, opacity: showFormula }}>
          <div
            style={{
              padding: "44px 72px",
              border: `1px solid ${COLORS.gold}66`,
              background: `${COLORS.bg}E6`,
              borderRadius: 14,
              textAlign: "center",
            }}
          >
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted, letterSpacing: "0.14em" }}>
              碰撞偏倚 · COLLIDER BIAS
            </div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.gold, marginTop: 14 }}>
              独立变量 + 共同门槛 = 虚假负相关
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.text, marginTop: 20 }}>
              不是世界互相排斥，而是你的筛选框切掉了左下角
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
