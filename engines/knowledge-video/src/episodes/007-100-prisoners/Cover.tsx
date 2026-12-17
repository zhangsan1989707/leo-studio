// 007：纯代码封面（atlas + 10×10 抽屉矩阵与金色闭环）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/007-100-prisoners/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  useFonts([c.main, c.second, "100 PRISONERS 31.18%"]);
  const lit = new Set([2, 14, 27, 36, 45, 53, 62, 74, 86, 78, 67, 58, 47, 33, 22, 11]);
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <div
        style={{
          position: "absolute",
          left: landscape ? 720 : 210,
          top: landscape ? 320 : 720,
          display: "grid",
          gridTemplateColumns: "repeat(10, 58px)",
          gap: 8,
        }}
      >
        {Array.from({ length: 100 }, (_, i) => {
          const on = lit.has(i);
          return (
            <div
              key={i}
              style={{
                height: 46,
                borderRadius: 5,
                border: `1.5px solid ${on ? COLORS.gold : COLORS.muted}66`,
                background: on ? `${COLORS.gold}30` : `${COLORS.bg}CC`,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontFamily: FONTS.mono,
                fontSize: 16,
                color: on ? COLORS.gold : COLORS.muted,
                boxShadow: on ? `0 0 14px ${COLORS.gold}66` : undefined,
              }}
            >
              {i + 1}
            </div>
          );
        })}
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
          100 PRISONERS PROBLEM
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 102 : 112, lineHeight: 1.18 }}>
          {c.main}
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 88 : 84, lineHeight: 1.2, marginTop: 14, whiteSpace: "nowrap" }}>
          <RichLine line={c.second} highlight={[c.highlight]} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const Ep007Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
