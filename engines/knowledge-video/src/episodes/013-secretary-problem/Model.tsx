// 013：秘书问题 24 候选人扫描演示 + n=100 精确最优停止曲线（37% 峰顶 37.1%）（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { computeSecretaryCurve, sampleCandidateRun } from "../../lib/secretary-problem";
import { useTheme } from "../../styles";

export const SecretaryCurveModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const run = useMemo(() => sampleCandidateRun(24, 1960), []);
  const exact = useMemo(() => computeSecretaryCurve(100), []);

  const showBars = p("b11", 0, 0.5) * (1 - p("b16", 0, 0.35));
  const scanProg = lin("b12", 0.05, 0.92);

  const showCurve = p("b16", 0.08, 0.5);
  const drawCurve = lin("b17", 0.05, 0.9);
  const mark37 = p("b20", 0.05, 0.65);
  const showFormula = p("b26", 0.05, 0.55);

  const X0 = 320;
  const X1 = 1600;
  const Y0 = 700;
  const Y1 = 220;
  const px = (r: number) => X0 + (r / 100) * (X1 - X0);
  const py = (pct: number) => Y0 - (pct / 45) * (Y0 - Y1);

  const curveSteps = Math.max(2, Math.round(exact.curve.length * Math.max(0.05, drawCurve)));
  const curvePath = exact.curve
    .slice(0, curveSteps)
    .map((pt, i) => `${i === 0 ? "M" : "L"}${px(pt.r).toFixed(1)} ${py(pt.probPct).toFixed(1)}`)
    .join(" ");

  return (
    <AbsoluteFill>
      {showBars > 0.02 ? (
        <AbsoluteFill style={{ opacity: showBars }}>
          <Tag text="模拟 · 24 位候选人前 37% 观察标杆" opacity={showBars} />
          <div style={{ position: "absolute", left: 210, top: 220, width: 1500, height: 460, display: "flex", alignItems: "flex-end", gap: 14 }}>
            {run.scores.map((sc, idx) => {
              const revealed = idx <= Math.round(run.scores.length * scanProg);
              const isSkip = idx < run.skipCount;
              const isPick = idx === run.pickedIndex && revealed;
              const bg = isPick ? COLORS.gold : isSkip ? COLORS.blue : COLORS.muted;
              return (
                <div
                  key={idx}
                  style={{
                    flex: 1,
                    height: revealed ? `${sc}%` : "4%",
                    background: bg,
                    borderRadius: "6px 6px 0 0",
                    opacity: revealed ? (isPick ? 1 : 0.72) : 0.2,
                    boxShadow: isPick ? `0 0 24px ${COLORS.gold}88` : undefined,
                  }}
                />
              );
            })}
          </div>
          <div style={{ position: "absolute", left: 210, top: 705, fontFamily: FONTS.mono, fontSize: 24, color: COLORS.blue }}>
            前 37% 观察区（只记最高标杆 {run.benchmark} 分，不录用）
          </div>
        </AbsoluteFill>
      ) : null}

      {showCurve > 0.02 ? (
        <AbsoluteFill style={{ opacity: showCurve }}>
          <Tag text="精确计算 · n=100 跳过前 r 人选中第 1 名概率" opacity={showCurve * (1 - showFormula * 0.7)} />
          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.78 }}>
            <line x1={X0} x2={X1} y1={Y0} y2={Y0} stroke={COLORS.muted} strokeWidth={2} />
            <line x1={X0} x2={X0} y1={Y0} y2={Y1} stroke={COLORS.muted} strokeWidth={2} />
            <path d={curvePath} fill="none" stroke={COLORS.gold} strokeWidth={5} style={{ filter: glow(COLORS.gold, 0.7) }} />

            {mark37 > 0.05 ? (
              <g opacity={mark37}>
                <line x1={px(37)} x2={px(37)} y1={Y0} y2={py(37.1)} stroke={COLORS.gold} strokeDasharray="8 8" strokeWidth={2.5} />
                <circle cx={px(37)} cy={py(37.1)} r={10} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.9) }} />
                <text x={px(37) + 18} y={py(37.1) - 16} fill={COLORS.gold} fontFamily={FONTS.mono} fontSize={28}>
                  最优观察 37% → 胜率 {exact.bestProbPct}%
                </text>
              </g>
            ) : null}
          </svg>

          {showFormula > 0.02 ? (
            <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
              <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>最优停止理论 · OPTIMAL STOPPING</div>
                <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold, marginTop: 14 }}>
                  1 / e ≈ 36.79%
                </div>
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
                  先用 37% 校准尺子，再用 63% 果断出手
                </div>
              </div>
            </AbsoluteFill>
          ) : null}
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
