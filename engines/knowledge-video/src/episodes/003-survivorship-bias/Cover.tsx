// 003：纯代码封面（atlas 舆图线框 + 轰炸机蓝图与红点弹孔 + 引擎金色护盾）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/003-survivorship-bias/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;

  useFonts([c.main, c.second, "SURVIVORSHIP BIAS 1943"]);

  const holes: [number, number][] = [
    [220, 290], [260, 275], [300, 298], [340, 282], [660, 285], [700, 295], [740, 278], [780, 292],
    [495, 220], [508, 355], [492, 410], [505, 450],
  ];

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}

      <svg
        width={1000}
        height={600}
        style={{
          position: "absolute",
          left: landscape ? 220 : 40,
          top: landscape ? 440 : 720,
          transform: landscape ? "scale(0.95)" : "scale(1.02)",
          opacity: 0.92,
        }}
      >
        <g stroke={COLORS.text} strokeWidth={3} fill={`${COLORS.bg}AA`}>
          <path d="M 500 90 C 524 110, 530 180, 528 345 L 516 510 L 484 510 L 472 345 C 470 180, 476 110, 500 90 Z" />
          <path d="M 472 235 L 150 275 L 150 315 L 470 330 Z" />
          <path d="M 528 235 L 850 275 L 850 315 L 530 330 Z" />
          <path d="M 484 465 L 375 492 L 375 512 L 484 508 Z" />
          <path d="M 516 465 L 625 492 L 625 512 L 516 508 Z" />
        </g>
        <circle cx={380} cy={270} r={44} fill={`${COLORS.gold}22`} stroke={COLORS.gold} strokeWidth={4} style={{ filter: glow(COLORS.gold, 0.8) }} />
        <circle cx={620} cy={270} r={44} fill={`${COLORS.gold}22`} stroke={COLORS.gold} strokeWidth={4} style={{ filter: glow(COLORS.gold, 0.8) }} />
        {holes.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={6.5} fill={COLORS.red} style={{ filter: glow(COLORS.red, 0.7) }} />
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
          SURVIVORSHIP BIAS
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

export const Ep003Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
