// 纪录片风格通用组件：照片底图、年份戳、标签、读数、旧纸文献、粉笔字、按 beat 取进度
// 图片路径一律是 public/ 下的相对路径，如 "assets/ep013/opening.png"
import React from "react";
import { AbsoluteFill, Img, staticFile, useCurrentFrame } from "remotion";
import { useBeatClock } from "./Scene";
import { easeMain, progress } from "../lib/easing";
import { useTheme } from "../styles";

export const useBeatEase = () => {
  const frame = useCurrentFrame();
  const { at } = useBeatClock();
  return {
    frame,
    at,
    // beat id 内 a→b 比例区间的缓动进度
    p: (id: string, a = 0, b = 0.4) => easeMain(progress(frame, at(id, a), at(id, b))),
    lin: (id: string, a = 0, b = 1) => progress(frame, at(id, a), at(id, b)),
  };
};

// GPT 底图：铺满画面，底部压暗留出字幕位置
export const Photo: React.FC<{ src: string; dim?: number; children?: React.ReactNode }> = ({ src, dim = 0.15, children }) => {
  return (
  <AbsoluteFill>
    <Img src={staticFile(src)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
    <AbsoluteFill style={{ background: `rgba(7,8,11,${dim})` }} />
    <AbsoluteFill style={{ background: "linear-gradient(180deg, rgba(7,8,11,0) 62%, rgba(7,8,11,0.85) 100%)" }} />
    {children}
  </AbsoluteFill>
  );
};

// 左上角年份戳（对标视频的“进度条”）；支持传 opacity 实现同场景平滑退场，严禁两个 Stamp 同时叠放
export const Stamp: React.FC<{ year: string; place: string; at: number; opacity?: number }> = ({
  year,
  place,
  at,
  opacity = 1,
}) => {
  const { COLORS, FONTS } = useTheme();
  const frame = useCurrentFrame();
  const enter = easeMain(progress(frame, at, at + 18));
  const o = enter * opacity;
  if (o <= 0.01) return null;
  return (
    <div style={{ position: "absolute", left: 90, top: 70, opacity: o }}>
      <div style={{ fontFamily: FONTS.serifEN, fontWeight: 600, fontSize: 64, color: COLORS.text, letterSpacing: "0.04em", lineHeight: 1 }}>{year}</div>
      <div style={{ marginTop: 10, display: "flex", alignItems: "center", gap: 12 }}>
        <div style={{ width: 36 * enter, height: 1, background: COLORS.gold }} />
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.gold, letterSpacing: "0.15em" }}>{place}</div>
      </div>
    </div>
  );
};

// 右上角小标签：“模拟”“示意模拟”“原始数据”
export const Tag: React.FC<{ text: string; opacity?: number }> = ({ text, opacity = 1 }) => {
  const { COLORS, FONTS } = useTheme();
  return (
  <div
    style={{
      position: "absolute", right: 90, top: 80, opacity,
      fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted,
      border: `1px solid ${COLORS.muted}`, padding: "3px 14px", borderRadius: 4, letterSpacing: "0.1em",
    }}
  >
    {text}
  </div>
  );
};

// 读数：说明 + 大号等宽数字
export const DataReadout: React.FC<{ label: string; value: string; x: number; y: number; color?: string; opacity?: number; align?: "left" | "right" }> = ({
  label, value, x, y, color, opacity = 1, align = "left",
}) => {
  const { COLORS, FONTS, glow } = useTheme();
  color = color ?? COLORS.gold;
  return (
  <div style={{ position: "absolute", left: align === "left" ? x : undefined, right: align === "right" ? 1920 - x : undefined, top: y, opacity, textAlign: align }}>
    <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted, letterSpacing: "0.1em" }}>{label}</div>
    <div style={{ fontFamily: FONTS.mono, fontWeight: 500, fontSize: 68, color, filter: glow(color, 0.5), lineHeight: 1.15 }}>{value}</div>
  </div>
  );
};

// 旧纸上的文献：标题由代码排版，保证与原文一致
export type PaperLine = { text: string; size: number; italic?: boolean; gap?: number; sc?: boolean };
// paper 不传时，用代码画一张旧纸（不需要任何图片）
export const PaperDoc: React.FC<{ paper?: string; lines: PaperLine[]; enter: number; tilt?: number }> = ({
  paper, lines, enter, tilt = -2,
}) => {
  const { FONTS } = useTheme();
  const frame = useCurrentFrame();
  const o = easeMain(progress(frame, enter, enter + 24));
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 170 }}>
      <div
        style={{
          position: "relative", width: 1100, height: 620, opacity: o,
          transform: `translateY(${(1 - o) * 30}px) rotate(${tilt}deg)`,
          boxShadow: "0 40px 120px rgba(0,0,0,0.7)",
        }}
      >
        {paper ? (
          <Img src={staticFile(paper)} style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" }} />
        ) : (
          <div style={{ position: "absolute", inset: 0, borderRadius: 6, background: "radial-gradient(ellipse at 40% 35%, #f1e4c4 0%, #e2cfa3 55%, #c9ae7c 100%)", boxShadow: "inset 0 0 80px rgba(110,70,20,0.45)" }}>
            <svg width="100%" height="100%" style={{ position: "absolute", inset: 0, opacity: 0.35, mixBlendMode: "multiply" }}>
              <filter id="paperGrain"><feTurbulence type="fractalNoise" baseFrequency="0.8" numOctaves="3" seed="4" /><feColorMatrix values="0 0 0 0 0.45  0 0 0 0 0.32  0 0 0 0 0.18  0 0 0 0.55 0" /></filter>
              <rect width="100%" height="100%" filter="url(#paperGrain)" />
            </svg>
          </div>
        )}
        <div style={{ position: "absolute", inset: "90px 120px", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", textAlign: "center", color: "#3a2a1a" }}>
          {lines.map((l, i) => (
            <div
              key={i}
              style={{
                fontFamily: l.sc ? FONTS.serifSC : FONTS.serifEN, fontStyle: l.italic ? "italic" : "normal",
                fontWeight: 600, fontSize: l.size, marginTop: l.gap ?? 14, lineHeight: 1.2, letterSpacing: "0.02em",
              }}
            >
              {l.text}
            </div>
          ))}
        </div>
      </div>
    </AbsoluteFill>
  );
};

// 黑板 / 画面上的粉笔字
export const Chalk: React.FC<{ text: string; x: number; y: number; size?: number; opacity?: number; strike?: number }> = ({ text, x, y, size = 72, opacity = 1, strike = 0 }) => {
  const { COLORS, FONTS } = useTheme();
  return (
  <div style={{ position: "absolute", left: x, top: y, transform: "translateX(-50%)", opacity }}>
    <div style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: size, color: "rgba(240,236,224,0.82)", whiteSpace: "nowrap", textShadow: "0 0 8px rgba(255,255,255,0.15)" }}>{text}</div>
    <div style={{ position: "absolute", left: -20, top: "52%", height: 6, width: `calc(${strike * 100}% + 40px)`, background: COLORS.red, opacity: strike > 0 ? 0.9 : 0, transform: "rotate(-4deg)", borderRadius: 3 }} />
  </div>
  );
};
