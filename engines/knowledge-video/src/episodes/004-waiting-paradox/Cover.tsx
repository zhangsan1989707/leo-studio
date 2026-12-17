// 004：纯代码封面（spotlight 剧场聚光 + 不均匀时间轴与落点）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/004-waiting-paradox/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;

  useFonts([c.main, c.second, "THE INSPECTION PARADOX 90%"]);

  const marks = [120, 180, 560, 620, 1000];
  const dots = [260, 310, 355, 410, 470, 520, 710, 760, 820, 880, 940];

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}

      <svg
        width={1120}
        height={320}
        style={{
          position: "absolute",
          left: landscape ? 160 : -20,
          top: landscape ? 560 : 880,
          opacity: 0.94,
        }}
      >
        <rect x={184} y={115} width={372} height={90} rx={10} fill={COLORS.gold} opacity={0.18} />
        <rect x={624} y={115} width={372} height={90} rx={10} fill={COLORS.gold} opacity={0.18} />
        <line x1={120} x2={1000} y1={160} y2={160} stroke={COLORS.text} strokeWidth={4} />
        {marks.map((x, i) => (
          <g key={i}>
            <line x1={x} x2={x} y1={100} y2={220} stroke={COLORS.gold} strokeWidth={5} />
            <circle cx={x} cy={100} r={9} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.8) }} />
          </g>
        ))}
        {dots.map((x, i) => (
          <circle key={i} cx={x} cy={145 - (i % 3) * 16} r={7.5} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.6) }} />
        ))}
      </svg>

      <div
        style={{
          position: "absolute",
          top: landscape ? 95 : 235,
          left: landscape ? 85 : 50,
          right: landscape ? 85 : 50,
          textAlign: landscape ? "left" : "center",
          color: COLORS.text,
          textShadow: "0 6px 28px #000",
        }}
      >
        <div style={{ fontFamily: FONTS.serifEN, fontSize: 26, letterSpacing: "0.42em", color: COLORS.gold, marginBottom: 22 }}>
          THE INSPECTION PARADOX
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

export const Ep004Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
