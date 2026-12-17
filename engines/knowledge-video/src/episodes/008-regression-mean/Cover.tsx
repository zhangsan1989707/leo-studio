// 008：纯代码封面（amber + 钟形均值线与双箭头回落）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/008-regression-mean/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  useFonts([c.main, c.second, "REGRESSION TO THE MEAN"]);
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <svg
        width={680}
        height={480}
        style={{ position: "absolute", left: landscape ? 690 : 200, top: landscape ? 360 : 760 }}
      >
        <line x1={40} x2={640} y1={240} y2={240} stroke={COLORS.gold} strokeWidth={3} strokeDasharray="10 8" />
        <path d="M 80 70 Q 340 210 600 236" fill="none" stroke={COLORS.red} strokeWidth={6} style={{ filter: glow(COLORS.red, 0.85) }} />
        <path d="M 80 410 Q 340 270 600 244" fill="none" stroke={COLORS.gold} strokeWidth={6} style={{ filter: glow(COLORS.gold, 0.85) }} />
        <circle cx={80} cy={70} r={11} fill={COLORS.red} />
        <circle cx={80} cy={410} r={11} fill={COLORS.gold} />
        <circle cx={600} cy={240} r={13} fill={COLORS.text} />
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
          REGRESSION TO THE MEAN
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 102 : 112, lineHeight: 1.18 }}>
          {c.main}
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 88 : 86, lineHeight: 1.2, marginTop: 14, whiteSpace: "nowrap" }}>
          <RichLine line={c.second} highlight={[c.highlight]} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const Ep008Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
