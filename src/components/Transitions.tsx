import React from 'react';
import { AbsoluteFill, interpolate } from 'remotion';
import type { TransitionPresentation, TransitionPresentationComponentProps } from '@remotion/transitions';

type P = Record<string, never>;

/** 冲击推镜：新画面从 1.35 倍砸进来，旧画面放大 + 模糊消失 */
const ZoomPunchComp: React.FC<TransitionPresentationComponentProps<P>> = ({ children, presentationDirection, presentationProgress }) => {
  const p = presentationProgress;
  const entering = presentationDirection === 'entering';
  const scale = entering ? interpolate(p, [0, 1], [1.35, 1]) : interpolate(p, [0, 1], [1, 1.6]);
  const blur = entering ? interpolate(p, [0, 1], [16, 0]) : interpolate(p, [0, 1], [0, 22]);
  const opacity = entering ? interpolate(p, [0, 0.5, 1], [0, 1, 1]) : interpolate(p, [0, 0.6, 1], [1, 0.4, 0]);
  return (
    <AbsoluteFill style={{ transform: `scale(${scale})`, filter: `blur(${blur}px)`, opacity }}>{children}</AbsoluteFill>
  );
};
export const zoomPunch = (): TransitionPresentation<P> => ({ component: ZoomPunchComp, props: {} });

/** 甩镜：带运动模糊的横向快速甩动 */
const WhipComp: React.FC<TransitionPresentationComponentProps<P>> = ({ children, presentationDirection, presentationProgress }) => {
  const p = presentationProgress;
  const entering = presentationDirection === 'entering';
  const x = entering ? interpolate(p, [0, 1], [1080, 0]) : interpolate(p, [0, 1], [0, -1080]);
  const blur = interpolate(Math.sin(p * Math.PI), [0, 1], [0, 26]);
  return (
    <AbsoluteFill style={{ transform: `translateX(${x}px) skewX(${entering ? -(1 - p) * 8 : p * 8}deg)`, filter: `blur(${blur}px)` }}>
      {children}
    </AbsoluteFill>
  );
};
export const whip = (): TransitionPresentation<P> => ({ component: WhipComp, props: {} });

