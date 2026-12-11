import React, { useContext } from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { CollageItem, SceneVisual } from '../types';
import { FONT, MONO, SERIF_FONT, useTheme } from './Theme';
import { Pop, SceneCtx, resolveCue } from './fx';
import { Sfx } from './Sfx';

const PALETTES = {
  yellow: {
    paper: '#F6D536',
    paperAlt: '#EBC623',
    ink: '#111111',
    cardBg: '#FFFDF5',
    cardBorder: '#111111',
    accent: '#E11D48',
    highlight: '#FFE600',
    tape: 'rgba(255, 255, 255, 0.58)',
    dotColor: 'rgba(17, 17, 17, 0.12)',
  },
  cream: {
    paper: '#F4EFE4',
    paperAlt: '#E8E0CF',
    ink: '#141413',
    cardBg: '#FFFFFF',
    cardBorder: '#141413',
    accent: '#D97706',
    highlight: '#FDE047',
    tape: 'rgba(250, 204, 21, 0.45)',
    dotColor: 'rgba(20, 20, 19, 0.09)',
  },
  dark: {
    paper: '#141418',
    paperAlt: '#1E1E24',
    ink: '#F8FAFC',
    cardBg: '#1C1D24',
    cardBorder: '#FFE600',
    accent: '#FFE600',
    highlight: '#FFE600',
    tape: 'rgba(255, 230, 0, 0.35)',
    dotColor: 'rgba(255, 230, 0, 0.10)',
  },
} as const;

const ClippingCard: React.FC<{
  item: CollageItem;
  start: number;
  idx: number;
  paletteKey: keyof typeof PALETTES;
  compact: boolean;
}> = ({ item, start, idx, paletteKey, compact }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pal = PALETTES[paletteKey];
  const isDark = paletteKey === 'dark';

  if (frame < start) return null;

  const enter = spring({
    frame: Math.max(0, frame - start),
    fps,
    config: { damping: 12, stiffness: 210, mass: 0.7 },
  });

  // 4fps 定格拼贴微抖动，增强真实杂志剪报手感
  const step = Math.floor(frame / 8);
  const baseTilt = idx % 2 === 0 ? -1.4 : 1.3;
  const microTilt = baseTilt + Math.sin(step * 1.9 + idx) * 0.35;
  const translateY = interpolate(enter, [0, 1], [64, 0]);
  const scale = interpolate(enter, [0, 1], [0.88, 1]);
  const markerW = interpolate(frame - start, [6, 20], [0, 100], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  const hasImg = Boolean(item.src);
  const imgSrc = item.src ? (/^https?:\/\//i.test(item.src) ? item.src : staticFile(item.src)) : '';

  return (
    <div
      style={{
        position: 'relative',
        background: pal.cardBg,
        border: `4px solid ${pal.cardBorder}`,
        borderRadius: 6,
        padding: compact ? '18px 22px' : '22px 26px',
        boxShadow: isDark ? '8px 10px 0px rgba(255,230,0,0.28)' : '9px 11px 0px rgba(17,17,17,0.92)',
        transform: `translateY(${translateY}px) scale(${scale}) rotate(${microTilt}deg)`,
        opacity: enter,
        display: 'flex',
        flexDirection: hasImg ? 'row' : 'column',
        alignItems: hasImg ? 'center' : 'stretch',
        gap: hasImg ? 22 : 10,
      }}
    >
      {/* 顶部半透明胶带装饰 */}
      <div
        style={{
          position: 'absolute',
          top: -15,
          left: idx % 2 === 0 ? '36%' : '48%',
          width: 118,
          height: 28,
          background: pal.tape,
          border: '1.5px solid rgba(0,0,0,0.14)',
          transform: `rotate(${idx % 2 === 0 ? -3 : 4}deg)`,
          pointerEvents: 'none',
        }}
      />

      {hasImg && (
        <div
          style={{
            width: compact ? 220 : 280,
            height: compact ? 168 : 236,
            flexShrink: 0,
            border: `3px solid ${pal.cardBorder}`,
            overflow: 'hidden',
            background: '#0F172A',
          }}
        >
          <Img
            src={imgSrc}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              objectPosition: 'center 20%',
              filter: 'contrast(1.08) saturate(1.06)',
            }}
          />
        </div>
      )}

      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 8 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
          {item.tag && (
            <span
              style={{
                background: isDark ? pal.accent : pal.ink,
                color: isDark ? '#111111' : '#FFE600',
                fontFamily: MONO,
                fontSize: compact ? 24 : 28,
                fontWeight: 900,
                padding: compact ? '4px 14px' : '6px 16px',
                letterSpacing: 1,
              }}
            >
              {item.tag}
            </span>
          )}
          {item.stat && (
            <span
              style={{
                color: pal.accent,
                fontFamily: MONO,
                fontSize: compact ? 42 : 52,
                fontWeight: 900,
                lineHeight: 1,
                marginLeft: 'auto',
              }}
            >
              {item.stat}
            </span>
          )}
        </div>

        {/* 带荧光笔动态刷色的高亮标题 */}
        <div style={{ position: 'relative', display: 'inline-block', alignSelf: 'flex-start' }}>
          <span
            style={{
              position: 'absolute',
              left: -4,
              bottom: 2,
              height: '44%',
              width: `${markerW}%`,
              background: isDark ? 'rgba(255, 230, 0, 0.25)' : pal.highlight,
              zIndex: 0,
            }}
          />
          <span
            style={{
              position: 'relative',
              zIndex: 1,
              color: pal.ink,
              fontFamily: FONT,
              fontSize: compact ? 42 : 50,
              fontWeight: 900,
              lineHeight: 1.22,
            }}
          >
            {item.title}
          </span>
        </div>

        {item.text && (
          <div
            style={{
              color: isDark ? '#CBD5E1' : '#334155',
              fontFamily: FONT,
              fontSize: compact ? 28 : 32,
              fontWeight: 700,
              lineHeight: 1.38,
            }}
          >
            {item.text}
          </div>
        )}
      </div>

      <Sfx kind={idx === 0 ? 'whoosh' : 'pop'} at={start} volume={0.45} />
    </div>
  );
};

