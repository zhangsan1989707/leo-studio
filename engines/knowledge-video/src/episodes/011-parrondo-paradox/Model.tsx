// 011：帕隆多悖论 400 轮×120 步资金曲线（A 亏、B 亏、A+B 交替反赢）（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { simulateParrondo } from "../../lib/parrondo-paradox";
import { useTheme } from "../../styles";

export const ParrondoCurveModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const sim = useMemo(() => simulateParrondo(120, 400, 1996), []);

  const show = p("b11", 0, 0.5);
  const drawA = lin("b15", 0.05, 0.85);
  const drawB = lin("b16", 0.05, 0.85);
  const drawAB = lin("b19", 0.05, 0.9);
  const showFormula = p("b26", 0.05, 0.55);

  const X0 = 300;
  const X1 = 1600;
  const Y0 = 700;
  const Y1 = 210;
  const px = (s: number) => X0 + (s / 120) * (X1 - X0);
  // range [-1.8, +1.2]
  const py = (v: number) => Y0 - ((v + 1.8) / 3.0) * (Y0 - Y1);

  const toPath = (arr: number[], prog: number) => {
    const n = Math.max(2, Math.round(arr.length * prog));
    return arr.slice(0, n).map((v, i) => `${i === 0 ? "M" : "L"}${px(i).toFixed(1)} ${py(v).toFixed(1)}`).join(" ");
  };

  return (
    <AbsoluteFill style={{ opacity: show }}>
      <Tag text="模拟 · 400 轮 × 120 步帕隆多收益曲线" opacity={show * (1 - showFormula * 0.7)} />

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.78 }}>
        <line x1={X0} x2={X1} y1={Y0} y2={Y0} stroke={COLORS.muted} strokeWidth={2} />
        <line x1={X0} x2={X0} y1={Y0} y2={Y1} stroke={COLORS.muted} strokeWidth={2} />
        {/* 盈亏零线 */}
        <line x1={X0} x2={X1} y1={py(0)} y2={py(0)} stroke={COLORS.muted} strokeOpacity={0.55} strokeDasharray="8 8" />
        <text x={X0 - 16} y={py(0) + 8} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="end">0.00</text>

        {drawA > 0.02 ? (
          <g>
            <path d={toPath(sim.curveA, drawA)} fill="none" stroke={COLORS.red} strokeWidth={4} />
            {drawA > 0.7 ? (
              <text x={X1 - 12} y={py(sim.endA) - 12} fill={COLORS.red} fontFamily={FONTS.mono} fontSize={24} textAnchor="end">
                单玩 A：{sim.endA.toFixed(2)}
              </text>
            ) : null}
          </g>
        ) : null}

        {drawB > 0.02 ? (
          <g>
            <path d={toPath(sim.curveB, drawB)} fill="none" stroke={COLORS.blue} strokeWidth={4} />
            {drawB > 0.7 ? (
              <text x={X1 - 12} y={py(sim.endB) + 28} fill={COLORS.blue} fontFamily={FONTS.mono} fontSize={24} textAnchor="end">
                单玩 B：{sim.endB.toFixed(2)}
              </text>
            ) : null}
          </g>
        ) : null}

        {drawAB > 0.02 ? (
          <g>
            <path d={toPath(sim.curveAB, drawAB)} fill="none" stroke={COLORS.gold} strokeWidth={5.5} style={{ filter: glow(COLORS.gold, 0.9) }} />
            {drawAB > 0.7 ? (
              <text x={X1 - 12} y={py(sim.endAB) - 16} fill={COLORS.gold} fontFamily={FONTS.mono} fontSize={28} textAnchor="end">
                交替 A+B：+{sim.endAB.toFixed(2)}（反败为胜！）
              </text>
            ) : null}
          </g>
        ) : null}
      </svg>

      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
          <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>布朗棘轮 · BROWNIAN RATCHET</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.gold, marginTop: 14 }}>
              坏游戏 A 打破陷阱 + 坏游戏 B 锁住收益 = 净赢
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
              随机扰动叠加非对称结构，也能把劣势扭转为上升通道
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
