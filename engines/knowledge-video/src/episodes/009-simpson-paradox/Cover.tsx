// 009：纯代码封面（noir-gold + 分组全胜 vs 合并反输对比条）
import React from "react";
import { AbsoluteFill, useVideoConfig } from "remotion";
import script from "../../../episodes/009-simpson-paradox/script.json";
import { RichLine } from "../../components";
import { ThemeProvider, useTheme } from "../../styles";
import { useFonts } from "../../theme/fonts";

const Inner: React.FC = () => {
  const c = script.cover_text;
  const { COLORS, FONTS, titleWeight, Backdrop } = useTheme();
  const { width, height } = useVideoConfig();
  const landscape = width > height;
  useFonts([c.main, c.second, "SIMPSON'S PARADOX 93.1% 73.0% 78.0% 82.6%"]);
  return (
    <AbsoluteFill style={{ backgroundColor: COLORS.bg, overflow: "hidden" }}>
      {Backdrop ? <Backdrop /> : null}
      <div
        style={{
          position: "absolute",
          left: landscape ? 720 : 180,
          top: landscape ? 350 : 760,
          width: 640,
          display: "flex",
          flexDirection: "column",
          gap: 26,
        }}
      >
        {[
          { label: "小组①  A 93.1% > B 86.7%", wA: 93, wB: 86, goldWin: true },
          { label: "小组②  A 73.0% > B 68.8%", wA: 73, wB: 69, goldWin: true },
          { label: "合并后  A 78.0% < B 82.6%", wA: 78, wB: 83, goldWin: false },
        ].map((row, idx) => (
          <div key={idx} style={{ padding: 20, border: `1px solid ${row.goldWin ? COLORS.gold : COLORS.red}66`, borderRadius: 12, background: `${COLORS.bg}CC` }}>
            <div style={{ fontFamily: FONTS.mono, fontSize: 22, color: row.goldWin ? COLORS.gold : COLORS.red }}>{row.label}</div>
            <div style={{ height: 14, background: `${COLORS.muted}25`, borderRadius: 6, marginTop: 10 }}>
              <div style={{ width: `${row.wA}%`, height: "100%", background: COLORS.gold, borderRadius: 6, boxShadow: `0 0 14px ${COLORS.gold}66` }} />
            </div>
            <div style={{ height: 14, background: `${COLORS.muted}25`, borderRadius: 6, marginTop: 8 }}>
              <div style={{ width: `${row.wB}%`, height: "100%", background: COLORS.blue, borderRadius: 6 }} />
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
          SIMPSON&apos;S PARADOX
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

export const Ep009Cover: React.FC = () => (
  <ThemeProvider styleId={script.style}>
    <Inner />
  </ThemeProvider>
);
