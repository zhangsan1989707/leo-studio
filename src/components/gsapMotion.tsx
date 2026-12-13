import React, { useMemo } from 'react';
import gsap from 'gsap';
import { useCurrentFrame, useVideoConfig } from 'remotion';

/**
 * 确定性 GSAP 缓动引擎（专用于 Remotion 多进程无头渲染）
 * 通过纯函数 gsap.parseEase 与无 DOM 副作用的 headless gsap.timeline({ paused: true })
 * 按 frame / fps 精确求值，保证 --concurrency=3 并发渲染下零抖动、逐帧可复现。
 */

export type GsapEaseName =
  | 'power2.out'
  | 'power3.out'
  | 'power4.out'
  | 'expo.out'
  | 'back.out(1.4)'
  | 'back.out(1.7)'
  | 'back.out(2.1)'
  | 'elastic.out(1, 0.55)'
  | 'elastic.out(1, 0.7)'
  | 'power3.inOut'
  | 'sine.inOut'
  | (string & {});

const easeCache = new Map<string, (progress: number) => number>();

/** 解析并缓存任意 GSAP 缓动函数，输入 rawProgress ∈ [0, 1] */
export const gsapEase = (ease: GsapEaseName, rawProgress: number): number => {
  const clamped = Math.max(0, Math.min(1, rawProgress));
  let fn = easeCache.get(ease);
  if (!fn) {
    fn = gsap.parseEase(ease) as (p: number) => number;
    easeCache.set(ease, fn);
  }
  return fn(clamped);
};

/**
 * 返回基于 GSAP 缓动曲线的归一化进度（支持 back / elastic 过冲）
 */
export const useGsapProgress = (
  startFrame: number,
  durationFrames = 18,
  ease: GsapEaseName = 'power4.out'
): number => {
  const frame = useCurrentFrame();
  if (frame <= startFrame) return 0;
  const raw = Math.min(1, (frame - startFrame) / Math.max(1, durationFrames));
  return gsapEase(ease, raw);
};

/**
 * 计算 GSAP 风格的错峰入场进度（stagger）
 */
export const useGsapStagger = (
  index: number,
  startFrame: number,
  opts: {
    staggerFrames?: number;
    durationFrames?: number;
    ease?: GsapEaseName;
    from?: 'start' | 'end' | 'center';
    total?: number;
  } = {}
): { progress: number; opacity: number; itemStart: number; visible: boolean } => {
  const frame = useCurrentFrame();
  const {
    staggerFrames = 4,
    durationFrames = 16,
    ease = 'back.out(1.7)',
    from = 'start',
    total = index + 1,
  } = opts;

  let order = index;
  if (from === 'end') {
    order = Math.max(0, total - 1 - index);
  } else if (from === 'center') {
    const mid = (total - 1) / 2;
    order = Math.abs(index - mid);
  }

  const itemStart = startFrame + order * staggerFrames;
  if (frame < itemStart) {
    return { progress: 0, opacity: 0, itemStart, visible: false };
  }
  const raw = Math.min(1, (frame - itemStart) / Math.max(1, durationFrames));
  const progress = gsapEase(ease, raw);
  const opacity = Math.min(1, (frame - itemStart) / Math.max(1, Math.min(6, durationFrames * 0.35)));
  return { progress, opacity, itemStart, visible: true };
};

/**
 * 无头 GSAP Timeline 求值器：
 * 允许用标准 gsap.timeline() 语法编排多段关键帧（入场 → 停顿 → 强调 → 落位），
 * 并在每一帧同步 seek 到当前时间戳，返回该帧的纯数值状态。
 */
export function useGsapTimeline<T extends Record<string, number>>(
  initialState: T,
  build: (tl: gsap.core.Timeline, state: T) => void,
  startFrame = 0
): T {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const localSec = Math.max(0, (frame - startFrame) / fps);

  // 每帧使用独立克隆状态求值，彻底杜绝并发 worker 间状态污染
  return useMemo(() => {
    const state: T = { ...initialState };
    const tl = gsap.timeline({ paused: true });
    build(tl, state);
    tl.time(localSec, true);
    tl.kill();
    return state;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [localSec]);
}

export type GsapRevealPreset =
  | 'punch'
  | 'slideUp'
  | 'slideLeft'
  | 'slideRight'
  | 'elasticPop'
  | 'focusZoom';

/**
 * 声明式 GSAP 高质感入场包装器，可直接替代机械的 Pop / interpolate
 */
export const GsapReveal: React.FC<{
  start: number;
  durationFrames?: number;
  preset?: GsapRevealPreset;
  staggerIndex?: number;
  staggerFrames?: number;
  distance?: number;
  style?: React.CSSProperties;
  children: React.ReactNode;
}> = ({
  start,
  durationFrames = 16,
  preset = 'slideUp',
  staggerIndex = 0,
  staggerFrames = 4,
  distance = 44,
  style,
  children,
}) => {
  const easeMap: Record<GsapRevealPreset, GsapEaseName> = {
    punch: 'back.out(1.7)',
    slideUp: 'power4.out',
    slideLeft: 'expo.out',
    slideRight: 'expo.out',
    elasticPop: 'elastic.out(1, 0.58)',
    focusZoom: 'power3.out',
  };

  const { progress, opacity, visible } = useGsapStagger(staggerIndex, start, {
    staggerFrames,
    durationFrames,
    ease: easeMap[preset],
  });

  if (!visible) {
    return <div style={{ ...style, opacity: 0 }}>{children}</div>;
  }

  let transform = '';
  let filter: string | undefined;

  switch (preset) {
    case 'punch': {
      const scale = 0.72 + progress * 0.28;
      const y = (1 - progress) * (distance * 0.65);
      transform = `translateY(${y}px) scale(${scale})`;
      break;
    }
    case 'slideUp': {
      const y = (1 - progress) * distance;
      const scale = 0.96 + progress * 0.04;
      transform = `translateY(${y}px) scale(${scale})`;
      break;
    }
    case 'slideLeft': {
      const x = -(1 - progress) * distance * 2.2;
      transform = `translateX(${x}px)`;
      break;
    }
    case 'slideRight': {
      const x = (1 - progress) * distance * 2.2;
      transform = `translateX(${x}px)`;
      break;
    }
    case 'elasticPop': {
      const scale = 0.45 + progress * 0.55;
      transform = `scale(${scale})`;
      break;
    }
    case 'focusZoom': {
      const scale = 1.14 - progress * 0.14;
      const blur = Math.max(0, (1 - progress) * 8);
      transform = `scale(${scale})`;
      filter = blur > 0.2 ? `blur(${blur.toFixed(2)}px)` : undefined;
      break;
    }
  }

  return (
    <div style={{ transform, opacity, filter, willChange: 'transform, opacity', ...style }}>
      {children}
    </div>
  );
};
