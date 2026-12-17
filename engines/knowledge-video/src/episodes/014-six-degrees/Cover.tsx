// 014：纯代码封面（lineart 白线极简 + 40 节点小世界环网与 6 条金色虫洞）
import React, { useMemo } from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/014-six-degrees/script.json";
import { RichLine } from "../../components";
import { buildSmallWorld } from "../../lib/six-degrees";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  const net = useMemo(() => buildSmallWorld(40, 6, 1998), []);
  useFonts([c.main, c.second, "SIX DEGREES SMALL WORLD"]);

  const cx = 330;
  const cy = 330;
  const R = 230;
  const pts = useMemo(
    () =>
      Array.from({ length: net.n }, (_, i) => {
        const a = (i / net.n) * Math.PI * 2 - Math.PI / 2;
        return [cx + Math.cos(a) * R, cy + Math.sin(a) * R] as [number, number];
      }),
    [net.n]
  );

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <svg width={660} height={660} style={{ position: "absolute", left: landscape ? 690 : 210, top: landscape ? 310 : 680 }}>
        {net.ringEdges.map((e, i) => (
          <line key={`r${i}`} x1={pts[e.u][0]} y1={pts[e.u][1]} x2={pts[e.v][0]} y2={pts[e.v][1]} stroke={COLORS.text} strokeWidth={1.2} strokeOpacity={0.28} />
        ))}
        {net.shortcuts.map((e, i) => (
          <line key={`s${i}`} x1={pts[e.u][0]} y1={pts[e.u][1]} x2={pts[e.v][0]} y2={pts[e.v][1]} stroke={COLORS.gold} strokeWidth={4.5} style={{ filter: glow(COLORS.gold, 0.9) }} />
        ))}
        {pts.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={5} fill={COLORS.text} />
        ))}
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
          SMALL-WORLD NETWORK
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 102 : 112, lineHeight: 1.18 }}>
          {c.main}
        </div>
        <div style={{ fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: landscape ? 88 : 88, lineHeight: 1.2, marginTop: 14, whiteSpace: "nowrap" }}>
          <RichLine line={c.second} highlight={[c.highlight]} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const Ep014Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
