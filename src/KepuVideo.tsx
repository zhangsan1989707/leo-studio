import React from 'react';
import { AbsoluteFill, Audio, Img, Sequence, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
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
import { C, FONT, STROKE } from './components/Theme';

export const TRANSITION_FRAMES = 12;

const presentations = [zoomPunch(), whip(), glitch(), slide({ direction: 'from-bottom' })] as const;

/** 单个分镜：背景 + 缓慢推镜 + 模板内容 */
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
  const { durationInFrames } = useVideoConfig();
  const scenes = episode.scenes ?? [];
  const accountName = episode.accountName ?? 'AI风向标';
  const accountTag = episode.accountTag ?? 'AI TRENDS';

  // 计算每个分镜起点（与配音时间轴一致）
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
    <SfxCtx.Provider value={episode.sfx ?? {}}>
      <AbsoluteFill style={{ backgroundColor: C.bg }}>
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

        {/* 全局：品牌条 */}
        <BrandHud accountName={accountName} accountTag={accountTag} chapters={scenes.map((s) => s.id)} activeIndex={activeIdx} progress={progress} />

        {/* 全局：配音 + 字幕 + 转场音效（按真实时间轴挂载） */}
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
        {frame > durationInFrames - 1 && null}
      </AbsoluteFill>
    </SfxCtx.Provider>
  );
};

/** 抖音封面：黑底黄字三行大标题 */
export const KepuCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const lines = episode.coverTitle ?? [episode.title];
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg, fontFamily: FONT }}>
      <Backdrop seed="cover" />
      <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: 60, gap: 10 }}>
        {lines.map((l, i) => (
          <div
            key={i}
            style={{
              fontSize: i === 1 ? 170 : 120,
              fontWeight: 900,
              lineHeight: 1.12,
              color: i === 1 ? C.yellow : '#fff',
              textAlign: 'center',
              transform: `rotate(${i === 1 ? -3 : 0}deg)`,
              ...STROKE(12),
              textShadow: '0 14px 40px rgba(0,0,0,0.9)',
            }}
          >
            {l}
          </div>
        ))}
      </AbsoluteFill>
      <div style={{ position: 'absolute', top: 120, left: 0, right: 0, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 18 }}>
        <div style={{ width: 96, height: 96, borderRadius: '50%', overflow: 'hidden', border: `4px solid ${C.cyan}` }}>
          <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
        </div>
        <div style={{ color: '#fff', fontSize: 52, fontWeight: 900 }}>{episode.accountName ?? 'AI风向标'}</div>
      </div>
      <div style={{ position: 'absolute', bottom: 380, left: 0, right: 0, textAlign: 'center' }}>
        <span style={{ background: C.red, color: '#fff', fontSize: 48, fontWeight: 900, padding: '10px 30px', borderRadius: 12 }}>
          {episode.topic}
        </span>
      </div>
    </AbsoluteFill>
  );
};
