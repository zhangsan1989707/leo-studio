// 008：开场、1886 高尔顿 & 1973 卡尼曼空军教官故事、现实错觉迁移、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const converge = p("b03", 0.05, 0.75);
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <line x1={420} x2={1500} y1={450} y2={450} stroke={COLORS.gold} strokeDasharray="10 8" strokeWidth={3} strokeOpacity={0.65} />
        <path d={`M 540 240 Q 960 ${240 + 180 * converge} 1380 ${240 + 205 * converge}`} fill="none" stroke={COLORS.red} strokeWidth={5} style={{ filter: glow(COLORS.red, 0.8) }} />
        <path d={`M 540 660 Q 960 ${660 - 180 * converge} 1380 ${660 - 205 * converge}`} fill="none" stroke={COLORS.gold} strokeWidth={5} style={{ filter: glow(COLORS.gold, 0.8) }} />
      </svg>
    </AbsoluteFill>
  );
};

export const KahnemanStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showCard = p("b08", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="1973" place="丹尼尔·卡尼曼 · 以色列空军教官" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "ISRAELI AIR FORCE · 1973 / NOBEL 2002", size: 24, gap: 0 },
            { text: "On the Psychology of Prediction", size: 52, italic: true, gap: 24 },
            { text: "DANIEL KAHNEMAN & AMOS TVERSKY", size: 30, gap: 32 },
            { text: "《为什么教官深信：骂比夸更管用？》", size: 30, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showCard > 0.02 ? (
        <AbsoluteFill style={{ opacity: showCard, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ display: "flex", gap: 48, width: 1120 }}>
            <div style={{ flex: 1, padding: 34, border: `1px solid ${COLORS.red}66`, borderRadius: 12, textAlign: "center" }}>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.red }}>完美降落 → 教官表扬</div>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 38, color: COLORS.text, marginTop: 18 }}>下一次往往变差</div>
            </div>
            <div style={{ flex: 1, padding: 34, border: `1px solid ${COLORS.gold}66`, borderRadius: 12, textAlign: "center" }}>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.gold }}>糟糕降落 → 教官痛骂</div>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 38, color: COLORS.text, marginTop: 18 }}>下一次往往变好</div>
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const EverydayTraps: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b33", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "体育杂志", title: "封面魔咒", desc: "登上封面恰逢生涯运气巅峰，次年自然回落", op: 1 },
          { tag: "基金投资", title: "冠军基金魔咒", desc: "追买去年第一名，买在运气均值回归前夜", op: Math.max(0.2, c2) },
          { tag: "亲子教育", title: "打击式教育错觉", desc: "把孩子的自然波动误当成骂出来的进步", op: Math.max(0.2, c3) },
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
        <line x1={480} x2={1440} y1={450} y2={450} stroke={COLORS.gold} strokeWidth={3.5} style={{ filter: glow(COLORS.gold, 0.7) }} />
      </svg>
    </AbsoluteFill>
  );
};
