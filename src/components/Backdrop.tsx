import React from 'react';
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from 'remotion';
import { noise2D } from '@remotion/noise';
import { EpisodeScript } from '../types';
import { FONT, useTheme } from './Theme';

/** 多主题动态背景：按 theme 呈现 5 种迥异视觉气质 */
export const Backdrop: React.FC<{ seed?: string }> = ({ seed = 'kepu' }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const gridShift = (frame * 1.2) % 90;

  // 1. Apple 极简银白发布会风：柔和 Apple Intelligence 流光球 + 极简浅灰白
  if (th.id === 'apple') {
    const x1 = 120 + Math.sin(frame / 45) * 90;
    const y1 = 180 + Math.cos(frame / 55) * 70;
    const x2 = 620 + Math.cos(frame / 40) * 100;
    const y2 = 1280 + Math.sin(frame / 50) * 80;
    return (
      <AbsoluteFill style={{ backgroundColor: th.bg, overflow: 'hidden' }}>
        <div
          style={{
            position: 'absolute',
            left: x1 - 300,
            top: y1 - 300,
            width: 820,
            height: 820,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(0,113,227,0.16) 0%, rgba(168,85,247,0.08) 45%, rgba(245,245,247,0) 72%)',
          }}
        />
        <div
          style={{
            position: 'absolute',
            left: x2 - 300,
            top: y2 - 300,
            width: 780,
            height: 780,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(236,72,153,0.12) 0%, rgba(56,189,248,0.10) 45%, rgba(245,245,247,0) 72%)',
          }}
        />
        <AbsoluteFill style={{ background: th.vignette }} />
      </AbsoluteFill>
    );
  }

  // 2. Claude 暖米人文书卷风：羊皮纸暖底 + 细微点阵 + 陶土暖光
  if (th.id === 'claude') {
    const ox = 160 + Math.sin(frame / 55) * 70;
    return (
      <AbsoluteFill style={{ backgroundColor: th.bg, overflow: 'hidden' }}>
        <div
          style={{
            position: 'absolute',
            top: -260,
            left: ox,
            width: 820,
            height: 820,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(217,119,87,0.16) 0%, rgba(244,239,230,0) 68%)',
          }}
        />
        <div
          style={{
            position: 'absolute',
            bottom: -240,
            right: -120,
            width: 720,
            height: 720,
            borderRadius: '50%',
            background: 'radial-gradient(circle, rgba(180,130,90,0.12) 0%, rgba(244,239,230,0) 68%)',
          }}
        />
        {/* 极简纸张点阵 */}
        <AbsoluteFill
          style={{
            backgroundImage: 'radial-gradient(rgba(25,25,24,0.09) 1.5px, transparent 1.5px)',
            backgroundSize: '42px 42px',
            backgroundPosition: `0 ${(frame * 0.35) % 42}px`,
          }}
        />
        <AbsoluteFill style={{ background: th.vignette }} />
      </AbsoluteFill>
    );
  }

  // 3. 深色系主题 (dark_yellow / financial / terminal)：动态粒子 + 特色网格 + 主题光晕
  const particles = new Array(34).fill(0).map((_, i) => {
    const bx = noise2D(seed + 'x', i * 0.37, 0) * 0.5 + 0.5;
    const by = noise2D(seed + 'y', 0, i * 0.41) * 0.5 + 0.5;
    const dx = noise2D(seed + 'dx', i, frame / 160) * 60;
    const dy = ((frame * (0.4 + (i % 5) * 0.15)) % 2100) - 100;
    const size = 2 + (i % 4) * 1.6;
    const accentDot = i % 5 === 0;
    return {
      left: bx * 1080 + dx,
      top: ((by * 1920 - dy + 2100) % 2100) - 100,
      size,
      color: accentDot ? th.accent : '#ffffff',
      op: accentDot ? 0.55 : 0.16 + (i % 3) * 0.07,
    };
  });

  return (
    <AbsoluteFill style={{ backgroundColor: th.bg, overflow: 'hidden' }}>
      {/* 顶部主题光晕 */}
      <div
        style={{
          position: 'absolute',
          top: -420,
          left: 140 + Math.sin(frame / 50) * 60,
          width: 820,
          height: 820,
          borderRadius: '50%',
          background: `radial-gradient(circle, ${th.accentGlow} 0%, rgba(0,0,0,0) 65%)`,
        }}
      />

      {/* financial 专属：背景微弱金融折线坐标网 */}
      {th.id === 'financial' && (
        <AbsoluteFill
          style={{
            backgroundImage:
              'linear-gradient(rgba(240,185,11,0.05) 1px, transparent 1px), linear-gradient(90deg, rgba(240,185,11,0.05) 1px, transparent 1px)',
            backgroundSize: '80px 80px',
          }}
        />
      )}

      {/* terminal 专属：细微 CRT 扫描线 */}
      {th.id === 'terminal' && (
        <AbsoluteFill
          style={{
            backgroundImage: 'repeating-linear-gradient(0deg, rgba(0,255,136,0.04) 0 2px, transparent 2px 6px)',
            pointerEvents: 'none',
          }}
        />
      )}

      {/* 底部透视网格地面 */}
      <div
        style={{
          position: 'absolute',
          left: -400,
          right: -400,
          bottom: -200,
          height: 900,
          transform: 'perspective(600px) rotateX(62deg)',
          transformOrigin: 'bottom',
          backgroundImage: `linear-gradient(${th.gridColor} 2px, transparent 2px), linear-gradient(90deg, ${th.gridColor} 2px, transparent 2px)`,
          backgroundSize: '90px 90px',
          backgroundPosition: `0 ${gridShift}px`,
          maskImage: 'linear-gradient(to top, rgba(0,0,0,0.9), rgba(0,0,0,0))',
          WebkitMaskImage: 'linear-gradient(to top, rgba(0,0,0,0.9), rgba(0,0,0,0))',
        }}
      />

      {particles.map((p, i) => (
        <div
          key={i}
          style={{
            position: 'absolute',
            left: p.left,
            top: p.top,
            width: p.size,
            height: p.size,
            borderRadius: '50%',
            background: p.color,
            opacity: p.op,
            boxShadow: p.color === th.accent ? `0 0 10px ${th.accent}` : 'none',
          }}
        />
      ))}
      <AbsoluteFill style={{ background: th.vignette }} />
    </AbsoluteFill>
  );
};

