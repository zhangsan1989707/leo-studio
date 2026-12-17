// 010：纯代码封面（noir-gold + 凯利 25% 稳涨金线 vs 满仓梭哈红线归零）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/010-kelly-criterion/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  useFonts([c.main, c.second, "THE KELLY CRITERION 25%"]);
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <svg
        width={680}
        height={480}
        style={{ position: "absolute", left: landscape ? 690 : 200, top: landscape ? 360 : 760 }}
      >
        <line x1={40} x2={640} y1={240} y2={240} stroke={COLORS.muted} strokeOpacity={0.4} strokeDasharray="8 8" />
        <path d="M 50 240 L 140 190 L 230 220 L 330 155 L 440 120 L 540 85 L 620 55" fill="none" stroke={COLORS.gold} strokeWidth={6} style={{ filter: glow(COLORS.gold, 0.9) }} />
        <path d="M 50 240 L 140 120 L 230 300 L 330 260 L 440 385 L 540 420 L 620 445" fill="none" stroke={COLORS.red} strokeWidth={5.5} style={{ filter: glow(COLORS.red, 0.85) }} />
        <circle cx={620} cy={55} r={11} fill={COLORS.gold} />
        <circle cx={620} cy={445} r={11} fill={COLORS.red} />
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
          THE KELLY CRITERION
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

export const Ep010Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
