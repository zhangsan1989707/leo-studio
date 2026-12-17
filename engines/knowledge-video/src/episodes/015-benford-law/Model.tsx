// 015：本福德定律首位数字 1..9 理论/1000 笔自然账本/假账对比柱图（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { benfordDistribution, simulateNaturalLedger } from "../../lib/benford-law";
import { useTheme } from "../../styles";

export const BenfordBarModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const dist = useMemo(() => benfordDistribution(), []);
  const ledger = useMemo(() => simulateNaturalLedger(1000, 1938), []);

  const showTheory = p("b11", 0, 0.55);
  const showSim = p("b13", 0.05, 0.7);
  const showFake = p("b23", 0.05, 0.75);
  const showFormula = p("b26", 0.05, 0.55);

  return (
    <AbsoluteFill style={{ opacity: showTheory }}>
      <Tag text="模拟 · 1000 笔自然账本 vs 假账首位分布" opacity={showTheory * (1 - showFormula * 0.7)} />

      {/* 图例 */}
      <div style={{ position: "absolute", right: 170, top: 165, display: "flex", gap: 32, fontFamily: FONTS.serifSC, fontSize: 22, opacity: 1 - showFormula * 0.78 }}>
        <div style={{ color: COLORS.gold }}>■ 自然账本（1 占 {ledger.digit1Pct}%）</div>
        {showFake > 0.1 ? <div style={{ color: COLORS.red }}>■ 人工假账（1 跌到 11.4%）</div> : null}
      </div>

      {/* 1..9 柱状图 */}
      <div
        style={{
          position: "absolute",
          left: 220,
          top: 230,
          width: 1480,
          height: 460,
          display: "flex",
          alignItems: "flex-end",
          gap: 28,
          opacity: 1 - showFormula * 0.78,
        }}
      >
        {dist.map((item, idx) => {
          const simPct = ledger.countsPct[idx];
          const realH = (simPct / 34) * 100 * Math.max(0.2, showTheory);
          const fakeH = (item.fakePct / 34) * 100 * showFake;
          return (
            <div key={item.digit} style={{ flex: 1, height: "100%", display: "flex", flexDirection: "column", justifyContent: "flex-end", alignItems: "center" }}>
              <div style={{ width: "100%", height: "86%", display: "flex", alignItems: "flex-end", justifyContent: "center", gap: 8 }}>
                <div
                  style={{
                    width: showFake > 0.1 ? "46%" : "72%",
                    height: `${realH}%`,
                    background: item.digit === 1 ? COLORS.gold : `${COLORS.gold}BB`,
                    borderRadius: "8px 8px 0 0",
                    boxShadow: item.digit === 1 ? `0 0 24px ${COLORS.gold}88` : undefined,
                  }}
                />
                {showFake > 0.05 ? (
                  <div
                    style={{
                      width: "46%",
                      height: `${fakeH}%`,
                      background: COLORS.red,
                      borderRadius: "8px 8px 0 0",
                      opacity: showFake,
                    }}
                  />
                ) : null}
              </div>
              <div style={{ fontFamily: FONTS.mono, fontSize: 28, color: item.digit === 1 ? COLORS.gold : COLORS.text, marginTop: 12 }}>
                {item.digit}
              </div>
              <div style={{ fontFamily: FONTS.mono, fontSize: 18, color: COLORS.muted }}>
                {showSim > 0.2 ? `${simPct}%` : `${item.theoryPct}%`}
              </div>
            </div>
          );
        })}
      </div>

      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
          <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>本福德定律 · BENFORD&apos;S LAW</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 60, color: COLORS.gold, filter: glow(COLORS.gold, 0.5), marginTop: 14 }}>
              P(d) = log₁₀(1 + 1/d)
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
              从 1 翻倍到 2 要涨 100%，从 9 跨到 10 只需涨 11%
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
