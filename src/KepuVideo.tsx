import React from 'react';
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { slide } from '@remotion/transitions/slide';
import '@fontsource/noto-sans-sc/900.css';
import '@fontsource/noto-sans-sc/700.css';
import { EpisodeScript, SceneItem } from './types';
import { Backdrop, BrandHud, Flash } from './components/Backdrop';
import { SceneRenderer } from './components/SceneTemplates';
import { KaraokeCaptions } from './components/Captions';
import { SceneCtx, resolveCue } from './components/fx';
import { SfxCtx, Sfx } from './components/Sfx';
import { glitch, whip, zoomPunch } from './components/Transitions';
import { FONT, SERIF_FONT, STROKE, ThemeCtx, getTheme, useTheme } from './components/Theme';

export const TRANSITION_FRAMES = 12;

const presentations = [zoomPunch(), whip(), glitch(), slide({ direction: 'from-bottom' })] as const;

const resolveBgSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));

const SceneView: React.FC<{ scene: SceneItem; idx: number; accountName: string; duration: number }> = ({
  scene,
  idx,
  accountName,
  duration,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const zoom = 1 + 0.045 * Math.min(1, frame / Math.max(1, duration));
  const bgZoom = 1.04 + 0.08 * Math.min(1, frame / Math.max(1, duration));
  const showGlobalBg = Boolean(scene.visual.bgImage && scene.type !== 'hook' && scene.type !== 'video');

  const sfxCues = scene.visual.sfxCues ?? [];
  const resolvedCues = sfxCues.map((c, i) => ({
    ...c,
    frame: resolveCue(scene.words ?? [], fps, c.at, 6 + i * 24),
  }));

  let shakeX = 0;
  let shakeY = 0;
  for (const c of resolvedCues) {
    if (!c.shake) continue;
    const t = frame - c.frame;
    if (t >= 0 && t < 14) {
      const decay = (1 - t / 14) ** 2;
      const strength = c.kind === 'explosion' || c.kind === 'cannon' ? 22 : 12;
      shakeX += Math.sin(t * 2.9) * strength * decay;
      shakeY += Math.cos(t * 3.7) * strength * 0.7 * decay;
    }
  }

  return (
    <SceneCtx.Provider value={{ words: scene.words ?? [], duration }}>
      <AbsoluteFill>
        <Backdrop seed={`s${idx}`} />
        {showGlobalBg && scene.visual.bgImage && (
          <AbsoluteFill style={{ overflow: 'hidden', pointerEvents: 'none' }}>
            <Img
              src={resolveBgSrc(scene.visual.bgImage)}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                transform: `scale(${bgZoom})`,
                opacity: th.isLight ? 0.24 : 0.32,
                filter: 'saturate(1.08) contrast(1.04)',
              }}
            />
            <AbsoluteFill
              style={{
                background: th.isLight
                  ? `linear-gradient(180deg, ${th.bg}CC 0%, ${th.bg}88 38%, ${th.bg}AA 76%, ${th.bg}EE 100%)`
                  : 'linear-gradient(180deg, rgba(8,10,16,0.72) 0%, rgba(8,10,16,0.46) 44%, rgba(8,10,16,0.82) 100%)',
              }}
            />
          </AbsoluteFill>
        )}
        <AbsoluteFill style={{ transform: `translate(${shakeX}px, ${shakeY}px) scale(${zoom})` }}>
          <SceneRenderer scene={scene} accountName={accountName} duration={duration} />
        </AbsoluteFill>
        {idx === 0 && <Flash at={0} len={8} />}
        {resolvedCues.map((c, i) => (
          <React.Fragment key={i}>
            <Sfx kind={c.kind} at={c.frame} volume={c.volume ?? 0.65} />
            {c.flash && <Flash at={c.frame} len={8} />}
          </React.Fragment>
        ))}
      </AbsoluteFill>
    </SceneCtx.Provider>
  );
};

export const KepuVideo: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const frame = useCurrentFrame();
  const scenes = episode.scenes ?? [];
  const accountName = episode.accountName ?? 'AI风向标';
  const accountTag = episode.accountTag ?? 'AI TRENDS';
  const theme = getTheme(episode.theme);

  let acc = 0;
  const starts = scenes.map((s) => {
    const st = s.startFrame ?? acc;
    acc = st + (s.durationInFrames ?? 150);
    return st;
  });
  let activeIdx = 0;
  starts.forEach((s, i) => {
    if (frame >= s) activeIdx = i;
  });
  const curDur = scenes[activeIdx]?.durationInFrames ?? 150;
  const progress = (activeIdx + Math.min(1, (frame - starts[activeIdx]) / curDur)) / Math.max(1, scenes.length);

  return (
    <ThemeCtx.Provider value={theme}>
      <SfxCtx.Provider value={episode.sfx ?? {}}>
        <AbsoluteFill style={{ backgroundColor: theme.bg }}>
          <TransitionSeries>
            {scenes.map((scene, i) => {
              const d = scene.durationInFrames ?? 150;
              const isLast = i === scenes.length - 1;
              const seqDur = isLast ? d : d + TRANSITION_FRAMES;
              return (
                <React.Fragment key={scene.id}>
                  <TransitionSeries.Sequence durationInFrames={seqDur}>
                    <SceneView scene={scene} idx={i} accountName={accountName} duration={d} />
                  </TransitionSeries.Sequence>
                  {!isLast && (
                    <TransitionSeries.Transition
                      presentation={presentations[i % presentations.length] as never}
                      timing={linearTiming({ durationInFrames: TRANSITION_FRAMES })}
                    />
                  )}
                </React.Fragment>
              );
            })}
          </TransitionSeries>

          <BrandHud
            accountName={accountName}
            accountTag={accountTag}
            chapters={scenes.map((s) => s.id)}
            activeIndex={activeIdx}
            progress={progress}
            onDarkBg={scenes[activeIdx]?.type === 'video' && scenes[activeIdx]?.visual?.video?.layout !== 'framed'}
          />

          {scenes.map((scene, i) => (
            <Sequence key={scene.id} from={starts[i]} durationInFrames={scene.durationInFrames ?? 150}>
              {scene.audioFile && <Audio src={staticFile(scene.audioFile)} />}
              <KaraokeCaptions words={scene.words ?? []} emphasis={scene.visual.emphasis} redWords={scene.visual.redWords} />
            </Sequence>
          ))}
          {starts.slice(1).map((s, i) => (
            <Sfx key={i} kind="whoosh" at={s - 6} volume={0.45} />
          ))}

          {episode.bgmFile && <Audio src={staticFile(episode.bgmFile)} volume={episode.bgmVolume ?? 0.26} loop />}
        </AbsoluteFill>
      </SfxCtx.Provider>
    </ThemeCtx.Provider>
  );
};

