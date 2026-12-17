// 004：60 分钟公交时间尺 + 40 位乘客随机落点 + 公式卡片（b10–b25）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { simulatePassengerDrops } from "../../lib/waiting-paradox";
import { useTheme } from "../../styles";

export const WaitingRulerModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const sim = useMemo(() => simulatePassengerDrops(2018, 40), []);

  const showRuler = p("b10", 0, 0.45);
  const showUniform = p("b11", 0, 0.5);
  const show5 = p("b12", 0, 0.45);
  const morphBunch = p("b13", 0.08, 0.85);
  const dropProg = lin("b16", 0.05, 0.92);
  const hlLong = p("b17", 0.05, 0.65);
  const show90 = p("b19", 0, 0.45);
  const show82 = p("b20", 0, 0.5);
  const show10 = p("b21", 0.1, 0.75);
  const showBars3 = p("b23", 0.05, 0.55) * (1 - p("b24", 0, 0.35));
  const showFormula = p("b24", 0.05, 0.55);
  const hlVar = p("b25", 0.05, 0.55);

  const X0 = 200;
  const X1 = 1720;
  const Y = 460;
  const toX = (t: number) => X0 + (t / 60) * (X1 - X0);

  // 6 辆车的位置：均匀 [0,10,20,30,40,50,60] -> 串车 [0,2,20,22,40,42,60]
  const uniformMarks = [0, 10, 20, 30, 40, 50, 60];
  const bunchedMarks = [0, 2, 20, 22, 40, 42, 60];
  const curMarks = uniformMarks.map((u, i) => u + (bunchedMarks[i] - u) * morphBunch);

  const waitVal = show10 > 0.2 ? 5.0 + 3.2 + 1.8 * show10 : show82 > 0.05 ? 5.0 + 3.2 * show82 : 5.0;
  const visibleDrops = Math.round(sim.drops.length * dropProg);

  return (
    <AbsoluteFill style={{ opacity: showRuler }}>
      <Tag text={morphBunch > 0.5 ? "模拟 · 2 分钟 / 18 分钟交替发车（均值仍 10 分钟）" : "模拟 · 60 分钟公交时间轴"} opacity={showRuler} />

      {/* 右上角实时等待时间读数 */}
      <div style={{ position: "absolute", right: 110, top: 130, textAlign: "right", opacity: show5 * (1 - showFormula * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted }}>乘客平均等待时间</div>
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 76,
            color: show10 > 0.3 ? COLORS.red : show82 > 0.2 ? COLORS.gold : COLORS.text,
            filter: show82 > 0.2 ? glow(show10 > 0.3 ? COLORS.red : COLORS.gold, 0.6) : undefined,
            marginTop: 4,
          }}
        >
          {waitVal.toFixed(1)} <span style={{ fontSize: 28, color: COLORS.muted }}>分钟</span>
        </div>
        {show90 > 0.1 && show10 < 0.2 ? (
          <div style={{ fontFamily: FONTS.mono, fontSize: 28, color: COLORS.gold, marginTop: 6, opacity: show90 }}>
            90% 落入 18 分钟长间隔
          </div>
        ) : null}
      </div>

      {/* 左侧均值不变提示 */}
      <div style={{ position: "absolute", left: 110, top: 145, opacity: showUniform * (1 - showFormula * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted }}>平均发车间隔 μ</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 58, color: COLORS.text, marginTop: 4 }}>10.0 分钟</div>
      </div>

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.75 }}>
        {/* 间隔色块 */}
        {curMarks.slice(0, -1).map((m, i) => {
          const xStart = toX(m);
          const xEnd = toX(curMarks[i + 1]);
          const isLong = i % 2 === 1;
          const bg = morphBunch > 0.4 && isLong ? COLORS.gold : COLORS.blue;
          const op = morphBunch > 0.4 ? (isLong ? 0.14 + 0.16 * hlLong : 0.08) : 0.1;
          return (
            <g key={i}>
              <rect x={xStart + 3} y={Y - 36} width={Math.max(2, xEnd - xStart - 6)} height={72} rx={8} fill={bg} opacity={op} />
              {morphBunch > 0.55 ? (
                <text x={(xStart + xEnd) / 2} y={Y + 72} fill={isLong ? COLORS.gold : COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="middle">
                  {isLong ? "18m" : "2m"}
                </text>
              ) : (
                <text x={(xStart + xEnd) / 2} y={Y + 72} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="middle" opacity={showUniform}>
                  10m
                </text>
              )}
            </g>
          );
        })}

        {/* 主时间轴线 */}
        <line x1={X0} x2={X1} y1={Y} y2={Y} stroke={COLORS.text} strokeWidth={3} strokeOpacity={0.6} />

        {/* 7 个公交到达刻度 */}
        {curMarks.map((m, i) => {
          const x = toX(m);
          return (
            <g key={i}>
              <line x1={x} x2={x} y1={Y - 46} y2={Y + 46} stroke={COLORS.gold} strokeWidth={3.5} />
              <circle cx={x} cy={Y - 46} r={7} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.6) }} />
            </g>
          );
        })}

        {/* 40 颗随机乘客落点 */}
        {sim.drops.slice(0, visibleDrops).map((d, i) => {
          const x = toX(d.t);
          const col = d.inLong ? COLORS.gold : COLORS.blue;
          return (
            <g key={i}>
              <line x1={x} x2={x} y1={Y - 125} y2={Y - 6} stroke={col} strokeOpacity={0.22} strokeWidth={1.2} />
              <circle cx={x} cy={Y - 10 - (i % 4) * 14} r={5.5} fill={col} style={d.inLong ? { filter: glow(COLORS.gold, 0.5) } : undefined} />
            </g>
          );
        })}
      </svg>

      {/* b23 三级对比浮层 */}
      {showBars3 > 0.05 ? (
        <div
          style={{
            position: "absolute",
            left: 360,
            top: 580,
            width: 1200,
            display: "flex",
            gap: 36,
            opacity: showBars3,
          }}
        >
          {[
            { label: "严格准点（σ=0）", val: "5.0 分钟", col: COLORS.blue },
            { label: "2/18 交替（σ=8）", val: "8.2 分钟", col: COLORS.gold },
            { label: "完全随机（σ=10）", val: "10.0 分钟", col: COLORS.red },
          ].map((b) => (
            <div key={b.label} style={{ flex: 1, padding: "20px 24px", background: `${COLORS.bg}DD`, border: `1px solid ${b.col}55`, borderRadius: 12, textAlign: "center" }}>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted }}>{b.label}</div>
              <div style={{ fontFamily: FONTS.mono, fontSize: 44, color: b.col, marginTop: 8 }}>{b.val}</div>
            </div>
          ))}
        </div>
      ) : null}

      {/* b24-b25 公式揭晓 */}
      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 100, opacity: showFormula }}>
          <div
            style={{
              padding: "44px 72px",
              border: `1px solid ${COLORS.gold}66`,
              background: `${COLORS.bg}DD`,
              borderRadius: 14,
              textAlign: "center",
              boxShadow: `0 0 50px ${COLORS.gold}22`,
            }}
          >
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted, letterSpacing: "0.14em", marginBottom: 16 }}>
              检查悖论恒等式 · RENEWAL THEORY
            </div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold, filter: glow(COLORS.gold, 0.7) }}>
              平均等待 = μ / 2 + σ² / 2μ
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: hlVar > 0.3 ? COLORS.red : COLORS.text, marginTop: 22 }}>
              发车越不稳定（方差 σ² 越大），你等得越久
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
