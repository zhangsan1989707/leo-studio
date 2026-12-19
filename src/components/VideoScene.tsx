import React, { useContext, useEffect, useState } from 'react';
import { AbsoluteFill, Img, Loop, OffthreadVideo, continueRender, delayRender, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { CueText, SceneVisual } from '../types';

const landscapeImageCache = new Map<string, boolean>();

/**
 * 智能适配 9:16 竖屏全屏模式下的横屏截图/UI 演示图：
 * - 若图片为横屏（宽/高 > 1.15）且当前为竖屏全屏：自动切换为「同图高斯模糊暗底 + 居中 contain 完整高清展示」，
 *   彻底避免 1280x720 横图被 objectFit:cover 强行放大 3 倍导致发糊。
 * - 竖图或方图保持原生全屏 cover 沉浸运镜。
 */
const SmartSlideImage: React.FC<{
  src: string;
  opacity: number;
  transform: string;
  subtleScale: number;
  enableSmartBackdrop: boolean;
}> = ({ src, opacity, transform, subtleScale, enableSmartBackdrop }) => {
  const [isLandscape, setIsLandscape] = useState<boolean>(() => landscapeImageCache.get(src) ?? false);

  useEffect(() => {
    if (!enableSmartBackdrop) return;
    if (landscapeImageCache.has(src)) {
      setIsLandscape(landscapeImageCache.get(src)!);
      return;
    }
    const handle = delayRender(`probe-img-${src}`);
    const img = new window.Image();
    let settled = false;
    const finish = (landscape: boolean) => {
      if (settled) return;
      settled = true;
      landscapeImageCache.set(src, landscape);
      setIsLandscape(landscape);
      continueRender(handle);
    };
    img.onload = () => finish(img.naturalWidth > img.naturalHeight * 1.15);
    img.onerror = () => finish(false);
    img.src = src;
    const fallbackTimer = window.setTimeout(() => finish(false), 4000);
    return () => {
      window.clearTimeout(fallbackTimer);
      if (!settled) {
        settled = true;
        continueRender(handle);
      }
    };
  }, [src, enableSmartBackdrop]);

  if (enableSmartBackdrop && isLandscape) {
    return (
      <AbsoluteFill style={{ opacity, overflow: 'hidden' }}>
        {/* 柔和模糊暗底，消除黑边同时保持 9:16 沉浸氛围 */}
        <Img
          src={src}
          style={{
            position: 'absolute',
            inset: 0,
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            filter: 'blur(26px) brightness(0.42) saturate(1.15)',
            transform: 'scale(1.14)',
          }}
        />
        {/* 居中高清完整展示原图，杜绝 3x 裁切放大发糊 */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '220px 28px 420px',
          }}
        >
          <Img
            src={src}
            style={{
              maxWidth: '100%',
              maxHeight: '100%',
              width: 'auto',
              height: 'auto',
              objectFit: 'contain',
              borderRadius: 20,
              border: '2px solid rgba(255, 255, 255, 0.2)',
              boxShadow: '0 24px 64px rgba(0, 0, 0, 0.65)',
              transform: `scale(${subtleScale.toFixed(4)})`,
            }}
          />
        </div>
      </AbsoluteFill>
    );
  }

  return (
    <Img
      src={src}
      style={{
        position: 'absolute',
        inset: 0,
        width: '100%',
        height: '100%',
        objectFit: 'cover',
        opacity,
        transform,
      }}
    />
  );
};
import { FONT, MONO, SERIF_FONT, STROKE, toneColor, useCinematicPreset, useTheme } from './Theme';
import { CountUp, Kicker, LightSweep, MaskReveal, Pop, SceneCtx, Slam, TitleReveal, resolveCue, useCue } from './fx';
import { Sfx } from './Sfx';

