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
import { BeatCtx, LottieBadge, SceneCtx, VibeMotionCtx, gsapEase, resolveCue, resolveVibeMotionConfig, snapFrameToBeat, useBeatPulse, useVibeMotion } from './components/fx';
import { SfxCtx, Sfx } from './components/Sfx';
import { glitch, impactFlash, shutterSlice, vibeSmooth, whip, zoomPunch } from './components/Transitions';
import { CINEMATIC_TECH_DOCU_THEME, CinematicCtx, FONT, STROKE, ThemeCtx, getTheme, useCinematicPreset, useTheme } from './components/Theme';
import { ACCENT_ORDER, COVER_PRESETS, PresetVariant } from './theme/presets';

export const TRANSITION_FRAMES = 12;

const presentations = [zoomPunch(), whip(), shutterSlice(), glitch()] as const;

const pickTransition = (nextScene: SceneItem | undefined, idx: number, noBombardFx = false) => {
  if (noBombardFx) {
    if (nextScene?.type === 'outro' || nextScene?.tensionLevel === 'release') {
      return vibeSmooth('up');
    }
    return vibeSmooth(idx % 2 === 0 ? 'left' : 'up');
  }
  if (!nextScene) return presentations[idx % presentations.length];
  if (nextScene.type === 'outro' || nextScene.tensionLevel === 'release') {
    return slide({ direction: 'from-bottom' });
  }
  if (
    nextScene.tensionLevel === 'peak' ||
    nextScene.type === 'bignumber' ||
    nextScene.type === 'beforeafter' ||
    nextScene.type === 'dramastage'
  ) {
    return impactFlash();
  }
  return presentations[idx % presentations.length];
};
const resolveAsset = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));
const coverVisualLen = (s: string) =>
  Array.from(s.trim()).reduce((sum, ch) => sum + (/[\u4e00-\u9fa5\u3000-\u303f\uff00-\uffef]/.test(ch) ? 1 : 0.58), 0);

const DEFAULT_CHIP_COLORS = ['#38BDF8', '#A855F7', '#34D399', '#FBBF24', '#F472B6'];
const DEFAULT_CHIP_ICONS = ['⚡', '🤖', '🛠️', '🚀', '✨'];

const GridBg: React.FC<{ id: string; size: number; stroke: string; strokeWidth: number; opacity: number; w?: number; h?: number }> = ({ id, size, stroke, strokeWidth, opacity, w = 1080, h = 1920 }) => (
  <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} style={{ position: 'absolute', inset: 0, opacity, pointerEvents: 'none' }}>
    <defs>
      <pattern id={id} width={size} height={size} patternUnits="userSpaceOnUse">
        <path d={`M ${size} 0 L 0 0 0 ${size}`} fill="none" stroke={stroke} strokeWidth={strokeWidth} />
      </pattern>
    </defs>
    <rect width={w} height={h} fill={`url(#${id})`} />
  </svg>
);

