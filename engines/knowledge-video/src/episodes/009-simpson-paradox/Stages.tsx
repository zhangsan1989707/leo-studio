// 009：开场、1986 BMJ 临床总账、职场/商业数据陷阱、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const flip = p("b03", 0.05, 0.75);
  return (
    <AbsoluteFill style={{ opacity: appear, alignItems: "center", justifyContent: "center", paddingBottom: 120 }}>
      <div style={{ display: "flex", gap: 60 }}>
        <div style={{ padding: "36px 52px", border: `2px solid ${COLORS.gold}`, borderRadius: 14, textAlign: "center" }}>
          <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.muted }}>A 方案总成功率</div>
          <div style={{ fontFamily: FONTS.mono, fontSize: 66, color: COLORS.gold, filter: glow(COLORS.gold, 0.6), marginTop: 10 }}>78.0%</div>
        </div>
        <div style={{ padding: "36px 52px", border: `2px solid ${COLORS.blue}`, borderRadius: 14, textAlign: "center", opacity: 1 - 0.3 * flip }}>
          <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.muted }}>B 方案总成功率</div>
          <div style={{ fontFamily: FONTS.mono, fontSize: 66, color: COLORS.blue, marginTop: 10 }}>82.6%</div>
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const BmjStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b07", 0, 0.35);
  const showTotal = p("b07", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="1986" place="《英国医学杂志》BMJ · 700 例临床统计" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "BRITISH MEDICAL JOURNAL · VOL. 292 · 1986", size: 24, gap: 0 },
            { text: "Comparison of Treatment of Renal Calculi", size: 48, italic: true, gap: 24 },
            { text: "C. R. CHARIG ET AL. · LONDON", size: 28, gap: 32 },
            { text: "《700 例肾结石临床数据：总账赢家为何两项全输？》", size: 28, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showTotal > 0.02 ? (
        <AbsoluteFill style={{ opacity: showTotal, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted }}>医院合并总账单（各 350 人）</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 54, color: COLORS.text, marginTop: 22 }}>
              A：273 / 350 = 78.0%  vs  B：289 / 350 = 82.6%
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const DataTraps: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b33", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "1973 伯克利", title: "招生性别歧视乌龙", desc: "全校男录率高，分学院一看反而女生略高", op: 1 },
          { tag: "电商运营", title: "转化率越改越低？", desc: "新流量涌入低转化渠道，拉低了全局均值", op: Math.max(0.2, c2) },
          { tag: "职场考核", title: "只看总 KPI 的坑", desc: "挑简单项目刷高均分，接硬骨头反而吃亏", op: Math.max(0.2, c3) },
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
        <line x1={620} x2={1300} y1={450} y2={450} stroke={COLORS.gold} strokeWidth={3.5} style={{ filter: glow(COLORS.gold, 0.7) }} />
      </svg>
    </AbsoluteFill>
  );
};