/** 顶部品牌条 + 章节进度（支持风格 C 固定栏目条：头像 + 栏目名 + 定位语 + 红色 EP 胶囊） */
export const BrandHud: React.FC<{
  accountName: string;
  accountTag: string;
  chapters: string[];
  activeIndex: number;
  progress: number;
  onDarkBg?: boolean;
  styleC?: EpisodeScript['styleC'];
  hideBrandLogo?: boolean;
}> = ({ accountName, accountTag, chapters, activeIndex, progress, onDarkBg = false, styleC, hideBrandLogo = false }) => {
  const th = useTheme();
  const nameColor = onDarkBg ? '#FFFFFF' : th.text;
  const tagColor = onDarkBg ? th.accent : th.isLight ? th.accent : th.cyan;

  if (styleC) {
    const avatarSrc = styleC.avatar ?? 'brand/logo.jpg';
    return (
      <div style={{ position: 'absolute', top: 88, left: 44, right: 44, zIndex: 50, fontFamily: FONT }}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            background: 'rgba(10, 14, 24, 0.88)',
            border: '2px solid rgba(255, 230, 0, 0.45)',
            borderRadius: 22,
            padding: '12px 20px',
            boxShadow: '0 12px 32px rgba(0, 0, 0, 0.55), 0 0 22px rgba(255, 230, 0, 0.14)',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, minWidth: 0 }}>
            <div
              style={{
                width: 62,
                height: 62,
                borderRadius: '50%',
                overflow: 'hidden',
                border: '3px solid #FFE600',
                boxShadow: '0 0 16px rgba(255, 230, 0, 0.4)',
                flexShrink: 0,
                background: '#06080E',
              }}
            >
              <Img src={staticFile(avatarSrc)} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            </div>
            <div style={{ minWidth: 0 }}>
              <div
                style={{
                  color: '#FFFFFF',
                  fontSize: 34,
                  fontWeight: 900,
                  lineHeight: 1.12,
                  letterSpacing: 1,
                  whiteSpace: 'nowrap',
                }}
              >
                {styleC.seriesName}
              </div>
              <div
                style={{
                  color: '#FFE600',
                  fontSize: 20,
                  fontWeight: 800,
                  letterSpacing: 1.2,
                  marginTop: 2,
                  whiteSpace: 'nowrap',
                }}
              >
                {styleC.tagline}
              </div>
            </div>
          </div>

          <div
            style={{
              flexShrink: 0,
              background: 'linear-gradient(135deg, #FF2E4C 0%, #E11D48 100%)',
              color: '#FFFFFF',
              fontWeight: 900,
              fontSize: 28,
              padding: '8px 22px',
              borderRadius: 999,
              border: '2px solid rgba(255, 255, 255, 0.35)',
              boxShadow: '0 6px 20px rgba(255, 46, 76, 0.5)',
              letterSpacing: 1.2,
              whiteSpace: 'nowrap',
            }}
          >
            {styleC.episodeBadge}
          </div>
        </div>

        {/* 分段进度条 */}
        <div style={{ display: 'flex', gap: 8, marginTop: 12, padding: '0 6px' }}>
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
                  background: 'rgba(255,255,255,0.14)',
                  overflow: 'hidden',
                }}
              >
                <div style={{ width: `${fill * 100}%`, height: '100%', background: '#FFE600' }} />
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  return (
    <div style={{ position: 'absolute', top: 96, left: 48, right: 48, zIndex: 50, fontFamily: FONT }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        {hideBrandLogo ? (
          <div />
        ) : (
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div
              style={{
                width: 64,
                height: 64,
                borderRadius: '50%',
                overflow: 'hidden',
                border: `3px solid ${th.isLight ? th.accent : th.cyan}`,
                boxShadow: `0 4px 16px ${th.accentGlow}`,
              }}
            >
              <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            </div>
            <div>
              <div
                style={{
                  color: nameColor,
                  fontSize: 32,
                  fontWeight: 900,
                  lineHeight: 1.1,
                  textShadow: onDarkBg ? '0 2px 10px rgba(0,0,0,0.65)' : 'none',
                }}
              >
                {accountName}
              </div>
              <div style={{ color: tagColor, fontSize: 18, fontWeight: 800, letterSpacing: 3 }}>{accountTag}</div>
            </div>
          </div>
        )}
        <div
          style={{
            color: th.accentText,
            background: th.accent,
            fontWeight: 900,
            fontSize: 24,
            padding: '6px 16px',
            borderRadius: th.isLight ? 999 : 8,
            boxShadow: th.isLight ? `0 4px 14px ${th.accentGlow}` : 'none',
          }}
        >
          {String(activeIndex + 1).padStart(2, '0')} / {String(chapters.length).padStart(2, '0')}
        </div>
      </div>
      {/* 分段进度条 */}
      <div style={{ display: 'flex', gap: 8, marginTop: 18 }}>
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
                height: 7,
                borderRadius: 4,
                background: th.isLight ? 'rgba(0,0,0,0.10)' : 'rgba(255,255,255,0.14)',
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

/** 转场白闪 */
export const Flash: React.FC<{ at?: number; len?: number; color?: string }> = ({ at = 0, len = 6, color = '#fff' }) => {
  const frame = useCurrentFrame();
  const op = interpolate(frame - at, [0, 1, len], [0, 0.55, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  if (op <= 0) return null;
  return <AbsoluteFill style={{ background: color, opacity: op, zIndex: 80, pointerEvents: 'none' }} />;
};
