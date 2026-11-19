import React from 'react';
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from 'remotion';
import { noise2D } from '@remotion/noise';
import { C, FONT } from './Theme';

/** 深黑底 + 噪声漂浮粒子 + 透视网格 + 暗角 + 胶片颗粒 */
export const Backdrop: React.FC<{ seed?: string }> = ({ seed = 'kepu' }) => {
  const frame = useCurrentFrame();
  const particles = new Array(38).fill(0).map((_, i) => {
    const bx = noise2D(seed + 'x', i * 0.37, 0) * 0.5 + 0.5;
    const by = noise2D(seed + 'y', 0, i * 0.41) * 0.5 + 0.5;
    const dx = noise2D(seed + 'dx', i, frame / 160) * 60;
    const dy = ((frame * (0.4 + (i % 5) * 0.15)) % 2100) - 100;
    const size = 2 + (i % 4) * 1.6;
    const yellow = i % 6 === 0;
    return {
      left: bx * 1080 + dx,
      top: (by * 1920 - dy + 2100) % 2100 - 100,
      size,
      color: yellow ? C.yellow : '#ffffff',
      op: yellow ? 0.55 : 0.18 + (i % 3) * 0.08,
    };
  });
  const gridShift = (frame * 1.2) % 90;

  return (
    <AbsoluteFill style={{ backgroundColor: C.bg, overflow: 'hidden' }}>
      {/* 顶部黄色光晕 */}
      <div
        style={{
          position: 'absolute',
          top: -420,
          left: 140 + Math.sin(frame / 50) * 60,
          width: 800,
          height: 800,
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(255,230,0,0.13) 0%, rgba(0,0,0,0) 65%)',
        }}
      />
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
          backgroundImage:
            'linear-gradient(rgba(255,230,0,0.16) 2px, transparent 2px), linear-gradient(90deg, rgba(255,230,0,0.16) 2px, transparent 2px)',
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
            boxShadow: p.color === C.yellow ? `0 0 10px ${C.yellow}` : 'none',
          }}
        />
      ))}
      {/* 暗角 */}
      <AbsoluteFill
        style={{ background: 'radial-gradient(ellipse at center, rgba(0,0,0,0) 45%, rgba(0,0,0,0.75) 100%)' }}
      />
    </AbsoluteFill>
  );
};

/** 顶部品牌条 + 章节进度 */
export const BrandHud: React.FC<{
  accountName: string;
  accountTag: string;
  chapters: string[];
  activeIndex: number;
  progress: number; // 0~1 全片进度
}> = ({ accountName, accountTag, chapters, activeIndex, progress }) => {
  return (
    <div style={{ position: 'absolute', top: 96, left: 48, right: 48, zIndex: 50, fontFamily: FONT }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
          <div
            style={{
              width: 64,
              height: 64,
              borderRadius: '50%',
              overflow: 'hidden',
              border: `3px solid ${C.cyan}`,
              boxShadow: `0 0 18px rgba(0,229,199,0.5)`,
            }}
          >
            <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
          </div>
          <div>
            <div style={{ color: '#fff', fontSize: 32, fontWeight: 900, lineHeight: 1.1 }}>{accountName}</div>
            <div style={{ color: C.cyan, fontSize: 18, fontWeight: 700, letterSpacing: 3 }}>{accountTag}</div>
          </div>
        </div>
        <div
          style={{
            color: '#000',
            background: C.yellow,
            fontWeight: 900,
            fontSize: 24,
            padding: '6px 16px',
            borderRadius: 8,
          }}
        >
          {String(activeIndex + 1).padStart(2, '0')} / {String(chapters.length).padStart(2, '0')}
        </div>
      </div>
      {/* 分段进度条 */}
      <div style={{ display: 'flex', gap: 8, marginTop: 18 }}>
        {chapters.map((_, i) => {
          const segStart = i / chapters.length;
          const segEnd = (i + 1) / chapters.length;
          const fill = Math.max(0, Math.min(1, (progress - segStart) / (segEnd - segStart)));
          return (
            <div key={i} style={{ flex: 1, height: 7, borderRadius: 4, background: 'rgba(255,255,255,0.14)', overflow: 'hidden' }}>
              <div style={{ width: `${fill * 100}%`, height: '100%', background: C.yellow }} />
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
