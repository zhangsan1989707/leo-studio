import React from "react";
import { useCurrentFrame } from "remotion";
import { easeMain, progress } from "../lib/easing";
import { SPACE, TYPE } from "../theme";
import { RichLine } from "./RichText";
import { useTheme } from "../styles";

type Props = {
  items: string[];
  // 每条出现的帧（相对 origin）；打勾在出现后 checkDelay 帧开始
  appearAt: number[];
  checkDelay?: number;
  origin?: number;
  x?: number;
  y?: number;
  size?: number;
  highlight?: string[];
  maxWidth?: number;
};

// 去掉脚本里行首的 ✓ 符号（由组件画勾）
export const stripCheck = (s: string) => s.replace(/^\s*[✓✔☑]\s*/, "");

// 逐条出现并打勾的清单
export const Checklist: React.FC<Props> = ({
  items,
  appearAt,
  checkDelay = 14,
  origin = 0,
  x = 360,
  y = 420,
  size = TYPE.subtitleSize,
  highlight,
  maxWidth,
}) => {
  const { COLORS, FONTS, glow } = useTheme();
  const f = useCurrentFrame() - origin;
  const box = size * 0.9;
  return (
    <div style={{ position: "absolute", left: x, top: y }}>
      {items.map((it, i) => {
        const a = easeMain(progress(f, appearAt[i], appearAt[i] + 16));
        const c = easeMain(progress(f, appearAt[i] + checkDelay, appearAt[i] + checkDelay + 14));
        return (
          <div
            key={i}
            style={{
              display: "flex",
              alignItems: "center",
              gap: size * 0.45,
              marginBottom: size * 0.7,
              opacity: a,
              transform: `translateY(${(1 - a) * SPACE.subtitleRise}px)`,
            }}
          >
            <svg width={box} height={box} viewBox="0 0 40 40" style={{ flex: "none", overflow: "visible" }}>
              <rect x={2} y={2} width={36} height={36} rx={6} fill="none" stroke={c > 0 ? COLORS.gold : COLORS.muted} strokeWidth={2.5} />
              <path
                d="M9 21 L17 29 L32 11"
                fill="none"
                stroke={COLORS.gold}
                strokeWidth={4.5}
                strokeLinecap="round"
                strokeLinejoin="round"
                pathLength={1}
                strokeDasharray={1}
                strokeDashoffset={1 - c}
                style={{ filter: glow(COLORS.gold, 0.6) }}
              />
            </svg>
            <div
              style={{
                fontFamily: FONTS.serifSC,
                fontWeight: TYPE.subtitleWeight,
                fontSize: size,
                color: COLORS.text,
                whiteSpace: maxWidth ? "normal" : "nowrap",
                maxWidth,
                lineHeight: 1.35,
                opacity: 0.75 + 0.25 * c,
              }}
            >
              <RichLine line={stripCheck(it)} highlight={highlight} />
            </div>
          </div>
        );
      })}
    </div>
  );
};
