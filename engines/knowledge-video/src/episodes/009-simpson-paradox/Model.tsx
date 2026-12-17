// 009：辛普森悖论 BMJ 1986 肾结石分组 vs 合并权重翻转（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { computeKidneyParadox } from "../../lib/simpson-paradox";
import { useTheme } from "../../styles";

export const SimpsonBarModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const data = useMemo(() => computeKidneyParadox(), []);

  const showSmall = p("b11", 0, 0.55);
  const showLarge = p("b14", 0, 0.55);
  const showWeights = p("b18", 0.05, 0.7);
  const showFormula = p("b26", 0.05, 0.55);

  return (
    <AbsoluteFill style={{ opacity: showSmall }}>
      <Tag text="真实临床 · 1986 BMJ 肾结石对照（N=700）" opacity={showSmall * (1 - showFormula * 0.7)} />

      <div style={{ position: "absolute", left: 170, top: 180, width: 1580, opacity: 1 - showFormula * 0.78 }}>
        <div style={{ display: "flex", gap: 44 }}>
          {/* 小结石 */}
          <div style={{ flex: 1, padding: 34, border: `1px solid ${COLORS.gold}55`, borderRadius: 14, background: `${COLORS.bg}CC` }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.gold }}>小结石组（A 胜出）</div>
            <div style={{ marginTop: 24 }}>
              <div style={{ fontFamily: FONTS.mono, fontSize: 28, color: COLORS.gold }}>A 方案：{data.smallA}%（81/87）</div>
              <div style={{ height: 26, background: `${COLORS.muted}25`, borderRadius: 6, marginTop: 8 }}>
                <div style={{ width: `${data.smallA * showSmall}%`, height: "100%", background: COLORS.gold, borderRadius: 6 }} />
              </div>
            </div>
            <div style={{ marginTop: 22 }}>
              <div style={{ fontFamily: FONTS.mono, fontSize: 26, color: COLORS.muted }}>B 方案：{data.smallB}%（234/270）</div>
              <div style={{ height: 26, background: `${COLORS.muted}25`, borderRadius: 6, marginTop: 8 }}>
                <div style={{ width: `${data.smallB * showSmall}%`, height: "100%", background: COLORS.blue, borderRadius: 6 }} />
              </div>
            </div>
          </div>

          {/* 大结石 */}
          <div style={{ flex: 1, padding: 34, border: `1px solid ${COLORS.gold}55`, borderRadius: 14, background: `${COLORS.bg}CC`, opacity: Math.max(0.15, showLarge) }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.gold }}>大结石组（A 再胜出）</div>
            <div style={{ marginTop: 24 }}>
              <div style={{ fontFamily: FONTS.mono, fontSize: 28, color: COLORS.gold }}>A 方案：{data.largeA}%（192/263）</div>
              <div style={{ height: 26, background: `${COLORS.muted}25`, borderRadius: 6, marginTop: 8 }}>
                <div style={{ width: `${data.largeA * showLarge}%`, height: "100%", background: COLORS.gold, borderRadius: 6 }} />
              </div>
            </div>
            <div style={{ marginTop: 22 }}>
              <div style={{ fontFamily: FONTS.mono, fontSize: 26, color: COLORS.muted }}>B 方案：{data.largeB}%（55/80）</div>
              <div style={{ height: 26, background: `${COLORS.muted}25`, borderRadius: 6, marginTop: 8 }}>
                <div style={{ width: `${data.largeB * showLarge}%`, height: "100%", background: COLORS.blue, borderRadius: 6 }} />
              </div>
            </div>
          </div>
        </div>

        {/* 隐藏混淆变量：病例难度权重对比 */}
        {showWeights > 0.05 ? (
          <div
            style={{
              marginTop: 36,
              padding: "28px 36px",
              border: `1.5px solid ${COLORS.red}88`,
              background: `${COLORS.red}14`,
              borderRadius: 14,
              opacity: showWeights,
            }}
          >
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.red }}>
              真相揭晓：大结石（极难治）在两组里的占比严重失衡！
            </div>
            <div style={{ display: "flex", gap: 60, marginTop: 18, fontFamily: FONTS.mono, fontSize: 32 }}>
              <div style={{ color: COLORS.gold, filter: glow(COLORS.gold, 0.5) }}>A 方案接了 {data.aLargeSharePct}% 重症（263/350）</div>
              <div style={{ color: COLORS.blue }}>B 方案只接 {data.bLargeSharePct}% 重症（80/350）</div>
            </div>
          </div>
        ) : null}
      </div>

      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
          <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>辛普森悖论 · SIMPSON&apos;S PARADOX</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.gold, marginTop: 14 }}>
              总均值 = 组内胜率 × 样本权重
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
              合并数据抹掉了难度权重，让弱方案靠挑软柿子反超
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
