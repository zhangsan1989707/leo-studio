// 011：纯代码封面（spotlight + 两条下跌红蓝线合成一条金色上升线）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/011-parrondo-paradox/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  useFonts([c.main, c.second, "PARRONDO'S PARADOX"]);
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <svg width={680} height={460} style={{ position: "absolute", left: landscape ? 690 : 200, top: landscape ? 360 : 760 }}>
        <line x1={40} x2={640} y1={240} y2={240} stroke={COLORS.muted} strokeOpacity={0.4} strokeDasharray="8 8" />
        <path d="M 60 240 L 240 310 L 440 370 L 620 415" fill="none" stroke={COLORS.red} strokeWidth={5} />
        <path d="M 60 240 L 240 285 L 440 350 L 620 390" fill="none" stroke={COLORS.blue} strokeWidth={5} />
        <path d="M 60 240 L 200 185 L 340 155 L 480 105 L 620 50" fill="none" stroke={COLORS.gold} strokeWidth={6.5} style={{ filter: glow(COLORS.gold, 0.95) }} />
        <circle cx={620} cy={50} r={12} fill={COLORS.gold} />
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
          PARRONDO&apos;S PARADOX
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

export const Ep011Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
