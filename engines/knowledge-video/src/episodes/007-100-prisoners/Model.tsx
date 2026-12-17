// 007：100 抽屉 10×10 矩阵 + 闭环链条 + 1000 局蒙特卡洛对比（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { buildBoxes, simulatePrisoners } from "../../lib/100-prisoners";
import { useTheme } from "../../styles";

export const PrisonersLoopModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const room = useMemo(() => buildBoxes(100, 2003), []);
  const sim = useMemo(() => simulatePrisoners(1000, 100, 2026), []);

  const showGrid = p("b11", 0, 0.5) * (1 - p("b21", 0, 0.35));
  const traceProg = lin("b13", 0.05, 0.9);
  const showLoop = p("b15", 0.05, 0.75);
  const show50Rule = p("b17", 0.05, 0.6);

  const showSim = p("b21", 0.08, 0.5);
  const barProg = p("b23", 0.05, 0.75);
  const showFormula = p("b26", 0.05, 0.55);

  // 取前 18 个节点演示一条优雅的闭环链
  const firstCycle = room.cycles[0] ?? [];
  const activeSet = useMemo(() => new Set(firstCycle.slice(0, Math.max(1, Math.round(firstCycle.length * traceProg)))), [firstCycle, traceProg]);

  return (
    <AbsoluteFill>
      {showGrid > 0.02 ? (
        <AbsoluteFill style={{ opacity: showGrid }}>
          <Tag text="模拟 · 100 抽屉置换闭环追踪" opacity={showGrid} />
          <div style={{ position: "absolute", left: 100, top: 185, width: 420 }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted }}>策略核心：顺藤摸瓜</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 44, color: COLORS.gold, marginTop: 12 }}>
              打开自己编号 → 按纸条跳
            </div>
            {showLoop > 0.1 ? (
              <div style={{ marginTop: 28, fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.text, lineHeight: 1.5, opacity: showLoop }}>
                100 个抽屉天然分成若干条首尾相连的闭环
              </div>
            ) : null}
            {show50Rule > 0.1 ? (
              <div style={{ marginTop: 22, fontFamily: FONTS.mono, fontSize: 30, color: COLORS.gold, opacity: show50Rule }}>
                最长闭环 ≤ 50 → 全员生还！
              </div>
            ) : null}
          </div>

          <div
            style={{
              position: "absolute",
              right: 120,
              top: 155,
              display: "grid",
              gridTemplateColumns: "repeat(10, 62px)",
              gap: 8,
            }}
          >
            {room.boxes.map((val, idx) => {
              const inLoop = activeSet.has(idx);
              return (
                <div
                  key={idx}
                  style={{
                    height: 54,
                    borderRadius: 6,
                    border: `1.5px solid ${inLoop ? COLORS.gold : COLORS.muted}77`,
                    background: inLoop ? `${COLORS.gold}2E` : `${COLORS.bg}CC`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontFamily: FONTS.mono,
                    fontSize: 18,
                    color: inLoop ? COLORS.gold : COLORS.muted,
                    boxShadow: inLoop ? `0 0 14px ${COLORS.gold}55` : undefined,
                  }}
                >
                  {inLoop ? `${val + 1}` : `${idx + 1}`}
                </div>
              );
            })}
          </div>
        </AbsoluteFill>
      ) : null}

      {showSim > 0.02 ? (
        <AbsoluteFill style={{ opacity: showSim }}>
          <Tag text="模拟 · 1000 局蒙特卡洛实战验证" opacity={showSim * (1 - showFormula * 0.7)} />
          <div style={{ position: "absolute", left: 280, top: 220, width: 1360, opacity: 1 - showFormula * 0.78 }}>
            <div style={{ marginBottom: 42 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>
                <span>随机盲抽策略</span>
                <span style={{ fontFamily: FONTS.mono, color: COLORS.red }}>0 / 1000 局（理论 0.000…08%）</span>
              </div>
              <div style={{ height: 34, background: `${COLORS.muted}25`, borderRadius: 8, marginTop: 12, overflow: "hidden" }}>
                <div style={{ width: "0.4%", height: "100%", background: COLORS.red }} />
              </div>
            </div>

            <div>
              <div style={{ display: "flex", justifyContent: "space-between", fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.gold }}>
                <span>置换闭环策略（顺号追踪）</span>
                <span style={{ fontFamily: FONTS.mono, color: COLORS.gold, filter: glow(COLORS.gold, 0.5) }}>
                  {Math.round(sim.loopWins * barProg)} / {sim.trials} 局（{sim.loopRatePct}%）
                </span>
              </div>
              <div style={{ height: 46, background: `${COLORS.muted}25`, borderRadius: 8, marginTop: 12, overflow: "hidden" }}>
                <div
                  style={{
                    width: `${sim.loopRatePct * barProg}%`,
                    height: "100%",
                    background: COLORS.gold,
                    boxShadow: `0 0 28px ${COLORS.gold}88`,
                  }}
                />
              </div>
            </div>
          </div>

          {showFormula > 0.02 ? (
            <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
              <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>渐近生还概率 · ASYMPTOTIC LIMIT</div>
                <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold, marginTop: 14 }}>
                  1 - ln 2 ≈ 30.69%（精确 31.18%）
                </div>
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
                  闭环策略把 100 次独立赌博，捆绑成 1 次共同命运
                </div>
              </div>
            </AbsoluteFill>
          ) : null}
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
