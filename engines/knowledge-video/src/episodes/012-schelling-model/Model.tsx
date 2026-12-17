// 012：谢林隔离模型 16×16 城市棋盘逐帧迁移演化（49% → 81%）（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { simulateSchelling } from "../../lib/schelling-model";
import { useTheme } from "../../styles";

export const SchellingGridModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const sim = useMemo(() => simulateSchelling(16, 0.34, 20, 1971), []);

  const show = p("b11", 0, 0.5);
  const stepProg = lin("b15", 0, 0.98) * 0.5 + lin("b18", 0, 0.98) * 0.5;
  const showFormula = p("b26", 0.05, 0.55);

  const snapIdx = Math.min(sim.snapshots.length - 1, Math.round(stepProg * (sim.snapshots.length - 1)));
  const snap = sim.snapshots[snapIdx];

  return (
    <AbsoluteFill style={{ opacity: show }}>
      <Tag text="模拟 · 16×16 谢林城市迁移模型（温和门槛 34%）" opacity={show * (1 - showFormula * 0.7)} />

      {/* 左侧读数 */}
      <div style={{ position: "absolute", left: 105, top: 205, width: 420, opacity: 1 - showFormula * 0.78 }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted }}>同类邻居平均占比</div>
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 78,
            color: snap.sameNeighborPct >= 70 ? COLORS.gold : COLORS.text,
            filter: snap.sameNeighborPct >= 70 ? glow(COLORS.gold, 0.7) : undefined,
            marginTop: 10,
          }}
        >
          {snap.sameNeighborPct}%
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 26, color: COLORS.muted, marginTop: 16 }}>
          迁移回合：第 {snap.step} 轮
        </div>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.text, marginTop: 22, lineHeight: 1.5 }}>
          每个人只要求周围有 1/3 同类，却亲手造出 81% 高度分裂的城市
        </div>
      </div>

      {/* 右侧 16×16 城市棋盘 */}
      <div
        style={{
          position: "absolute",
          right: 170,
          top: 150,
          display: "grid",
          gridTemplateColumns: "repeat(16, 36px)",
          gap: 4,
          opacity: 1 - showFormula * 0.78,
        }}
      >
        {snap.grid.map((cell, idx) => {
          const bg = cell === 1 ? COLORS.red : cell === 2 ? COLORS.blue : `${COLORS.muted}1A`;
          return (
            <div
              key={idx}
              style={{
                width: 36,
                height: 36,
                borderRadius: 5,
                background: bg,
                border: cell === 0 ? `1px solid ${COLORS.muted}33` : "none",
              }}
            />
          );
        })}
      </div>

      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
          <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>微观动机与宏观行为 · EMERGENCE</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.gold, marginTop: 14 }}>
              34% 微小偏好 → 81% 彻底隔离
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
              宏观极端分裂，不需要极端分子，只需一次次连锁搬家
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
