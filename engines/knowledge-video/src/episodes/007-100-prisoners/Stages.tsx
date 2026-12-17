// 007：开场、2003 论文起源、2 个抽屉拆环奇迹、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const ring = p("b03", 0.08, 0.75);
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <circle cx={960} cy={430} r={220} fill="none" stroke={COLORS.gold} strokeWidth={4} strokeDasharray="1385" strokeDashoffset={1385 * (1 - ring)} style={{ filter: glow(COLORS.gold, 0.8) }} />
        {Array.from({ length: 20 }, (_, i) => {
          const a = (i / 20) * Math.PI * 2 - Math.PI / 2;
          return <circle key={i} cx={960 + Math.cos(a) * 220} cy={430 + Math.sin(a) * 220} r={8} fill={ring > i / 20 ? COLORS.gold : COLORS.muted} />;
        })}
      </svg>
    </AbsoluteFill>
  );
};

export const OriginStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showOdds = p("b08", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="2003" place="安娜·加尔 & 彼得·米尔特森" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "ICALP 2003 · CELL PROBE COMPLEXITY", size: 24, gap: 0 },
            { text: "The Cell Probe Complexity of", size: 52, italic: true, gap: 24 },
            { text: "Succinct Data Structures", size: 52, italic: true, gap: 8 },
            { text: "ANNA GÁL & PETER BRO MILTERSEN", size: 28, gap: 32 },
            { text: "《100 囚徒难题：随机 0 胜率到 31.18% 的数学奇迹》", size: 28, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showOdds > 0.02 ? (
        <AbsoluteFill style={{ opacity: showOdds, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted }}>如果 100 人各自随机乱抽</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 66, color: COLORS.red, marginTop: 18 }}>(1/2)¹⁰⁰ ≈ 0.000…0008</div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>小数点后整整 30 个零，比中十次头奖还难</div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const SwapMiracle: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const split = p("b30", 0.08, 0.75);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ textAlign: "center", width: 1260 }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted }}>终极反转 · 只交换两个抽屉</div>
        <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: 60, marginTop: 42 }}>
          <div style={{ padding: "32px 44px", border: `2px solid ${COLORS.red}`, borderRadius: 14 }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.red }}>致命长环（&gt; 50）</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 54, color: COLORS.text, marginTop: 10 }}>最多 1 条</div>
          </div>
          <div style={{ fontFamily: FONTS.mono, fontSize: 52, color: COLORS.gold, opacity: split }}>✂ →</div>
          <div
            style={{
              padding: "32px 44px",
              border: `2px solid ${COLORS.gold}`,
              background: `${COLORS.gold}18`,
              borderRadius: 14,
              opacity: Math.max(0.25, split),
              boxShadow: split > 0.3 ? `0 0 36px ${COLORS.gold}44` : undefined,
            }}
          >
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.gold }}>一刀两断（全 ≤ 50）</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 54, color: COLORS.gold, filter: glow(COLORS.gold, 0.7), marginTop: 10 }}>
              100% 生还
            </div>
          </div>
        </div>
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
        <circle cx={960} cy={430} r={190} fill="none" stroke={COLORS.gold} strokeWidth={3.5} style={{ filter: glow(COLORS.gold, 0.7) }} />
      </svg>
    </AbsoluteFill>
  );
};
