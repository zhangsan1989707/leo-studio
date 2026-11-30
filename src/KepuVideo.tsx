import React from 'react';
import { AbsoluteFill, Audio, Img, OffthreadVideo, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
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

  const engage = scene.visual.engagePrompt;
  const engageStart = engage ? resolveCue(scene.words ?? [], fps, engage.at, 12) : -1;
  const engagePop =
    engage && frame >= engageStart
      ? spring({ frame: frame - engageStart, fps, config: { damping: 12, stiffness: 220, mass: 0.6 } })
      : 0;
  const engageTone = engage?.tone ?? 'yellow';
  const engageBg =
    engageTone === 'red' ? th.red : engageTone === 'cyan' ? th.cyan : '#FFE600';
  const engageColor = engageTone === 'red' ? '#FFFFFF' : '#111111';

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
                opacity: th.isLight ? 0.3 : 0.34,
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
        {engage && frame >= engageStart && (
          <div
            style={{
              position: 'absolute',
              top: 1472,
              left: 48,
              right: 120,
              display: 'flex',
              justifyContent: 'center',
              zIndex: 65,
              pointerEvents: 'none',
              transform: `translateY(${(1 - engagePop) * 28}px) scale(${0.86 + engagePop * 0.14})`,
              opacity: Math.min(1, engagePop * 1.4),
            }}
          >
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 12,
                background: engageBg,
                color: engageColor,
                fontFamily: FONT,
                fontSize: 34,
                fontWeight: 900,
                padding: '12px 28px',
                borderRadius: 999,
                border: '3px solid rgba(0,0,0,0.85)',
                boxShadow: '0 10px 28px rgba(0,0,0,0.45)',
                letterSpacing: 0.5,
              }}
            >
              <span>{engage.icon ?? '💬'}</span>
              <span>{engage.text}</span>
            </div>
          </div>
        )}
        {engage && <Sfx kind="pop" at={engageStart} volume={0.48} />}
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

  // 优先从首个就绪的 video 分镜提取高冲击画面帧，其次回退到 fallbackImage / hook.bgImage / media / 任意 bgImage
  const firstVideoScene = episode.scenes?.find(
    (s) => s.type === 'video' && s.visual?.video?.src && !s.visual.video.src.trim().toUpperCase().startsWith('TODO:')
  );
  const coverVideoSrc = firstVideoScene?.visual?.video?.src;
  const coverImgSrc =
    episode.scenes?.find((s) => s.visual?.video?.fallbackImage)?.visual?.video?.fallbackImage ??
    episode.scenes?.find((s) => s.type === 'hook' && s.visual?.bgImage)?.visual?.bgImage ??
    episode.scenes?.find((s) => s.type === 'media' && s.visual?.media?.src)?.visual?.media?.src ??
    episode.scenes?.find((s) => s.visual?.bgImage)?.visual?.bgImage;
  const resolveSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));

  // 提取极短爆点角标（≤6 字），彻底砍掉冗长底部 topic 胶囊
  const rawKicker = episode.scenes?.[0]?.visual?.kicker?.trim() ?? '';
  const shortKicker = rawKicker.length > 0 && rawKicker.length <= 6 ? rawKicker : '';

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill style={{ backgroundColor: '#090A0E', fontFamily: FONT }}>
        {coverVideoSrc ? (
          <AbsoluteFill>
            <OffthreadVideo
              src={resolveSrc(coverVideoSrc)}
              startFrom={75}
              muted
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
        ) : coverImgSrc ? (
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

        {/* 顶部轻量品牌角标（紧凑不抢主标题焦点） */}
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

        {/* 核心标题党大字区：最多 2 行，暴烈明黄 + 纯白高对比 + 粗黑描边 */}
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
