import React, { createContext, useContext } from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { Script } from "../lib/script";
import { ThemeProvider } from "../styles";
import { beatRange, getBeat, type Timing } from "../lib/timing";
import { PUSH_IN_MAX, PUSH_IN_PER_10S } from "../theme";

// —— 每期的脚本与节奏，通过 context 给所有画面组件 ——

type Episode = { script: Script; timing: Timing };
const EpisodeContext = createContext<Episode | null>(null);
export const EpisodeProvider: React.FC<Episode & { children: React.ReactNode }> = ({ children, ...ep }) => (
  <EpisodeContext.Provider value={ep}>
    <ThemeProvider styleId={ep.script.style}>{children}</ThemeProvider>
  </EpisodeContext.Provider>
);
export const useEpisode = () => {
  const ep = useContext(EpisodeContext);
  if (!ep) throw new Error("useEpisode 必须在 EpisodeProvider 内使用");
  return ep;
};

// beat 内部某个比例处的绝对帧号
export const useBeatClock = () => {
  const { timing, script } = useEpisode();
  return {
    timing,
    script,
    beat: (id: string) => getBeat(timing, id),
    at: (id: string, frac = 0) => {
      const b = getBeat(timing, id);
      return b.startFrame + Math.round(b.durationInFrames * frac);
    },
    beatScript: (id: string) => {
      const b = script.beats.find((x) => x.id === id);
      if (!b) throw new Error(`script 中没有 beat ${id}`);
      return b;
    },
  };
};

// 交叉淡化的不透明度：[from, to) 两端各向外延伸半个淡化时长
export const crossfadeOpacity = (frame: number, from: number, to: number, fade: number, total: number) => {
  const half = fade / 2;
  const a = from <= 0 ? 1 : Math.min(1, Math.max(0, (frame - (from - half)) / fade));
  const b = to >= total ? 1 : Math.min(1, Math.max(0, (to + half - frame) / fade));
  return Math.min(a, b);
};

type SceneProps = {
  from: string;
  to?: string;
  children: React.ReactNode;
  pushIn?: boolean;
  // 关闭入场或退场淡化（与相邻画面无缝衔接的连续粒子层用）
  fadeIn?: boolean;
  fadeOut?: boolean;
  style?: React.CSSProperties;
};

// 覆盖 beat from..to 的画面层。子组件用 useCurrentFrame() 拿到的是绝对帧。
export const Scene: React.FC<SceneProps> = ({ from, to, children, pushIn = true, fadeIn = true, fadeOut = true, style }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { timing } = useEpisode();
  const r = beatRange(timing, from, to ?? from);
  const half = timing.crossfadeFrames / 2;
  if (frame < r.from - half || frame >= r.to + half) return null;
  const opacity = crossfadeOpacity(
    frame,
    fadeIn ? r.from : 0,
    fadeOut ? r.to : timing.totalFrames,
    timing.crossfadeFrames,
    timing.totalFrames,
  );
  // 每 10 秒 3%；单个画面最多推近 PUSH_IN_MAX，避免长画面后期裁切
  const scale = pushIn ? 1 + Math.min(PUSH_IN_MAX, (PUSH_IN_PER_10S * Math.max(0, frame - r.from)) / (10 * fps)) : 1;
  return (
    <AbsoluteFill style={{ opacity, transform: `scale(${scale})`, ...style }}>{children}</AbsoluteFill>
  );
};
