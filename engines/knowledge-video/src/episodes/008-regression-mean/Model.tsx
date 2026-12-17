// 008：回归均值 120 名飞行员两次飞行成绩回落模型（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { simulateFlights } from "../../lib/regression-mean";
import { useTheme } from "../../styles";

export const RegressionFlightModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const sim = useMemo(() => simulateFlights(120, 75, 6, 10, 1973), []);

  const show = p("b11", 0, 0.5);
  const move = lin("b15", 0.05, 0.85);
  const showPraised = p("b17", 0.05, 0.6);
  const showScolded = p("b18", 0.05, 0.6);
  const showFormula = p("b26", 0.05, 0.55);

  const X1 = 560;
  const X2 = 1360;
  const Y0 = 720;
  const Y1 = 190;
  const py = (score: number) => Y0 - ((Math.max(40, Math.min(105, score)) - 40) / 65) * (Y0 - Y1);

  return (
    <AbsoluteFill style={{ opacity: show }}>
      <Tag text="模拟 · 120 名飞行员两次成绩回归均值" opacity={show * (1 - showFormula * 0.7)} />

      {/* 左侧夸奖组回落读数 */}
      <div style={{ position: "absolute", left: 85, top: 200, opacity: showPraised * (1 - showFormula * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.red }}>超常被夸组（≥88）</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 58, color: COLORS.red, marginTop: 6 }}>
          {sim.praisedDropAvg.toFixed(1)} 分
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 24, color: COLORS.muted, marginTop: 6 }}>
          {sim.praisedDropRatePct}% 退步
        </div>
      </div>

      {/* 右侧挨骂组反弹读数 */}
      <div style={{ position: "absolute", right: 85, top: 200, textAlign: "right", opacity: showScolded * (1 - showFormula * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.gold }}>失常挨骂组（≤62）</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 58, color: COLORS.gold, filter: glow(COLORS.gold, 0.6), marginTop: 6 }}>
          +{sim.scoldedGainAvg.toFixed(1)} 分
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 24, color: COLORS.muted, marginTop: 6 }}>
          {sim.scoldedGainRatePct}% 进步
        </div>
      </div>

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.78 }}>
        {/* 75 分均值基准线 */}
        <line x1={X1 - 60} x2={X2 + 60} y1={py(75)} y2={py(75)} stroke={COLORS.gold} strokeWidth={2.5} strokeDasharray="10 8" strokeOpacity={0.7} />
        <text x={X2 + 74} y={py(75) + 8} fill={COLORS.gold} fontFamily={FONTS.mono} fontSize={24}>均值 75</text>

        <text x={X1} y={Y0 + 42} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={24} textAnchor="middle">第 1 次飞行</text>
        <text x={X2} y={Y0 + 42} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={24} textAnchor="middle">第 2 次飞行</text>

        {sim.flights.slice(0, 70).map((f, i) => {
          const isHigh = f.tag === "praised";
          const isLow = f.tag === "scolded";
          const col = isHigh ? COLORS.red : isLow ? COLORS.gold : COLORS.muted;
          const op = isHigh || isLow ? 0.85 : 0.16;
          const yA = py(f.firstScore);
          const yB = py(f.secondScore);
          const curX = X1 + (X2 - X1) * move;
          const curY = yA + (yB - yA) * move;
          return (
            <g key={i}>
              <line x1={X1} y1={yA} x2={curX} y2={curY} stroke={col} strokeWidth={isHigh || isLow ? 2.4 : 1} strokeOpacity={op} />
              <circle cx={X1} cy={yA} r={isHigh || isLow ? 5.5 : 3} fill={col} fillOpacity={op} />
              {move > 0.05 ? <circle cx={curX} cy={curY} r={isHigh || isLow ? 5.5 : 3} fill={col} fillOpacity={op} /> : null}
            </g>
          );
        })}
      </svg>

      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
          <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>回归均值 · REGRESSION TO THE MEAN</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 58, color: COLORS.gold, marginTop: 14 }}>
              表现 = 真实实力 + 随机运气
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
              极端发挥后大概率回落，和夸骂本身毫无因果
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
