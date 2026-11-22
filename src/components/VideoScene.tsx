import React, { useContext } from 'react';
import { AbsoluteFill, Img, OffthreadVideo, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { CueText, SceneVisual } from '../types';
import { FONT, SERIF_FONT, STROKE, toneColor, useTheme } from './Theme';
import { Kicker, Pop, SceneCtx, Slam, TitleReveal, resolveCue, useCue } from './fx';
import { Sfx } from './Sfx';

const resolveMediaSrc = (src: string) => (/^https?:\/\//.test(src) ? src : staticFile(src));

const isReadyVideoSrc = (src?: string) => Boolean(src && src.trim() && !src.trim().toUpperCase().startsWith('TODO:'));

const OverlayLine: React.FC<{ line: CueText; start: number }> = ({ line, start }) => {
  const th = useTheme();
  return (
    <>
      <Slam start={start} style={{ textAlign: 'center' }}>
        <span
          style={{
            fontFamily: th.serifTitle ? SERIF_FONT : FONT,
            fontSize: line.tone === 'yellow' || line.tone === 'red' ? 98 : 82,
            fontWeight: 900,
            lineHeight: 1.16,
            color: toneColor(line.tone ?? 'white', th),
            ...STROKE(10, '#000000'),
            textShadow: '0 12px 32px rgba(0,0,0,0.85)',
          }}
        >
          {line.text}
        </span>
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
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const cfg = v.video;
  if (!cfg) return null;

  const hasVideo = isReadyVideoSrc(cfg.src);
  const layout = cfg.layout ?? 'fullscreen';
  const lines = v.lines ?? [];
  const lineStarts = lines.map((l, i) => (i === 0 ? 0 : resolveCue(words, fps, l.at, 6 + i * 18)));
  const eStart = useCue(v.explain?.at, 18);
  const titleStart = useCue(v.titleAt, 2);

  const fallbackScale = interpolate(frame, [0, Math.max(30, duration)], [1.03, 1.15], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const renderMediaLayer = () => {
    if (hasVideo && cfg.src) {
      return (
        <OffthreadVideo
          src={resolveMediaSrc(cfg.src)}
          muted={cfg.muted ?? true}
          playbackRate={cfg.playbackRate ?? 1}
          startFrom={Math.round((cfg.startFromSec ?? 0) * fps)}
          style={{ width: '100%', height: '100%', objectFit: 'cover' }}
        />
      );
    }
    if (cfg.fallbackImage) {
      return (
        <Img
          src={resolveMediaSrc(cfg.fallbackImage)}
          style={{
            width: '100%',
            height: '100%',
            objectFit: 'cover',
            transform: `scale(${fallbackScale})`,
          }}
        />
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
          {renderMediaLayer()}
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
          background:
            'linear-gradient(180deg, rgba(0,0,0,0.62) 0%, rgba(0,0,0,0.12) 32%, rgba(0,0,0,0.18) 62%, rgba(0,0,0,0.78) 100%)',
        }}
      />

      <div
        style={{
          position: 'absolute',
          top: 240,
          left: 52,
          right: 52,
          bottom: 700,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'space-between',
        }}
      >
        {/* 顶部角标 */}
        <div style={{ display: 'flex', gap: 16, alignItems: 'center' }}>
          {v.kicker && <Kicker text={v.kicker} start={0} />}
          {cfg.badge && (
            <div
              style={{
                padding: '10px 22px',
                borderRadius: 999,
                background: 'rgba(0,0,0,0.68)',
                border: `2px solid ${th.accent}`,
                color: '#FFFFFF',
                fontSize: 26,
                fontWeight: 900,
              }}
            >
              {cfg.badge}
            </div>
          )}
        </div>

        {/* 中部砸屏大字 */}
        {lines.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14, alignItems: 'center' }}>
            {lines.map((l, i) => (
              <OverlayLine key={i} line={l} start={lineStarts[i]} />
            ))}
          </div>
        )}

        {/* 底部补充说明条 */}
        {v.explain && frame >= eStart ? (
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
        ) : (
          <div />
        )}
      </div>
    </AbsoluteFill>
  );
};