/** 故障切：RGB 分离 + 横向错位 */
const GlitchComp: React.FC<TransitionPresentationComponentProps<P>> = ({ children, presentationDirection, presentationProgress }) => {
  const p = presentationProgress;
  const entering = presentationDirection === 'entering';
  const k = Math.sin(p * Math.PI);
  const jitter = Math.round(Math.sin(p * 40) * 30 * k);
  const opacity = entering ? (p > 0.5 ? 1 : 0) : p > 0.5 ? 0 : 1;
  return (
    <AbsoluteFill style={{ opacity }}>
      <AbsoluteFill style={{ transform: `translateX(${jitter}px)`, filter: `drop-shadow(${8 * k}px 0 0 rgba(255,0,60,0.8)) drop-shadow(${-8 * k}px 0 0 rgba(0,229,255,0.8))` }}>
        {children}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
export const glitch = (): TransitionPresentation<P> => ({ component: GlitchComp, props: {} });

/** 高张力白闪冲击切：专为反转/数据爆发/高潮分镜设计，瞬间曝光拉满 + 强力推镜 */
const ImpactFlashComp: React.FC<TransitionPresentationComponentProps<P>> = ({ children, presentationDirection, presentationProgress }) => {
  const p = presentationProgress;
  const entering = presentationDirection === 'entering';
  const flashPeak = Math.sin(p * Math.PI);
  const scale = entering ? interpolate(p, [0, 1], [1.22, 1]) : interpolate(p, [0, 1], [1, 1.18]);
  const brightness = 1 + flashPeak * 1.15;
  const opacity = entering ? interpolate(p, [0, 0.35, 1], [0, 1, 1]) : interpolate(p, [0, 0.5, 1], [1, 0.2, 0]);
  return (
    <AbsoluteFill style={{ transform: `scale(${scale})`, filter: `brightness(${brightness}) contrast(${1 + flashPeak * 0.15})`, opacity }}>
      {children}
    </AbsoluteFill>
  );
};
export const impactFlash = (): TransitionPresentation<P> => ({ component: ImpactFlashComp, props: {} });

/** 电影快门斜切：极速对角线遮罩切镜，增强信息推进节奏 */
const ShutterSliceComp: React.FC<TransitionPresentationComponentProps<P>> = ({ children, presentationDirection, presentationProgress }) => {
  const p = presentationProgress;
  const entering = presentationDirection === 'entering';
  if (!entering) {
    return (
      <AbsoluteFill style={{ transform: `scale(${interpolate(p, [0, 1], [1, 0.94])})`, opacity: interpolate(p, [0, 0.8, 1], [1, 0.5, 0]) }}>
        {children}
      </AbsoluteFill>
    );
  }
  const edge = interpolate(p, [0, 1], [-15, 115]);
  const clip = `polygon(0% 0%, ${Math.min(100, edge + 14)}% 0%, ${Math.max(0, edge)}% 100%, 0% 100%)`;
  return (
    <AbsoluteFill style={{ clipPath: clip, transform: `scale(${interpolate(p, [0, 1], [1.06, 1])})` }}>
      {children}
    </AbsoluteFill>
  );
};
export const shutterSlice = (): TransitionPresentation<P> => ({ component: ShutterSliceComp, props: {} });

/** Vibe Motion 物理阻尼平滑转场：临界阻尼缓动 + 180° 快门速度耦合微动态模糊，严禁闪白/故障/抖动 */
const VibeSmoothComp: React.FC<TransitionPresentationComponentProps<{ direction?: 'up' | 'left' }>> = ({
  children,
  presentationDirection,
  presentationProgress,
  passedProps,
}) => {
  const raw = Math.max(0, Math.min(1, presentationProgress));
  const eased = 1 - Math.pow(1 - raw, 3);
  const velocity = 3 * Math.pow(1 - raw, 2);
  const entering = presentationDirection === 'entering';
  const dir = passedProps?.direction ?? 'left';
  const blur = Math.min(6, velocity * 2.2);

  if (entering) {
    const offset = interpolate(eased, [0, 1], [dir === 'up' ? 42 : 56, 0]);
    const scale = interpolate(eased, [0, 1], [1.025, 1]);
    const opacity = interpolate(eased, [0, 0.75, 1], [0, 0.95, 1]);
    const tx = dir === 'up' ? `translateY(${offset}px)` : `translateX(${offset}px)`;
    return (
      <AbsoluteFill
        style={{
          transform: `${tx} scale(${scale})`,
          opacity,
          filter: blur > 0.2 ? `blur(${blur.toFixed(2)}px)` : undefined,
        }}
      >
        {children}
      </AbsoluteFill>
    );
  }

  const exitOffset = interpolate(eased, [0, 1], [0, dir === 'up' ? -24 : -32]);
  const exitScale = interpolate(eased, [0, 1], [1, 0.985]);
  const exitOpacity = interpolate(eased, [0, 0.85, 1], [1, 0.2, 0]);
  const tx = dir === 'up' ? `translateY(${exitOffset}px)` : `translateX(${exitOffset}px)`;
  return (
    <AbsoluteFill
      style={{
        transform: `${tx} scale(${exitScale})`,
        opacity: exitOpacity,
        filter: blur > 0.2 ? `blur(${(blur * 0.7).toFixed(2)}px)` : undefined,
      }}
    >
      {children}
    </AbsoluteFill>
  );
};
export const vibeSmooth = (direction: 'up' | 'left' = 'left'): TransitionPresentation<{ direction?: 'up' | 'left' }> => ({
  component: VibeSmoothComp,
  props: { direction },
});