const SceneView: React.FC<{
  scene: SceneItem;
  idx: number;
  accountName: string;
  duration: number;
  prePauseFrames?: number;
  minimalChannelsMode?: boolean;
}> = ({ scene, idx, accountName, duration, prePauseFrames = 0, minimalChannelsMode = false }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isLandscape = width > height;
  const th = useTheme();
  const vm = useVibeMotion();
  const isTechDocu = useCinematicPreset() === 'tech_docu';
  const isPeak = scene.tensionLevel === 'peak';
  const beatPulse = useBeatPulse({ downbeatOnly: !isPeak, decayFrames: isPeak ? 10 : 8 });
  const pulseScale = isTechDocu ? 0 : beatPulse * (isPeak ? 0.014 : 0.008);
  const zoom = isTechDocu
    ? 1 + 0.012 * Math.min(1, frame / Math.max(1, duration))
    : 1 + 0.045 * Math.min(1, frame / Math.max(1, duration)) + pulseScale;
  const bgZoom = 1.04 + 0.08 * Math.min(1, frame / Math.max(1, duration)) + pulseScale * 1.4;
  const bgMode = scene.visual.bgMode ?? 'default';
  const showGlobalBg = Boolean(
    bgMode !== 'matte' &&
      scene.visual.bgImage &&
      scene.type !== 'hook' &&
      scene.type !== 'video' &&
      scene.type !== 'psych'
  );

  const { beatGrid, sceneStartFrame } = React.useContext(BeatCtx);
  const pauseMs = prePauseFrames > 0 ? (prePauseFrames * 1000) / fps : 0;
  const syncedWords =
    pauseMs > 0
      ? (scene.words ?? []).map((w) => ({ ...w, startMs: w.startMs + pauseMs, endMs: w.endMs + pauseMs }))
      : (scene.words ?? []);

  // 词同步音效微吸附至 ±3 帧内真实 BGM 节拍，并做同类音效防拥挤间距（≥6f）
  const resolvedCues = (() => {
    const raw = (scene.visual.sfxCues ?? []).map((c, i) => {
      const baseFrame = resolveCue(syncedWords, fps, c.at, 6 + i * 24);
      const snappedFrame = snapFrameToBeat(baseFrame, sceneStartFrame, beatGrid, 3);
      return { ...c, frame: snappedFrame };
    });
    raw.sort((a, b) => a.frame - b.frame);
    const lastByKind = new Map<string, number>();
    return raw.filter((c) => {
      const prev = lastByKind.get(c.kind);
      if (prev !== undefined && c.frame - prev < 6) return false;
      lastByKind.set(c.kind, c.frame);
      return true;
    });
  })();

  let shakeX = 0;
  let shakeY = 0;
  if (!(vm.enabled && vm.noBombardFx)) {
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
  }

  const engage = scene.visual.engagePrompt;
  const engageStart = engage ? resolveCue(syncedWords, fps, engage.at, 12) : -1;
  const engageRaw = engage && frame >= engageStart ? Math.min(1, (frame - engageStart) / 16) : 0;
  const engagePop = engage && frame >= engageStart ? gsapEase('back.out(1.9)', engageRaw) : 0;
  const engageFloat = engage && frame >= engageStart ? Math.sin((frame - engageStart) * 0.14) * 3 : 0;
  const engageTone = engage?.tone ?? 'yellow';
  const engageBg = engageTone === 'red' ? th.red : engageTone === 'cyan' ? th.cyan : '#FFE600';

  return (
    <SceneCtx.Provider value={{ words: syncedWords, duration }}>
      <AbsoluteFill>
        <Backdrop seed={`s${idx}`} />
        {showGlobalBg && scene.visual.bgImage && (
          <AbsoluteFill style={{ overflow: 'hidden', pointerEvents: 'none' }}>
            <Img src={resolveAsset(scene.visual.bgImage)} style={{ width: '100%', height: '100%', objectFit: 'cover', transform: `scale(${bgZoom})`, opacity: bgMode === 'ambient' ? 0.22 : th.isLight ? 0.3 : 0.34, filter: isTechDocu ? 'saturate(0.92) contrast(1.05)' : 'saturate(1.08) contrast(1.04)' }} />
            <AbsoluteFill style={{ background: th.isLight ? `linear-gradient(180deg, ${th.bg}CC 0%, ${th.bg}88 38%, ${th.bg}AA 76%, ${th.bg}EE 100%)` : isTechDocu ? 'linear-gradient(180deg, rgba(7,11,20,0.82) 0%, rgba(7,11,20,0.62) 48%, rgba(7,11,20,0.92) 100%)' : 'linear-gradient(180deg, rgba(8,10,16,0.72) 0%, rgba(8,10,16,0.46) 44%, rgba(8,10,16,0.82) 100%)' }} />
          </AbsoluteFill>
        )}
        <AbsoluteFill style={{ transform: `translate(${shakeX}px, ${shakeY}px) scale(${zoom})` }}>
          <SceneRenderer scene={scene} accountName={accountName} duration={duration} minimalChannelsMode={minimalChannelsMode} />
        </AbsoluteFill>
        {isPeak && !isTechDocu && (
          <AbsoluteFill
            style={{
              pointerEvents: 'none',
              background: `radial-gradient(ellipse 72% 68% at 50% 50%, transparent 52%, rgba(220, 38, 38, ${0.14 + beatPulse * 0.14}) 100%)`,
              zIndex: 42,
            }}
          />
        )}
        {engage && frame >= engageStart && (
          <div style={{ position: 'absolute', top: isLandscape ? 830 : 1472, left: isLandscape ? 120 : 48, right: 120, display: 'flex', justifyContent: 'center', zIndex: 65, pointerEvents: 'none', transform: `translateY(${(1 - engagePop) * 30 + engageFloat}px) scale(${0.82 + engagePop * 0.18})`, opacity: Math.min(1, engageRaw * 2.5) }}>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 12, background: engageBg, color: engageTone === 'red' ? '#FFFFFF' : '#111111', fontFamily: FONT, fontSize: isLandscape ? 28 : 34, fontWeight: 900, padding: isLandscape ? '10px 22px 10px 24px' : '12px 24px 12px 28px', borderRadius: 999, border: '3px solid rgba(0,0,0,0.85)', boxShadow: '0 12px 32px rgba(0,0,0,0.48)', letterSpacing: 0.5 }}>
              <span>{engage.icon ?? '💬'}</span>
              <span>{engage.text}</span>
              <LottieBadge preset={engageTone === 'red' ? 'alert' : 'sparkle'} size={36} start={engageStart} style={{ flexShrink: 0 }} />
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
  const cinematicPreset = episode.cinematicPreset;
  const theme = cinematicPreset === 'tech_docu' ? CINEMATIC_TECH_DOCU_THEME : getTheme(episode.theme);
  const vibeMotion = resolveVibeMotionConfig(episode.vibeMotion);

  let acc = 0;
  const starts = scenes.map((s) => {
    const st = s.startFrame ?? acc;
    acc = st + (s.durationInFrames ?? 150);
    return st;
  });
  const effectivePrePause = (scene: SceneItem, idx: number): number => {
    if (typeof scene.prePauseFrames === 'number') return Math.max(0, scene.prePauseFrames);
    if (
      vibeMotion.enabled &&
      idx > 0 &&
      vibeMotion.conclusionPauseFrames > 0 &&
      (scene.type === 'outro' || scene.tensionLevel === 'release' || scene.tensionLevel === 'peak')
    ) {
      return vibeMotion.conclusionPauseFrames;
    }
    return 0;
  };
  let activeIdx = 0;
  starts.forEach((s, i) => {
    if (frame >= s) activeIdx = i;
  });
  const curDur = scenes[activeIdx]?.durationInFrames ?? 150;
  const progress = scenes.length > 0 && curDur > 0 ? (activeIdx + Math.min(1, Math.max(0, (frame - (starts[activeIdx] ?? 0)) / curDur))) / scenes.length : 0;

  const baseBgmVol = episode.bgmVolume ?? 0.26;
  const bgmVolumeProp = vibeMotion.enabled
    ? (f: number) => {
        // Vibe Motion 口播期自动压低 BGM 至 bgmDuckVolume（默认 0.10），静默呼吸段轻微抬升
        let idxAtFrame = 0;
        for (let k = 0; k < starts.length; k++) {
          if (f >= starts[k]) idxAtFrame = k;
        }
        const sc = scenes[idxAtFrame];
        if (!sc) return vibeMotion.bgmDuckVolume;
        const localF = f - (starts[idxAtFrame] ?? 0);
        const pauseF = effectivePrePause(sc, idxAtFrame);
        const hasVoice = Boolean(sc.audioFile || (sc.narration && sc.narration.trim().length > 0));
        if (!hasVoice || localF < pauseF) {
          return Math.min(baseBgmVol, Math.max(vibeMotion.bgmDuckVolume, 0.18));
        }
        return Math.min(baseBgmVol, vibeMotion.bgmDuckVolume);
      }
    : baseBgmVol;

  return (
    <CinematicCtx.Provider value={cinematicPreset}>
      <ThemeCtx.Provider value={theme}>
        <VibeMotionCtx.Provider value={vibeMotion}>
          <SfxCtx.Provider value={episode.sfx ?? {}}>
          <AbsoluteFill style={{ backgroundColor: theme.bg }}>
            <TransitionSeries>
              {scenes.map((scene, i) => {
                const d = scene.durationInFrames ?? 150;
                const isLast = i === scenes.length - 1;
                return (
                  <React.Fragment key={scene.id}>
                    <TransitionSeries.Sequence durationInFrames={isLast ? d : d + TRANSITION_FRAMES}>
                      <BeatCtx.Provider value={{ beatGrid: episode.beatGrid, sceneStartFrame: starts[i] ?? 0 }}>
                        <SceneView
                          scene={scene}
                          idx={i}
                          accountName={accountName}
                          duration={d}
                          prePauseFrames={effectivePrePause(scene, i)}
                          minimalChannelsMode={episode.minimalChannelsMode}
                        />
                      </BeatCtx.Provider>
                    </TransitionSeries.Sequence>
                    {!isLast && (
                      <TransitionSeries.Transition
                        presentation={pickTransition(scenes[i + 1], i, vibeMotion.enabled && vibeMotion.noBombardFx) as never}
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
              styleC={episode.styleC}
              hideBrandLogo={episode.hideBrandLogo}
              progressSteps={episode.progressSteps}
              minimalChannelsMode={episode.minimalChannelsMode}
            />

            {scenes.map((scene, i) => {
              const dur = scene.durationInFrames ?? 150;
              const prePauseFrames = effectivePrePause(scene, i);
              const audioAndCaptions = (
                <>
                  {scene.audioFile && <Audio src={staticFile(scene.audioFile)} />}
                  <KaraokeCaptions
                    words={scene.words ?? []}
                    emphasis={scene.visual.emphasis}
                    redWords={scene.visual.redWords}
                    styleVariant={episode.captionStyle ?? (cinematicPreset === 'tech_docu' ? 'cinematic' : episode.styleC?.captionStyle)}
                    avatar={episode.styleC?.captionAvatar ?? episode.styleC?.avatar}
                    maxChars={episode.styleC?.maxCaptionChars}
                  />
                </>
              );
              return (
                <Sequence key={scene.id} from={starts[i]} durationInFrames={dur}>
                  {prePauseFrames > 0 ? (
                    <Sequence from={prePauseFrames} durationInFrames={Math.max(1, dur - prePauseFrames)}>
                      {audioAndCaptions}
                    </Sequence>
                  ) : (
                    audioAndCaptions
                  )}
                </Sequence>
              );
            })}
            {episode.theme !== 'dark_psych' &&
              starts.slice(1).map((s, i) => {
                const prevType = scenes[i]?.type;
                const nextScene = scenes[i + 1];
                const nextType = nextScene?.type;
                if (prevType === 'psych' || nextType === 'psych') return null;
                const isPeakCut =
                  nextScene?.tensionLevel === 'peak' ||
                  nextType === 'bignumber' ||
                  nextType === 'beforeafter';
                const isVibeRestrained = vibeMotion.enabled && vibeMotion.noBombardFx;
                const swooshVol = isVibeRestrained
                  ? 0.14
                  : episode.minimalChannelsMode
                    ? 0.14
                    : 0.28;
                return (
                  <React.Fragment key={i}>
                    <Sfx kind="swoosh" at={s - 5} volume={swooshVol} durationInFrames={30} />
                    {isPeakCut && (
                      <Sfx
                        kind="subdrop"
                        at={s}
                        volume={isVibeRestrained ? 0.18 : 0.26}
                        durationInFrames={40}
                      />
                    )}
                  </React.Fragment>
                );
              })}
            {episode.bgmFile && <Audio src={staticFile(episode.bgmFile)} volume={bgmVolumeProp} loop />}
          </AbsoluteFill>
        </SfxCtx.Provider>
      </VibeMotionCtx.Provider>
    </ThemeCtx.Provider>
    </CinematicCtx.Provider>
  );
};

const ListicleCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const { width, height } = useVideoConfig();
  const isLandscape = width > height;
  const theme = getTheme(episode.theme);
  const lc = episode.listicleCover!;
  const variant: PresetVariant = lc.variant && lc.variant in COVER_PRESETS ? lc.variant : 'dark';
  const preset = COVER_PRESETS[variant];

  const headlineTop = (lc.headlineTop ?? episode.coverTitle?.[0] ?? '').trim() || '不能不知道的';
  const headlineMain = (lc.headlineMain ?? episode.coverTitle?.[1] ?? episode.title).trim();
  const items = (lc.items ?? []).slice(0, 5);
  const topVLen = coverVisualLen(headlineTop);
  const mainVLen = coverVisualLen(headlineMain);
  const maxTopLen = lc.stamp ? preset.headlineTop.maxLenWithStamp : preset.headlineTop.maxLenNoStamp;
  const topSize = topVLen <= maxTopLen ? preset.headlineTop.baseSize : Math.max(56, Math.round(preset.headlineTop.baseSize * (maxTopLen / topVLen)));
  const mainSize = mainVLen <= 7.5 ? preset.headlineMain.baseSize : Math.max(72, Math.round(preset.headlineMain.baseSize * (7.5 / mainVLen)));
  const cardLayout = items.length <= 3 ? preset.cardLayouts.three : items.length === 4 ? preset.cardLayouts.four : preset.cardLayouts.five;
  const arrowTop = 532;
  const arrowTipY = Math.max(58, cardLayout.top - arrowTop - 18);

  if (isLandscape) {
    const lCardH = items.length <= 3 ? 250 : items.length === 4 ? 198 : 158;
    const lGap = items.length <= 3 ? 28 : items.length === 4 ? 22 : 16;
    const lTop = Math.round((height - (items.length * lCardH + (items.length - 1) * lGap)) / 2);
    return (
      <ThemeCtx.Provider value={theme}>
        <AbsoluteFill style={{ background: preset.canvasBg, fontFamily: FONT, overflow: 'hidden' }}>
          {preset.glowOrbs.map((orb, idx) => (
            <div key={idx} style={{ position: 'absolute', borderRadius: '50%', pointerEvents: 'none', ...orb.style }} />
          ))}
          {preset.grid && <GridBg id={`listicleGridLand_${variant}`} {...preset.grid} w={width} h={height} />}

          {/* 16:9 / 4:3 safe outer neon frame */}
          <div style={{ position: 'absolute', top: 36, bottom: 36, left: 36, right: 36, pointerEvents: 'none', zIndex: 30, ...preset.outerFrame }} />

          {/* Left column: Headline + Stamp + Mascot + Series Pill */}
          <div style={{ position: 'absolute', top: 88, left: 96, width: 830, display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 16, zIndex: 20 }}>
            <div style={{ width: '100%', display: 'flex', alignItems: 'center', gap: 22 }}>
              <div style={{ fontSize: Math.min(82, topSize), whiteSpace: 'nowrap', ...(preset.headlineTop.stroke ? STROKE(...preset.headlineTop.stroke) : {}), ...preset.headlineTop.style }}>
                {headlineTop}
              </div>
              {lc.stamp && <div style={{ flexShrink: 0, fontWeight: 900, whiteSpace: 'nowrap', ...preset.stampStyle }}>{lc.stamp}</div>}
            </div>

            <div style={{ position: 'relative', display: 'inline-block' }}>
              <div style={{ fontSize: Math.min(118, mainSize), ...(preset.headlineMain.stroke ? STROKE(...preset.headlineMain.stroke) : {}), ...preset.headlineMain.style, ...(preset.headlineMain.gradientText ? { background: preset.headlineMain.gradientText, WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' } : {}) }}>
                {headlineMain}
              </div>
              {preset.headlineMain.showBrushUnderline && (
                <svg width="100%" height="24" viewBox="0 0 680 24" preserveAspectRatio="none" style={{ display: 'block', marginTop: 18, overflow: 'visible' }}>
                  <path d="M 6 15 Q 190 4 380 12 T 672 9" fill="none" stroke="#FF2E4C" strokeWidth="13" strokeLinecap="round" style={{ filter: 'drop-shadow(0 4px 12px rgba(255, 46, 76, 0.65))' }} />
                </svg>
              )}
            </div>
          </div>

          {lc.mascotImage && (
            <div style={{ position: 'absolute', bottom: 52, left: 92, width: 470, height: 470, zIndex: 15, pointerEvents: 'none' }}>
              <Img src={resolveAsset(lc.mascotImage)} style={{ width: '100%', height: '100%', objectFit: 'contain', objectPosition: 'bottom left', mixBlendMode: preset.mascotMixBlend }} />
            </div>
          )}

          {lc.seriesLabel && (
            <div style={{ position: 'absolute', bottom: 72, left: 530, zIndex: 25, pointerEvents: 'none' }}>
              <div style={{ fontSize: 26, padding: '10px 30px', borderRadius: 999, whiteSpace: 'nowrap', ...preset.seriesPillStyle }}>{lc.seriesLabel}</div>
            </div>
          )}

          {/* Right column: 4 crisp neon cards */}
          <div style={{ position: 'absolute', right: 92, top: lTop, width: 820, display: 'flex', flexDirection: 'column', gap: lGap, zIndex: 20 }}>
            {items.map((item, idx) => {
              const pal = preset.accents[item.accent ?? ACCENT_ORDER[idx % ACCENT_ORDER.length]];
              const starsText = /[★⭐]/.test(item.stars) ? item.stars.trim() : `★ ${item.stars.trim()}`;
              return (
                <div key={idx} style={{ height: lCardH, boxSizing: 'border-box', display: 'flex', alignItems: 'center', gap: 22, ...preset.cardBase, ...(pal.cardBorder ? { border: pal.cardBorder } : {}), ...(pal.cardShadow ? { boxShadow: pal.cardShadow } : {}) }}>
                  <div style={{ width: 96, height: 96, borderRadius: preset.badgeRadius, background: pal.badgeBg, border: `${preset.badgeBorderWidth}px solid ${pal.badgeBorder}`, boxShadow: pal.badgeShadow, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 52, lineHeight: 1, flexShrink: 0 }}>
                    {item.emoji}
                  </div>
                  <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 12 }}>
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                      <div style={{ color: preset.nameColor, fontSize: 42, fontWeight: 900, lineHeight: 1.15, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{item.name}</div>
                      <div style={{ whiteSpace: 'nowrap', flexShrink: 0, fontSize: 26, ...preset.starPillStyle }}>{starsText}</div>
                    </div>
                    <div style={{ color: preset.descColor, fontSize: 30, fontWeight: preset.descWeight, lineHeight: 1.25, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{item.desc}</div>
                  </div>
                </div>
              );
            })}
          </div>
        </AbsoluteFill>
      </ThemeCtx.Provider>
    );
  }

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill style={{ background: preset.canvasBg, fontFamily: FONT, overflow: 'hidden' }}>
        {preset.glowOrbs.map((orb, idx) => (
          <div key={idx} style={{ position: 'absolute', borderRadius: '50%', pointerEvents: 'none', ...orb.style }} />
        ))}
        {preset.grid && <GridBg id={`listicleGrid_${variant}`} {...preset.grid} />}

        {/* 3:4 safe crop outer frame (y = 240..1680) */}
        <div style={{ position: 'absolute', top: 240, bottom: 240, left: 16, right: 16, pointerEvents: 'none', zIndex: 30, ...preset.outerFrame }} />

        {/* Headline + Stamp */}
        <div style={{ position: 'absolute', top: variant === 'dark' ? 280 : 278, left: 52, right: 48, display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: variant === 'dark' ? 12 : 10, zIndex: 20 }}>
          <div style={{ width: '100%', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 20 }}>
            <div style={{ flex: 1, minWidth: 0, fontSize: topSize, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', ...(preset.headlineTop.stroke ? STROKE(...preset.headlineTop.stroke) : {}), ...preset.headlineTop.style }}>
              {headlineTop}
            </div>
            {lc.stamp && <div style={{ flexShrink: 0, fontWeight: 900, whiteSpace: 'nowrap', ...preset.stampStyle }}>{lc.stamp}</div>}
          </div>

          <div style={{ position: 'relative', display: 'inline-block' }}>
            <div style={{ fontSize: mainSize, ...(preset.headlineMain.stroke ? STROKE(...preset.headlineMain.stroke) : {}), ...preset.headlineMain.style, ...(preset.headlineMain.gradientText ? { background: preset.headlineMain.gradientText, WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' } : {}) }}>
              {headlineMain}
            </div>
            {preset.headlineMain.showBrushUnderline && (
              <svg width="100%" height="24" viewBox="0 0 680 24" preserveAspectRatio="none" style={{ display: 'block', marginTop: 22, overflow: 'visible' }}>
                <path d="M 6 15 Q 190 4 380 12 T 672 9" fill="none" stroke="#FF2E4C" strokeWidth="13" strokeLinecap="round" style={{ filter: 'drop-shadow(0 4px 12px rgba(255, 46, 76, 0.65))' }} />
              </svg>
            )}
          </div>
        </div>

        {preset.showRedArrow && (
          <svg width="220" height={arrowTipY + 14} viewBox={`0 0 220 ${arrowTipY + 14}`} style={{ position: 'absolute', top: arrowTop, left: 590, zIndex: 25, overflow: 'visible', pointerEvents: 'none' }}>
            <path d={`M 14 8 C 92 8, 148 ${Math.round(arrowTipY * 0.34)}, 174 ${arrowTipY}`} fill="none" stroke="#FF2E4C" strokeWidth="11" strokeLinecap="round" style={{ filter: 'drop-shadow(0 6px 14px rgba(255, 46, 76, 0.6))' }} />
            <path d={`M ${174 - 30} ${arrowTipY - 14} L 176 ${arrowTipY + 4} L ${174 + 18} ${arrowTipY - 28}`} fill="none" stroke="#FF2E4C" strokeWidth="11" strokeLinecap="round" strokeLinejoin="round" style={{ filter: 'drop-shadow(0 6px 14px rgba(255, 46, 76, 0.6))' }} />
          </svg>
        )}

        {lc.mascotImage && (
          <div style={{ position: 'absolute', zIndex: 10, pointerEvents: 'none', ...preset.mascotBox }}>
            <Img src={resolveAsset(lc.mascotImage)} style={{ width: '100%', height: '100%', objectFit: 'contain', objectPosition: 'bottom left', mixBlendMode: preset.mascotMixBlend }} />
          </div>
        )}

        {/* Adaptive Vertical Stack */}
        <div style={{ position: 'absolute', right: preset.cardRight, top: cardLayout.top, width: 575, display: 'flex', flexDirection: 'column', gap: cardLayout.gap, zIndex: 20 }}>
          {items.map((item, idx) => {
            const pal = preset.accents[item.accent ?? ACCENT_ORDER[idx % ACCENT_ORDER.length]];
            const starsText = /[★⭐]/.test(item.stars) ? item.stars.trim() : `★ ${item.stars.trim()}`;
            return (
              <div key={idx} style={{ height: cardLayout.height, boxSizing: 'border-box', display: 'flex', alignItems: 'center', gap: 18, ...preset.cardBase, ...(pal.cardBorder ? { border: pal.cardBorder } : {}), ...(pal.cardShadow ? { boxShadow: pal.cardShadow } : {}) }}>
                <div style={{ width: variant === 'dark' ? 88 : 86, height: variant === 'dark' ? 88 : 86, borderRadius: preset.badgeRadius, background: pal.badgeBg, border: `${preset.badgeBorderWidth}px solid ${pal.badgeBorder}`, boxShadow: pal.badgeShadow, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: variant === 'dark' ? 48 : 46, lineHeight: 1, flexShrink: 0 }}>
                  {item.emoji}
                </div>
                <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 10 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
                    <div style={{ color: preset.nameColor, fontSize: 36, fontWeight: 900, lineHeight: 1.15, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{item.name}</div>
                    <div style={{ whiteSpace: 'nowrap', flexShrink: 0, ...preset.starPillStyle }}>{starsText}</div>
                  </div>
                  <div style={{ color: preset.descColor, fontSize: 26, fontWeight: preset.descWeight, lineHeight: 1.25, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{item.desc}</div>
                </div>
              </div>
            );
          })}
        </div>

        {lc.seriesLabel && (
          <div style={{ position: 'absolute', bottom: 258, left: 0, right: 0, display: 'flex', justifyContent: 'center', zIndex: 25, pointerEvents: 'none' }}>
            <div style={{ fontSize: 24, padding: '8px 28px', borderRadius: 999, ...preset.seriesPillStyle }}>{lc.seriesLabel}</div>
          </div>
        )}
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};

export const KepuCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  if (episode.listicleCover) return <ListicleCover episode={episode} />;

  const rawLines = (episode.coverTitle?.length ? episode.coverTitle : [episode.title]).map((s) => s.trim()).filter(Boolean).slice(0, 2);
  const lines = rawLines.length > 0 ? rawLines : [episode.title];
  const theme = getTheme(episode.theme);
  const coverHeroImg =
    episode.coverImage ??
    episode.scenes?.[0]?.visual?.video?.fallbackImage ??
    episode.scenes?.find((s) => s.visual?.video?.fallbackImage)?.visual?.video?.fallbackImage ??
    episode.scenes?.find((s) => s.type === 'media' && s.visual?.media?.src)?.visual?.media?.src ??
    episode.scenes?.find((s) => s.visual?.bgImage)?.visual?.bgImage;

  const chips =
    episode.coverChips && episode.coverChips.length > 0
      ? episode.coverChips.slice(0, 5)
      : (episode.tags ?? ['开源免费', 'AI神器', '本地运行', '效率翻倍']).filter((t) => t.toLowerCase() !== 'github').slice(0, 4).map((t, i) => ({ icon: DEFAULT_CHIP_ICONS[i % DEFAULT_CHIP_ICONS.length], label: t.slice(0, 4), color: DEFAULT_CHIP_COLORS[i % DEFAULT_CHIP_COLORS.length] }));

  const line0 = lines[0] ?? episode.title;
  const line1 = lines[1] ?? '';
  const vlen0 = coverVisualLen(line0);
  const vlen1 = coverVisualLen(line1);
  const size0 = vlen0 <= 5 ? 124 : vlen0 <= 6.5 ? 108 : vlen0 <= 8 ? 94 : 80;
  const size1 = vlen1 <= 5 ? 148 : vlen1 <= 6.5 ? 132 : vlen1 <= 8 ? 112 : 96;

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill style={{ background: 'radial-gradient(ellipse 95% 58% at 50% 34%, #1A1654 0%, #0C0D2E 45%, #050611 100%)', fontFamily: FONT, overflow: 'hidden' }}>
        <div style={{ position: 'absolute', top: -120, right: -140, width: 720, height: 720, borderRadius: '50%', background: 'radial-gradient(circle, rgba(168,85,247,0.46) 0%, rgba(59,130,246,0.16) 45%, transparent 72%)', filter: 'blur(24px)' }} />
        <div style={{ position: 'absolute', top: 460, left: -180, width: 680, height: 680, borderRadius: '50%', background: 'radial-gradient(circle, rgba(56,189,248,0.34) 0%, rgba(99,102,241,0.12) 48%, transparent 72%)', filter: 'blur(28px)' }} />
        <div style={{ position: 'absolute', bottom: 80, right: -120, width: 620, height: 620, borderRadius: '50%', background: 'radial-gradient(circle, rgba(139,92,246,0.34) 0%, transparent 70%)', filter: 'blur(30px)' }} />
        <GridBg id="coverGrid" size={60} stroke="#60A5FA" strokeWidth={1} opacity={0.14} />
        {coverHeroImg && <Img src={resolveAsset(coverHeroImg)} style={{ position: 'absolute', inset: -24, width: 'calc(100% + 48px)', height: 'calc(100% + 48px)', objectFit: 'cover', objectPosition: 'center center', filter: 'blur(14px) brightness(0.30) contrast(1.18) saturate(1.25)' }} />}
        <div style={{ position: 'absolute', inset: 0, background: 'radial-gradient(ellipse 80% 55% at 50% 48%, rgba(56, 189, 248, 0.16) 0%, rgba(10, 14, 34, 0.62) 55%, rgba(5, 7, 18, 0.94) 100%)', pointerEvents: 'none' }} />

        {!episode.hideBrandLogo && (
          <div style={{ position: 'absolute', top: 468, left: 0, right: 0, display: 'flex', justifyContent: 'center' }}>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: 16, padding: '12px 30px 12px 14px', borderRadius: 999, background: 'rgba(10, 15, 38, 0.82)', border: '2.5px solid rgba(96, 165, 250, 0.55)', boxShadow: '0 12px 32px rgba(0, 0, 0, 0.55), 0 0 28px rgba(56, 189, 248, 0.25)' }}>
              <div style={{ width: 48, height: 48, borderRadius: '50%', overflow: 'hidden', border: '2.5px solid #38BDF8' }}>
                <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
              </div>
              <div style={{ color: '#F8FAFC', fontSize: 30, fontWeight: 900, letterSpacing: 1.5 }}>{episode.accountName ?? 'AI风向标'}</div>
              <div style={{ width: 2, height: 24, background: 'rgba(148,163,184,0.45)' }} />
              <div style={{ color: '#38BDF8', fontSize: 26, fontWeight: 800, letterSpacing: 1 }}>
                {episode.contentTrack === 'ai_tools' ? 'GitHub 开源神器' : episode.theme === 'financial' ? '全球财经特刊' : '深度科普特刊'}
              </div>
            </div>
          </div>
        )}

        <div style={{ position: 'absolute', top: 590, left: '50%', transform: 'translateX(-50%)', width: 860, height: 460, borderRadius: '50%', background: 'radial-gradient(ellipse at center, rgba(99, 102, 241, 0.34) 0%, rgba(56, 189, 248, 0.14) 48%, transparent 74%)', filter: 'blur(18px)', pointerEvents: 'none' }} />

        <div style={{ position: 'absolute', top: 635, left: 36, right: 36, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 28 }}>
          <div style={{ position: 'relative', display: 'inline-flex', alignItems: 'center' }}>
            <div style={{ fontSize: size0, fontWeight: 900, fontStyle: 'italic', lineHeight: 1.06, color: '#FFFFFF', textAlign: 'center', letterSpacing: 2, ...STROKE(14, '#090B1A'), textShadow: '0 10px 30px rgba(0,0,0,0.95), 0 0 28px rgba(56,189,248,0.45)' }}>{line0}</div>
            <svg width="58" height="58" viewBox="0 0 58 58" style={{ position: 'absolute', top: -18, right: -46, pointerEvents: 'none' }}>
              <path d="M10 42 L22 14" stroke="#FFE600" strokeWidth="6" strokeLinecap="round" />
              <path d="M22 46 L44 22" stroke="#FFE600" strokeWidth="6" strokeLinecap="round" />
              <path d="M30 52 L52 42" stroke="#FFE600" strokeWidth="5" strokeLinecap="round" />
            </svg>
          </div>

          {line1 && (
            <div style={{ position: 'relative', padding: '14px 42px', borderRadius: 24, background: 'linear-gradient(90deg, rgba(76,29,149,0.88) 0%, rgba(37,99,235,0.86) 50%, rgba(76,29,149,0.88) 100%)', border: '3px solid rgba(167, 139, 250, 0.78)', boxShadow: '0 18px 46px rgba(0, 0, 0, 0.72), 0 0 42px rgba(139, 92, 246, 0.55), inset 0 1px 0 rgba(255,255,255,0.35)', transform: 'skewX(-6deg)' }}>
              <div style={{ fontSize: size1, fontWeight: 900, lineHeight: 1.08, color: '#FFE600', textAlign: 'center', letterSpacing: 3, ...STROKE(16, '#090B1A'), textShadow: '0 14px 36px rgba(0,0,0,0.95), 0 0 40px rgba(255,230,0,0.5)' }}>{line1}</div>
            </div>
          )}
        </div>

        <div style={{ position: 'absolute', top: 1185, left: 44, right: 44, display: 'flex', justifyContent: 'center', gap: 22 }}>
          {chips.map((chip, idx) => {
            const c = chip.color ?? DEFAULT_CHIP_COLORS[idx % DEFAULT_CHIP_COLORS.length];
            return (
              <div key={idx} style={{ width: chips.length >= 5 ? 178 : 216, height: 174, borderRadius: 28, background: 'linear-gradient(180deg, rgba(17,24,52,0.92) 0%, rgba(9,13,32,0.96) 100%)', border: `3px solid ${c}`, boxShadow: `0 14px 32px rgba(0,0,0,0.65), 0 0 24px ${c}55, inset 0 0 22px ${c}28`, display: 'flex', flexDirection: 'column', justifyContent: 'center', alignItems: 'center', gap: 12 }}>
                <div style={{ fontSize: 56, lineHeight: 1 }}>{chip.icon}</div>
                <div style={{ color: '#F8FAFC', fontSize: 30, fontWeight: 900, letterSpacing: 1, textShadow: '0 2px 8px rgba(0,0,0,0.8)' }}>{chip.label}</div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};
