import React, { useEffect, useState } from 'react';
import { Lottie, LottieAnimationData } from '@remotion/lottie';
import { Sequence, continueRender, delayRender, staticFile } from 'remotion';
import pulseRingData from '../assets/lottie/pulse-ring.json';
import sparkleBurstData from '../assets/lottie/sparkle-burst.json';
import checkPopData from '../assets/lottie/check-pop.json';
import alertPulseData from '../assets/lottie/alert-pulse.json';

export type LottiePresetName = 'pulse' | 'sparkle' | 'check' | 'alert';

const BUNDLED_PRESETS: Record<LottiePresetName, LottieAnimationData> = {
  pulse: pulseRingData as unknown as LottieAnimationData,
  sparkle: sparkleBurstData as unknown as LottieAnimationData,
  check: checkPopData as unknown as LottieAnimationData,
  alert: alertPulseData as unknown as LottieAnimationData,
};

const RemoteOrStaticLottie: React.FC<{
  src: string;
  size: number;
  loop: boolean;
  playbackRate: number;
  style?: React.CSSProperties;
}> = ({ src, size, loop, playbackRate, style }) => {
  const [handle] = useState(() => delayRender(`Loading Lottie: ${src}`));
  const [data, setData] = useState<LottieAnimationData | null>(null);

  useEffect(() => {
    let cancelled = false;
    const url = /^https?:\/\//.test(src) ? src : staticFile(src);
    fetch(url)
      .then((res) => res.json())
      .then((json) => {
        if (!cancelled) {
          setData(json as LottieAnimationData);
          continueRender(handle);
        }
      })
      .catch(() => {
        if (!cancelled) {
          continueRender(handle);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [src, handle]);

  if (!data) return null;
  return (
    <Lottie
      animationData={data}
      loop={loop}
      playbackRate={playbackRate}
      style={{ width: size, height: size, ...style }}
    />
  );
};

/**
 * 轻量级微动效 Lottie 组件：
 * - 内置 4 套 100% 离线确定性矢量预设（pulse / sparkle / check / alert），零网络延迟
 * - 也支持通过 src 传入 public/lottie/ 下的自定义 AE 导出 JSON（如 LottieFiles 免费商用素材）
 */
export const LottieBadge: React.FC<{
  preset?: LottiePresetName;
  src?: string;
  size?: number;
  start?: number;
  loop?: boolean;
  playbackRate?: number;
  style?: React.CSSProperties;
}> = ({
  preset = 'pulse',
  src,
  size = 44,
  start = 0,
  loop = true,
  playbackRate = 1,
  style,
}) => {
  const inner = src ? (
    <RemoteOrStaticLottie src={src} size={size} loop={loop} playbackRate={playbackRate} style={style} />
  ) : (
    <Lottie
      animationData={BUNDLED_PRESETS[preset]}
      loop={loop}
      playbackRate={playbackRate}
      style={{ width: size, height: size, ...style }}
    />
  );

  if (start > 0) {
    return (
      <Sequence from={start} layout="none">
        {inner}
      </Sequence>
    );
  }
  return inner;
};
