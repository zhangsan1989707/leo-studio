// 012：纯代码封面（atlas + 16×16 城市棋盘分裂红蓝板块）
import React, { useMemo } from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/012-schelling-model/script.json";
import { RichLine } from "../../components";
import { simulateSchelling } from "../../lib/schelling-model";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  const sim = useMemo(() => simulateSchelling(16, 0.34, 20, 1971), []);
  const finalGrid = sim.snapshots[sim.snapshots.length - 1].grid;

  useFonts([c.main, c.second, "SCHELLING MODEL 81%"]);
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <div
        style={{
          position: "absolute",
          left: landscape ? 740 : 220,
          top: landscape ? 310 : 720,
          display: "grid",
          gridTemplateColumns: "repeat(16, 34px)",
          gap: 4,
        }}
      >
        {finalGrid.map((cell, idx) => (
          <div
            key={idx}
            style={{
              width: 34,
              height: 34,
              borderRadius: 4,
              background: cell === 1 ? COLORS.red : cell === 2 ? COLORS.blue : `${COLORS.muted}1F`,
            }}
          />
        ))}
      </div>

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
          SCHELLING MODEL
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

export const Ep012Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
