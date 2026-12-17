// 006：纯代码封面（spotlight + 200 人散点截断与负相关红线）
import React, { useMemo } from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/006-berkson-paradox/script.json";
import { RichLine } from "../../components";
import { simulateBerkson } from "../../lib/berkson-paradox";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  const sim = useMemo(() => simulateBerkson(140, 115, 1946), []);

  useFonts([c.main, c.second, "BERKSON'S PARADOX -0.50"]);

  const W = 620;
  const H = 520;
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <svg
        width={W}
        height={H}
        style={{
          position: "absolute",
          left: landscape ? 720 : 230,
          top: landscape ? 360 : 740,
          opacity: 0.95,
        }}
      >
        <rect x={20} y={20} width={W - 40} height={H - 40} fill="none" stroke={COLORS.muted} strokeOpacity={0.35} />
        {sim.points.map((pt, i) => (
          <circle
            key={i}
            cx={30 + (pt.looks / 100) * (W - 60)}
            cy={H - 30 - (pt.kindness / 100) * (H - 60)}
            r={pt.selected ? 6.5 : 4}
            fill={pt.selected ? COLORS.gold : COLORS.muted}
            fillOpacity={pt.selected ? 0.9 : 0.22}
          />
        ))}
        <line x1={105} y1={30} x2={W - 30} y2={H - 105} stroke={COLORS.gold} strokeWidth={4} strokeDasharray="10 8" style={{ filter: glow(COLORS.gold, 0.8) }} />
        <line x1={180} y1={65} x2={W - 55} y2={H - 170} stroke={COLORS.red} strokeWidth={5.5} style={{ filter: glow(COLORS.red, 0.9) }} />
      </svg>

      <div
        style={{
          position: "absolute",
          top: landscape ? 95 : 220,
          left: landscape ? 85 : 50,
          right: landscape ? 85 : 50,
          textAlign: landscape ? "left" : "center",
          color: COLORS.text,
          textShadow: "0 6px 28px #000",
        }}
      >
        <div style={{ fontFamily: FONTS.serifEN, fontSize: 26, letterSpacing: "0.42em", color: COLORS.gold, marginBottom: 22 }}>
          BERKSON&apos;S PARADOX
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 102 : 112, lineHeight: 1.18 }}>
          {c.main}
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 94 : 102, lineHeight: 1.2, marginTop: 14 }}>
          <RichLine line={c.second} highlight={[c.highlight]} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const Ep006Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
