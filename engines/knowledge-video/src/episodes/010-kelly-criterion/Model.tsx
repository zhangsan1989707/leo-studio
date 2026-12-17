// 010：凯利公式 60 轮对数资金演化曲线（算术均值 vs 凯利 25% vs 梭哈归零）（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { simulateKellyTrajectories } from "../../lib/kelly-criterion";
import { useTheme } from "../../styles";

export const KellyCurveModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const sim = useMemo(() => simulateKellyTrajectories(60, 1956), []);

  const show = p("b11", 0, 0.5);
  const drawEnsemble = lin("b12", 0.05, 0.85);
  const drawAllIn = lin("b15", 0.05, 0.85);
  const drawKelly = lin("b22", 0.05, 0.85);
  const showFormula = p("b26", 0.05, 0.55);

  const X0 = 300;
  const X1 = 1600;
  const Y0 = 710;
  const Y1 = 200;
  const px = (r: number) => X0 + (r / 60) * (X1 - X0);
  // log10 scale from 1 (0) to 2500 (3.4)
  const py = (val: number) => {
    const lv = Math.log10(Math.max(0.8, val));
    const norm = Math.max(0, Math.min(1, lv / 3.4));
    return Y0 - norm * (Y0 - Y1);
  };

  const toPath = (arr: number[], prog: number) => {
    const n = Math.max(2, Math.round(arr.length * prog));
    return arr.slice(0, n).map((v, i) => `${i === 0 ? "M" : "L"}${px(i).toFixed(1)} ${py(v).toFixed(1)}`).join(" ");
  };

  return (
    <AbsoluteFill style={{ opacity: show }}>
      <Tag text="模拟 · 60 轮资金曲线（对数坐标 · 初始 100）" opacity={show * (1 - showFormula * 0.7)} />

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.78 }}>
        <line x1={X0} x2={X1} y1={Y0} y2={Y0} stroke={COLORS.muted} strokeWidth={2} />
        <line x1={X0} x2={X0} y1={Y0} y2={Y1} stroke={COLORS.muted} strokeWidth={2} />
        {/* 初始本金 100 虚线 */}
        <line x1={X0} x2={X1} y1={py(100)} y2={py(100)} stroke={COLORS.muted} strokeOpacity={0.45} strokeDasharray="8 8" />
        <text x={X0 - 16} y={py(100) + 8} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="end">本金 100</text>

        {drawEnsemble > 0.02 ? (
          <g>
            <path d={toPath(sim.ensembleMeanPath, drawEnsemble)} fill="none" stroke={COLORS.blue} strokeWidth={3} strokeDasharray="8 6" />
            {drawEnsemble > 0.7 ? (
              <text x={X1 - 10} y={py(sim.ensembleEnd) - 16} fill={COLORS.blue} fontFamily={FONTS.mono} fontSize={24} textAnchor="end">
                算术平均：{sim.ensembleEnd.toFixed(1)}（假象）
              </text>
            ) : null}
          </g>
        ) : null}

        {drawAllIn > 0.02 ? (
          <g>
            <path d={toPath(sim.allInPath, drawAllIn)} fill="none" stroke={COLORS.red} strokeWidth={4.5} style={{ filter: glow(COLORS.red, 0.7) }} />
            {drawAllIn > 0.7 ? (
              <text x={X1 - 10} y={py(sim.allInEnd) - 18} fill={COLORS.red} fontFamily={FONTS.mono} fontSize={26} textAnchor="end">
                满仓梭哈：{sim.allInEnd.toFixed(2)}（{sim.ruinSharePct}% 濒临归零）
              </text>
            ) : null}
          </g>
        ) : null}

        {drawKelly > 0.02 ? (
          <g>
            <path d={toPath(sim.kellyPath, drawKelly)} fill="none" stroke={COLORS.gold} strokeWidth={5} style={{ filter: glow(COLORS.gold, 0.85) }} />
            {drawKelly > 0.7 ? (
              <text x={X1 - 10} y={py(sim.kellyEnd) - 18} fill={COLORS.gold} fontFamily={FONTS.mono} fontSize={28} textAnchor="end">
                凯利 25% 最优：{sim.kellyEnd.toFixed(2)}
              </text>
            ) : null}
          </g>
        ) : null}
      </svg>

      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
          <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>凯利公式 · KELLY CRITERION</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold, marginTop: 14 }}>
              f* = 25%（半凯利更稳）
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
              乘法世界里，不死比暴富更重要
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
