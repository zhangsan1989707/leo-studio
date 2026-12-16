import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { easeMain, progress } from "../lib/easing";
import { CHANNEL_NAME } from "../theme";
import { QuoteCard } from "./QuoteCard";
import { useTheme } from "../styles";

type Props = {
  lines: string[];
  highlight?: string[];
  en?: string;
  origin?: number;
  // 频道名出现的帧（相对 origin）
  channelAt?: number;
  quoteSize?: number;
};

// 结尾：金句 + 频道名（频道名来自 src/theme 的 CHANNEL_NAME）
export const EndCard: React.FC<Props> = ({ lines, highlight, en, origin = 0, channelAt = 30, quoteSize }) => {
  const { COLORS, FONTS } = useTheme();
  const { height } = useVideoConfig();
  const v = height > 1200;
  const f = useCurrentFrame() - origin;
  const p = easeMain(progress(f, channelAt, channelAt + 24));
  return (
    <AbsoluteFill>
      <QuoteCard lines={lines} highlight={highlight} en={en} origin={origin} offsetY={v ? -160 : -70} sizeOverride={quoteSize} />
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: v ? 560 : 150,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          opacity: p,
        }}
      >
        <div style={{ width: 80 * p, height: 1, background: COLORS.gold, marginBottom: 22, opacity: 0.8 }} />
        <div style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 34, letterSpacing: "0.2em", color: COLORS.text }}>
          {CHANNEL_NAME}
        </div>
      </div>
    </AbsoluteFill>
  );
};
