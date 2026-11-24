import React from 'react';
import { AbsoluteFill, Audio, Img, Sequence, staticFile, useCurrentFrame } from 'remotion';
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { slide } from '@remotion/transitions/slide';
import '@fontsource/noto-sans-sc/900.css';
import '@fontsource/noto-sans-sc/700.css';
import { EpisodeScript, SceneItem } from './types';
import { Backdrop, BrandHud, Flash } from './components/Backdrop';
import { SceneRenderer } from './components/SceneTemplates';
import { KaraokeCaptions } from './components/Captions';
import { SceneCtx } from './components/fx';
import { SfxCtx, Sfx } from './components/Sfx';
import { glitch, whip, zoomPunch } from './components/Transitions';
import { FONT, SERIF_FONT, STROKE, ThemeCtx, getTheme } from './components/Theme';

export const TRANSITION_FRAMES = 12;

const presentations = [zoomPunch(), whip(), glitch(), slide({ direction: 'from-bottom' })] as const;

const SceneView: React.FC<{ scene: SceneItem; idx: number; accountName: string; duration: number }> = ({
  scene,
  idx,
  accountName,
  duration,
}) => {
  const frame = useCurrentFrame();
  const zoom = 1 + 0.045 * Math.min(1, frame / Math.max(1, duration));
  return (
    <SceneCtx.Provider value={{ words: scene.words ?? [], duration }}>
      <AbsoluteFill>
        <Backdrop seed={`s${idx}`} />
        <AbsoluteFill style={{ transform: `scale(${zoom})` }}>
          <SceneRenderer scene={scene} accountName={accountName} duration={duration} />
        </AbsoluteFill>
        {idx === 0 && <Flash at={0} len={8} />}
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

const coverVisualLen = (s: string) =>
  Array.from(s.trim()).reduce((sum, ch) => sum + (/[\u4e00-\u9fa5\u3000-\u303f\uff00-\uffef]/.test(ch) ? 1 : 0.58), 0);

/** 抖音/视频号高点击率封面：极简少字（最多 2 行）+ 暴烈黄/白高对比 + 粗黑描边 + 暗角实景底 */
export const KepuCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const rawLines = (episode.coverTitle?.length ? episode.coverTitle : [episode.title])
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 2);
  const lines = rawLines.length > 0 ? rawLines : [episode.title];
  const theme = getTheme(episode.theme);

  const coverImgSrc =
    episode.scenes?.find((s) => s.type === 'hook' && s.visual?.bgImage)?.visual?.bgImage ??
    episode.scenes?.find((s) => s.type === 'media' && s.visual?.media?.src)?.visual?.media?.src;
  const resolveSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));

  const rawKicker = episode.scenes?.[0]?.visual?.kicker?.trim() ?? '';
  const shortKicker = rawKicker.length > 0 && rawKicker.length <= 6 ? rawKicker : '';

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill style={{ backgroundColor: '#090A0E', fontFamily: FONT }}>
        {coverImgSrc ? (
          <AbsoluteFill>
            <Img
              src={resolveSrc(coverImgSrc)}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'cover',
                filter: 'contrast(1.14) saturate(1.2) brightness(0.88)',
              }}
            />
            <AbsoluteFill
              style={{
                background:
                  'linear-gradient(180deg, rgba(0,0,0,0.72) 0%, rgba(0,0,0,0.28) 44%, rgba(0,0,0,0.88) 100%)',
              }}
            />
          </AbsoluteFill>
        ) : (
          <AbsoluteFill
            style={{
              background:
                'radial-gradient(circle at 50% 44%, rgba(255,230,0,0.22) 0%, rgba(255,36,66,0.12) 34%, #090A0E 78%)',
            }}
          />
        )}

        <div
          style={{
            position: 'absolute',
            top: 96,
            left: 0,
            right: 0,
            display: 'flex',
            justifyContent: 'center',
          }}
        >
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 12,
              padding: '8px 22px 8px 10px',
              borderRadius: 999,
              background: 'rgba(0,0,0,0.58)',
              border: '2px solid rgba(255,230,0,0.55)',
            }}
          >
            <div
              style={{
                width: 48,
                height: 48,
                borderRadius: '50%',
                overflow: 'hidden',
                border: '2px solid #FFE600',
              }}
            >
              <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            </div>
            <div style={{ color: '#FFFFFF', fontSize: 30, fontWeight: 900, letterSpacing: 1 }}>
              {episode.accountName ?? 'AI风向标'}
            </div>
          </div>
        </div>

        <AbsoluteFill
          style={{
            justifyContent: 'center',
            alignItems: 'center',
            padding: '0 44px',
            gap: 20,
            paddingTop: 120,
          }}
        >
          {shortKicker && (
            <div
              style={{
                background: '#FF2442',
                color: '#FFFFFF',
                fontSize: 44,
                fontWeight: 900,
                padding: '8px 30px',
                borderRadius: 12,
                transform: 'skewX(-8deg)',
                letterSpacing: 3,
                boxShadow: '0 10px 28px rgba(255,36,66,0.55)',
                border: '3px solid #FFFFFF',
                marginBottom: 8,
              }}
            >
              <span style={{ display: 'inline-block', transform: 'skewX(8deg)' }}>{shortKicker}</span>
            </div>
          )}

          {lines.map((l, i) => {
            const isHero = lines.length === 1 || i === 1;
            const vlen = coverVisualLen(l);
            const fontSize = isHero
              ? vlen <= 4.5
                ? 188
                : vlen <= 6.2
                  ? 162
                  : vlen <= 8
                    ? 136
                    : 112
              : vlen <= 4.5
                ? 156
                : vlen <= 6.2
                  ? 138
                  : vlen <= 8
                    ? 116
                    : 96;
            return (
              <div
                key={i}
                style={{
                  fontSize,
                  fontWeight: 900,
                  lineHeight: 1.08,
                  color: isHero ? '#FFE600' : '#FFFFFF',
                  textAlign: 'center',
                  letterSpacing: 2,
                  transform: isHero ? 'rotate(-2.5deg)' : 'none',
                  ...STROKE(isHero ? 18 : 16, '#000000'),
                  textShadow: isHero
                    ? '0 16px 42px rgba(0,0,0,0.96), 0 0 46px rgba(255,230,0,0.45)'
                    : '0 14px 36px rgba(0,0,0,0.96)',
                }}
              >
                {l}
              </div>
            );
          })}
        </AbsoluteFill>
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};
