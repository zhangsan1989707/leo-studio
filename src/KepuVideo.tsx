import React from 'react';
import { AbsoluteFill, Audio, Img, Sequence, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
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
  const progress =
    scenes.length > 0 && curDur > 0
      ? (activeIdx + Math.min(1, Math.max(0, (frame - (starts[activeIdx] ?? 0)) / curDur))) / scenes.length
      : 0;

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

/**
 * 抖音/视频号高点击率 3:4 安全区霓虹海报封面（对标爆款 AI 工具号三段式构图）：
 * - 上区（y: 370~910）：紫蓝霓虹光环底座 + 3D 微倾玻璃展示框（清晰展示项目官方主视觉，绝不把 16:9 录屏硬裁成糊图）
 * - 中区（y: 948~1340）：斜体纯白主标 + 紫蓝光带底衬暴烈明黄大字 + 漫画高光放射线
 * - 下区（y: 1388~1562）：4~5 枚霓虹发光能力图标卡片，0.3 秒看懂全部核心功能，彻底免疫抖音「截图封面」拦截
 */
const DEFAULT_CHIP_COLORS = ['#38BDF8', '#A855F7', '#34D399', '#FBBF24', '#F472B6'];
const DEFAULT_CHIP_ICONS = ['⚡', '🤖', '🛠️', '🚀', '✨'];

const LISTICLE_ACCENTS = {
  yellow: {
    border: '#FFE600',
    glow: 'rgba(255, 230, 0, 0.34)',
    badgeBg: 'rgba(255, 230, 0, 0.16)',
  },
  cyan: {
    border: '#38BDF8',
    glow: 'rgba(56, 189, 248, 0.34)',
    badgeBg: 'rgba(56, 189, 248, 0.16)',
  },
  purple: {
    border: '#A855F7',
    glow: 'rgba(168, 85, 247, 0.34)',
    badgeBg: 'rgba(168, 85, 247, 0.16)',
  },
  green: {
    border: '#34D399',
    glow: 'rgba(52, 211, 153, 0.34)',
    badgeBg: 'rgba(52, 211, 153, 0.16)',
  },
  red: {
    border: '#FB7185',
    glow: 'rgba(251, 113, 133, 0.34)',
    badgeBg: 'rgba(251, 113, 133, 0.16)',
  },
} as const;

const LISTICLE_ACCENT_ORDER: Array<keyof typeof LISTICLE_ACCENTS> = ['yellow', 'cyan', 'purple', 'green', 'red'];

const LISTICLE_EDITORIAL_ACCENTS = {
  yellow: {
    badgeBg: '#FEF08A',
    badgeBorder: '#1E2229',
  },
  cyan: {
    badgeBg: '#BAE6FD',
    badgeBorder: '#1E2229',
  },
  purple: {
    badgeBg: '#DDD6FE',
    badgeBorder: '#1E2229',
  },
  green: {
    badgeBg: '#BBF7D0',
    badgeBorder: '#1E2229',
  },
  red: {
    badgeBg: '#FECDD3',
    badgeBorder: '#1E2229',
  },
} as const;

const EditorialListicleCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const theme = getTheme(episode.theme);
  const lc = episode.listicleCover!;
  const headlineTop = (lc.headlineTop ?? episode.coverTitle?.[0] ?? '').trim() || '不能不知道的';
  const headlineMain = (lc.headlineMain ?? episode.coverTitle?.[1] ?? episode.title).trim();
  const items = (lc.items ?? []).slice(0, 5);
  const resolveSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));

  const topVLen = coverVisualLen(headlineTop);
  const mainVLen = coverVisualLen(headlineMain);
  const maxTopLen = lc.stamp ? 6.5 : 8.5;
  const topSize = topVLen <= maxTopLen ? 84 : Math.max(58, Math.round(84 * (maxTopLen / topVLen)));
  const mainSize = mainVLen <= 7.5 ? 112 : Math.max(74, Math.round(112 * (7.5 / mainVLen)));

  const cardLayout =
    items.length <= 3
      ? { top: 690, gap: 30, height: 215 }
      : items.length === 4
        ? { top: 635, gap: 22, height: 192 }
        : { top: 585, gap: 14, height: 168 };

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill
        style={{
          background: '#FAF3E7',
          fontFamily: FONT,
          overflow: 'hidden',
        }}
      >
        {/* Subtle warm paper grid lines */}
        <svg
          width="1080"
          height="1920"
          viewBox="0 0 1080 1920"
          style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}
        >
          <defs>
            <pattern id="editorialPaperGrid" width="48" height="48" patternUnits="userSpaceOnUse">
              <path d="M 48 0 L 0 0 0 48" fill="none" stroke="rgba(30,34,41,0.05)" strokeWidth="1.5" />
            </pattern>
          </defs>
          <rect width="1080" height="1920" fill="url(#editorialPaperGrid)" />
        </svg>

        {/* Clean dark charcoal outer frame around 3:4 safe crop (y = 240..1680) */}
        <div
          style={{
            position: 'absolute',
            top: 240,
            bottom: 240,
            left: 16,
            right: 16,
            borderRadius: 24,
            border: '6px solid #1E2229',
            boxShadow: 'inset 0 0 0 2px rgba(242, 92, 42, 0.14)',
            pointerEvents: 'none',
            zIndex: 30,
          }}
        />

        {/* Top Headline Block + Tilted Stamp to the right of headlineTop */}
        <div
          style={{
            position: 'absolute',
            top: 278,
            left: 52,
            right: 48,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-start',
            gap: 10,
            zIndex: 20,
          }}
        >
          <div
            style={{
              width: '100%',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 20,
            }}
          >
            <div
              style={{
                flex: 1,
                minWidth: 0,
                fontSize: topSize,
                fontWeight: 900,
                lineHeight: 1.08,
                color: '#1E2229',
                letterSpacing: 1.5,
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
              }}
            >
              {headlineTop}
            </div>

            {lc.stamp && (
              <div
                style={{
                  flexShrink: 0,
                  padding: '8px 20px',
                  borderRadius: 10,
                  border: '4px solid #E54826',
                  background: '#FFFDF9',
                  color: '#E54826',
                  fontSize: 30,
                  fontWeight: 900,
                  letterSpacing: 1.5,
                  transform: 'rotate(-6deg)',
                  boxShadow: '4px 4px 0 rgba(229, 72, 38, 0.22)',
                  whiteSpace: 'nowrap',
                }}
              >
                {lc.stamp}
              </div>
            )}
          </div>

          <div
            style={{
              fontSize: mainSize,
              fontWeight: 900,
              lineHeight: 1.06,
              color: '#F25C2A',
              letterSpacing: 2,
              textShadow: '4px 4px 0 #1E2229',
            }}
          >
            {headlineMain}
          </div>
        </div>

        {/* Bottom-left Mascot Image (multiply blends #FAF3E7 paper cleanly) */}
        {lc.mascotImage && (
          <div
            style={{
              position: 'absolute',
              left: 24,
              bottom: 295,
              width: 420,
              height: 560,
              zIndex: 10,
              pointerEvents: 'none',
            }}
          >
            <Img
              src={resolveSrc(lc.mascotImage)}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'contain',
                objectPosition: 'bottom left',
                mixBlendMode: 'multiply',
              }}
            />
          </div>
        )}

        {/* Right Side: Adaptive Vertical Stack of Crisp Editorial Cards */}
        <div
          style={{
            position: 'absolute',
            right: 42,
            top: cardLayout.top,
            width: 575,
            display: 'flex',
            flexDirection: 'column',
            gap: cardLayout.gap,
            zIndex: 20,
          }}
        >
          {items.map((item, idx) => {
            const accentKey = item.accent ?? LISTICLE_ACCENT_ORDER[idx % LISTICLE_ACCENT_ORDER.length];
            const pal = LISTICLE_EDITORIAL_ACCENTS[accentKey];
            const starsText = /[★⭐]/.test(item.stars) ? item.stars.trim() : `★ ${item.stars.trim()}`;
            return (
              <div
                key={idx}
                style={{
                  height: cardLayout.height,
                  boxSizing: 'border-box',
                  borderRadius: 20,
                  padding: '16px 22px',
                  background: '#FFFDF9',
                  border: '3.5px solid #1E2229',
                  boxShadow: '6px 6px 0 #1E2229',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 18,
                }}
              >
                {/* Left colored icon badge */}
                <div
                  style={{
                    width: 86,
                    height: 86,
                    borderRadius: 18,
                    background: pal.badgeBg,
                    border: `3px solid ${pal.badgeBorder}`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 46,
                    lineHeight: 1,
                    flexShrink: 0,
                  }}
                >
                  {item.emoji}
                </div>

                {/* Right text column */}
                <div
                  style={{
                    flex: 1,
                    minWidth: 0,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'center',
                    gap: 10,
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 10,
                    }}
                  >
                    <div
                      style={{
                        color: '#1E2229',
                        fontSize: 36,
                        fontWeight: 900,
                        lineHeight: 1.15,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {item.name}
                    </div>
                    <div
                      style={{
                        background: '#F25C2A',
                        color: '#FFFDF9',
                        fontSize: 24,
                        fontWeight: 900,
                        padding: '4px 14px',
                        borderRadius: 999,
                        border: '2px solid #1E2229',
                        whiteSpace: 'nowrap',
                        flexShrink: 0,
                      }}
                    >
                      {starsText}
                    </div>
                  </div>
                  <div
                    style={{
                      color: '#374151',
                      fontSize: 26,
                      fontWeight: 700,
                      lineHeight: 1.25,
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {item.desc}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Bottom center seriesLabel pill inside 3:4 safe frame */}
        {lc.seriesLabel && (
          <div
            style={{
              position: 'absolute',
              bottom: 258,
              left: 0,
              right: 0,
              display: 'flex',
              justifyContent: 'center',
              zIndex: 25,
              pointerEvents: 'none',
            }}
          >
            <div
              style={{
                background: '#1E2229',
                color: '#FAF3E7',
                fontSize: 24,
                fontWeight: 900,
                padding: '8px 28px',
                borderRadius: 999,
                letterSpacing: 1.5,
                boxShadow: '0 6px 18px rgba(30, 34, 41, 0.25)',
              }}
            >
              {lc.seriesLabel}
            </div>
          </div>
        )}
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};

const LISTICLE_APPLE_ACCENTS = {
  yellow: {
    badgeBg: 'linear-gradient(135deg, #FEF3C7 0%, #FDE68A 100%)',
    badgeBorder: 'rgba(245, 158, 11, 0.28)',
  },
  cyan: {
    badgeBg: 'linear-gradient(135deg, #E0F2FE 0%, #BAE6FD 100%)',
    badgeBorder: 'rgba(14, 165, 233, 0.28)',
  },
  purple: {
    badgeBg: 'linear-gradient(135deg, #F3E8FF 0%, #E9D5FF 100%)',
    badgeBorder: 'rgba(168, 85, 247, 0.28)',
  },
  green: {
    badgeBg: 'linear-gradient(135deg, #DCFCE7 0%, #BBF7D0 100%)',
    badgeBorder: 'rgba(34, 197, 94, 0.28)',
  },
  red: {
    badgeBg: 'linear-gradient(135deg, #FFE4E6 0%, #FECDD3 100%)',
    badgeBorder: 'rgba(244, 63, 94, 0.28)',
  },
} as const;

const AppleListicleCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const theme = getTheme(episode.theme);
  const lc = episode.listicleCover!;
  const headlineTop = (lc.headlineTop ?? episode.coverTitle?.[0] ?? '').trim() || '不能不知道的';
  const headlineMain = (lc.headlineMain ?? episode.coverTitle?.[1] ?? episode.title).trim();
  const items = (lc.items ?? []).slice(0, 5);
  const resolveSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));

  const topVLen = coverVisualLen(headlineTop);
  const mainVLen = coverVisualLen(headlineMain);
  const maxTopLen = lc.stamp ? 6.5 : 8.5;
  const topSize = topVLen <= maxTopLen ? 80 : Math.max(56, Math.round(80 * (maxTopLen / topVLen)));
  const mainSize = mainVLen <= 7.5 ? 108 : Math.max(72, Math.round(108 * (7.5 / mainVLen)));

  const cardLayout =
    items.length <= 3
      ? { top: 690, gap: 30, height: 215 }
      : items.length === 4
        ? { top: 635, gap: 22, height: 192 }
        : { top: 585, gap: 14, height: 168 };

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill
        style={{
          background: '#F4F6FA',
          fontFamily: FONT,
          overflow: 'hidden',
        }}
      >
        {/* Subtle soft blue-cyan & violet ambient radial blur orbs */}
        <div
          style={{
            position: 'absolute',
            top: 140,
            left: -120,
            width: 720,
            height: 720,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(56, 189, 248, 0.18) 0%, rgba(0, 113, 227, 0.06) 46%, transparent 72%)',
            filter: 'blur(34px)',
            pointerEvents: 'none',
          }}
        />
        <div
          style={{
            position: 'absolute',
            top: 540,
            right: -120,
            width: 760,
            height: 760,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(139, 92, 246, 0.14) 0%, rgba(59, 130, 246, 0.06) 46%, transparent 72%)',
            filter: 'blur(38px)',
            pointerEvents: 'none',
          }}
        />
        <div
          style={{
            position: 'absolute',
            bottom: 180,
            left: 160,
            width: 640,
            height: 640,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(0, 113, 227, 0.12) 0%, transparent 70%)',
            filter: 'blur(36px)',
            pointerEvents: 'none',
          }}
        />

        {/* Sleek frosted outer frame around 3:4 safe crop (y = 240..1680) */}
        <div
          style={{
            position: 'absolute',
            top: 240,
            bottom: 240,
            left: 16,
            right: 16,
            borderRadius: 28,
            border: '2px solid rgba(15, 23, 42, 0.08)',
            boxShadow: 'inset 0 1px 0 rgba(255, 255, 255, 0.85)',
            pointerEvents: 'none',
            zIndex: 30,
          }}
        />

        {/* Top Headline Block + Frosted Pill Stamp */}
        <div
          style={{
            position: 'absolute',
            top: 278,
            left: 52,
            right: 48,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-start',
            gap: 10,
            zIndex: 20,
          }}
        >
          <div
            style={{
              width: '100%',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 20,
            }}
          >
            <div
              style={{
                flex: 1,
                minWidth: 0,
                fontSize: topSize,
                fontWeight: 800,
                lineHeight: 1.1,
                color: '#111827',
                letterSpacing: 0.5,
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
              }}
            >
              {headlineTop}
            </div>

            {lc.stamp && (
              <div
                style={{
                  flexShrink: 0,
                  padding: '10px 24px',
                  borderRadius: 999,
                  border: '1.5px solid rgba(220, 38, 38, 0.28)',
                  background: 'rgba(254, 242, 242, 0.92)',
                  color: '#DC2626',
                  fontSize: 28,
                  fontWeight: 900,
                  letterSpacing: 1,
                  boxShadow: '0 8px 22px rgba(220, 38, 38, 0.12)',
                  whiteSpace: 'nowrap',
                }}
              >
                {lc.stamp}
              </div>
            )}
          </div>

          <div
            style={{
              fontSize: mainSize,
              fontWeight: 900,
              lineHeight: 1.08,
              letterSpacing: 1.5,
              background: 'linear-gradient(90deg, #0071E3 0%, #2563EB 100%)',
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
            }}
          >
            {headlineMain}
          </div>
        </div>

        {/* Bottom-left Mascot Image (transparent PNG alpha composites cleanly) */}
        {lc.mascotImage && (
          <div
            style={{
              position: 'absolute',
              left: 24,
              bottom: 295,
              width: 420,
              height: 540,
              zIndex: 10,
              pointerEvents: 'none',
            }}
          >
            <Img
              src={resolveSrc(lc.mascotImage)}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'contain',
                objectPosition: 'bottom left',
              }}
            />
          </div>
        )}

        {/* Right Side: Adaptive Vertical Stack of Pure White Frosted Cards */}
        <div
          style={{
            position: 'absolute',
            right: 42,
            top: cardLayout.top,
            width: 575,
            display: 'flex',
            flexDirection: 'column',
            gap: cardLayout.gap,
            zIndex: 20,
          }}
        >
          {items.map((item, idx) => {
            const accentKey = item.accent ?? LISTICLE_ACCENT_ORDER[idx % LISTICLE_ACCENT_ORDER.length];
            const pal = LISTICLE_APPLE_ACCENTS[accentKey];
            const starsText = /[★⭐]/.test(item.stars) ? item.stars.trim() : `★ ${item.stars.trim()}`;
            return (
              <div
                key={idx}
                style={{
                  height: cardLayout.height,
                  boxSizing: 'border-box',
                  borderRadius: 22,
                  padding: '16px 22px',
                  background: 'rgba(255, 255, 255, 0.94)',
                  border: '1.5px solid rgba(15, 23, 42, 0.08)',
                  boxShadow: '0 14px 34px rgba(15, 23, 42, 0.08)',
                  display: 'flex',
                  alignItems: 'center',
                  gap: 18,
                }}
              >
                {/* Left colored squircle icon badge */}
                <div
                  style={{
                    width: 86,
                    height: 86,
                    borderRadius: 22,
                    background: pal.badgeBg,
                    border: `1.5px solid ${pal.badgeBorder}`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 46,
                    lineHeight: 1,
                    flexShrink: 0,
                  }}
                >
                  {item.emoji}
                </div>

                {/* Right text column */}
                <div
                  style={{
                    flex: 1,
                    minWidth: 0,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'center',
                    gap: 10,
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 10,
                    }}
                  >
                    <div
                      style={{
                        color: '#111827',
                        fontSize: 36,
                        fontWeight: 900,
                        lineHeight: 1.15,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {item.name}
                    </div>
                    <div
                      style={{
                        background: '#EFF6FF',
                        color: '#0071E3',
                        fontSize: 24,
                        fontWeight: 800,
                        padding: '5px 14px',
                        borderRadius: 999,
                        whiteSpace: 'nowrap',
                        flexShrink: 0,
                      }}
                    >
                      {starsText}
                    </div>
                  </div>
                  <div
                    style={{
                      color: '#4B5563',
                      fontSize: 26,
                      fontWeight: 600,
                      lineHeight: 1.25,
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {item.desc}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Bottom center seriesLabel pill inside 3:4 safe frame */}
        {lc.seriesLabel && (
          <div
            style={{
              position: 'absolute',
              bottom: 258,
              left: 0,
              right: 0,
              display: 'flex',
              justifyContent: 'center',
              zIndex: 25,
              pointerEvents: 'none',
            }}
          >
            <div
              style={{
                background: '#111827',
                color: '#FFFFFF',
                fontSize: 24,
                fontWeight: 800,
                padding: '8px 28px',
                borderRadius: 999,
                letterSpacing: 1.2,
                boxShadow: '0 10px 24px rgba(15, 23, 42, 0.16)',
              }}
            >
              {lc.seriesLabel}
            </div>
          </div>
        )}
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};

const ViralListicleCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const theme = getTheme(episode.theme);
  const lc = episode.listicleCover!;
  if (lc.variant === 'editorial') {
    return <EditorialListicleCover episode={episode} />;
  }
  if (lc.variant === 'apple') {
    return <AppleListicleCover episode={episode} />;
  }
  const headlineTop = (lc.headlineTop ?? episode.coverTitle?.[0] ?? '').trim() || '不能不知道的';
  const headlineMain = (lc.headlineMain ?? episode.coverTitle?.[1] ?? episode.title).trim();
  const items = (lc.items ?? []).slice(0, 5);
  const resolveSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));

  const topVLen = coverVisualLen(headlineTop);
  const mainVLen = coverVisualLen(headlineMain);
  const maxTopLen = lc.stamp ? 6.5 : 8;
  const topSize = topVLen <= maxTopLen ? 88 : Math.max(60, Math.round(88 * (maxTopLen / topVLen)));
  const mainSize = mainVLen <= 7.5 ? 116 : Math.max(76, Math.round(116 * (7.5 / mainVLen)));

  const cardLayout =
    items.length <= 3
      ? { top: 720, gap: 32, height: 220 }
      : items.length === 4
        ? { top: 660, gap: 24, height: 195 }
        : { top: 630, gap: 14, height: 172 };
  const arrowTop = 532;
  const arrowTipY = Math.max(58, cardLayout.top - arrowTop - 18);

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill
        style={{
          background: '#06080E',
          fontFamily: FONT,
          overflow: 'hidden',
        }}
      >
        {/* Subtle radial cyan & gold ambient glow */}
        <div
          style={{
            position: 'absolute',
            top: 120,
            left: -140,
            width: 760,
            height: 760,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(56, 189, 248, 0.24) 0%, rgba(56, 189, 248, 0.06) 45%, transparent 72%)',
            filter: 'blur(26px)',
            pointerEvents: 'none',
          }}
        />
        <div
          style={{
            position: 'absolute',
            top: 560,
            right: -120,
            width: 780,
            height: 780,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(255, 230, 0, 0.20) 0%, rgba(245, 158, 11, 0.05) 45%, transparent 72%)',
            filter: 'blur(30px)',
            pointerEvents: 'none',
          }}
        />
        <div
          style={{
            position: 'absolute',
            bottom: 140,
            left: -80,
            width: 620,
            height: 620,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(56, 189, 248, 0.16) 0%, transparent 70%)',
            filter: 'blur(28px)',
            pointerEvents: 'none',
          }}
        />

        {/* Subtle grid */}
        <svg
          width="1080"
          height="1920"
          viewBox="0 0 1080 1920"
          style={{ position: 'absolute', inset: 0, opacity: 0.1, pointerEvents: 'none' }}
        >
          <defs>
            <pattern id="listicleCoverGrid" width="56" height="56" patternUnits="userSpaceOnUse">
              <path d="M 56 0 L 0 0 0 56" fill="none" stroke="#38BDF8" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width="1080" height="1920" fill="url(#listicleCoverGrid)" />
        </svg>

        {/* Crisp #FFE600 outer accent border around 3:4 safe frame (y = 240..1680) */}
        <div
          style={{
            position: 'absolute',
            top: 240,
            bottom: 240,
            left: 16,
            right: 16,
            borderRadius: 24,
            border: '4px solid #FFE600',
            boxShadow: '0 0 34px rgba(255, 230, 0, 0.28), inset 0 0 24px rgba(255, 230, 0, 0.12)',
            pointerEvents: 'none',
            zIndex: 30,
          }}
        />

        {/* Top-center-left Headline Block */}
        <div
          style={{
            position: 'absolute',
            top: 280,
            left: 52,
            right: 48,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-start',
            gap: 12,
            zIndex: 20,
          }}
        >
          <div
            style={{
              width: '100%',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 20,
            }}
          >
            <div
              style={{
                flex: 1,
                minWidth: 0,
                fontSize: topSize,
                fontWeight: 900,
                lineHeight: 1.08,
                color: '#FFFFFF',
                transform: 'rotate(-2deg)',
                transformOrigin: 'left center',
                letterSpacing: 1.5,
                ...STROKE(14, '#05070D'),
                textShadow: '0 10px 26px rgba(0, 0, 0, 0.95)',
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
              }}
            >
              {headlineTop}
            </div>

            {lc.stamp && (
              <div
                style={{
                  flexShrink: 0,
                  padding: '8px 20px',
                  borderRadius: 10,
                  border: '4px solid #F25C2A',
                  background: 'rgba(18, 12, 16, 0.9)',
                  color: '#F25C2A',
                  fontSize: 30,
                  fontWeight: 900,
                  letterSpacing: 1.5,
                  transform: 'rotate(-6deg)',
                  boxShadow: '0 8px 24px rgba(0, 0, 0, 0.6), 0 0 22px rgba(242, 92, 42, 0.35)',
                  whiteSpace: 'nowrap',
                }}
              >
                {lc.stamp}
              </div>
            )}
          </div>

          <div style={{ position: 'relative', display: 'inline-block' }}>
            <div
              style={{
                fontSize: mainSize,
                fontWeight: 900,
                lineHeight: 1.06,
                color: '#FFE600',
                letterSpacing: 2,
                ...STROKE(18, '#05070D'),
                textShadow: '0 14px 32px rgba(0, 0, 0, 0.96), 0 0 34px rgba(255, 230, 0, 0.35)',
              }}
            >
              {headlineMain}
            </div>

            {/* Red brush underline */}
            <svg
              width="100%"
              height="24"
              viewBox="0 0 680 24"
              preserveAspectRatio="none"
              style={{ display: 'block', marginTop: 22, overflow: 'visible' }}
            >
              <path
                d="M 6 15 Q 190 4 380 12 T 672 9"
                fill="none"
                stroke="#FF2E4C"
                strokeWidth="13"
                strokeLinecap="round"
                style={{ filter: 'drop-shadow(0 4px 12px rgba(255, 46, 76, 0.65))' }}
              />
            </svg>
          </div>
        </div>

        {/* Bold red curved SVG arrow pointing down-right toward the cards */}
        <svg
          width="220"
          height={arrowTipY + 14}
          viewBox={`0 0 220 ${arrowTipY + 14}`}
          style={{
            position: 'absolute',
            top: arrowTop,
            left: 590,
            zIndex: 25,
            overflow: 'visible',
            pointerEvents: 'none',
          }}
        >
          <path
            d={`M 14 8 C 92 8, 148 ${Math.round(arrowTipY * 0.34)}, 174 ${arrowTipY}`}
            fill="none"
            stroke="#FF2E4C"
            strokeWidth="11"
            strokeLinecap="round"
            style={{ filter: 'drop-shadow(0 6px 14px rgba(255, 46, 76, 0.6))' }}
          />
          <path
            d={`M ${174 - 30} ${arrowTipY - 14} L 176 ${arrowTipY + 4} L ${174 + 18} ${arrowTipY - 28}`}
            fill="none"
            stroke="#FF2E4C"
            strokeWidth="11"
            strokeLinecap="round"
            strokeLinejoin="round"
            style={{ filter: 'drop-shadow(0 6px 14px rgba(255, 46, 76, 0.6))' }}
          />
        </svg>

        {/* Bottom-left Mascot Image */}
        {lc.mascotImage && (
          <div
            style={{
              position: 'absolute',
              left: 24,
              top: 820,
              width: 425,
              height: 780,
              zIndex: 10,
              pointerEvents: 'none',
            }}
          >
            <Img
              src={resolveSrc(lc.mascotImage)}
              style={{
                width: '100%',
                height: '100%',
                objectFit: 'contain',
                objectPosition: 'bottom left',
                mixBlendMode: 'lighten',
              }}
            />
          </div>
        )}

        {/* Right Side: Vertical stack of up to 5 cards */}
        <div
          style={{
            position: 'absolute',
            right: 44,
            top: cardLayout.top,
            width: 575,
            display: 'flex',
            flexDirection: 'column',
            gap: cardLayout.gap,
            zIndex: 20,
          }}
        >
          {items.map((item, idx) => {
            const accentKey = item.accent ?? LISTICLE_ACCENT_ORDER[idx % LISTICLE_ACCENT_ORDER.length];
            const pal = LISTICLE_ACCENTS[accentKey];
            const starsText = /[★⭐]/.test(item.stars) ? item.stars.trim() : `★ ${item.stars.trim()}`;
            return (
              <div
                key={idx}
                style={{
                  height: cardLayout.height,
                  boxSizing: 'border-box',
                  borderRadius: 20,
                  padding: '18px 22px',
                  background: 'rgba(12, 16, 28, 0.92)',
                  border: `2.5px solid ${pal.border}`,
                  boxShadow: `0 12px 28px rgba(0, 0, 0, 0.62), 0 0 22px ${pal.glow}, inset 0 1px 0 rgba(255, 255, 255, 0.12)`,
                  display: 'flex',
                  alignItems: 'center',
                  gap: 18,
                }}
              >
                {/* Left emoji / icon badge */}
                <div
                  style={{
                    width: 88,
                    height: 88,
                    borderRadius: 18,
                    background: pal.badgeBg,
                    border: `2px solid ${pal.border}`,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontSize: 48,
                    lineHeight: 1,
                    flexShrink: 0,
                    boxShadow: `0 0 16px ${pal.glow}`,
                  }}
                >
                  {item.emoji}
                </div>

                {/* Right text column */}
                <div
                  style={{
                    flex: 1,
                    minWidth: 0,
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'center',
                    gap: 10,
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 10,
                    }}
                  >
                    <div
                      style={{
                        color: '#FFFFFF',
                        fontSize: 36,
                        fontWeight: 900,
                        lineHeight: 1.15,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {item.name}
                    </div>
                    <div
                      style={{
                        color: '#FFE600',
                        fontSize: 26,
                        fontWeight: 900,
                        whiteSpace: 'nowrap',
                        flexShrink: 0,
                        textShadow: '0 0 12px rgba(255, 230, 0, 0.45)',
                      }}
                    >
                      {starsText}
                    </div>
                  </div>
                  <div
                    style={{
                      color: '#E2E8F0',
                      fontSize: 26,
                      fontWeight: 700,
                      lineHeight: 1.25,
                      whiteSpace: 'nowrap',
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                    }}
                  >
                    {item.desc}
                  </div>
                </div>
              </div>
            );
          })}
        </div>

        {/* Bottom center seriesLabel pill inside 3:4 safe frame */}
        {lc.seriesLabel && (
          <div
            style={{
              position: 'absolute',
              bottom: 258,
              left: 0,
              right: 0,
              display: 'flex',
              justifyContent: 'center',
              zIndex: 25,
              pointerEvents: 'none',
            }}
          >
            <div
              style={{
                background: 'rgba(12, 16, 28, 0.94)',
                border: '2px solid rgba(255, 230, 0, 0.72)',
                color: '#FFE600',
                fontSize: 24,
                fontWeight: 900,
                padding: '8px 28px',
                borderRadius: 999,
                letterSpacing: 1.5,
                boxShadow: '0 8px 24px rgba(0, 0, 0, 0.55), 0 0 18px rgba(255, 230, 0, 0.24)',
              }}
            >
              {lc.seriesLabel}
            </div>
          </div>
        )}
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};

export const KepuCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  if (episode.listicleCover) {
    return <ViralListicleCover episode={episode} />;
  }
  const rawLines = (episode.coverTitle?.length ? episode.coverTitle : [episode.title])
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 2);
  const lines = rawLines.length > 0 ? rawLines : [episode.title];
  const theme = getTheme(episode.theme);

  // 封面主视觉优先顺序：显式 coverImage > 首镜 fallbackImage > media.src > 任意 bgImage（严禁直接裁切 16:9 录屏 video.src）
  const coverHeroImg =
    episode.coverImage ??
    episode.scenes?.[0]?.visual?.video?.fallbackImage ??
    episode.scenes?.find((s) => s.visual?.video?.fallbackImage)?.visual?.video?.fallbackImage ??
    episode.scenes?.find((s) => s.type === 'media' && s.visual?.media?.src)?.visual?.media?.src ??
    episode.scenes?.find((s) => s.visual?.bgImage)?.visual?.bgImage;
  const resolveSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));

  // 底部 4~5 枚能力卡片：优先使用显式 coverChips，否则自动从 tags 提取
  const chips =
    episode.coverChips && episode.coverChips.length > 0
      ? episode.coverChips.slice(0, 5)
      : (episode.tags ?? ['开源免费', 'AI神器', '本地运行', '效率翻倍'])
          .filter((t) => t.toLowerCase() !== 'github')
          .slice(0, 4)
          .map((t, i) => ({
            icon: DEFAULT_CHIP_ICONS[i % DEFAULT_CHIP_ICONS.length],
            label: t.slice(0, 4),
            color: DEFAULT_CHIP_COLORS[i % DEFAULT_CHIP_COLORS.length],
          }));

  const line0 = lines[0] ?? episode.title;
  const line1 = lines[1] ?? '';
  const vlen0 = coverVisualLen(line0);
  const vlen1 = coverVisualLen(line1);
  const size0 = vlen0 <= 5 ? 124 : vlen0 <= 6.5 ? 108 : vlen0 <= 8 ? 94 : 80;
  const size1 = vlen1 <= 5 ? 148 : vlen1 <= 6.5 ? 132 : vlen1 <= 8 ? 112 : 96;

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 95% 58% at 50% 34%, #1A1654 0%, #0C0D2E 45%, #050611 100%)',
          fontFamily: FONT,
          overflow: 'hidden',
        }}
      >
        {/* 霓虹环境光束（右上电光紫 + 左下深邃青 + 底部紫光微映） */}
        <div
          style={{
            position: 'absolute',
            top: -120,
            right: -140,
            width: 720,
            height: 720,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(168,85,247,0.46) 0%, rgba(59,130,246,0.16) 45%, transparent 72%)',
            filter: 'blur(24px)',
          }}
        />
        <div
          style={{
            position: 'absolute',
            top: 460,
            left: -180,
            width: 680,
            height: 680,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(56,189,248,0.34) 0%, rgba(99,102,241,0.12) 48%, transparent 72%)',
            filter: 'blur(28px)',
          }}
        />
        <div
          style={{
            position: 'absolute',
            bottom: 80,
            right: -120,
            width: 620,
            height: 620,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(139,92,246,0.34) 0%, transparent 70%)',
            filter: 'blur(30px)',
          }}
        />

        {/* 细微科技网格纹理 */}
        <svg
          width="1080"
          height="1920"
          viewBox="0 0 1080 1920"
          style={{ position: 'absolute', inset: 0, opacity: 0.14, pointerEvents: 'none' }}
        >
          <defs>
            <pattern id="coverGrid" width="60" height="60" patternUnits="userSpaceOnUse">
              <path d="M 60 0 L 0 0 0 60" fill="none" stroke="#60A5FA" strokeWidth="1" />
            </pattern>
          </defs>
          <rect width="1080" height="1920" fill="url(#coverGrid)" />
        </svg>

        {/* 全屏柔焦电影感氛围底图（避免裸露软件窗口/截屏框触发抖音「请勿使用截屏当封面」限流） */}
        {coverHeroImg && (
          <Img
            src={resolveSrc(coverHeroImg)}
            style={{
              position: 'absolute',
              inset: -24,
              width: 'calc(100% + 48px)',
              height: 'calc(100% + 48px)',
              objectFit: 'cover',
              objectPosition: 'center center',
              filter: 'blur(14px) brightness(0.30) contrast(1.18) saturate(1.25)',
            }}
          />
        )}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background:
              'radial-gradient(ellipse 80% 55% at 50% 48%, rgba(56, 189, 248, 0.16) 0%, rgba(10, 14, 34, 0.62) 55%, rgba(5, 7, 18, 0.94) 100%)',
            pointerEvents: 'none',
          }}
        />

        {/* 顶部居中品牌胶囊（严格落在抖音 3:4 与 4:3 双重安全区内，绝不被裁切） */}
        <div
          style={{
            position: 'absolute',
            top: 468,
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
              gap: 16,
              padding: '12px 30px 12px 14px',
              borderRadius: 999,
              background: 'rgba(10, 15, 38, 0.82)',
              border: '2.5px solid rgba(96, 165, 250, 0.55)',
              boxShadow: '0 12px 32px rgba(0, 0, 0, 0.55), 0 0 28px rgba(56, 189, 248, 0.25)',
            }}
          >
            <div
              style={{
                width: 48,
                height: 48,
                borderRadius: '50%',
                overflow: 'hidden',
                border: '2.5px solid #38BDF8',
              }}
            >
              <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            </div>
            <div style={{ color: '#F8FAFC', fontSize: 30, fontWeight: 900, letterSpacing: 1.5 }}>
              {episode.accountName ?? 'AI风向标'}
            </div>
            <div style={{ width: 2, height: 24, background: 'rgba(148,163,184,0.45)' }} />
            <div style={{ color: '#38BDF8', fontSize: 26, fontWeight: 800, letterSpacing: 1 }}>
              {episode.contentTrack === 'ai_tools'
                ? 'GitHub 开源神器'
                : episode.theme === 'financial'
                  ? '全球财经特刊'
                  : '深度科普特刊'}
            </div>
          </div>
        </div>

        {/* 中央视觉焦点光环装饰（纯海报质感，无任何截屏窗口元素） */}
        <div
          style={{
            position: 'absolute',
            top: 590,
            left: '50%',
            transform: 'translateX(-50%)',
            width: 860,
            height: 460,
            borderRadius: '50%',
            background:
              'radial-gradient(ellipse at center, rgba(99, 102, 241, 0.34) 0%, rgba(56, 189, 248, 0.14) 48%, transparent 74%)',
            filter: 'blur(18px)',
            pointerEvents: 'none',
          }}
        />

        {/* 中段：高点击率双行冲击大字（严格居中于 3:4 & 4:3 黄金视觉中心） */}
        <div
          style={{
            position: 'absolute',
            top: 635,
            left: 36,
            right: 36,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 28,
          }}
        >
          {/* 第 1 行：纯白斜体强锚点 + 漫画高光三道杠 */}
          <div style={{ position: 'relative', display: 'inline-flex', alignItems: 'center' }}>
            <div
              style={{
                fontSize: size0,
                fontWeight: 900,
                fontStyle: 'italic',
                lineHeight: 1.06,
                color: '#FFFFFF',
                textAlign: 'center',
                letterSpacing: 2,
                ...STROKE(14, '#090B1A'),
                textShadow: '0 10px 30px rgba(0,0,0,0.95), 0 0 28px rgba(56,189,248,0.45)',
              }}
            >
              {line0}
            </div>
            {/* 右上角漫画黄高光放射线 */}
            <svg
              width="58"
              height="58"
              viewBox="0 0 58 58"
              style={{ position: 'absolute', top: -18, right: -46, pointerEvents: 'none' }}
            >
              <path d="M10 42 L22 14" stroke="#FFE600" strokeWidth="6" strokeLinecap="round" />
              <path d="M22 46 L44 22" stroke="#FFE600" strokeWidth="6" strokeLinecap="round" />
              <path d="M30 52 L52 42" stroke="#FFE600" strokeWidth="5" strokeLinecap="round" />
            </svg>
          </div>

          {/* 第 2 行：紫蓝渐变光带底衬 + 巨型暴烈明黄大字 */}
          {line1 && (
            <div
              style={{
                position: 'relative',
                padding: '14px 42px',
                borderRadius: 24,
                background:
                  'linear-gradient(90deg, rgba(76,29,149,0.88) 0%, rgba(37,99,235,0.86) 50%, rgba(76,29,149,0.88) 100%)',
                border: '3px solid rgba(167, 139, 250, 0.78)',
                boxShadow:
                  '0 18px 46px rgba(0, 0, 0, 0.72), 0 0 42px rgba(139, 92, 246, 0.55), inset 0 1px 0 rgba(255,255,255,0.35)',
                transform: 'skewX(-6deg)',
              }}
            >
              <div
                style={{
                  fontSize: size1,
                  fontWeight: 900,
                  lineHeight: 1.08,
                  color: '#FFE600',
                  textAlign: 'center',
                  letterSpacing: 3,
                  ...STROKE(16, '#090B1A'),
                  textShadow: '0 14px 36px rgba(0,0,0,0.95), 0 0 40px rgba(255,230,0,0.5)',
                }}
              >
                {line1}
              </div>
            </div>
          )}
        </div>

        {/* 下段：4~5 枚发光玻璃能力图标栏（紧凑衔接主标题，严格在 3:4 安全区内） */}
        <div
          style={{
            position: 'absolute',
            top: 1185,
            left: 44,
            right: 44,
            display: 'flex',
            justifyContent: 'center',
            gap: 22,
          }}
        >
          {chips.map((chip, idx) => {
            const c = chip.color ?? DEFAULT_CHIP_COLORS[idx % DEFAULT_CHIP_COLORS.length];
            const cardW = chips.length >= 5 ? 178 : 216;
            return (
              <div
                key={idx}
                style={{
                  width: cardW,
                  height: 174,
                  borderRadius: 28,
                  background: 'linear-gradient(180deg, rgba(17,24,52,0.92) 0%, rgba(9,13,32,0.96) 100%)',
                  border: `3px solid ${c}`,
                  boxShadow: `0 14px 32px rgba(0,0,0,0.65), 0 0 24px ${c}55, inset 0 0 22px ${c}28`,
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'center',
                  alignItems: 'center',
                  gap: 12,
                }}
              >
                <div style={{ fontSize: 56, lineHeight: 1 }}>{chip.icon}</div>
                <div
                  style={{
                    color: '#F8FAFC',
                    fontSize: 30,
                    fontWeight: 900,
                    letterSpacing: 1,
                    textShadow: '0 2px 8px rgba(0,0,0,0.8)',
                  }}
                >
                  {chip.label}
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};
