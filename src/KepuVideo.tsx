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

/**
 * 抖音/视频号高点击率 3:4 安全区霓虹海报封面（对标爆款 AI 工具号三段式构图）：
 * - 上区（y: 370~910）：紫蓝霓虹光环底座 + 3D 微倾玻璃展示框（清晰展示项目官方主视觉，绝不把 16:9 录屏硬裁成糊图）
 * - 中区（y: 948~1340）：斜体纯白主标 + 紫蓝光带底衬暴烈明黄大字 + 漫画高光放射线
 * - 下区（y: 1388~1562）：4~5 枚霓虹发光能力图标卡片，0.3 秒看懂全部核心功能，彻底免疫抖音「截图封面」拦截
 */
const DEFAULT_CHIP_COLORS = ['#38BDF8', '#A855F7', '#34D399', '#FBBF24', '#F472B6'];
const DEFAULT_CHIP_ICONS = ['⚡', '🤖', '🛠️', '🚀', '✨'];

export const KepuCover: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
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

        {/* 左上角极简品牌角标（严格落在抖音 3:4 个人主页安全区 y >= 260 内） */}
        <div
          style={{
            position: 'absolute',
            top: 274,
            left: 56,
            display: 'inline-flex',
            alignItems: 'center',
            gap: 14,
            padding: '10px 24px 10px 12px',
            borderRadius: 999,
            background: 'rgba(8, 12, 32, 0.72)',
            border: '2px solid rgba(96, 165, 250, 0.45)',
            boxShadow: '0 8px 24px rgba(0, 0, 0, 0.45)',
          }}
        >
          <div
            style={{
              width: 44,
              height: 44,
              borderRadius: '50%',
              overflow: 'hidden',
              border: '2px solid #38BDF8',
            }}
          >
            <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
          </div>
          <div style={{ color: '#F8FAFC', fontSize: 28, fontWeight: 900, letterSpacing: 1 }}>
            {episode.accountName ?? 'AI风向标'}
          </div>
          <div style={{ width: 2, height: 22, background: 'rgba(148,163,184,0.45)' }} />
          <div style={{ color: '#38BDF8', fontSize: 24, fontWeight: 800, letterSpacing: 0.8 }}>
            GitHub 开源神器
          </div>
        </div>

        {/* 上半区：3D 悬浮发光展示台 + 项目真实高清主视觉 */}
        <div
          style={{
            position: 'absolute',
            top: 370,
            left: 0,
            right: 0,
            height: 540,
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
          }}
        >
          {/* 底部多层霓虹椭圆光环底座 */}
          <div
            style={{
              position: 'absolute',
              bottom: 18,
              width: 820,
              height: 150,
              borderRadius: '50%',
              border: '4px solid rgba(56, 189, 248, 0.65)',
              background:
                'radial-gradient(ellipse at center, rgba(139, 92, 246, 0.45) 0%, rgba(56, 189, 248, 0.16) 52%, transparent 78%)',
              boxShadow: '0 0 60px rgba(56, 189, 248, 0.45), inset 0 0 36px rgba(168, 85, 247, 0.5)',
            }}
          />
          <div
            style={{
              position: 'absolute',
              bottom: 36,
              width: 640,
              height: 100,
              borderRadius: '50%',
              border: '2px solid rgba(192, 132, 252, 0.65)',
            }}
          />

          {/* 3D 微倾暗黑玻璃设备画框 */}
          <div
            style={{
              width: 820,
              height: 462,
              borderRadius: 28,
              overflow: 'hidden',
              background: '#0B1024',
              border: '3px solid rgba(96, 165, 250, 0.72)',
              boxShadow:
                '0 30px 70px rgba(0, 0, 0, 0.82), 0 0 50px rgba(99, 102, 241, 0.45), inset 0 1px 0 rgba(255,255,255,0.28)',
              transform: 'perspective(1100px) rotateX(6deg) rotateY(-5deg) rotateZ(-1.8deg)',
              position: 'relative',
            }}
          >
            {/* 顶部极简 macOS 窗口亮灯条 */}
            <div
              style={{
                height: 34,
                background: 'linear-gradient(90deg, #111834 0%, #1E1B4B 100%)',
                borderBottom: '1px solid rgba(148,163,184,0.2)',
                display: 'flex',
                alignItems: 'center',
                padding: '0 18px',
                gap: 9,
              }}
            >
              <div style={{ width: 12, height: 12, borderRadius: '50%', background: '#FF5F56' }} />
              <div style={{ width: 12, height: 12, borderRadius: '50%', background: '#FFBD2E' }} />
              <div style={{ width: 12, height: 12, borderRadius: '50%', background: '#27C93F' }} />
              <div
                style={{
                  marginLeft: 'auto',
                  color: 'rgba(226,232,240,0.75)',
                  fontSize: 16,
                  fontWeight: 700,
                  letterSpacing: 1,
                }}
              >
                OPEN SOURCE · FREE
              </div>
            </div>
            <div style={{ width: '100%', height: 428, position: 'relative', overflow: 'hidden' }}>
              {coverHeroImg ? (
                <Img
                  src={resolveSrc(coverHeroImg)}
                  style={{
                    width: '100%',
                    height: '100%',
                    objectFit: 'cover',
                    objectPosition: 'center top',
                    filter: 'contrast(1.06) saturate(1.12)',
                  }}
                />
              ) : (
                <div
                  style={{
                    width: '100%',
                    height: '100%',
                    background: 'linear-gradient(135deg, #1E1B4B 0%, #0F172A 100%)',
                  }}
                />
              )}
              {/* 顶部玻璃斜角高光反射 */}
              <div
                style={{
                  position: 'absolute',
                  inset: 0,
                  background:
                    'linear-gradient(125deg, rgba(255,255,255,0.14) 0%, rgba(255,255,255,0.03) 34%, transparent 55%)',
                  pointerEvents: 'none',
                }}
              />
            </div>
          </div>
        </div>

        {/* 中段：高点击率双行冲击大字（斜体纯白 + 紫蓝光带底衬暴烈明黄） */}
        <div
          style={{
            position: 'absolute',
            top: 948,
            left: 36,
            right: 36,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 22,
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

        {/* 下段：4~5 枚发光玻璃能力图标栏（严格在 3:4 安全区 y <= 1620 内） */}
        <div
          style={{
            position: 'absolute',
            top: 1388,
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
