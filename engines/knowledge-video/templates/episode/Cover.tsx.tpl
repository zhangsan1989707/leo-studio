// {{ID}}：封面 = 出图模型的无字底图 + 代码排版标题（中文取自脚本，不会出错字）
import React from "react";
import { AbsoluteFill, Img, staticFile, useVideoConfig } from "remotion";
import script from "../../../episodes/{{ID}}/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";
import { img } from "./common";

const Inner: React.FC = () => {
  const { COLORS, FONTS, titleWeight } = useTheme();
  const c = script.cover_text;
  useFonts([c.main, c.second, "【ENGLISH TITLE】"]);
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg }}>
      <Img src={staticFile(img(`cover-bg-${landscape ? "4x3" : "3x4"}.png`))} style={{ width, height, objectFit: "cover" }} />
      <AbsoluteFill style={{ background: "linear-gradient(180deg, rgba(7,8,11,0.55) 0%, rgba(7,8,11,0) 60%)" }} />
      <div style={{ position: "absolute", top: landscape ? 120 : 150, left: landscape ? 90 : 0, right: landscape ? undefined : 0, textAlign: landscape ? "left" : "center", fontFamily: FONTS.title, fontWeight: titleWeight, color: COLORS.text, textShadow: "0 4px 24px #07080B, 0 0 48px #07080B" }}>
        <div style={{ fontFamily: FONTS.serifEN, fontWeight: 600, fontSize: 26, letterSpacing: "0.45em", color: COLORS.gold, marginBottom: 26 }}>【ENGLISH TITLE】</div>
        <div style={{ fontSize: landscape ? 110 : 128, lineHeight: 1.2, whiteSpace: "nowrap" }}>{c.main}</div>
        <div style={{ marginTop: 16, fontSize: landscape ? 92 : 100, lineHeight: 1.2, whiteSpace: "nowrap" }}>
          <RichLine line={c.second} highlight={[c.highlight]} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

// 封面也跟随本期风格
export const Ep{{NUM}}Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
