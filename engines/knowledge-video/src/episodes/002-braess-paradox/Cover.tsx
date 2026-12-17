// 002：纯代码封面（noir-gold 暗金档案 + 菱形路网与红金堵点）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/002-braess-paradox/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;

  useFonts([c.main, c.second, "BRAESS'S PARADOX 65→80 MIN"]);

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}

      <svg
        width={1200}
        height={640}
        style={{
          position: "absolute",
          left: landscape ? 120 : -60,
          top: landscape ? 440 : 760,
          transform: landscape ? "scale(0.95)" : "scale(0.92)",
          opacity: 0.92,
        }}
      >
        <line x1={160} y1={320} x2={600} y2={120} stroke={COLORS.red} strokeWidth={10} style={{ filter: glow(COLORS.red, 0.7) }} />
        <line x1={600} y1={120} x2={1040} y2={320} stroke={COLORS.muted} strokeWidth={5} strokeDasharray="12 10" />
        <line x1={160} y1={320} x2={600} y2={520} stroke={COLORS.muted} strokeWidth={5} strokeDasharray="12 10" />
        <line x1={600} y1={520} x2={1040} y2={320} stroke={COLORS.red} strokeWidth={10} style={{ filter: glow(COLORS.red, 0.7) }} />
        <line x1={600} y1={120} x2={600} y2={520} stroke={COLORS.gold} strokeWidth={10} style={{ filter: glow(COLORS.gold, 0.9) }} />
        {[
          [160, 320, COLORS.gold],
          [600, 120, COLORS.red],
          [600, 520, COLORS.red],
          [1040, 320, COLORS.gold],
        ].map(([x, y, col], i) => (
          <circle key={i} cx={x as number} cy={y as number} r={24} fill={COLORS.bg} stroke={col as string} strokeWidth={5} />
        ))}
      </svg>

      <div
        style={{
          position: "absolute",
          top: landscape ? 90 : 230,
          left: landscape ? 85 : 50,
          right: landscape ? 85 : 50,
          textAlign: landscape ? "left" : "center",
          color: COLORS.text,
          textShadow: "0 6px 28px #000",
        }}
      >
        <div style={{ fontFamily: FONTS.serifEN, fontSize: 26, letterSpacing: "0.42em", color: COLORS.gold, marginBottom: 22 }}>
          BRAESS&apos;S PARADOX
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 104 : 114, lineHeight: 1.18 }}>
          {c.main}
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 96 : 104, lineHeight: 1.2, marginTop: 14 }}>
          <RichLine line={c.second} highlight={[c.highlight]} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const Ep002Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
