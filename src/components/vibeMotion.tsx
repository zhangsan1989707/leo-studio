import React, { createContext, useContext } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import type { EpisodeScript, VibeMotionConfig } from '../types';
import { useTheme } from './Theme';

export interface ResolvedVibeMotionConfig {
  enabled: boolean;
  /** 禁用闪白、震屏、故障切与无因果 whoosh 轰炸 */
  noBombardFx: boolean;
  /** 背景连续对角微漂移速度（px/s），默认 14 */
  bgDriftPxPerSec: number;
  /** 是否启用 180° 快门速度耦合动态模糊 */
  motionBlur: boolean;
  /** 是否启用密集文字背后的局部柔焦底光 */
  textSoftGlow: boolean;
  /** 口播期间 BGM 自动闪避音量（0..1），默认 0.10 */
  bgmDuckVolume: number;
  /** 关键结论/收口分镜前的静默呼吸帧数（默认 8 帧 ≈ 0.25s @ 30fps） */
  conclusionPauseFrames: number;
}

export const DEFAULT_VIBE_MOTION_OFF: ResolvedVibeMotionConfig = {
  enabled: false,
  noBombardFx: false,
  bgDriftPxPerSec: 14,
  motionBlur: false,
  textSoftGlow: false,
  bgmDuckVolume: 0.1,
  conclusionPauseFrames: 8,
};

export const DEFAULT_VIBE_MOTION_ON: ResolvedVibeMotionConfig = {
  enabled: true,
  noBombardFx: true,
  bgDriftPxPerSec: 14,
  motionBlur: true,
  textSoftGlow: true,
  bgmDuckVolume: 0.1,
  conclusionPauseFrames: 8,
};

export const resolveVibeMotionConfig = (
  input: EpisodeScript['vibeMotion'] | VibeMotionConfig | boolean | undefined
): ResolvedVibeMotionConfig => {
  if (!input) return DEFAULT_VIBE_MOTION_OFF;
  if (input === true) return DEFAULT_VIBE_MOTION_ON;
  if (input.enabled === false) return DEFAULT_VIBE_MOTION_OFF;
  return {
    enabled: true,
    noBombardFx: input.noBombardFx ?? true,
    bgDriftPxPerSec:
      typeof input.bgDriftPxPerSec === 'number' && input.bgDriftPxPerSec >= 0
        ? input.bgDriftPxPerSec
        : 14,
    motionBlur: input.motionBlur ?? true,
    textSoftGlow: input.textSoftGlow ?? true,
    bgmDuckVolume:
      typeof input.bgmDuckVolume === 'number' && input.bgmDuckVolume >= 0 && input.bgmDuckVolume <= 1
        ? input.bgmDuckVolume
        : 0.1,
    conclusionPauseFrames:
      typeof input.conclusionPauseFrames === 'number' && input.conclusionPauseFrames >= 0
        ? Math.round(input.conclusionPauseFrames)
        : 8,
  };
};

export const VibeMotionCtx = createContext<ResolvedVibeMotionConfig>(DEFAULT_VIBE_MOTION_OFF);

export const useVibeMotion = (): ResolvedVibeMotionConfig => useContext(VibeMotionCtx);

/**
 * Vibe Motion 连续背景微漂移 + 切场高斯速度脉冲（默认 14 px/s）。
 * 在分镜切换前 0.45 秒内叠加平滑高斯脉冲，随后保持 14 px/s 均匀对角微漂移，彻底消除静态死板感。
 */
export const vibeDriftOffset = (frame: number, fps = 30, pxPerSec = 14): number => {
  const safeFps = Math.max(1, fps);
  const tSec = Math.max(0, frame) / safeFps;
  const linearDrift = tSec * pxPerSec;
  // 平滑切场推进积分：在 t ∈ [0, 0.45s] 内产生轻微加速脉冲后平滑收敛
  const pulse = pxPerSec * 0.9 * (0.5 + 0.5 * Math.tanh((tSec - 0.16) / 0.11));
  return linearDrift + pulse;
};

/**
 * Vibe Motion 物理阻尼弹簧：高刚度 + 临界阻尼，杜绝匀速塑料感与廉价过度回弹。
 */
