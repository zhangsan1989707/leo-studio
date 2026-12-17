// 014：开场、1967 米尔格拉姆寄信 & 1998 Nature 论文、弱连接迁移、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const chord = p("b03", 0.05, 0.75);
  const cx = 960;
  const cy = 440;
  const R = 215;
  const pts = Array.from({ length: 24 }, (_, i) => {
    const a = (i / 24) * Math.PI * 2 - Math.PI / 2;
    return [cx + Math.cos(a) * R, cy + Math.sin(a) * R] as [number, number];
  });
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <circle cx={cx} cy={cy} r={R} fill="none" stroke={COLORS.text} strokeOpacity={0.22} strokeWidth={1.5} />
        {chord > 0.02 ? (
          <>
            <line x1={pts[2][0]} y1={pts[2][1]} x2={pts[14][0]} y2={pts[14][1]} stroke={COLORS.gold} strokeWidth={4} opacity={chord} style={{ filter: glow(COLORS.gold, 0.85) }} />
            <line x1={pts[7][0]} y1={pts[7][1]} x2={pts[19][0]} y2={pts[19][1]} stroke={COLORS.gold} strokeWidth={4} opacity={chord} style={{ filter: glow(COLORS.gold, 0.85) }} />
          </>
        ) : null}
        {pts.map(([x, y], i) => <circle key={i} cx={x} cy={y} r={4.5} fill={COLORS.text} />)}
      </svg>
    </AbsoluteFill>
  );
};

export const MilgramStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showHops = p("b08", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="1967" place="斯坦利·米尔格拉姆 · 哈佛寄信实验" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "PSYCHOLOGY TODAY 1967 / NATURE VOL. 393 · 1998", size: 22, gap: 0 },
            { text: "Collective Dynamics of", size: 52, italic: true, gap: 24 },
            { text: "'Small-World' Networks", size: 52, italic: true, gap: 8 },
            { text: "DUNCAN WATTS & STEVEN STROGATZ", size: 28, gap: 32 },
            { text: "《内布拉斯加到波士顿：中位数只需 6 次转手》", size: 28, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showHops > 0.02 ? (
        <AbsoluteFill style={{ opacity: showHops, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted }}>跨越半个美国的陌生人链条</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold, marginTop: 22 }}>
              1 → 2 → 3 → 4 → 5 → 6
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>中位数恰好 6 步，六度分隔就此诞生</div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const WeakTiesApps: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b33", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "职场机会", title: "弱连接的威力", desc: "关键跳槽和机遇，常来自点头之交而非密友", op: 1 },
          { tag: "内容传播", title: "跨圈层引爆点", desc: "爆款不是圈内自嗨，而是穿过 1 条破圈捷径", op: Math.max(0.2, c2) },
          { tag: "神经科学", title: "人脑也是小世界", desc: "局部高效处理 + 少量长程轴突极速互联", op: Math.max(0.2, c3) },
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
        <circle cx={960} cy={440} r={200} fill="none" stroke={COLORS.text} strokeOpacity={0.2} />
        <line x1={790} y1={340} x2={1130} y2={540} stroke={COLORS.gold} strokeWidth={4} style={{ filter: glow(COLORS.gold, 0.85) }} />
      </svg>
    </AbsoluteFill>
  );
};