/**
 * 商业杂志风报纸拼贴 B-roll 分镜（参考 gbro-collage-broll）
 * 特点：黄底网点报纸质感 + 头版大字报头 + 胶带剪报拼贴卡 + 红色倾斜印章 + 4fps 定格微抖动
 * 极适合视频号商业反转/社会实验/健康科普，以及抖音第 2 镜新闻实证与背景交代
 */
export const CollageScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const cfg = v.collage;
  if (!cfg || !cfg.items || cfg.items.length === 0) return null;

  const paletteKey = cfg.palette ?? 'yellow';
  const pal = PALETTES[paletteKey];
  const isDark = paletteKey === 'dark';

  // 首帧即出画面：报头、头版大标题与第 1 张剪报第 0 帧立刻可见，绝不黑屏
  const itemStarts = cfg.items.map((it, i) =>
    i === 0 ? 0 : resolveCue(words, fps, it.at, 36 + (i - 1) * 38)
  );
  const lastItemStart = itemStarts[itemStarts.length - 1] ?? 36;
  const stampStart = resolveCue(words, fps, cfg.stamp?.at, lastItemStart + 10);
  const summaryStart = resolveCue(words, fps, cfg.summary?.at, lastItemStart + 18);

  const stampPop = spring({
    frame: Math.max(0, frame - stampStart),
    fps,
    config: { damping: 10, stiffness: 260, mass: 0.6 },
  });

  const compact = cfg.items.length >= 3;
  const { width, height } = useVideoConfig();
  const isLandscape = width > height;

  return (
    <div
      style={{
        position: 'absolute',
        top: isLandscape ? 105 : 222,
        left: isLandscape ? 110 : 48,
        right: isLandscape ? 110 : 48,
        height: isLandscape ? 785 : 1065,
        borderRadius: 24,
        background: pal.paper,
        border: `5px solid ${pal.cardBorder}`,
        boxShadow: isDark ? `0 24px 60px rgba(0,0,0,0.7), 0 0 36px ${th.accentGlow}` : '0 24px 60px rgba(0,0,0,0.58)',
        overflow: 'hidden',
        padding: isLandscape ? '18px 28px 16px' : '26px 28px 24px',
        display: 'flex',
        flexDirection: 'column',
        fontFamily: FONT,
      }}
    >
      {/* 报纸半调网点纹理层 */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          backgroundImage: `radial-gradient(${pal.dotColor} 2px, transparent 2px)`,
          backgroundSize: '18px 18px',
          pointerEvents: 'none',
        }}
      />

      {/* 顶部报纸报头栏 */}
      <div
        style={{
          position: 'relative',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          borderBottom: `5px double ${pal.ink}`,
          paddingBottom: 12,
          marginBottom: 16,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <span
            style={{
              background: isDark ? pal.accent : pal.ink,
              color: isDark ? '#111111' : '#FFE600',
              fontFamily: FONT,
              fontWeight: 900,
              fontSize: 28,
              padding: '6px 18px',
              letterSpacing: 1.5,
              boxShadow: isDark ? 'none' : '4px 4px 0px rgba(17,17,17,0.28)',
            }}
          >
            {v.kicker ?? cfg.masthead ?? 'AI风向标 · 深度特刊'}
          </span>
        </div>
        <span
          style={{
            color: pal.ink,
            fontFamily: MONO,
            fontSize: 22,
            fontWeight: 900,
            letterSpacing: 1,
            opacity: 0.85,
          }}
        >
          {cfg.issue ?? 'SPECIAL REPORT'}
        </span>
      </div>

      {/* 头版主标题（第 0 帧立刻可见） */}
      <div style={{ position: 'relative', marginBottom: 18 }}>
        <div
          style={{
            fontFamily: SERIF_FONT,
            fontSize: (cfg.headline ?? '').length > 14 ? 50 : 58,
            fontWeight: 900,
            lineHeight: 1.18,
            color: pal.ink,
            letterSpacing: 1,
          }}
        >
          {cfg.headline ?? ''}
        </div>
        {cfg.subhead && (
          <div
            style={{
              marginTop: 8,
              fontSize: 28,
              fontWeight: 800,
              color: isDark ? '#CBD5E1' : '#262626',
              borderLeft: `6px solid ${pal.accent}`,
              paddingLeft: 14,
            }}
          >
            {cfg.subhead}
          </div>
        )}
      </div>

      {/* 剪报拼贴卡片区 */}
      <div
        style={{
          position: 'relative',
          flex: 1,
          display: 'flex',
          flexDirection: isLandscape ? 'row' : 'column',
          alignItems: isLandscape ? 'stretch' : 'stretch',
          justifyContent: 'center',
          gap: compact ? 20 : 26,
        }}
      >
        {cfg.items.map((item, i) => (
          <div key={i} style={isLandscape ? { flex: 1, display: 'flex', flexDirection: 'column', justifyContent: 'center' } : undefined}>
            <ClippingCard
              item={item}
              start={itemStarts[i]}
              idx={i}
              paletteKey={paletteKey}
              compact={compact || isLandscape}
            />
          </div>
        ))}
      </div>

      {/* 底部杂志结论条 */}
      {cfg.summary && frame >= summaryStart && (
        <Pop start={summaryStart} from="up" style={{ position: 'relative', marginTop: isLandscape ? 12 : 18 }}>
          <div
            style={{
              background: isDark ? '#FFE600' : '#111111',
              color: isDark ? '#111111' : '#FFE600',
              padding: isLandscape ? '12px 24px' : '18px 26px',
              borderRadius: 8,
              fontSize: isLandscape ? 30 : 38,
              fontWeight: 900,
              lineHeight: 1.3,
              boxShadow: '0 10px 24px rgba(0,0,0,0.35)',
            }}
          >
            ▸ {cfg.summary.text}
          </div>
          <Sfx kind="ding" at={summaryStart} volume={0.5} />
        </Pop>
      )}

      {/* 红色倾斜编辑部印章 */}
      {cfg.stamp && frame >= stampStart && (
        <div
          style={{
            position: 'absolute',
            top: 94,
            right: 26,
            transform: `rotate(-12deg) scale(${interpolate(stampPop, [0, 1], [2.4, 1])})`,
            opacity: stampPop,
            border: `6px solid ${pal.accent}`,
            color: pal.accent,
            background: isDark ? 'rgba(20, 20, 24, 0.88)' : 'rgba(255, 253, 245, 0.92)',
            padding: '8px 20px',
            borderRadius: 10,
            fontSize: 34,
            fontWeight: 900,
            letterSpacing: 3,
            boxShadow: '0 8px 24px rgba(0,0,0,0.22)',
            pointerEvents: 'none',
          }}
        >
          {cfg.stamp.text}
          <Sfx kind="hit" at={stampStart} volume={0.55} />
        </div>
      )}
    </div>
  );
};
