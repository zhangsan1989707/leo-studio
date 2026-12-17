// 005：纯代码封面（lineart 白线极简 + 23 人几何星网与金色碰撞线）
import React, { useMemo } from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/005-birthday-paradox/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;

  useFonts([c.main, c.second, "THE BIRTHDAY PARADOX 253"]);

  const cx = 360;
  const cy = 360;
  const R = 240;
  const pts = useMemo(
    () =>
      Array.from({ length: 23 }, (_, i) => {
        const a = (i / 23) * Math.PI * 2 - Math.PI / 2;
        return [cx + Math.cos(a) * R, cy + Math.sin(a) * R] as [number, number];
      }),
    []
  );

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}

      <svg
        width={720}
        height={720}
        style={{
          position: "absolute",
          left: landscape ? 660 : 180,
          top: landscape ? 310 : 660,
          transform: landscape ? "scale(0.95)" : "scale(1.0)",
          opacity: 0.94,
        }}
      >
        {pts.map(([x1, y1], i) =>
          pts.slice(i + 1).map(([x2, y2], j) =>
            (i + j) % 2 === 0 ? (
              <line key={`${i}-${j}`} x1={x1} y1={y1} x2={x2} y2={y2} stroke={COLORS.text} strokeWidth={0.9} strokeOpacity={0.18} />
            ) : null
          )
        )}
        <line x1={pts[3][0]} y1={pts[3][1]} x2={pts[14][0]} y2={pts[14][1]} stroke={COLORS.gold} strokeWidth={5.5} style={{ filter: glow(COLORS.gold, 0.95) }} />
        {pts.map(([x, y], i) => (
          <circle
            key={i}
            cx={x}
            cy={y}
            r={i === 3 || i === 14 ? 12 : 5.5}
            fill={i === 3 || i === 14 ? COLORS.gold : COLORS.text}
            style={i === 3 || i === 14 ? { filter: glow(COLORS.gold, 0.85) } : undefined}
          />
        ))}
      </svg>

      <div
        style={{
          position: "absolute",
          top: landscape ? 95 : 230,
          left: landscape ? 85 : 50,
          right: landscape ? 85 : 50,
          textAlign: landscape ? "left" : "center",
          color: COLORS.text,
          textShadow: "0 6px 28px #000",
        }}
      >
        <div style={{ fontFamily: FONTS.serifEN, fontSize: 26, letterSpacing: "0.42em", color: COLORS.gold, marginBottom: 22 }}>
          THE BIRTHDAY PARADOX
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

export const Ep005Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
