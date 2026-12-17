// 012：开场、1971 谢林诺贝尔奖研究、信息茧房迁移、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const split = p("b03", 0.05, 0.8);
  return (
    <AbsoluteFill style={{ opacity: appear, alignItems: "center", justifyContent: "center", paddingBottom: 110 }}>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(10, 42px)", gap: 6 }}>
        {Array.from({ length: 60 }, (_, i) => {
          const r = Math.floor(i / 10);
          const c = i % 10;
          const isRed = split > 0.4 ? c < 5 : (r + c) % 2 === 0;
          return <div key={i} style={{ width: 42, height: 42, borderRadius: 6, background: isRed ? COLORS.red : COLORS.blue }} />;
        })}
      </div>
    </AbsoluteFill>
  );
};

export const SchellingStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showRule = p("b08", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="1971" place="托马斯·谢林 · 2005 诺贝尔经济学奖" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "JOURNAL OF MATHEMATICAL SOCIOLOGY · 1971", size: 24, gap: 0 },
            { text: "Dynamic Models of Segregation", size: 54, italic: true, gap: 24 },
            { text: "THOMAS C. SCHELLING · HARVARD", size: 28, gap: 32 },
            { text: "《为什么温和的偏好，会自发演变成彻底的城市隔离？》", size: 28, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showRule > 0.02 ? (
        <AbsoluteFill style={{ opacity: showRule, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted }}>谢林给棋盘上的每个人只设一条极其温和的规则：</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.gold, marginTop: 22 }}>
              邻居里只要有 1/3 同类（34%），就满意不动
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const EchoChambers: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b33", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "推荐算法", title: "信息茧房的形成", desc: "你只是顺手多看一眼同温层，算法便帮你搬了家", op: 1 },
          { tag: "社区社群", title: "温和派退场效应", desc: "一人离开改变邻居比例，引发连锁退出", op: Math.max(0.2, c2) },
          { tag: "组织团队", title: "同质化盲区", desc: "只招「聊得来」的人，最终只剩一种声音", op: Math.max(0.2, c3) },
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
        <rect x={760} y={280} width={400} height={320} fill="none" stroke={COLORS.gold} strokeWidth={3} style={{ filter: glow(COLORS.gold, 0.6) }} />
      </svg>
    </AbsoluteFill>
  );
};
