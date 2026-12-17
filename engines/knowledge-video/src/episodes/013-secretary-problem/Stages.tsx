// 013：开场、1960 马丁·加德纳专栏、现实择偶与跳槽宽容版、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const gate = p("b03", 0.05, 0.75);
  return (
    <AbsoluteFill style={{ opacity: appear, alignItems: "center", justifyContent: "center", paddingBottom: 110 }}>
      <div style={{ textAlign: "center" }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 116, color: COLORS.gold, filter: glow(COLORS.gold, 0.85), opacity: Math.max(0.25, gate) }}>
          37%
        </div>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.text, marginTop: 12 }}>
          看太少容易将就 · 看太多错过最好
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const GardnerStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showRules = p("b08", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="1960" place="马丁·加德纳 · 《科学美国人》" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "SCIENTIFIC AMERICAN · FEBRUARY 1960", size: 24, gap: 0 },
            { text: "Mathematical Games:", size: 52, italic: true, gap: 24 },
            { text: "The Secretary / Marriage Problem", size: 46, italic: true, gap: 8 },
            { text: "MARTIN GARDNER", size: 28, gap: 32 },
            { text: "《人生只能单向前行、不能回头时，何时该停下？》", size: 28, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showRules > 0.02 ? (
        <AbsoluteFill style={{ opacity: showRules, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.muted }}>单向不可逆决策的残酷规则</div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 40, color: COLORS.gold, marginTop: 22 }}>
              按顺序面试 100 人 · 当场决定录不录 · 错过永不回头
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const RealTolerance: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b31", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "租房买房", title: "37% 时间看盘", desc: "先看一轮摸清行情底线，超过标杆果断拿下", op: 1 },
          { tag: "允许回头", title: "观察期缩到 25%", desc: "现实中前任或老东家有一半概率愿回头", op: Math.max(0.2, c2) },
          { tag: "满意即可", title: "前 10% 胜率超八成", desc: "不执着于绝对第一，幸福概率大幅飙升", op: Math.max(0.2, c3) },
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
        <line x1={740} x2={740} y1={240} y2={620} stroke={COLORS.gold} strokeDasharray="8 8" strokeWidth={3} style={{ filter: glow(COLORS.gold, 0.7) }} />
      </svg>
    </AbsoluteFill>
  );
};
