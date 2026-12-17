// 010：开场、1956 贝尔实验室凯利论文、仓位与人生下注迁移、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const crash = p("b03", 0.05, 0.75);
  return (
    <AbsoluteFill style={{ opacity: appear, alignItems: "center", justifyContent: "center", paddingBottom: 110 }}>
      <div style={{ textAlign: "center" }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 54, color: COLORS.gold, filter: glow(COLORS.gold, 0.6) }}>
          正面 +50%   /   反面 -40%
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 42, color: COLORS.red, marginTop: 28, opacity: crash }}>
          1.5 × 0.6 = 0.90（每两轮净亏 10%）
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const KellyStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showMath = p("b08", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="1956" place="约翰·凯利 · 贝尔实验室" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "BELL SYSTEM TECHNICAL JOURNAL · 1956", size: 24, gap: 0 },
            { text: "A New Interpretation of", size: 52, italic: true, gap: 24 },
            { text: "Information Rate", size: 52, italic: true, gap: 8 },
            { text: "JOHN L. KELLY JR. · BELL LABS", size: 28, gap: 32 },
            { text: "《连乘复利世界里，唯一不会破产的最优仓位》", size: 28, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showMath > 0.02 ? (
        <AbsoluteFill style={{ opacity: showMath, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted }}>单次期望看似正收益</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 58, color: COLORS.gold, marginTop: 18 }}>
              (+50% - 40%) ÷ 2 = +5%
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.red, marginTop: 18 }}>
              但你的本金是连乘，不是相加！
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const RiskLessons: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b33", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "投资仓位", title: "满仓杠杆必爆仓", desc: "哪怕胜率占优，一次回撤就能清空筹码", op: 1 },
          { tag: "创业经营", title: "现金流是生命线", desc: "留出安全垫，才能熬到正期望兑现那天", op: Math.max(0.2, c2) },
          { tag: "人生决策", title: "绝不赌上全部底牌", desc: "半凯利策略，换来 75% 收益与极低波动", op: Math.max(0.2, c3) },
        ].map((item, idx) => (
          <div key={idx} style={{ flex: 1, padding: "36px 30px", border: `1px solid ${COLORS.gold}55`, background: `${COLORS.bg}D8`, borderRadius: 14, opacity: item.op }}>
            <div style={{ fontFamily: FONTS.mono, fontSize: 22, color: COLORS.gold }}>{item.tag}</div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 36, color: COLORS.text, marginTop: 14 }}>{item.title}</div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted, marginTop: 16, lineHeight: 1.5 }}>{item.desc}</div>
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};

export const Ending: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p } = useBeatEase();
  const dim = 1 - 0.72 * p("b40", 0, 0.4);
  return (
    <AbsoluteFill style={{ opacity: dim }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <path d="M 520 620 Q 960 440 1400 240" fill="none" stroke={COLORS.gold} strokeWidth={4} style={{ filter: glow(COLORS.gold, 0.8) }} />
      </svg>
    </AbsoluteFill>
  );
};
