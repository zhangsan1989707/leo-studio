// 015：纯代码封面（amber + 本福德 1..9 对数阶梯与 30.1% 金柱）
import React, { useMemo } from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/015-benford-law/script.json";
import { RichLine } from "../../components";
import { benfordDistribution } from "../../lib/benford-law";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  const dist = useMemo(() => benfordDistribution(), []);
  useFonts([c.main, c.second, "BENFORD'S LAW 30.1%"]);

  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <div
        style={{
          position: "absolute",
          left: landscape ? 700 : 180,
          top: landscape ? 360 : 760,
          width: 680,
          height: 400,
          display: "flex",
          alignItems: "flex-end",
          gap: 16,
        }}
      >
        {dist.map((item) => (
          <div key={item.digit} style={{ flex: 1, height: "100%", display: "flex", flexDirection: "column", justifyContent: "flex-end", alignItems: "center" }}>
            <div
              style={{
                width: "100%",
                height: `${(item.theoryPct / 32) * 86}%`,
                background: item.digit === 1 ? COLORS.gold : `${COLORS.gold}88`,
                borderRadius: "8px 8px 0 0",
                boxShadow: item.digit === 1 ? `0 0 26px ${COLORS.gold}99` : undefined,
              }}
            />
            <div style={{ fontFamily: FONTS.mono, fontSize: 26, color: item.digit === 1 ? COLORS.gold : COLORS.muted, marginTop: 10 }}>
              {item.digit}
            </div>
          </div>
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
          BENFORD&apos;S LAW · 30.1%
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

export const Ep015Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