export const useVibeSpring = (
  start: number,
  opts: { damping?: number; stiffness?: number; mass?: number } = {}
): number => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  return spring({
    frame: Math.max(0, frame - start),
    fps,
    config: {
      damping: opts.damping ?? 23,
      stiffness: opts.stiffness ?? 210,
      mass: opts.mass ?? 0.85,
    },
  });
};

/**
 * 180° 快门速度耦合动态模糊：根据当前帧与上一帧的物理位移速度动态计算模糊像素，静止后自动归零。
 */
export const vibeMotionBlurPx = (
  frame: number,
  start: number,
  fps: number,
  maxBlurPx = 10,
  opts: { damping?: number; stiffness?: number; mass?: number } = {}
): number => {
  const local = frame - start;
  if (local <= 0) return 0;
  const config = {
    damping: opts.damping ?? 23,
    stiffness: opts.stiffness ?? 210,
    mass: opts.mass ?? 0.85,
  };
  const curr = spring({ frame: local, fps, config });
  const prev = spring({ frame: Math.max(0, local - 1), fps, config });
  const velocity = Math.abs(curr - prev);
  // 180° 快门近似：模糊量与瞬时速度成正比，上限 maxBlurPx，静止时精确归 0
  const blur = Math.min(maxBlurPx, velocity * maxBlurPx * 5.2);
  return blur < 0.15 ? 0 : Number(blur.toFixed(2));
};

/**
 * Vibe Motion 物理入场包装器：阻尼弹簧位移 + 180° 快门速度耦合动态模糊。
 */
export const VibeMotionReveal: React.FC<{
  start?: number;
  from?: 'up' | 'down' | 'left' | 'right' | 'scale';
  distance?: number;
  maxBlurPx?: number;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({ start = 0, from = 'up', distance = 56, maxBlurPx = 8, children, style }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const vm = useVibeMotion();

  if (frame < start) {
    return <div style={{ ...style, opacity: 0 }}>{children}</div>;
  }

  const p = useVibeSpring(start);
  const opacity = interpolate(frame - start, [0, 5], [0, 1], { extrapolateRight: 'clamp' });
  const blur = vm.motionBlur ? vibeMotionBlurPx(frame, start, fps, maxBlurPx) : 0;

  let transform = '';
  if (from === 'up') transform = `translateY(${interpolate(p, [0, 1], [distance, 0])}px)`;
  else if (from === 'down') transform = `translateY(${interpolate(p, [0, 1], [-distance, 0])}px)`;
  else if (from === 'left') transform = `translateX(${interpolate(p, [0, 1], [-distance, 0])}px)`;
  else if (from === 'right') transform = `translateX(${interpolate(p, [0, 1], [distance, 0])}px)`;
  else if (from === 'scale') transform = `scale(${interpolate(p, [0, 1], [0.88, 1])})`;

  return (
    <div
      style={{
        ...style,
        transform,
        opacity,
        filter: blur > 0 ? `blur(${blur}px)` : style?.filter,
      }}
    >
      {children}
    </div>
  );
};

/**
 * 局部背景柔焦底光（反双层白框套娃）：
 * 仅在密集文字区背后铺设低对比度径向柔光，保证背景网格与装饰线在边缘清晰可见，同时维持文字高可读性。
 */
export const TextSoftGlow: React.FC<{
  children: React.ReactNode;
  padding?: string;
  radiusPx?: number;
  strength?: number;
  style?: React.CSSProperties;
}> = ({ children, padding = '14px 24px', radiusPx = 28, strength = 0.72, style }) => {
  const th = useTheme();
  const baseRgb = th.isLight ? '245, 245, 247' : '6, 8, 14';
  const halo = `radial-gradient(ellipse 88% 82% at 50% 50%, rgba(${baseRgb}, ${strength}) 0%, rgba(${baseRgb}, ${(strength * 0.55).toFixed(2)}) 58%, rgba(${baseRgb}, 0) 100%)`;

  return (
    <div
      style={{
        position: 'relative',
        display: 'inline-block',
        padding,
        borderRadius: radiusPx,
        ...style,
      }}
    >
      <div
        style={{
          position: 'absolute',
          inset: -14,
          borderRadius: radiusPx + 14,
          background: halo,
          filter: 'blur(12px)',
          pointerEvents: 'none',
          zIndex: 0,
        }}
      />
      <div style={{ position: 'relative', zIndex: 1 }}>{children}</div>
    </div>
  );
};
