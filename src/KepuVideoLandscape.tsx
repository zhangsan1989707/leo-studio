import React, { useContext, useMemo } from 'react';
import {
  AbsoluteFill,
  Audio,
  Img,
  Loop,
  OffthreadVideo,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import { TransitionSeries, linearTiming } from '@remotion/transitions';
import { slide } from '@remotion/transitions/slide';
import '@fontsource/noto-sans-sc/900.css';
import '@fontsource/noto-sans-sc/700.css';
import { EpisodeScript, SceneItem, SceneVisual, WordTiming } from './types';
import { Backdrop, Flash } from './components/Backdrop';
import { CountUp, Kicker, LightSweep, Pop, SceneCtx, Slam, resolveCue, useCue } from './components/fx';
import { Sfx, SfxCtx } from './components/Sfx';
import { glitch, whip, zoomPunch } from './components/Transitions';
import { FONT, MONO, SERIF_FONT, STROKE, ThemeCtx, getTheme, toneColor, useTheme } from './components/Theme';
import { TRANSITION_FRAMES } from './KepuVideo';

const presentations = [zoomPunch(), whip(), glitch(), slide({ direction: 'from-right' })] as const;

const resolveSrc = (s: string) => (/^https?:\/\//.test(s) ? s : staticFile(s));
const isReadyVideo = (src?: string) => Boolean(src && src.trim() && !src.trim().toUpperCase().startsWith('TODO:'));

/* ============ 横屏顶部 HUD ============ */
const LandscapeHud: React.FC<{
  accountName: string;
  accountTag: string;
  chapters: string[];
  activeIndex: number;
  progress: number;
}> = ({ accountName, accountTag, chapters, activeIndex, progress }) => {
  const th = useTheme();
  return (
    <div style={{ position: 'absolute', top: 28, left: 60, right: 60, zIndex: 50, fontFamily: FONT }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          <div
            style={{
              width: 52,
              height: 52,
              borderRadius: '50%',
              overflow: 'hidden',
              border: `3px solid ${th.accent}`,
              boxShadow: `0 4px 16px ${th.accentGlow}`,
            }}
          >
            <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
          </div>
          <div style={{ display: 'flex', alignItems: 'baseline', gap: 14 }}>
            <span style={{ color: '#FFFFFF', fontSize: 30, fontWeight: 900, letterSpacing: 1 }}>{accountName}</span>
            <span style={{ color: th.accent, fontSize: 18, fontWeight: 800, letterSpacing: 3 }}>{accountTag}</span>
          </div>
        </div>
        <div
          style={{
            color: th.accentText,
            background: th.accent,
            fontWeight: 900,
            fontSize: 22,
            padding: '5px 16px',
            borderRadius: 8,
          }}
        >
          {String(activeIndex + 1).padStart(2, '0')} / {String(chapters.length).padStart(2, '0')}
        </div>
      </div>
      <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
        {chapters.map((_, i) => {
          const count = Math.max(1, chapters.length);
          const segStart = i / count;
          const segEnd = (i + 1) / count;
          const fill = Math.max(0, Math.min(1, (progress - segStart) / (segEnd - segStart)));
          return (
            <div
              key={i}
              style={{
                flex: 1,
                height: 6,
                borderRadius: 4,
                background: 'rgba(255,255,255,0.16)',
                overflow: 'hidden',
              }}
            >
              <div style={{ width: `${fill * 100}%`, height: '100%', background: th.accent }} />
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* ============ 横屏底部居中逐字字幕 ============ */
const strip = (s: string) => s.replace(/[\s，。！？、；：,.!?;:“”"'‘’（）()《》【】\-—…·]/g, '').toLowerCase();

const LandscapeCaptions: React.FC<{
  words: WordTiming[];
  emphasis?: string[];
  redWords?: string[];
}> = ({ words, emphasis = [], redWords = [] }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const ms = (frame / fps) * 1000;

  const phrases = useMemo(() => {
    let joined = '';
    const spans: [number, number][] = [];
    words.forEach((w) => {
      const t = strip(w.text);
      spans.push([joined.length, joined.length + t.length]);
      joined += t;
    });
    const mark = (keys: string[]) => {
      const hit = new Array(words.length).fill(false);
      keys.forEach((k) => {
        const key = strip(k);
        if (!key) return;
        let from = 0;
        while (true) {
          const idx = joined.indexOf(key, from);
          if (idx < 0) break;
          const end = idx + key.length;
          spans.forEach(([s, e], i) => {
            if (s < end && e > idx) hit[i] = true;
          });
          from = end;
        }
      });
      return hit;
    };
    const y = mark(emphasis);
    const r = mark(redWords);
    const tagged = words.map((w, i) => ({ ...w, tone: (r[i] ? 'r' : y[i] ? 'y' : 'w') as 'y' | 'r' | 'w' }));

    const out: { words: typeof tagged; startMs: number; endMs: number }[] = [];
    let cur: (typeof out)[number] | null = null;
    let chars = 0;
    tagged.forEach((w, i) => {
      const prev = tagged[i - 1];
      const gap = prev ? w.startMs - prev.endMs : 0;
      const len = strip(w.text).length;
      if (!cur || gap > 180 || chars + len > 18) {
        cur = { words: [], startMs: w.startMs, endMs: w.endMs };
        out.push(cur);
        chars = 0;
      }
      cur.words.push(w);
      cur.endMs = w.endMs;
      chars += len;
    });
    return out;
  }, [words, emphasis, redWords]);

  if (phrases.length === 0) return null;
  let active = phrases.findIndex(
    (p, i) => ms >= p.startMs - 60 && (i === phrases.length - 1 || ms < phrases[i + 1].startMs - 60)
  );
  if (active < 0) active = ms < phrases[0].startMs ? -1 : phrases.length - 1;
  if (active < 0) return null;
  const phrase = phrases[active];
  if (ms > phrase.endMs + 600) return null;

  const visible = phrase.words.filter((w) => frame >= (w.startMs / 1000) * fps - 2);
  if (visible.length === 0) return null;

  return (
    <div
      style={{
        position: 'absolute',
        left: 80,
        right: 80,
        bottom: 26,
        height: 110,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 70,
        fontFamily: FONT,
      }}
    >
      <div
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexWrap: 'wrap',
          padding: '8px 28px',
          borderRadius: 20,
          background: 'rgba(8, 10, 16, 0.72)',
          border: '2px solid rgba(255,255,255,0.12)',
          boxShadow: '0 10px 28px rgba(0,0,0,0.65)',
        }}
      >
        {phrase.words.map((w, i) => {
          const startF = (w.startMs / 1000) * fps - 2;
          if (frame < startF) return null;
          const s = spring({ frame: frame - startF, fps, config: { damping: 11, stiffness: 260, mass: 0.5 } });
          const big = w.tone !== 'w';
          const scale = interpolate(s, [0, 1], [big ? 1.45 : 1.18, 1]);
          const color = w.tone === 'y' ? th.captionEmphasis : w.tone === 'r' ? th.captionRed : '#FFFFFF';
          return (
            <span
              key={i}
              style={{
                display: 'inline-block',
                transform: `scale(${scale})`,
                color,
                fontSize: big ? 58 : 50,
                fontWeight: 900,
                lineHeight: 1.2,
                margin: '0 2px',
                ...STROKE(big ? 7 : 6, '#000000'),
              }}
            >
              {w.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};

/* ============ 左侧 iPhone 手机实机画框 ============ */
const PhoneShowcase: React.FC<{
  videoSrc?: string;
  imageSrc?: string;
  badge?: string;
  duration: number;
  loop?: boolean;
  playbackRate?: number;
  startFromSec?: number;
}> = ({ videoSrc, imageSrc, badge, duration, loop = true, playbackRate = 1, startFromSec = 0 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const floatY = Math.sin(frame / 28) * 6;
  const imgScale = interpolate(frame, [0, Math.max(30, duration)], [1.0, 1.07], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <div
      style={{
        width: 400,
        height: 780,
        borderRadius: 48,
        padding: 12,
        background: 'linear-gradient(145deg, #2B3040 0%, #11131A 55%, #262A38 100%)',
        border: `3px solid ${th.accent}`,
        boxShadow: `0 28px 70px rgba(0,0,0,0.8), 0 0 42px ${th.accentGlow}`,
        transform: `translateY(${floatY}px)`,
        position: 'relative',
        flexShrink: 0,
      }}
    >
      {/* 灵动岛 */}
      <div
        style={{
          position: 'absolute',
          top: 22,
          left: '50%',
          transform: 'translateX(-50%)',
          width: 108,
          height: 24,
          borderRadius: 999,
          background: '#090A0D',
          zIndex: 10,
        }}
      />
      <div
        style={{
          width: '100%',
          height: '100%',
          borderRadius: 38,
          overflow: 'hidden',
          background: '#090A0E',
          position: 'relative',
        }}
      >
        {isReadyVideo(videoSrc) && videoSrc ? (
          loop ? (
            <Loop durationInFrames={Math.max(90, Math.round((6 / playbackRate) * fps))}>
              <OffthreadVideo
                src={resolveSrc(videoSrc)}
                muted
                playbackRate={playbackRate}
                startFrom={Math.round(startFromSec * fps)}
                style={{ width: '100%', height: '100%', objectFit: 'cover' }}
              />
            </Loop>
          ) : (
            <OffthreadVideo
              src={resolveSrc(videoSrc)}
              muted
              playbackRate={playbackRate}
              startFrom={Math.round(startFromSec * fps)}
              style={{ width: '100%', height: '100%', objectFit: 'cover' }}
            />
          )
        ) : imageSrc ? (
          <Img
            src={resolveSrc(imageSrc)}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              transform: `scale(${imgScale})`,
            }}
          />
        ) : null}

        {badge && (
          <div
            style={{
              position: 'absolute',
              bottom: 18,
              left: 16,
              right: 16,
              padding: '8px 14px',
              borderRadius: 14,
              background: 'rgba(10,12,18,0.84)',
              border: `2px solid ${th.accent}`,
              color: '#FFE600',
              fontSize: 22,
              fontWeight: 900,
              textAlign: 'center',
              fontFamily: FONT,
            }}
          >
            {badge}
          </div>
        )}
      </div>
    </div>
  );
};

/* ============ 右侧宽屏内容区 ============ */
const LandscapeRightPanel: React.FC<{ scene: SceneItem; accountName: string }> = ({ scene, accountName }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const v: SceneVisual = scene.visual;

  const lines = v.lines ?? [];
  const lineStarts = lines.map((l, i) => (i === 0 ? 0 : resolveCue(words, fps, l.at, 8 + i * 18)));
  const statStart = resolveCue(words, fps, v.stat?.at, 18);
  const newsStart = resolveCue(words, fps, v.newsCard?.at, 8);
  const explainStart = useCue(v.explain?.at, 20);
  const titleStart = useCue(v.titleAt, 2);

  const nodes = v.nodes ?? [];
  const nodeStarts = nodes.map((n, i) => resolveCue(words, fps, n.at, 10 + i * 24));
  const checklist = v.checklist ?? [];
  const checkStarts = checklist.map((c, i) => resolveCue(words, fps, c.at, 6 + i * 20));
  const qStart = resolveCue(words, fps, undefined, 24);

  return (
    <div
      style={{
        flex: 1,
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'center',
        gap: 24,
        fontFamily: FONT,
        minWidth: 0,
      }}
    >
      {/* Kicker + Title */}
      {(v.kicker || v.title) && (
        <div>
          {v.kicker && <Kicker text={v.kicker} start={0} />}
          {v.title && frame >= titleStart && (
            <Pop start={titleStart} from="left" style={{ marginTop: 14 }}>
              <div
                style={{
                  fontSize: 64,
                  fontWeight: 900,
                  lineHeight: 1.18,
                  color: '#FFFFFF',
                  ...STROKE(6, '#000000'),
                }}
              >
                {v.title}
              </div>
            </Pop>
          )}
        </div>
      )}

      {/* 大字冲击行 (hook / video lines) */}
      {lines.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {lines.map((l, i) => {
            const st = lineStarts[i];
            const isRed = l.tone === 'red';
            const isYellow = l.tone === 'yellow';
            return (
              <React.Fragment key={i}>
                <Slam start={st} style={{ textAlign: 'left' }}>
                  {isRed ? (
                    <span
                      style={{
                        display: 'inline-block',
                        padding: '10px 28px',
                        borderRadius: 18,
                        background: 'linear-gradient(135deg, #DC2626 0%, #991B1B 100%)',
                        border: '3px solid rgba(254,226,226,0.8)',
                        color: '#FFFFFF',
                        fontSize: 62,
                        fontWeight: 900,
                        lineHeight: 1.15,
                        boxShadow: '0 14px 36px rgba(220,38,38,0.45)',
                      }}
                    >
                      {l.text}
                    </span>
                  ) : (
                    <span
                      style={{
                        fontFamily: th.serifTitle ? SERIF_FONT : FONT,
                        fontSize: isYellow ? 86 : 68,
                        fontWeight: 900,
                        lineHeight: 1.15,
                        color: toneColor(l.tone ?? 'white', th),
                        ...STROKE(isYellow ? 10 : 7, '#000000'),
                        textShadow: isYellow ? '0 10px 30px rgba(255,214,0,0.4)' : '0 8px 20px rgba(0,0,0,0.85)',
                      }}
                    >
                      {l.text}
                    </span>
                  )}
                </Slam>
                <Sfx kind="hit" at={st} volume={0.55} />
              </React.Fragment>
            );
          })}
        </div>
      )}

      {/* 巨型数字卡 */}
      {v.stat && frame >= statStart && (
        <Pop start={statStart} from="left">
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'baseline',
              gap: 24,
              background: th.accent,
              color: th.accentText,
              padding: '16px 40px',
              borderRadius: th.radius,
              boxShadow: `0 18px 48px ${th.accentGlow}`,
              position: 'relative',
              overflow: 'hidden',
            }}
          >
            <CountUp
              start={statStart}
              value={v.stat.value}
              decimals={v.stat.decimals}
              prefix={v.stat.prefix}
              suffix={v.stat.suffix}
              style={{ fontSize: 108, fontWeight: 900, lineHeight: 1 }}
            />
            <span style={{ fontSize: 38, fontWeight: 900 }}>{v.stat.label}</span>
            <LightSweep start={statStart + 8} every={60} />
          </div>
          <Sfx kind="hit" at={statStart} volume={0.6} />
        </Pop>
      )}

      {/* 新闻速报 / 实锤卡片 */}
      {v.newsCard && frame >= newsStart && (
        <Pop start={newsStart} from="up">
          <div
            style={{
              background: 'rgba(14, 18, 28, 0.9)',
              border: `3px solid ${th.accent}`,
              borderRadius: 24,
              padding: '24px 32px',
              boxShadow: '0 20px 50px rgba(0,0,0,0.65)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
              <span style={{ color: th.accent, fontSize: 24, fontWeight: 900, fontFamily: MONO }}>
                ● {v.newsCard.source}
              </span>
              {v.newsCard.status && (
                <span
                  style={{
                    background: '#10B981',
                    color: '#052E16',
                    padding: '5px 16px',
                    borderRadius: 999,
                    fontSize: 22,
                    fontWeight: 900,
                  }}
                >
                  {v.newsCard.status}
                </span>
              )}
            </div>
            <div style={{ color: '#FFFFFF', fontSize: 42, fontWeight: 900, lineHeight: 1.3 }}>
              {v.newsCard.headline}
            </div>
            {v.newsCard.subline && (
              <div style={{ color: '#CBD5E1', fontSize: 28, fontWeight: 700, marginTop: 10, lineHeight: 1.4 }}>
                {v.newsCard.subline}
              </div>
            )}
          </div>
          <Sfx kind="pop" at={newsStart} volume={0.45} />
        </Pop>
      )}

      {/* 流程步骤节点 (flow) */}
      {nodes.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {nodes.map((n, i) => {
            const st = nodeStarts[i];
            if (frame < st) return null;
            return (
              <Pop key={i} start={st} from="right">
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 22,
                    background: th.card,
                    border: `3px solid ${i === nodes.length - 1 ? th.accent : th.cardBorder}`,
                    borderRadius: 20,
                    padding: '18px 26px',
                    boxShadow: i === nodes.length - 1 ? `0 12px 36px ${th.accentGlow}` : th.cardShadow,
                  }}
                >
                  <span style={{ fontSize: 48 }}>{n.icon}</span>
                  <div>
                    <div style={{ color: '#FFFFFF', fontSize: 36, fontWeight: 900 }}>{n.title}</div>
                    {n.desc && <div style={{ color: th.muted, fontSize: 26, fontWeight: 700, marginTop: 4 }}>{n.desc}</div>}
                  </div>
                </div>
                <Sfx kind="pop" at={st} volume={0.4} />
              </Pop>
            );
          })}
        </div>
      )}

      {/* 总结清单 & 关注条 (outro) */}
      {checklist.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {checklist.map((c, i) => {
            const st = checkStarts[i];
            if (frame < st) return null;
            return (
              <Pop key={i} start={st} from="left">
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 16,
                    background: th.card,
                    borderLeft: `10px solid ${th.accent}`,
                    borderRadius: 16,
                    padding: '16px 24px',
                    color: '#FFFFFF',
                    fontSize: 34,
                    fontWeight: 900,
                  }}
                >
                  <span style={{ color: th.accent }}>✓</span>
                  <span>{c.text}</span>
                </div>
                <Sfx kind="pop" at={st} volume={0.4} />
              </Pop>
            );
          })}
        </div>
      )}

      {scene.type === 'outro' && v.question && frame >= qStart && (
        <Pop start={qStart} from="up">
          <div
            style={{
              background: th.cardActive,
              border: `3px solid ${th.accent}`,
              borderRadius: 20,
              padding: '20px 28px',
              color: '#FFE600',
              fontSize: 36,
              fontWeight: 900,
              lineHeight: 1.35,
            }}
          >
            💬 {v.question}
          </div>
          <div
            style={{
              marginTop: 16,
              display: 'inline-flex',
              alignItems: 'center',
              gap: 18,
              background: th.accent,
              color: th.accentText,
              borderRadius: 999,
              padding: '10px 26px 10px 12px',
              fontSize: 30,
              fontWeight: 900,
            }}
          >
            <Img
              src={staticFile('brand/logo.jpg')}
              style={{ width: 52, height: 52, borderRadius: '50%', objectFit: 'cover' }}
            />
            <span>{v.cta ?? `关注@${accountName} 每天看懂一个AI真相`}</span>
          </div>
        </Pop>
      )}

      {/* 底部解释条 */}
      {v.explain && frame >= explainStart && (
        <Pop start={explainStart} from="up">
          <div
            style={{
              background: 'rgba(16, 20, 30, 0.88)',
              borderLeft: `12px solid ${th.accent}`,
              borderRadius: 18,
              padding: '18px 26px',
              color: '#FFFFFF',
              fontSize: 34,
              fontWeight: 900,
              lineHeight: 1.35,
            }}
          >
            {v.explain.text}
          </div>
          <Sfx kind="ding" at={explainStart} volume={0.45} />
        </Pop>
      )}
    </div>
  );
};

/* ============ 单镜横屏容器 ============ */
const LandscapeSceneView: React.FC<{
  scene: SceneItem;
  idx: number;
  accountName: string;
  duration: number;
  fallbackMediaSrc?: string;
}> = ({ scene, idx, accountName, duration, fallbackMediaSrc }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const v = scene.visual;

  const videoSrc = isReadyVideo(v.video?.src) ? v.video?.src : undefined;
  const imageSrc =
    v.media?.src ?? v.video?.fallbackImage ?? v.bgImage ?? fallbackMediaSrc;
  const badge = v.video?.badge ?? v.media?.badge ?? v.kicker;

  const engage = v.engagePrompt;
  const engageStart = engage ? resolveCue(scene.words ?? [], fps, engage.at, 12) : -1;
  const engagePop =
    engage && frame >= engageStart
      ? spring({ frame: frame - engageStart, fps, config: { damping: 12, stiffness: 220, mass: 0.6 } })
      : 0;
  const engageTone = engage?.tone ?? 'yellow';
  const engageBg = engageTone === 'red' ? th.red : engageTone === 'cyan' ? th.cyan : '#FFE600';
  const engageColor = engageTone === 'red' ? '#FFFFFF' : '#111111';

  return (
    <SceneCtx.Provider value={{ words: scene.words ?? [], duration }}>
      <AbsoluteFill>
        <Backdrop seed={`ls${idx}`} />
        {/* 柔和右侧径向聚光 */}
        <AbsoluteFill
          style={{
            background:
              'radial-gradient(circle at 22% 50%, rgba(255,230,0,0.14) 0%, rgba(10,12,18,0.45) 50%, rgba(8,10,14,0.85) 100%)',
          }}
        />
        {/* 主双栏舞台 */}
        <div
          style={{
            position: 'absolute',
            top: 112,
            bottom: 146,
            left: 72,
            right: 72,
            display: 'flex',
            alignItems: 'center',
            gap: 68,
          }}
        >
          <PhoneShowcase
            videoSrc={videoSrc}
            imageSrc={imageSrc}
            badge={badge}
            duration={duration}
            loop={v.video?.loop ?? true}
            playbackRate={v.video?.playbackRate ?? 1}
            startFromSec={v.video?.startFromSec ?? 0}
          />
          <LandscapeRightPanel scene={scene} accountName={accountName} />
        </div>

        {/* 互动胶囊（右上悬浮） */}
        {engage && frame >= engageStart && (
          <div
            style={{
              position: 'absolute',
              top: 118,
              right: 72,
              zIndex: 65,
              transform: `translateY(${(1 - engagePop) * 20}px) scale(${0.88 + engagePop * 0.12})`,
              opacity: Math.min(1, engagePop * 1.4),
            }}
          >
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 10,
                background: engageBg,
                color: engageColor,
                fontFamily: FONT,
                fontSize: 28,
                fontWeight: 900,
                padding: '10px 24px',
                borderRadius: 999,
                border: '3px solid rgba(0,0,0,0.85)',
                boxShadow: '0 10px 24px rgba(0,0,0,0.5)',
              }}
            >
              <span>{engage.icon ?? '💬'}</span>
              <span>{engage.text}</span>
            </div>
          </div>
        )}
        {engage && <Sfx kind="pop" at={engageStart} volume={0.48} />}
        {idx === 0 && <Flash at={0} len={8} />}
      </AbsoluteFill>
    </SceneCtx.Provider>
  );
};

/* ============ 16:9 横屏主视频 ============ */
export const KepuVideoLandscape: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const frame = useCurrentFrame();
  const scenes = episode.scenes ?? [];
  const accountName = episode.accountName ?? 'AI风向标';
  const accountTag = episode.accountTag ?? 'AI TRENDS';
  const theme = getTheme(episode.theme);

  const fallbackMediaSrc =
    scenes.find((s) => s.visual?.media?.src)?.visual?.media?.src ??
    scenes.find((s) => s.visual?.video?.fallbackImage)?.visual?.video?.fallbackImage ??
    scenes.find((s) => s.visual?.bgImage)?.visual?.bgImage;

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
                    <LandscapeSceneView
                      scene={scene}
                      idx={i}
                      accountName={accountName}
                      duration={d}
                      fallbackMediaSrc={fallbackMediaSrc}
                    />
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

          <LandscapeHud
            accountName={accountName}
            accountTag={accountTag}
            chapters={scenes.map((s) => s.id)}
            activeIndex={activeIdx}
            progress={progress}
          />

          {scenes.map((scene, i) => (
            <Sequence key={scene.id} from={starts[i]} durationInFrames={scene.durationInFrames ?? 150}>
              {scene.audioFile && <Audio src={staticFile(scene.audioFile)} />}
              <LandscapeCaptions
                words={scene.words ?? []}
                emphasis={scene.visual.emphasis}
                redWords={scene.visual.redWords}
              />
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

/* ============ 16:9 横屏抖音震惊体封面 ============ */
export const KepuCoverLandscape: React.FC<{ episode: EpisodeScript }> = ({ episode }) => {
  const rawLines = (episode.coverTitle?.length ? episode.coverTitle : [episode.title])
    .map((s) => s.trim())
    .filter(Boolean)
    .slice(0, 2);
  const lines = rawLines.length > 0 ? rawLines : [episode.title];
  const theme = getTheme(episode.theme);

  const coverImgSrc =
    episode.scenes?.find((s) => s.visual?.video?.fallbackImage)?.visual?.video?.fallbackImage ??
    episode.scenes?.find((s) => s.visual?.media?.src)?.visual?.media?.src ??
    episode.scenes?.find((s) => s.visual?.bgImage)?.visual?.bgImage;
  const rawKicker = episode.scenes?.[0]?.visual?.kicker?.trim() ?? '';
  const shortKicker = rawKicker.length > 0 && rawKicker.length <= 6 ? rawKicker : '全网首发';

  return (
    <ThemeCtx.Provider value={theme}>
      <AbsoluteFill
        style={{
          backgroundColor: '#090A0E',
          fontFamily: FONT,
          overflow: 'hidden',
        }}
      >
        {/* 暗角科技底 */}
        <AbsoluteFill
          style={{
            background:
              'radial-gradient(circle at 26% 52%, rgba(255,230,0,0.28) 0%, rgba(255,36,66,0.14) 38%, #090A0E 78%)',
          }}
        />
        {coverImgSrc && (
          <Img
            src={resolveSrc(coverImgSrc)}
            style={{
              position: 'absolute',
              inset: 0,
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              opacity: 0.22,
              filter: 'blur(18px) saturate(1.2)',
            }}
          />
        )}

        {/* 左侧倾斜手机实拍卡片 */}
        <div
          style={{
            position: 'absolute',
            left: 110,
            top: 90,
            width: 440,
            height: 900,
            borderRadius: 52,
            padding: 12,
            background: '#161924',
            border: '5px solid #FFE600',
            boxShadow: '0 32px 80px rgba(0,0,0,0.85), 0 0 50px rgba(255,230,0,0.35)',
            transform: 'rotate(-4deg)',
            overflow: 'hidden',
          }}
        >
          {coverImgSrc && (
            <Img
              src={resolveSrc(coverImgSrc)}
              style={{ width: '100%', height: '100%', objectFit: 'cover', borderRadius: 40 }}
            />
          )}
        </div>

        {/* 右侧暴烈明黄 + 纯白震惊体大字 */}
        <div
          style={{
            position: 'absolute',
            left: 620,
            right: 80,
            top: 0,
            bottom: 0,
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'center',
            alignItems: 'flex-start',
            gap: 28,
          }}
        >
          {/* 顶部品牌 + 红底爆点角标 */}
          <div style={{ display: 'flex', alignItems: 'center', gap: 22 }}>
            <div
              style={{
                background: '#FF2442',
                color: '#FFFFFF',
                fontSize: 44,
                fontWeight: 900,
                padding: '10px 32px',
                borderRadius: 12,
                transform: 'skewX(-8deg)',
                letterSpacing: 3,
                border: '3px solid #FFFFFF',
                boxShadow: '0 10px 28px rgba(255,36,66,0.55)',
              }}
            >
              <span style={{ display: 'inline-block', transform: 'skewX(8deg)' }}>{shortKicker}</span>
            </div>
            <div
              style={{
                display: 'inline-flex',
                alignItems: 'center',
                gap: 12,
                padding: '8px 22px 8px 10px',
                borderRadius: 999,
                background: 'rgba(0,0,0,0.6)',
                border: '2px solid rgba(255,230,0,0.55)',
              }}
            >
              <Img
                src={staticFile('brand/logo.jpg')}
                style={{ width: 46, height: 46, borderRadius: '50%', objectFit: 'cover' }}
              />
              <span style={{ color: '#FFFFFF', fontSize: 30, fontWeight: 900 }}>
                {episode.accountName ?? 'AI风向标'}
              </span>
            </div>
          </div>

          {lines.map((l, i) => {
            const isHero = lines.length === 1 || i === 1;
            return (
              <div
                key={i}
                style={{
                  fontSize: isHero ? 168 : 142,
                  fontWeight: 900,
                  lineHeight: 1.06,
                  color: isHero ? '#FFE600' : '#FFFFFF',
                  letterSpacing: 2,
                  transform: isHero ? 'rotate(-1.8deg)' : 'none',
                  ...STROKE(isHero ? 18 : 15, '#000000'),
                  textShadow: isHero
                    ? '0 18px 42px rgba(0,0,0,0.95), 0 0 46px rgba(255,230,0,0.45)'
                    : '0 14px 36px rgba(0,0,0,0.95)',
                }}
              >
                {l}
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    </ThemeCtx.Provider>
  );
};
