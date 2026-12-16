// 001：纯代码封面（moonlit 月夜红线背景 + 社交星群示意图 + 标题）
import React, { useMemo } from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/001-friendship-paradox/script.json";
import { RichLine } from "../../components";
import { simulateSocialNetwork } from "../../lib/friendship-paradox";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  const sim = useMemo(() => simulateSocialNetwork(), []);

  useFonts([c.main, c.second, "THE FRIENDSHIP PARADOX 92.7%"]);

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}

      {/* 下半区社交星图预览 */}
      <svg
        width={1920}
        height={1080}
        style={{
          position: "absolute",
          left: landscape ? -120 : -420,
          top: landscape ? 180 : 540,
          transform: landscape ? "scale(0.82)" : "scale(0.84)",
          transformOrigin: "50% 50%",
          opacity: 0.9,
        }}
      >
        {sim.edges.map(([u, v], i) => (
          <line
            key={i}
            x1={sim.nodes[u].x}
            y1={sim.nodes[u].y}
            x2={sim.nodes[v].x}
            y2={sim.nodes[v].y}
            stroke={COLORS.gold}
            strokeOpacity={0.22}
            strokeWidth={1.6}
          />
        ))}
        {sim.nodes.map((node) => {
          const isHub = !node.fewerThanFriends;
          const r = 4.5 + Math.sqrt(node.degree) * 2.6;
          return (
            <circle
              key={node.id}
              cx={node.x}
              cy={node.y}
              r={r}
              fill={isHub ? COLORS.gold : COLORS.blue}
              style={{ filter: isHub ? glow(COLORS.gold, 0.7) : undefined }}
              opacity={isHub ? 0.98 : 0.78}
            />
          );
        })}
      </svg>

      {/* 标题排版 */}
      <div
        style={{
          position: "absolute",
          top: landscape ? 95 : 295,
          left: landscape ? 85 : 50,
          right: landscape ? 85 : 50,
          textAlign: landscape ? "left" : "center",
          color: COLORS.text,
          textShadow: "0 6px 28px #000",
        }}
      >
        <div style={{ fontFamily: FONTS.serifEN, fontSize: 26, letterSpacing: "0.42em", color: COLORS.gold, marginBottom: 22 }}>
          THE FRIENDSHIP PARADOX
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

export const Ep001Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
