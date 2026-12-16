import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import { easeMain, progress } from "../lib/easing";
import { useTheme } from "../styles";

type Props = {
  options: string[];
  // 每个选项亮起的帧（相对 origin）
  lightAt: number[];
  // 统一熄灭的帧（相对 origin），不传则不熄灭
  offAt?: number;
  offDuration?: number;
  origin?: number;
  y?: number;
  cardWidth?: number;
  gap?: number;
  // 选项整体缩小（倒计时时让出中央）
  scale?: number;
};

// 谜题型选项卡：依次亮起、统一熄灭
export const Choices: React.FC<Props> = ({
  options,
  lightAt,
  offAt,
  offDuration = 14,
  origin = 0,
  y = 540,
  cardWidth = 300,
  gap = 70,
  scale = 1,
}) => {
  const { COLORS, FONTS, glow } = useTheme();
  const cx = useVideoConfig().width / 2;
  const f = useCurrentFrame() - origin;
  const off = offAt === undefined ? 0 : easeMain(progress(f, offAt, offAt + offDuration));
  const total = options.length * cardWidth + (options.length - 1) * gap;
  return (
    <div
      style={{
        position: "absolute",
        left: cx - total / 2,
        top: y,
        width: total,
        display: "flex",
        gap,
        transform: `translateY(-50%) scale(${scale})`,
        transformOrigin: "50% 50%",
      }}
    >
      {options.map((o, i) => {
        const appear = easeMain(progress(f, lightAt[i] - 4, lightAt[i] + 10));
        const lit = easeMain(progress(f, lightAt[i], lightAt[i] + 12)) * (1 - off);
        const c = lit > 0.5 ? COLORS.gold : COLORS.text;
        return (
          <div
            key={i}
            style={{
              width: cardWidth,
              height: cardWidth * 0.62,
              borderRadius: 18,
              border: `2px solid ${lit > 0.02 ? COLORS.gold : COLORS.muted}`,
              borderColor: `rgba(232,194,122,${0.25 + 0.75 * lit})`,
              background: `rgba(232,194,122,${0.1 * lit})`,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              fontFamily: FONTS.mono,
              fontWeight: 500,
              fontSize: 76,
              color: c,
              opacity: appear * (1 - 0.65 * off),
              transform: `translateY(${(1 - appear) * 16}px)`,
              filter: lit > 0.02 ? glow(COLORS.gold, 0.5 * lit) : undefined,
              boxShadow: lit > 0.02 ? `0 0 ${40 * lit}px rgba(232,194,122,${0.25 * lit})` : undefined,
            }}
          >
            {o}
          </div>
        );
      })}
    </div>
  );
};
