// 015：开场、1881 纽科姆 & 1938 本福德 20229 组数据、审计查假迁移、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const pop = p("b03", 0.05, 0.75);
  return (
    <AbsoluteFill style={{ opacity: appear, alignItems: "center", justifyContent: "center", paddingBottom: 110 }}>
      <div style={{ textAlign: "center" }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 120, color: COLORS.gold, filter: glow(COLORS.gold, 0.85) }}>
          1 → 30.1%
        </div>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.text, marginTop: 14, opacity: pop }}>
          数字 1 出现概率是数字 9 的 6.5 倍
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const BenfordStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showStat = p("b08", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="1938" place="弗兰克·本福德 · 20,229 组真实数据" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "PROC. AMERICAN PHILOSOPHICAL SOCIETY · 1938", size: 22, gap: 0 },
            { text: "The Law of Anomalous Numbers", size: 54, italic: true, gap: 24 },
            { text: "FRANK BENFORD · GENERAL ELECTRIC", size: 28, gap: 32 },
            { text: "《为什么对数表前几页总是被翻得最黑最破？》", size: 28, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showStat > 0.02 ? (
        <AbsoluteFill style={{ opacity: showStat, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted }}>跨越河流、人口、账单与物理常数的 20,229 组实测</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.gold, marginTop: 22 }}>
              1: 30.1%   ·   2: 17.6%   ·   3: 12.5%   ·   9: 4.6%
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const AuditCases: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b33", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "法务审计", title: "税务与财报查假", desc: "人工编造的假账往往太均匀，4 和 5 异常偏高", op: 1 },
          { tag: "尺度不变", title: "换算汇率照样准", desc: "人民币换成美元，首位 1 依然精准锁死 30.1%", op: Math.max(0.2, c2) },
          { tag: "乘法思维", title: "开头最慢，后面起飞", desc: "从 1 到 2 需翻倍，跨过前期后复利极速放大", op: Math.max(0.2, c3) },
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
        <rect x={890} y={240} width={140} height={380} rx={12} fill={`${COLORS.gold}28`} stroke={COLORS.gold} strokeWidth={3.5} style={{ filter: glow(COLORS.gold, 0.8) }} />
      </svg>
    </AbsoluteFill>
  );
};