/** 抖音封面：自适应 5 大视觉风格 + 自动提取首段奇观视频帧作为吸睛底图 */
export const KepuCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const lines = episode.coverTitle ?? [episode.title];
  const theme = getTheme(episode.theme);

  // 优先从首个就绪的 video 分镜提取高冲击画面帧，其次回退到 fallbackImage / hook.bgImage
  const firstVideoScene = episode.scenes?.find(
    (s) => s.type === 'video' && s.visual?.video?.src && !s.visual.video.src.trim().toUpperCase().startsWith('TODO:')
  );
  const coverVideoSrc = firstVideoScene?.visual?.video?.src;
  const coverImgSrc =
    episode.scenes?.find((s) => s.visual?.video?.fallbackImage)?.visual?.video?.fallbackImage ??
    episode.scenes?.find((s) => s.type === 'hook' && s.visual?.bgImage)?.visual?.bgImage;
  const hasRichBg = Boolean(coverVideoSrc || coverImgSrc);
  const resolveSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill style={{ backgroundColor: theme.bg, fontFamily: theme.serifTitle ? SERIF_FONT : FONT }}>
        {coverVideoSrc ? (
          <AbsoluteFill>
            <OffthreadVideo
              src={resolveSrc(coverVideoSrc)}
              startFrom={75}
              muted
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />
            <AbsoluteFill
              style={{
                background:
                  'linear-gradient(180deg, rgba(0,0,0,0.68) 0%, rgba(0,0,0,0.34) 48%, rgba(0,0,0,0.78) 100%)',
              }}
            />
          </AbsoluteFill>
        ) : coverImgSrc ? (
          <AbsoluteFill>
            <Img src={resolveSrc(coverImgSrc)} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            <AbsoluteFill
              style={{
                background:
                  'linear-gradient(180deg, rgba(0,0,0,0.68) 0%, rgba(0,0,0,0.34) 48%, rgba(0,0,0,0.78) 100%)',
              }}
            />
          </AbsoluteFill>
        ) : (
          <Backdrop seed="cover" />
        )}
        <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: 60, gap: 14 }}>
          {lines.map((l, i) => (
            <div
              key={i}
              style={{
                fontSize: i === 1 ? 158 : 114,
                fontWeight: 900,
                lineHeight: 1.12,
                color: i === 1 ? theme.accent : hasRichBg ? '#FFFFFF' : theme.text,
                textAlign: 'center',
                transform: theme.skewKicker && i === 1 ? 'rotate(-3deg)' : 'none',
                ...(theme.isLight && !hasRichBg ? {} : STROKE(12, '#000000')),
                textShadow:
                  theme.isLight && !hasRichBg ? '0 10px 30px rgba(0,0,0,0.08)' : '0 14px 40px rgba(0,0,0,0.9)',
              }}
            >
              {l}
            </div>
          ))}
        </AbsoluteFill>
        <div
          style={{
            position: 'absolute',
            top: 120,
            left: 0,
            right: 0,
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            gap: 18,
          }}
        >
          <div
            style={{
              width: 96,
              height: 96,
              borderRadius: '50%',
              overflow: 'hidden',
              border: `4px solid ${theme.isLight ? theme.accent : theme.cyan}`,
              boxShadow: theme.isLight ? `0 8px 24px ${theme.accentGlow}` : 'none',
            }}
          >
            <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
          </div>
          <div
            style={{
              color: hasRichBg ? '#FFFFFF' : theme.text,
              fontSize: 52,
              fontWeight: 900,
              fontFamily: FONT,
              textShadow: hasRichBg ? '0 4px 16px rgba(0,0,0,0.8)' : 'none',
            }}
          >
            {episode.accountName ?? 'AI风向标'}
          </div>
        </div>
        <div style={{ position: 'absolute', bottom: 380, left: 48, right: 48, textAlign: 'center' }}>
          <span
            style={{
              display: 'inline-block',
              background: theme.red,
              color: '#fff',
              fontFamily: FONT,
              fontSize: 44,
              fontWeight: 900,
              padding: '12px 32px',
              borderRadius: theme.isLight ? 999 : 14,
              boxShadow: '0 12px 30px rgba(0,0,0,0.22)',
            }}
          >
            {episode.topic}
          </span>
        </div>
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};
