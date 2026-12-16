// 000：封面（纯代码：风格背景 + 三扇门 + 标题）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/000-monty-hall/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";
import { Doors } from "./Doors";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  useFonts([c.main, c.second, "THE MONTY HALL PROBLEM123"]);
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <AbsoluteFill style={{ transform: landscape ? "scale(0.75) translate(240px, 260px)" : "scale(0.55) translate(0px, 900px)", transformOrigin: "50% 0" }}>
        <Doors doors={[{}, { glow: 1, open: 1, reveal: "car" }, { open: 1, reveal: "goat" }]} />
      </AbsoluteFill>
      <div style={{ position: "absolute", top: landscape ? 110 : 150, left: landscape ? 90 : 0, right: landscape ? undefined : 0, textAlign: landscape ? "left" : "center", color: COLORS.text, textShadow: "0 4px 24px #000" }}>
        <div style={{ fontFamily: FONTS.serifEN, fontSize: 26, letterSpacing: "0.45em", color: COLORS.gold, marginBottom: 24 }}>THE MONTY HALL PROBLEM</div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 120 : 140, lineHeight: 1.2 }}>{c.main}</div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 100 : 110, lineHeight: 1.2, marginTop: 10 }}>
          <RichLine line={c.second} highlight={[c.highlight]} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const Ep000Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
