import React from "react";
import { useCurrentFrame } from "remotion";
import { easeMain, progress } from "../lib/easing";
import { SPACE, TYPE } from "../theme";
import { useLayout } from "../theme/layout";
import { wrapLines } from "../lib/wrap";
import { RichLine } from "./RichText";
import { useTheme } from "../styles";

export type Align = "left" | "center" | "right";

export type SubtitleProps = {
  lines: string[];
  en?: string;
  highlight?: string[];
  // 锚点：align=center 时为文字块上沿中点，left 为左上角，right 为右上角
  x?: number;
  y?: number;
  align?: Align;
  size?: number;
  weight?: number;
  color?: string;
  // 相对当前帧原点的入场起点与每行间隔（帧）
  delay?: number;
  stagger?: number;
  enterFrames?: number;
  // 第 0 帧就要可见时，入场从这个不透明度开始
  initialOpacity?: number;
  maxWidth?: number;
  // 当前帧的原点（通常为 beat 起点）
  origin?: number;
};

// 一到两行字幕 + 英文副标题。逐句淡入并上移 16px。
export const Subtitle: React.FC<SubtitleProps> = ({
  lines,
  en,
  highlight,
  x,
  y,
  align = "center",
  size = TYPE.subtitleSize,
  weight = TYPE.subtitleWeight,
  color,
  delay = 0,
  stagger = 10,
  enterFrames = 18,
  initialOpacity = 0,
  maxWidth,
  origin = 0,
}) => {
  const { COLORS, FONTS } = useTheme();
  color = color ?? COLORS.text;
  const L = useLayout();
  x = x ?? L.cx;
  y = y ?? L.pick(170, 260);
  const maxW = maxWidth ?? L.W - 2 * L.pick(SPACE.gutter, 72);
  // 竖屏按标点/词边界预先断行，每段不超过一行宽
  const shown = L.v ? wrapLines(lines, Math.floor(maxW / size)) : lines;
  const f = useCurrentFrame() - origin;
  const enter = (i: number) => {
    const p = enterFrames <= 0 ? 1 : easeMain(progress(f, delay + i * stagger, delay + i * stagger + enterFrames));
    return initialOpacity + (1 - initialOpacity) * p;
  };
  const translate = align === "center" ? "translateX(-50%)" : align === "right" ? "translateX(-100%)" : "none";
  return (
    <div
      style={{
        position: "absolute",
        left: x,
        top: y,
        transform: translate,
        textAlign: align,
        maxWidth: maxW,
        width: L.v ? maxW : "max-content",
      }}
    >
      {shown.map((l, i) => {
        const p = enter(i);
        return (
          <div
            key={i}
            style={{
              fontFamily: FONTS.serifSC,
              fontWeight: weight,
              fontSize: size,
              lineHeight: 1.35,
              color,
              opacity: p,
              transform: `translateY(${(1 - p) * SPACE.subtitleRise}px)`,
              whiteSpace: "nowrap",
              marginBottom: i < shown.length - 1 ? (L.v ? 4 : SPACE.lineGap) : 0,
              textShadow: "0 2px 18px rgba(0,0,0,0.85)",
            }}
          >
            <RichLine line={l} highlight={highlight} />
          </div>
        );
      })}
      {en ? (
        <div
          style={{
            marginTop: 16,
            fontFamily: FONTS.serifEN,
            fontWeight: 600,
            fontSize: TYPE.enSize,
            letterSpacing: TYPE.enTracking,
            textTransform: "uppercase",
            color: COLORS.muted,
            opacity: enter(shown.length),
            // 字间距会在末尾多出一截，居中时补回
            marginRight: align === "center" ? `-${TYPE.enTracking}` : 0,
          }}
        >
          {en}
        </div>
      ) : null}
    </div>
  );
};