const resolveMediaSrc = (src: string) => (/^https?:\/\//.test(src) ? src : staticFile(src));

const isReadyVideoSrc = (src?: string) => Boolean(src && src.trim() && !src.trim().toUpperCase().startsWith('TODO:'));

const overlayTextColor = (tone: CueText['tone']): string => {
  switch (tone) {
    case 'yellow':
      return '#FFD84D';
    case 'red':
      return '#FFFFFF';
    case 'cyan':
      return '#67E8F9';
    case 'green':
      return '#4ADE80';
    default:
      return '#FFFFFF';
  }
};

const OverlayLine: React.FC<{ line: CueText; start: number; idx: number }> = ({ line, start, idx }) => {
  const th = useTheme();
  const cinematicPreset = useCinematicPreset();
  const isRed = line.tone === 'red';
  const isYellow = line.tone === 'yellow';
  const isPrimaryHook = isYellow || isRed || idx === 0;
  const charLen = line.text.length;

  if (cinematicPreset === 'tech_docu') {
    const docuColor = isRed ? '#F87171' : isYellow ? '#E8C96D' : '#F8FAFC';
    const docuSize = isYellow
      ? charLen >= 11 ? 64 : charLen >= 9 ? 72 : 82
      : charLen >= 12 ? 56 : 64;
    return (
      <MaskReveal start={start} durationFrames={15} direction="up" style={{ textAlign: 'center' }}>
        <div
          style={{
            fontFamily: FONT,
            fontSize: docuSize,
            fontWeight: isYellow || idx === 0 ? 900 : 700,
            lineHeight: 1.22,
            letterSpacing: isYellow ? 1.5 : 0.8,
            color: docuColor,
            textShadow: '0 8px 28px rgba(0, 0, 0, 0.85)',
          }}
        >
          {line.text}
        </div>
      </MaskReveal>
    );
  }

  if (isRed) {
    const redSize = charLen >= 11 ? 68 : charLen >= 9 ? 78 : 86;
    return (
      <>
        <Slam start={start} style={{ textAlign: 'center' }}>
          <div
            style={{
              display: 'inline-block',
              padding: '12px 32px',
              borderRadius: 20,
              background: 'linear-gradient(135deg, #DC2626 0%, #991B1B 100%)',
              border: '3px solid rgba(254, 226, 226, 0.78)',
              boxShadow: '0 16px 40px rgba(220, 38, 38, 0.55)',
            }}
          >
            <span
              style={{
                fontFamily: th.serifTitle ? SERIF_FONT : FONT,
                fontSize: redSize,
                fontWeight: 900,
                lineHeight: 1.15,
                letterSpacing: 1.5,
                color: '#FFFFFF',
                textShadow: '0 4px 14px rgba(0,0,0,0.6)',
              }}
            >
              {line.text}
            </span>
          </div>
        </Slam>
        <Sfx kind="hit" at={start} volume={0.55} />
      </>
    );
  }

  const fontSize = isYellow
    ? charLen >= 10
      ? 80
      : charLen >= 9
        ? 88
        : charLen >= 8
          ? 96
          : 106
    : charLen >= 11
      ? 66
      : isPrimaryHook
        ? 80
        : 72;

  return (
    <>
      <Slam start={start} style={{ textAlign: 'center' }}>
        <div
          style={{
            display: 'inline-block',
            padding: isYellow ? '4px 14px' : '10px 28px',
            borderRadius: isYellow ? 0 : 18,
            background: isYellow ? 'transparent' : 'rgba(10, 12, 18, 0.72)',
            border: isYellow ? undefined : '2px solid rgba(255, 255, 255, 0.24)',
            boxShadow: isYellow ? undefined : '0 10px 28px rgba(0, 0, 0, 0.55)',
          }}
        >
          <span
            style={{
              fontFamily: th.serifTitle ? SERIF_FONT : FONT,
              fontSize,
              fontWeight: 900,
              lineHeight: 1.15,
              letterSpacing: isYellow ? 2 : 1,
              color: overlayTextColor(line.tone),
              ...STROKE(isYellow ? 11 : 7, '#000000'),
              textShadow: isYellow
                ? '0 10px 36px rgba(255, 200, 40, 0.45), 0 14px 30px rgba(0,0,0,0.9)'
                : '0 6px 20px rgba(0,0,0,0.9)',
            }}
          >
            {line.text}
          </span>
        </div>
      </Slam>
      <Sfx kind="hit" at={start} volume={0.55} />
    </>
  );
};

/**
 * Google Flow / Veo 9:16 动态视频分镜
 * - 若 video.src 已就位：直接播放 9:16 实景/3D 奇观视频，并叠加防遮挡暗角与词同步大字。
 * - 若 video.src 尚未生成（留空或 "TODO:..."）：自动优雅降级为 fallbackImage 推镜，或 Flow 镜头占位预览卡片，
 *   确保整个剧集在等待 Flow 渲染素材前即可 0 报错本地预览与出片。
 */
export const VideoScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v, duration }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const isTechDocu = useCinematicPreset() === 'tech_docu';
  const eStart = useCue(v.explain?.at, 18);
  const titleStart = useCue(v.titleAt, 2);
  const newsStart = useCue(v.newsCard?.at, 6);
  const statStart = useCue(v.stat?.at, 16);
  const cfg = v.video;
  if (!cfg) return null;

  const hasVideo = isReadyVideoSrc(cfg.src);
  const layout = cfg.layout ?? 'fullscreen';
  const isVerticalCanvas = height > width;
  const lines = v.lines ?? [];
  // 黄金前 2 秒锁留存：第 1 行第 0 帧直出，第 2 行核心卖点最多延迟 14 帧 (~0.45s) 立刻亮出，绝不拖到第 5 秒
  const lineStarts = lines.map((l, i) => {
    if (i === 0) return 0;
    const cued = resolveCue(words, fps, l.at, 6 + i * 16);
    if (i === 1) return Math.min(cued, 14);
    return cued;
  });

  const safeDuration = Math.max(30, duration);
  const motionMode = cfg.motion ?? 'cinematic';

  const getKenBurnsTransform = (localProgress: number, variant = 0) => {
    const swayX = Math.sin(frame * 0.035 + variant * 1.7) * 7;
    const swayY = Math.cos(frame * 0.028 + variant * 1.3) * 6;
    const microRot = Math.sin(frame * 0.022 + variant) * 0.45;
    if (motionMode === 'zoom-out') {
      const s = interpolate(localProgress, [0, 1], [1.11, 1.02]);
      return `scale(${s.toFixed(4)}) translate(${swayX.toFixed(1)}px, ${swayY.toFixed(1)}px)`;
    }
    if (motionMode === 'pan-up') {
      const s = interpolate(localProgress, [0, 1], [1.07, 1.12]);
      const y = interpolate(localProgress, [0, 1], [20, -20]);
      return `scale(${s.toFixed(4)}) translate(${(swayX * 0.6).toFixed(1)}px, ${y.toFixed(1)}px)`;
    }
    if (motionMode === 'pan-down') {
      const s = interpolate(localProgress, [0, 1], [1.07, 1.12]);
      const y = interpolate(localProgress, [0, 1], [-20, 20]);
      return `scale(${s.toFixed(4)}) translate(${(swayX * 0.6).toFixed(1)}px, ${y.toFixed(1)}px)`;
    }
    if (motionMode === 'zoom-in') {
      const s = interpolate(localProgress, [0, 1], [1.01, 1.11]);
      return `scale(${s.toFixed(4)})`;
    }
    const s = interpolate(localProgress, [0, 1], variant % 2 === 0 ? [1.02, 1.11] : [1.1, 1.02]);
    const driftX = interpolate(localProgress, [0, 1], variant % 2 === 0 ? [-10, 10] : [10, -10]);
    const driftY = interpolate(localProgress, [0, 1], variant % 2 === 0 ? [9, -9] : [-8, 8]);
    return `scale(${s.toFixed(4)}) translate(${(driftX + swayX * 0.5).toFixed(1)}px, ${(driftY + swayY * 0.5).toFixed(1)}px) rotate(${microRot.toFixed(2)}deg)`;
  };

  const renderMediaLayer = (fitMode: 'cover' | 'contain' = 'cover') => {
    if (hasVideo && cfg.src) {
      const rate = cfg.playbackRate ?? 1;
      const vid = (
        <OffthreadVideo
          src={resolveMediaSrc(cfg.src)}
          muted={cfg.muted ?? true}
          playbackRate={rate}
          startFrom={Math.round((cfg.startFromSec ?? 0) * fps)}
          style={{ width: '100%', height: '100%', objectFit: fitMode }}
        />
      );
      if (cfg.loop) {
        const remainingSec =
          typeof cfg.sourceDurationSec === 'number' && cfg.sourceDurationSec > 0
            ? (cfg.sourceDurationSec - (cfg.startFromSec ?? 0)) / rate
            : 0;
        const loopFrames =
          remainingSec > 0
            ? Math.max(1, Math.round(remainingSec * fps))
            : Math.max(90, Math.round((8 / rate) * fps));
        return <Loop durationInFrames={loopFrames}>{vid}</Loop>;
      }
      return vid;
    }

    const imageList =
      cfg.fallbackImages && cfg.fallbackImages.length > 0
        ? cfg.fallbackImages
        : cfg.fallbackImage
          ? [cfg.fallbackImage]
          : [];

    if (imageList.length > 0) {
      const glowOpacity = 0.14 + 0.08 * Math.sin(frame * 0.07);
      const segLen = safeDuration / imageList.length;
      const fadeFrames = Math.min(18, Math.floor(segLen * 0.25));
      return (
        <AbsoluteFill style={{ overflow: 'hidden' }}>
          {imageList.map((imgSrc, idx) => {
            const segStart = idx * segLen;
            const segEnd = (idx + 1) * segLen;
            const localP = interpolate(frame, [segStart, segEnd], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            });
            const opacity =
              imageList.length === 1
                ? 1
                : idx === 0
                  ? 1
                  : interpolate(frame, [segStart - fadeFrames, segStart + fadeFrames], [0, 1], {
                      extrapolateLeft: 'clamp',
                      extrapolateRight: 'clamp',
                    });
            const subtleScale = interpolate(localP, [0, 1], [1.0, 1.045]);
            return (
              <SmartSlideImage
                key={`${imgSrc}-${idx}`}
                src={resolveMediaSrc(imgSrc)}
                opacity={opacity}
                transform={getKenBurnsTransform(localP, idx)}
                subtleScale={subtleScale}
                enableSmartBackdrop={isVerticalCanvas && layout === 'fullscreen'}
              />
            );
          })}
          <div
            style={{
              position: 'absolute',
              inset: 0,
              pointerEvents: 'none',
              background: `radial-gradient(circle at ${50 + Math.sin(frame * 0.04) * 18}% ${38 + Math.cos(frame * 0.03) * 12}%, ${th.accentGlow}, transparent 58%)`,
              opacity: glowOpacity,
              mixBlendMode: 'screen',
            }}
          />
          <LightSweep start={10} every={75} />
        </AbsoluteFill>
      );
    }
    return (
      <div
        style={{
          width: '100%',
          height: '100%',
          background: `radial-gradient(circle at 50% 40%, ${th.bg2}, ${th.bg})`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 64,
          textAlign: 'center',
          gap: 20,
        }}
      >
        <div
          style={{
            padding: '10px 24px',
            borderRadius: 999,
            background: th.accent,
            color: th.accentText,
            fontSize: 28,
            fontWeight: 900,
          }}
        >
          🎬 GOOGLE FLOW / VEO 镜头待填充
        </div>
        {cfg.placeholderPrompt && (
          <div
            style={{
              maxWidth: 820,
              color: th.muted,
              fontSize: 32,
              fontWeight: 700,
              lineHeight: 1.5,
            }}
          >
            {cfg.placeholderPrompt}
          </div>
        )}
      </div>
    );
  };

  if (layout === 'framed') {
    if (isTechDocu) {
      const ruleW = interpolate(frame, [0, 14], [0, 100], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
      const stageScale = interpolate(frame, [0, 16], [0.975, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
      const stageHeight = lines.length > 1 ? 860 : 910;
      return (
        <div
          style={{
            position: 'absolute',
            top: 152,
            left: 44,
            right: 44,
            bottom: 500,
            fontFamily: FONT,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'flex-start',
            gap: 18,
          }}
        >
          <div>
            {v.kicker && (
              <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 10 }}>
                <div style={{ width: 22, height: 2, background: th.accent, flexShrink: 0 }} />
                <span style={{ color: '#E8C96D', fontSize: 23, fontWeight: 700, letterSpacing: 2.5, whiteSpace: 'nowrap' }}>
                  {v.kicker}
                </span>
                <div style={{ flex: 1, height: 1, background: 'rgba(212, 175, 55, 0.22)', overflow: 'hidden' }}>
                  <div style={{ width: `${ruleW}%`, height: '100%', background: 'linear-gradient(90deg, #D4AF37, transparent)' }} />
                </div>
              </div>
            )}
            {v.title ? (
              <MaskReveal start={titleStart} durationFrames={14} direction="up">
                <div style={{ color: '#F8FAFC', fontSize: 52, fontWeight: 900, lineHeight: 1.18, letterSpacing: 0.5 }}>
                  {v.title}
                </div>
              </MaskReveal>
            ) : lines.length > 0 ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                {lines.map((l, i) => (
                  <MaskReveal key={i} start={lineStarts[i]} durationFrames={13} direction="up">
                    <div
                      style={{
                        color: l.tone === 'yellow' ? '#E8C96D' : l.tone === 'red' ? '#F87171' : '#F8FAFC',
                        fontSize: l.tone === 'yellow' ? 60 : 48,
                        fontWeight: 900,
                        lineHeight: 1.15,
                        letterSpacing: 0.8,
                      }}
                    >
                      {l.text}
                    </div>
                  </MaskReveal>
                ))}
              </div>
            ) : null}
          </div>

          <div
            style={{
              position: 'relative',
              width: '100%',
              height: stageHeight,
              flexShrink: 0,
              borderRadius: 20,
              overflow: 'hidden',
              background: '#050810',
              border: '1px solid rgba(212, 175, 55, 0.28)',
              boxShadow: '0 28px 72px rgba(0, 0, 0, 0.78), 0 0 40px rgba(212, 175, 55, 0.08)',
              transform: `scale(${stageScale.toFixed(4)})`,
            }}
          >
            {renderMediaLayer('cover')}
            {cfg.badge && (
              <div
                style={{
                  position: 'absolute',
                  top: 18,
                  left: 18,
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 10,
                  background: 'rgba(7, 11, 20, 0.82)',
                  border: '1px solid rgba(212, 175, 55, 0.42)',
                  color: '#F8FAFC',
                  padding: '8px 18px',
                  borderRadius: 999,
                  fontSize: 22,
                  fontWeight: 700,
                  letterSpacing: 0.8,
                }}
              >
                <span style={{ width: 8, height: 8, borderRadius: '50%', background: '#D4AF37' }} />
                {cfg.badge}
              </div>
            )}
            {cfg.caption && (
              <div
                style={{
                  position: 'absolute',
                  left: 0,
                  right: 0,
                  bottom: 0,
                  padding: '28px 22px 16px',
                  background: 'linear-gradient(180deg, rgba(5,8,16,0) 0%, rgba(5,8,16,0.88) 100%)',
                  color: '#CBD5E1',
                  fontSize: 24,
                  fontWeight: 700,
                }}
              >
                {cfg.caption}
              </div>
            )}
          </div>

          {v.explain && frame >= eStart ? (
            <MaskReveal start={eStart} durationFrames={14} direction="up">
              <div
                style={{
                  background: 'rgba(13, 20, 36, 0.84)',
                  border: '1px solid rgba(255, 255, 255, 0.08)',
                  borderLeft: `4px solid ${th.accent}`,
                  borderRadius: 14,
                  padding: '16px 24px',
                  color: '#E2E8F0',
                  fontSize: 30,
                  fontWeight: 700,
                  lineHeight: 1.42,
                }}
              >
                {v.explain.text}
              </div>
            </MaskReveal>
          ) : (
            <div style={{ height: 12 }} />
          )}
        </div>
      );
    }

    return (
      <div
        style={{
          position: 'absolute',
          top: 235,
          left: 56,
          right: 56,
          height: 1020,
          fontFamily: FONT,
          display: 'flex',
          flexDirection: 'column',
        }}
      >
        <div style={{ marginBottom: 24 }}>
          {v.kicker && <Kicker text={v.kicker} start={0} />}
          {v.title && (
            <div style={{ marginTop: 18 }}>
              <TitleReveal text={v.title} start={titleStart} size={66} />
            </div>
          )}
        </div>
        <div
          style={{
            position: 'relative',
            width: '100%',
            height: 620,
            borderRadius: th.radius + 6,
            overflow: 'hidden',
            border: `4px solid ${th.accent}`,
            boxShadow: th.cardShadow,
          }}
        >
          {renderMediaLayer('cover')}
          {cfg.badge && (
            <div
              style={{
                position: 'absolute',
                top: 20,
                left: 20,
                background: th.accent,
                color: th.accentText,
                padding: '8px 20px',
                borderRadius: 12,
                fontSize: 28,
                fontWeight: 900,
              }}
            >
              {cfg.badge}
            </div>
          )}
          {cfg.caption && (
            <div
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 0,
                padding: '32px 24px 18px',
                background: 'linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(0,0,0,0.82) 100%)',
                color: '#FFFFFF',
                fontSize: 30,
                fontWeight: 800,
              }}
            >
              {cfg.caption}
            </div>
          )}
        </div>
        {v.explain && frame >= eStart && (
          <Pop start={eStart} from="up" style={{ marginTop: 24 }}>
            <div
              style={{
                background: th.cardActive,
                borderLeft: `14px solid ${th.accent}`,
                borderRadius: th.radius,
                padding: '20px 26px',
                color: th.text,
                fontSize: 38,
                fontWeight: 900,
                boxShadow: th.cardShadow,
              }}
            >
              {v.explain.text}
            </div>
            <Sfx kind="ding" at={eStart} volume={0.45} />
          </Pop>
        )}
      </div>
    );
  }

  // 全屏 9:16 沉浸模式（最适合前 3 秒黄金钩子与高潮奇观）
  return (
    <AbsoluteFill style={{ fontFamily: FONT }}>
      <AbsoluteFill>{renderMediaLayer()}</AbsoluteFill>

      {/* 上下电影感压暗遮罩，确保顶部 HUD、大字标题和底部字幕高对比清晰 */}
      <AbsoluteFill
        style={{
          background: isTechDocu
            ? 'linear-gradient(180deg, rgba(7,11,20,0.78) 0%, rgba(7,11,20,0.22) 34%, rgba(7,11,20,0.32) 64%, rgba(7,11,20,0.90) 100%)'
            : 'linear-gradient(180deg, rgba(0,0,0,0.62) 0%, rgba(0,0,0,0.12) 32%, rgba(0,0,0,0.18) 62%, rgba(0,0,0,0.78) 100%)',
        }}
      />

      <div
        style={{
          position: 'absolute',
          top: isVerticalCanvas ? (isTechDocu ? 210 : 240) : 108,
          left: isVerticalCanvas ? 56 : 120,
          right: isVerticalCanvas ? 56 : 120,
          bottom: isVerticalCanvas ? (isTechDocu ? 560 : 700) : 190,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        {/* 顶部角标：精简去噪，有 kicker 时不再并排塞重复 badge 避免折行拥挤 */}
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', justifyContent: 'center', maxWidth: '100%' }}>
          {v.kicker ? (
            isTechDocu ? (
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: 12, padding: '8px 22px', borderRadius: 999, background: 'rgba(7, 11, 20, 0.72)', border: '1px solid rgba(212, 175, 55, 0.35)', backdropFilter: 'blur(8px)' }}>
                <div style={{ width: 20, height: 2, background: th.accent }} />
                <span style={{ color: '#E8C96D', fontSize: 24, fontWeight: 700, letterSpacing: 3, whiteSpace: 'nowrap' }}>{v.kicker}</span>
              </div>
            ) : (
              <Kicker text={v.kicker} start={0} />
            )
          ) : cfg.badge ? (
            <div
              style={{
                padding: '8px 22px',
                borderRadius: 999,
                background: 'rgba(0,0,0,0.72)',
                border: `2px solid ${th.accent}`,
                color: '#FFFFFF',
                fontSize: 26,
                fontWeight: 900,
                whiteSpace: 'nowrap',
              }}
            >
              {cfg.badge}
            </div>
          ) : null}
        </div>

        {/* 中部砸屏大字 / 新闻速报卡 / 巨型数字 */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 22, alignItems: 'center', width: '100%' }}>
          {lines.length > 0 && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 14, alignItems: 'center' }}>
              {lines.map((l, i) => (
                <OverlayLine key={i} line={l} start={lineStarts[i]} idx={i} />
              ))}
            </div>
          )}

          {v.newsCard && frame >= newsStart && (
            <Pop start={newsStart} from="up" style={{ width: '100%' }}>
              <div
                style={{
                  background: 'rgba(10, 14, 24, 0.86)',
                  border: `3px solid ${th.accent}`,
                  borderRadius: 26,
                  padding: '26px 32px',
                  boxShadow: '0 24px 60px rgba(0,0,0,0.75)',
                  backdropFilter: 'blur(12px)',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                    <div
                      style={{
                        width: 14,
                        height: 14,
                        borderRadius: '50%',
                        background: '#EF4444',
                        boxShadow: '0 0 12px #EF4444',
                      }}
                    />
                    <span style={{ color: th.accent, fontSize: 26, fontWeight: 900, fontFamily: MONO }}>
                      {v.newsCard.source}
                    </span>
                  </div>
                  {v.newsCard.status && (
                    <div
                      style={{
                        background: '#10B981',
                        color: '#052E16',
                        padding: '6px 16px',
                        borderRadius: 999,
                        fontSize: 24,
                        fontWeight: 900,
                      }}
                    >
                      {v.newsCard.status}
                    </div>
                  )}
                </div>
                <div style={{ color: '#FFFFFF', fontSize: 44, fontWeight: 900, lineHeight: 1.3 }}>
                  {v.newsCard.headline}
                </div>
                {v.newsCard.subline && (
                  <div style={{ color: '#CBD5E1', fontSize: 30, fontWeight: 700, marginTop: 12, lineHeight: 1.4 }}>
                    {v.newsCard.subline}
                  </div>
                )}
              </div>
              <Sfx kind="pop" at={newsStart} volume={0.5} />
            </Pop>
          )}

          {v.stat && frame >= statStart && (
            <Pop start={statStart} style={{ textAlign: 'center' }}>
              <div
                style={{
                  position: 'relative',
                  background: th.accent,
                  color: th.accentText,
                  padding: isVerticalCanvas ? '18px 46px 24px' : '12px 36px 16px',
                  borderRadius: th.radius,
                  boxShadow: `0 20px 60px ${th.accentGlow}`,
                  overflow: 'hidden',
                }}
              >
                <CountUp
                  start={statStart}
                  value={v.stat.value}
                  decimals={v.stat.decimals}
                  prefix={v.stat.prefix}
                  suffix={v.stat.suffix}
                  style={{ fontSize: isVerticalCanvas ? 128 : 88, fontWeight: 900, lineHeight: 1 }}
                />
                <div style={{ fontSize: isVerticalCanvas ? 36 : 28, fontWeight: 900, marginTop: 8 }}>{v.stat.label}</div>
                <LightSweep start={statStart + 8} every={55} />
              </div>
              <Sfx kind="hit" at={statStart} volume={0.65} />
            </Pop>
          )}
        </div>

        {/* 底部补充说明条 */}
        {v.explain && frame >= eStart ? (
          isTechDocu ? (
            <MaskReveal start={eStart} durationFrames={14} direction="up" style={{ width: '100%' }}>
              <div
                style={{
                  background: 'rgba(13, 20, 36, 0.84)',
                  border: '1px solid rgba(255, 255, 255, 0.08)',
                  borderLeft: `4px solid ${th.accent}`,
                  borderRadius: 14,
                  padding: '18px 26px',
                  color: '#E2E8F0',
                  fontSize: 32,
                  fontWeight: 700,
                  lineHeight: 1.45,
                  textAlign: 'left',
                  backdropFilter: 'blur(10px)',
                }}
              >
                {v.explain.text}
              </div>
            </MaskReveal>
          ) : (
            <Pop start={eStart} from="up" style={{ width: '100%' }}>
              <div
                style={{
                  background: 'rgba(10,10,12,0.82)',
                  borderLeft: `12px solid ${th.accent}`,
                  borderRadius: 22,
                  padding: '20px 26px',
                  color: '#FFFFFF',
                  fontSize: 36,
                  fontWeight: 900,
                  textAlign: 'center',
                }}
              >
                {v.explain.text}
              </div>
            </Pop>
          )
        ) : (
          <div />
        )}
      </div>
    </AbsoluteFill>
  );
};
