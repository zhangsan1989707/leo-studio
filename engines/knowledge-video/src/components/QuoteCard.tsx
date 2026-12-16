import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { easeMain, progress } from "../lib/easing";
import { SPACE, TYPE } from "../theme";
import { plainText } from "../lib/script";
import { wrapLines } from "../lib/wrap";
import { RichLine } from "./RichText";
import { useTheme } from "../styles";

const usableWidth = (W: number) => W - SPACE.gutter * (W > 1200 ? 2 : 1.2);

// 一行放不下最小字号时断行（规则见 src/lib/wrap.ts）
export const fitQuoteLines = (lines: string[], W = 1920): string[] =>
  wrapLines(lines, Math.floor(usableWidth(W) / TYPE.quoteSizeMin));

export const quoteSize = (lines: string[], W = 1920) => {
  const longest = Math.max(...lines.map((l) => [...plainText(l)].length));
  return Math.max(TYPE.quoteSizeMin, Math.min(TYPE.quoteSizeMax, Math.floor(usableWidth(W) / longest)));
};

type Props = {
  lines: string[];
  highlight?: string[];
  en?: string;
  origin?: number;
  // 垂直方向偏移（EndCard 用来给频道名留位置）
  offsetY?: number;
  sizeOverride?: number;
};

// 金句满屏：900 字重，96–120px，画面中央
export const QuoteCard: React.FC<Props> = ({ lines, highlight, en, origin = 0, offsetY = 0, sizeOverride }) => {
  const { COLORS, FONTS, titleWeight } = useTheme();
  const { width: W } = useVideoConfig();
  const f = useCurrentFrame() - origin;
  const shown = fitQuoteLines(lines, W);
  const size = sizeOverride ?? quoteSize(shown, W);
  return (
    <AbsoluteFill style={{ justifyContent: "center", alignItems: "center", transform: `translateY(${offsetY}px)` }}>
      <div style={{ textAlign: "center" }}>
        {shown.map((l, i) => {
          const p = easeMain(progress(f, i * 10, i * 10 + 22));
          return (
            <div
              key={i}
              style={{
                fontFamily: FONTS.title,
                fontWeight: titleWeight,
                fontSize: size,
                lineHeight: 1.3,
                color: COLORS.text,
                whiteSpace: "nowrap",
                opacity: p,
                transform: `translateY(${(1 - p) * SPACE.subtitleRise}px)`,
                textShadow: "0 4px 30px rgba(0,0,0,0.9)",
              }}
            >
              <RichLine line={l} highlight={highlight} />
            </div>
          );
        })}
        {en ? (
          <div
            style={{
              marginTop: 34,
              fontFamily: FONTS.serifEN,
              fontWeight: 600,
              fontSize: TYPE.enSize,
              letterSpacing: TYPE.enTracking,
              marginRight: `-${TYPE.enTracking}`,
              textTransform: "uppercase",
              color: COLORS.muted,
              opacity: easeMain(progress(f, shown.length * 10 + 6, shown.length * 10 + 28)),
            }}
          >
            {en}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
