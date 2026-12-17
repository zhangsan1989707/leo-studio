// 013：纯代码封面（moonlit + 37% 最优停止峰顶曲线与金色标杆）
import React, { useMemo } from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/013-secretary-problem/script.json";
import { RichLine } from "../../components";
import { computeSecretaryCurve } from "../../lib/secretary-problem";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop, glow } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  const exact = useMemo(() => computeSecretaryCurve(100), []);
  useFonts([c.main, c.second, "OPTIMAL STOPPING 37%"]);

  const W = 640;
  const H = 430;
  const px = (r: number) => 40 + (r / 100) * (W - 80);
  const py = (pct: number) => H - 40 - (pct / 44) * (H - 80);
  const path = exact.curve.map((pt, i) => `${i === 0 ? "M" : "L"}${px(pt.r).toFixed(1)} ${py(pt.probPct).toFixed(1)}`).join(" ");

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <svg width={W} height={H} style={{ position: "absolute", left: landscape ? 710 : 220, top: landscape ? 370 : 770 }}>
        <line x1={40} x2={W - 40} y1={H - 40} y2={H - 40} stroke={COLORS.muted} strokeOpacity={0.4} />
        <line x1={px(37)} x2={px(37)} y1={H - 40} y2={py(37.1)} stroke={COLORS.gold} strokeWidth={3} strokeDasharray="8 8" />
        <path d={path} fill="none" stroke={COLORS.gold} strokeWidth={6} style={{ filter: glow(COLORS.gold, 0.9) }} />
        <circle cx={px(37)} cy={py(37.1)} r={12} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.9) }} />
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
          OPTIMAL STOPPING · 1/e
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

export const Ep013Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
