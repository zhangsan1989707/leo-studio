import React, { useContext, useId } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { PsychBeat, PsychMetaphor, SceneVisual, Tone } from '../types';
import { FONT, SERIF_FONT, useTheme } from './Theme';
import { LottieBadge, SceneCtx, resolveCue, useGsapProgress } from './fx';

const SPRING_CFG = { damping: 16, stiffness: 120, mass: 0.9 };

const highlightSegment = (
  text: string,
  target: string | undefined,
  color: string,
  opts: { scale?: number; weight?: number; glow?: string } = {}
): React.ReactNode => {
  if (!target) return text;
  const idx = text.indexOf(target);
  if (idx < 0) return text;
  const before = text.slice(0, idx);
  const after = text.slice(idx + target.length);
  return (
    <>
      {before}
      <span
        style={{
          color,
          fontWeight: opts.weight ?? 900,
          display: 'inline-block',
          fontSize: opts.scale ? `${opts.scale}em` : undefined,
          textShadow: opts.glow ?? `0 0 24px ${color}66`,
          margin: '0 2px',
        }}
      >
        {target}
      </span>
      {after}
    </>
  );
};

const resolveBeatColor = (tone: Tone | undefined, fallbackAccent: string, themeAccent: { green: string; cyan: string }): string => {
  if (tone === 'yellow') return '#FFE600';
  if (tone === 'red') return '#FF3B30';
  if (tone === 'green') return themeAccent.green;
  if (tone === 'cyan') return themeAccent.cyan;
  if (tone === 'white') return '#F5F5F7';
  return fallbackAccent;
};

/* ---------------- 8 大暗黑心理学隐喻 SVG 舞台 (viewBox 800x540) ---------------- */

const CrabBucketSvg: React.FC<{ accent: string; frame: number; fps: number; uid: string }> = ({ accent, frame, fps, uid }) => {
  const enter = spring({ frame, fps, config: SPRING_CFG });
  const climb = spring({ frame: Math.max(0, frame - 8), fps, config: { damping: 18, stiffness: 80, mass: 1.1 } });
  const struggleY = Math.sin(frame / 16) * 5 - climb * 18;
  const rippleR = (frame * 1.4) % 140;
  const rippleOp = interpolate(rippleR, [0, 140], [0.45, 0], { extrapolateRight: 'clamp' });

  const arms = [
    { x: 285, baseY: 365, reachX: 356, reachY: 220, phase: 0 },
    { x: 332, baseY: 410, reachX: 382, reachY: 245, phase: 1.1 },
    { x: 400, baseY: 425, reachX: 400, reachY: 256, phase: 2.2 },
    { x: 468, baseY: 408, reachX: 422, reachY: 242, phase: 0.7 },
    { x: 515, baseY: 362, reachX: 444, reachY: 222, phase: 1.9 },
  ];

  return (
    <svg viewBox="0 0 800 540" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <linearGradient id={`${uid}-cone`} x1="0.5" y1="0" x2="0.5" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.16" />
          <stop offset="65%" stopColor={accent} stopOpacity="0.06" />
          <stop offset="100%" stopColor="#050507" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={`${uid}-bucket`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="rgba(255,255,255,0.28)" />
          <stop offset="100%" stopColor="rgba(255,255,255,0.04)" />
        </linearGradient>
        <radialGradient id={`${uid}-hero`} cx="50%" cy="40%" r="60%">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="1" />
          <stop offset="100%" stopColor="#D1D5DB" stopOpacity="0.88" />
        </radialGradient>
        <filter id={`${uid}-glow`} x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="7" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* 顶部体积光锥 */}
      <polygon points="310,12 490,12 630,490 170,490" fill={`url(#${uid}-cone)`} />

      {/* 桶口张力涟漪 */}
      <ellipse
        cx="400"
        cy="176"
        rx={145 + rippleR * 0.7}
        ry={26 + rippleR * 0.14}
        fill="none"
        stroke={accent}
        strokeWidth="1.5"
        opacity={rippleOp}
      />

      {/* 暗色圆柱桶轮廓 */}
      <path
        d="M 255 176 L 284 452 C 284 472, 516 472, 516 452 L 545 176"
        fill="rgba(10,10,14,0.82)"
        stroke={`url(#${uid}-bucket)`}
        strokeWidth="2.5"
      />
      <ellipse cx="400" cy="176" rx="145" ry="26" fill="rgba(5,5,7,0.72)" stroke="rgba(255,255,255,0.34)" strokeWidth="2.2" />
      <ellipse cx="400" cy="452" rx="116" ry="18" fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="1.5" />

      {/* 向上攀爬的发光白色人形剪影 */}
      <g transform={`translate(400, ${174 + struggleY}) scale(${0.92 + enter * 0.08})`} filter={`url(#${uid}-glow)`}>
        <circle cx="0" cy="-48" r="17" fill={`url(#${uid}-hero)`} />
        <path
          d="M -18 -24 C -18 -30, 18 -30, 18 -24 L 28 -58 L 36 -52 L 16 -8 L 14 48 L 4 48 L 0 12 L -4 48 L -14 48 L -16 -8 L -34 -52 L -26 -58 Z"
          fill={`url(#${uid}-hero)`}
        />
      </g>

      {/* 5 只从下方伸出、带深红微光指尖的阴影拉扯手臂 */}
      {arms.map((a, idx) => {
        const pull = Math.sin(frame / 14 + a.phase) * 7 * enter;
        const cx1 = (a.x + a.reachX) * 0.5 - (idx - 2) * 14;
        const cy1 = (a.baseY + a.reachY) * 0.5 + 16;
        const tipY = a.reachY + pull;
        return (
          <g key={idx}>
            <path
              d={`M ${a.x} ${a.baseY} Q ${cx1} ${cy1} ${a.reachX} ${tipY}`}
              fill="none"
              stroke="rgba(22,22,28,0.95)"
              strokeWidth="16"
              strokeLinecap="round"
            />
            <path
              d={`M ${a.x} ${a.baseY} Q ${cx1} ${cy1} ${a.reachX} ${tipY}`}
              fill="none"
              stroke="rgba(255,255,255,0.10)"
              strokeWidth="2"
              strokeLinecap="round"
            />
            {/* 深红指尖 */}
            <circle cx={a.reachX} cy={tipY} r="7" fill={accent} filter={`url(#${uid}-glow)`} opacity={0.85} />
            <circle cx={a.reachX - 6} cy={tipY + 4} r="3.5" fill={accent} opacity={0.7} />
            <circle cx={a.reachX + 6} cy={tipY + 4} r="3.5" fill={accent} opacity={0.7} />
          </g>
        );
      })}
    </svg>
  );
};

const SpotlightCrowdSvg: React.FC<{ accent: string; frame: number; fps: number; uid: string }> = ({ accent, frame, fps, uid }) => {
  const enter = spring({ frame, fps, config: SPRING_CFG });
  const ringExpand = spring({ frame: Math.max(0, frame - 6), fps, config: { damping: 16, stiffness: 95, mass: 1 } });
  const auraPulse = 1 + Math.sin(frame / 14) * 0.08;
  const heroStep = ringExpand * 22;

  // 18 个半圆形围观暗影人物
  const crowd = new Array(18).fill(0).map((_, i) => {
    const row = i < 10 ? 0 : 1;
    const countInRow = row === 0 ? 10 : 8;
    const idxInRow = row === 0 ? i : i - 10;
    const t = idxInRow / Math.max(1, countInRow - 1);
    const angle = Math.PI * (0.12 + t * 0.76);
    const rx = row === 0 ? 275 : 210;
    const ry = row === 0 ? 115 : 82;
    return {
      x: 400 + Math.cos(angle) * rx,
      y: 295 + Math.sin(angle) * ry,
      scale: row === 0 ? 0.86 : 0.72,
      op: row === 0 ? 0.75 : 0.52,
    };
  });

  return (
    <svg viewBox="0 0 800 540" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <linearGradient id={`${uid}-spot`} x1="0.5" y1="0" x2="0.5" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.22" />
          <stop offset="55%" stopColor="#FFFFFF" stopOpacity="0.06" />
          <stop offset="100%" stopColor="#050507" stopOpacity="0" />
        </linearGradient>
        <radialGradient id={`${uid}-aura`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={accent} stopOpacity="0.55" />
          <stop offset="65%" stopColor={accent} stopOpacity="0.14" />
          <stop offset="100%" stopColor={accent} stopOpacity="0" />
        </radialGradient>
        <filter id={`${uid}-glow`} x="-50%" y="-50%" width="200%" height="200%">
          <feGaussianBlur stdDeviation="6" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* 扩散的深红隔离环 */}
      <ellipse
        cx="400"
        cy="345"
        rx={120 + ringExpand * 195}
        ry={44 + ringExpand * 72}
        fill="none"
        stroke={accent}
        strokeWidth="2.5"
        strokeDasharray="8 6"
        opacity={0.75 * enter}
      />
      <ellipse
        cx="400"
        cy="345"
        rx={80 + ringExpand * 110}
        ry={28 + ringExpand * 40}
        fill="none"
        stroke="rgba(255,255,255,0.20)"
        strokeWidth="1.5"
      />

      {/* 18 个半圆暗影人群 */}
      {crowd.map((c, idx) => (
        <g key={idx} transform={`translate(${c.x}, ${c.y}) scale(${c.scale})`} opacity={c.op}>
          <circle cx="0" cy="-34" r="11" fill="#27272E" stroke="rgba(255,255,255,0.08)" strokeWidth="1" />
          <path d="M -14 -18 C -14 -24, 14 -24, 14 -18 L 16 24 L -16 24 Z" fill="#1E1E24" stroke="rgba(255,255,255,0.06)" strokeWidth="1" />
        </g>
      ))}

      {/* 顶部聚光灯锥 */}
      <polygon points={`345,16 455,16 ${510 + heroStep * 0.2},365 ${290 - heroStep * 0.2},365`} fill={`url(#${uid}-spot)`} />

      {/* 聚光灯中心发光人物 */}
      <g transform={`translate(400, ${282 - heroStep})`}>
        <ellipse cx="0" cy="64" rx={58 * auraPulse} ry={18 * auraPulse} fill={`url(#${uid}-aura)`} />
        <circle cx="0" cy="-42" r="15" fill="#FFFFFF" filter={`url(#${uid}-glow)`} />
        <path
          d="M -17 -22 C -17 -28, 17 -28, 17 -22 L 20 30 L 10 30 L 8 64 L -8 64 L -10 30 L -20 30 Z"
          fill="#F5F5F7"
          filter={`url(#${uid}-glow)`}
        />
      </g>
    </svg>
  );
};

const EyesSvg: React.FC<{ accent: string; frame: number; fps: number; uid: string }> = ({ accent, frame, fps, uid }) => {
  const open = spring({ frame, fps, config: SPRING_CFG });
  const eyeOpen = 0.42 + open * 0.58; // Frame 0 已经明显睁开，随后自然舒展
  const irisTrackX = Math.sin(frame / 28) * 10;
  const irisPulse = 1 + Math.sin(frame / 12) * 0.06;

  const miniEyes = [
    { x: 135, y: 120, s: 0.44, d: 4 },
    { x: 665, y: 125, s: 0.42, d: 6 },
    { x: 96, y: 265, s: 0.36, d: 9 },
    { x: 704, y: 270, s: 0.38, d: 11 },
    { x: 165, y: 418, s: 0.45, d: 13 },
    { x: 635, y: 415, s: 0.43, d: 15 },
    { x: 255, y: 88, s: 0.32, d: 8 },
    { x: 545, y: 92, s: 0.32, d: 10 },
    { x: 280, y: 458, s: 0.34, d: 16 },
    { x: 520, y: 456, s: 0.34, d: 18 },
    { x: 195, y: 196, s: 0.28, d: 12 },
    { x: 605, y: 198, s: 0.28, d: 14 },
  ];

  return (
    <svg viewBox="0 0 800 540" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <radialGradient id={`${uid}-iris`} cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#050507" />
          <stop offset="32%" stopColor="#120608" />
          <stop offset="68%" stopColor={accent} />
          <stop offset="100%" stopColor="#7F1D1D" />
        </radialGradient>
        <filter id={`${uid}-glow`} x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="8" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <clipPath id={`${uid}-clip`}>
          <path d={`M 210 270 Q 400 ${270 - 145 * eyeOpen} 590 270 Q 400 ${270 + 145 * eyeOpen} 210 270 Z`} />
        </clipPath>
      </defs>

      {/* 小眼睛矩阵 */}
      {miniEyes.map((e, i) => {
        const s = spring({ frame: Math.max(0, frame - e.d), fps, config: SPRING_CFG });
        const blink = 0.78 + Math.sin(frame / 18 + i) * 0.22;
        return (
          <g key={i} transform={`translate(${e.x}, ${e.y}) scale(${e.s * (0.7 + s * 0.3)})`} opacity={0.18 + s * 0.58 * blink}>
            <path d="M -68 0 Q 0 -36 68 0 Q 0 36 -68 0 Z" fill="#121218" stroke="rgba(255,255,255,0.28)" strokeWidth="2.5" />
            <circle cx="0" cy="0" r="18" fill={accent} opacity="0.88" />
            <circle cx="0" cy="0" r="7" fill="#050507" />
          </g>
        );
      })}

      {/* 中央巨大凝视之眼 */}
      <g clipPath={`url(#${uid}-clip)`}>
        <ellipse cx="400" cy="270" rx="195" ry="120" fill="#ECEEF2" />
        <ellipse cx="400" cy="270" rx="195" ry="120" fill="radial-gradient(circle, transparent 50%, rgba(0,0,0,0.4) 100%)" opacity="0.2" />
        <g transform={`translate(${400 + irisTrackX}, 270) scale(${irisPulse})`}>
          <circle cx="0" cy="0" r="64" fill={`url(#${uid}-iris)`} filter={`url(#${uid}-glow)`} />
          <circle cx="0" cy="0" r="24" fill="#050507" />
          <circle cx="-18" cy="-20" r="9" fill="#FFFFFF" opacity="0.88" />
          <circle cx="14" cy="14" r="4" fill="#FFFFFF" opacity="0.5" />
        </g>
      </g>

      {/* 眼睑高光外框 */}
      <path
        d={`M 210 270 Q 400 ${270 - 145 * eyeOpen} 590 270 Q 400 ${270 + 145 * eyeOpen} 210 270 Z`}
        fill="none"
        stroke="rgba(255,255,255,0.55)"
        strokeWidth="3"
      />
    </svg>
  );
};

const MaskDetachSvg: React.FC<{ accent: string; frame: number; fps: number; uid: string }> = ({ accent, frame, fps, uid }) => {
  const detach = spring({ frame: Math.max(0, frame - 4), fps, config: SPRING_CFG });
  const floatY = Math.sin(frame / 18) * 5;
  const mx = 42 + detach * 112;
  const my = -14 - detach * 58 + floatY;
  const mRot = 6 + detach * 14;

  return (
    <svg viewBox="0 0 800 540" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <radialGradient id={`${uid}-inner`} cx="50%" cy="45%" r="55%">
          <stop offset="0%" stopColor="#FFF7E0" stopOpacity="0.95" />
          <stop offset="45%" stopColor="#FBBF24" stopOpacity="0.35" />
          <stop offset="100%" stopColor="#050507" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`${uid}-mask`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#FFFDF7" />
          <stop offset="100%" stopColor="#E7CFA0" />
        </linearGradient>
        <filter id={`${uid}-glow`} x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="8" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* 内在平静光辉 */}
      <circle cx="355" cy="240" r={110 + detach * 45} fill={`url(#${uid}-inner)`} opacity={0.35 + detach * 0.65} />

      {/* 侧脸暗影剪影 */}
      <path
        d="M 270 465 L 284 378 C 258 352, 245 304, 250 250 C 256 176, 304 128, 365 130 C 414 132, 434 166, 438 206 L 456 244 L 434 256 L 438 278 L 424 292 L 426 314 C 424 338, 404 352, 378 356 L 382 465 Z"
        fill="#14141A"
        stroke="rgba(255,255,255,0.22)"
        strokeWidth="2.5"
      />

      {/* 剥离弧线轨迹 */}
      <path
        d="M 412 246 Q 485 190 545 170"
        fill="none"
        stroke={accent}
        strokeWidth="2"
        strokeDasharray="6 6"
        opacity={0.25 + detach * 0.5}
      />

      {/* 向上右方优雅剥离的象牙白/金面具 */}
      <g transform={`translate(${372 + mx}, ${252 + my}) rotate(${mRot})`} filter={`url(#${uid}-glow)`}>
        <path
          d="M -38 -68 C -6 -82, 44 -72, 54 -34 C 64 12, 46 66, 6 86 C -26 78, -42 36, -42 -12 Z"
          fill={`url(#${uid}-mask)`}
          stroke="rgba(255,255,255,0.75)"
          strokeWidth="2"
        />
        <ellipse cx="14" cy="-16" rx="14" ry="7" fill="#050507" />
        <path d="M -2 34 Q 14 42 28 32" fill="none" stroke="#050507" strokeWidth="3.5" strokeLinecap="round" />
      </g>
    </svg>
  );
};

const RingTimerSvg: React.FC<{ accent: string; frame: number; fps: number; uid: string }> = ({ accent, frame, fps, uid }) => {
  const sweep = spring({ frame, fps, config: { damping: 20, stiffness: 75, mass: 1.2 } });
  const r = 172;
  const circ = 2 * Math.PI * r;
  const progress = 0.22 + sweep * 0.56 + Math.sin(frame / 40) * 0.02;
  const needleDeg = -90 + progress * 360;
  const corePulse = 1 + Math.sin(frame / 14) * 0.1;

  return (
    <svg viewBox="0 0 800 540" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <linearGradient id={`${uid}-arc`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor={accent} />
          <stop offset="100%" stopColor="#FBBF24" />
        </linearGradient>
        <filter id={`${uid}-glow`} x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="6" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      <g transform="translate(400, 270)">
        {/* 外环刻度 */}
        {new Array(60).fill(0).map((_, i) => {
          const isMajor = i % 5 === 0;
          const deg = i * 6;
          return (
            <line
              key={i}
              x1="0"
              y1={isMajor ? -212 : -204}
              x2="0"
              y2="-192"
              stroke={isMajor ? 'rgba(255,255,255,0.65)' : 'rgba(255,255,255,0.20)'}
              strokeWidth={isMajor ? 2.5 : 1.2}
              transform={`rotate(${deg})`}
            />
          );
        })}

        {/* 背景轨道环 */}
        <circle cx="0" cy="0" r={r} fill="none" stroke="rgba(255,255,255,0.10)" strokeWidth="14" />
        <circle cx="0" cy="0" r={134} fill="none" stroke="rgba(255,255,255,0.08)" strokeWidth="1.5" strokeDasharray="4 8" />

        {/* 扫掠深红/金弧线 */}
        <circle
          cx="0"
          cy="0"
          r={r}
          fill="none"
          stroke={`url(#${uid}-arc)`}
          strokeWidth="14"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={circ * (1 - progress)}
          transform="rotate(-90)"
          filter={`url(#${uid}-glow)`}
        />

        {/* 精密指针 */}
        <g transform={`rotate(${needleDeg + 90})`}>
          <line x1="0" y1="22" x2="0" y2={-r + 18} stroke="#FFFFFF" strokeWidth="3" strokeLinecap="round" />
          <circle cx="0" cy={-r + 18} r="6" fill={accent} filter={`url(#${uid}-glow)`} />
        </g>

        {/* 脉冲核心 */}
        <circle cx="0" cy="0" r={26 * corePulse} fill={`${accent}33`} />
        <circle cx="0" cy="0" r="11" fill="#FFFFFF" />
      </g>
    </svg>
  );
};

const PrismSvg: React.FC<{ accent: string; frame: number; fps: number; uid: string }> = ({ accent, frame, fps, uid }) => {
  const enter = spring({ frame, fps, config: SPRING_CFG });
  const shimmer = Math.sin(frame / 20) * 0.08;
  const rays = [
    { y2: 148, color: accent, width: 8, op: 0.92 },
    { y2: 205, color: '#FBBF24', width: 6, op: 0.78 },
    { y2: 266, color: '#F5F5F7', width: 5, op: 0.65 },
    { y2: 332, color: '#93C5FD', width: 5, op: 0.55 },
    { y2: 396, color: '#A78BFA', width: 4, op: 0.45 },
  ];

  return (
    <svg viewBox="0 0 800 540" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <linearGradient id={`${uid}-glass`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="rgba(255,255,255,0.22)" />
          <stop offset="50%" stopColor="rgba(255,255,255,0.06)" />
          <stop offset="100%" stopColor="rgba(255,255,255,0.16)" />
        </linearGradient>
        <filter id={`${uid}-glow`} x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="6" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* 入射锐利白光 */}
      <line
        x1="48"
        y1="305"
        x2="338"
        y2="255"
        stroke="#FFFFFF"
        strokeWidth="6"
        strokeLinecap="round"
        filter={`url(#${uid}-glow)`}
        opacity={0.75 + enter * 0.25}
      />

      {/* 色散出射光束 */}
      {rays.map((r, i) => {
        const spread = 0.6 + enter * 0.4;
        const targetX = 468 + 280 * spread;
        const targetY = 262 + (r.y2 - 262) * spread;
        return (
          <line
            key={i}
            x1="454"
            y1="262"
            x2={targetX}
            y2={targetY}
            stroke={r.color}
            strokeWidth={r.width}
            strokeLinecap="round"
            opacity={r.op + shimmer}
            filter={`url(#${uid}-glow)`}
          />
        );
      })}

      {/* 玻璃三棱镜 */}
      <polygon
        points="400,108 538,386 262,386"
        fill={`url(#${uid}-glass)`}
        stroke="rgba(255,255,255,0.68)"
        strokeWidth="3"
        strokeLinejoin="round"
      />
      <line x1="338" y1="255" x2="454" y2="262" stroke="rgba(255,255,255,0.72)" strokeWidth="4" />
      <polygon points="400,108 424,386 262,386" fill="rgba(255,255,255,0.04)" />
    </svg>
  );
};

const WaveCalmSvg: React.FC<{ accent: string; frame: number; fps: number; uid: string }> = ({ accent, frame, fps, uid }) => {
  const morph = spring({ frame, fps, config: { damping: 18, stiffness: 80, mass: 1 } });
  const points: string[] = [];
  const totalPts = 64;
  for (let i = 0; i <= totalPts; i++) {
    const t = i / totalPts;
    const x = 70 + t * 660;
    // 左侧剧烈锯齿波形，向右侧渐变为平静直线
    const chaosEnvelope = Math.max(0, 1 - t * (0.95 + morph * 0.35));
    const jagged =
      (Math.sin(t * 36 - frame * 0.22) * 0.65 + Math.cos(t * 72 + frame * 0.3) * 0.35) *
      115 *
      Math.pow(chaosEnvelope, 1.35);
    const y = 270 + jagged;
    points.push(`${i === 0 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`);
  }
  const splitX = 400 + (morph - 0.5) * 40;

  return (
    <svg viewBox="0 0 800 540" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <linearGradient id={`${uid}-wave`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor={accent} />
          <stop offset="46%" stopColor="#F59E0B" />
          <stop offset="72%" stopColor="#E5E7EB" />
          <stop offset="100%" stopColor="#FFFFFF" />
        </linearGradient>
        <filter id={`${uid}-glow`} x="-30%" y="-40%" width="160%" height="180%">
          <feGaussianBlur stdDeviation="6" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* 基准参考线 */}
      <line x1="70" y1="270" x2="730" y2="270" stroke="rgba(255,255,255,0.12)" strokeWidth="1.5" strokeDasharray="5 7" />
      <line x1={splitX} y1="120" x2={splitX} y2="420" stroke="rgba(255,255,255,0.16)" strokeWidth="1.5" />

      {/* 动态渐平波形 */}
      <path
        d={points.join(' ')}
        fill="none"
        stroke={`url(#${uid}-wave)`}
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
        filter={`url(#${uid}-glow)`}
      />
      <circle cx="730" cy="270" r="8" fill="#FFFFFF" filter={`url(#${uid}-glow)`} />
    </svg>
  );
};

const MirrorReversalSvg: React.FC<{ accent: string; frame: number; fps: number; uid: string }> = ({ accent, frame, fps, uid }) => {
  const pulse = spring({ frame: Math.max(0, frame - 6), fps, config: SPRING_CFG });
  const impactR = 14 + ((frame * 1.3) % 44);
  const impactOp = interpolate((frame * 1.3) % 44, [0, 44], [0.75, 0], { extrapolateRight: 'clamp' });

  return (
    <svg viewBox="0 0 800 540" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <linearGradient id={`${uid}-mirror`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.1" />
          <stop offset="50%" stopColor="#FFFFFF" stopOpacity="0.95" />
          <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0.1" />
        </linearGradient>
        <filter id={`${uid}-glow`} x="-40%" y="-40%" width="180%" height="180%">
          <feGaussianBlur stdDeviation="7" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* 地面透视线 */}
      <line x1="110" y1="395" x2="690" y2="395" stroke="rgba(255,255,255,0.14)" strokeWidth="2" />

      {/* 中央发光镜面 */}
      <line x1="400" y1="74" x2="400" y2="455" stroke={`url(#${uid}-mirror)`} strokeWidth="6" filter={`url(#${uid}-glow)`} />
      <rect x="394" y="96" width="12" height="335" fill="rgba(255,255,255,0.12)" />

      {/* 左侧主体人物 */}
      <g transform="translate(195, 295)">
        <circle cx="0" cy="-54" r="19" fill="#F5F5F7" />
        <path d="M -22 -28 C -22 -36, 22 -36, 22 -28 L 26 44 L 12 44 L 10 98 L -10 98 L -12 44 L -26 44 Z" fill="#E5E7EB" />
      </g>

      {/* 右侧镜像人物 */}
      <g transform="translate(605, 295)" opacity={0.45 + pulse * 0.45}>
        <circle cx="0" cy="-54" r="19" fill="#27272E" stroke="rgba(255,255,255,0.28)" strokeWidth="2" />
        <path
          d="M -22 -28 C -22 -36, 22 -36, 22 -28 L 26 44 L 12 44 L 10 98 L -10 98 L -12 44 L -26 44 Z"
          fill="#18181E"
          stroke="rgba(255,255,255,0.22)"
          strokeWidth="2"
        />
      </g>

      {/* 反射光束（从镜像射向镜面并反弹回主体） */}
      <path
        d={`M 580 250 L 400 226 L ${400 - 184 * (0.45 + pulse * 0.55)} ${226 + 34 * (0.45 + pulse * 0.55)}`}
        fill="none"
        stroke={accent}
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
        filter={`url(#${uid}-glow)`}
      />

      {/* 镜面撞击光环 */}
      <circle cx="400" cy="226" r="7" fill="#FFFFFF" filter={`url(#${uid}-glow)`} />
      <circle cx="400" cy="226" r={impactR} fill="none" stroke={accent} strokeWidth="2" opacity={impactOp} />
    </svg>
  );
};

const MetaphorStage: React.FC<{ metaphor: PsychMetaphor; accent: string }> = ({ metaphor, accent }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const rawUid = useId();
  const uid = rawUid.replace(/:/g, '');

  switch (metaphor) {
    case 'crab_bucket':
      return <CrabBucketSvg accent={accent} frame={frame} fps={fps} uid={uid} />;
    case 'spotlight_crowd':
      return <SpotlightCrowdSvg accent={accent} frame={frame} fps={fps} uid={uid} />;
    case 'eyes':
      return <EyesSvg accent={accent} frame={frame} fps={fps} uid={uid} />;
    case 'mask_detach':
      return <MaskDetachSvg accent={accent} frame={frame} fps={fps} uid={uid} />;
    case 'ring_timer':
      return <RingTimerSvg accent={accent} frame={frame} fps={fps} uid={uid} />;
    case 'prism':
      return <PrismSvg accent={accent} frame={frame} fps={fps} uid={uid} />;
    case 'wave_calm':
      return <WaveCalmSvg accent={accent} frame={frame} fps={fps} uid={uid} />;
    case 'mirror_reversal':
      return <MirrorReversalSvg accent={accent} frame={frame} fps={fps} uid={uid} />;
    default:
      return null;
  }
};

export const PsychScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v, duration }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isLandscape = width > height;
  const th = useTheme();
  const { words } = useContext(SceneCtx);
  const p = v.psych;
  if (!p) return null;

  const accent = p.accentColor ?? th.red;
  const enter = useGsapProgress(0, 20, 'expo.out');
  const headBlur = Math.max(0, (1 - enter) * 6);
  const headChars = Array.from(p.headline).length;
  const headlineSize = isLandscape
    ? headChars <= 10
      ? 68
      : 56
    : headChars <= 10
      ? 84
      : headChars <= 14
        ? 76
        : 66;

  // 解析节奏句 beats：beat 0 默认在第 0 帧即出现（若配置了 at 则按词匹配）
  const beats: PsychBeat[] = p.beats ?? [];
  const beatCues = beats.map((b, i) =>
    resolveCue(words, fps, b.at, i === 0 ? 0 : Math.round((duration / Math.max(1, beats.length)) * i))
  );
  let activeBeatIdx = -1;
  beatCues.forEach((c, i) => {
    if (frame >= c) activeBeatIdx = i;
  });
  const activeBeat = activeBeatIdx >= 0 ? beats[activeBeatIdx] : null;
  const activeBeatStart = activeBeatIdx >= 0 ? beatCues[activeBeatIdx] : 0;
  const beatEnter = useGsapProgress(activeBeatStart, 16, 'power4.out');
  const beatPreset = activeBeat?.tone === 'red' ? 'alert' : activeBeat?.tone === 'green' ? 'check' : 'pulse';

  const headlineBlock = (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: isLandscape ? 'flex-start' : 'center',
        textAlign: isLandscape ? 'left' : 'center',
        transform: `translateY(${(1 - enter) * 22}px)`,
        filter: headBlur > 0.15 ? `blur(${headBlur.toFixed(2)}px)` : undefined,
      }}
    >
      {p.enSub && (
        <div
          style={{
            fontFamily: FONT,
            fontSize: isLandscape ? 18 : 20,
            fontWeight: 700,
            letterSpacing: 6,
            textTransform: 'uppercase',
            color: th.muted,
            marginBottom: 12,
          }}
        >
          {p.enSub}
        </div>
      )}
      <div
        style={{
          fontFamily: SERIF_FONT,
          fontSize: headlineSize,
          fontWeight: 900,
          lineHeight: 1.18,
          color: '#F5F5F7',
          letterSpacing: 2,
          textShadow: '0 10px 30px rgba(0,0,0,0.85)',
        }}
      >
        {highlightSegment(p.headline, p.highlightWord, accent, { scale: 1.08 })}
      </div>
      {p.citation && (
        <div
          style={{
            marginTop: 16,
            paddingTop: 12,
            borderTop: '1px solid rgba(255,255,255,0.16)',
            fontFamily: FONT,
            fontSize: isLandscape ? 19 : 22,
            fontWeight: 600,
            color: th.muted,
            letterSpacing: 1.5,
          }}
        >
          {p.citation}
        </div>
      )}
    </div>
  );

  const beatBlock = activeBeat ? (
    <div
      style={{
        display: 'flex',
        alignItems: 'center',
        justifyContent: isLandscape ? 'flex-start' : 'center',
        gap: 12,
        fontFamily: FONT,
        fontSize: isLandscape ? 34 : 40,
        fontWeight: 700,
        lineHeight: 1.48,
        color: '#E5E7EB',
        textAlign: isLandscape ? 'left' : 'center',
        transform: `translateY(${(1 - beatEnter) * 22}px) scale(${0.95 + beatEnter * 0.05})`,
        opacity: 0.2 + beatEnter * 0.8,
        textShadow: '0 4px 20px rgba(0,0,0,0.85)',
      }}
    >
      <LottieBadge preset={beatPreset} size={34} start={activeBeatStart} loop={beatPreset !== 'check'} style={{ flexShrink: 0 }} />
      <span>
        {highlightSegment(
          activeBeat.text,
          activeBeat.highlight,
          resolveBeatColor(activeBeat.tone, accent, th),
          { weight: 900 }
        )}
      </span>
    </div>
  ) : p.subline ? (
    <div
      style={{
        fontFamily: FONT,
        fontSize: isLandscape ? 30 : 35,
        fontWeight: 600,
        lineHeight: 1.5,
        color: th.muted,
        textAlign: isLandscape ? 'left' : 'center',
        opacity: 0.6 + enter * 0.4,
      }}
    >
      {p.subline}
    </div>
  ) : null;

  if (isLandscape) {
    return (
      <div
        style={{
          position: 'absolute',
          top: 120,
          bottom: 180,
          left: 90,
          right: 90,
          display: 'flex',
          alignItems: 'center',
          gap: 56,
        }}
      >
        <div
          style={{
            width: 840,
            height: 567,
            flexShrink: 0,
            transform: `scale(${0.96 + enter * 0.04})`,
          }}
        >
          <MetaphorStage metaphor={p.metaphor} accent={accent} />
        </div>
        <div style={{ flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: 36 }}>
          {headlineBlock}
          {beatBlock}
        </div>
      </div>
    );
  }

  return (
    <div style={{ position: 'absolute', inset: 0, pointerEvents: 'none' }}>
      {/* 上半区：大字标题 + 英文副标 + 文献细线 */}
      <div
        style={{
          position: 'absolute',
          top: 205,
          left: 64,
          right: 64,
          display: 'flex',
          justifyContent: 'center',
        }}
      >
        {headlineBlock}
      </div>

      {/* 中上部舞台：800×540 博物馆级暗黑心理 SVG 隐喻 */}
      <div
        style={{
          position: 'absolute',
          top: 448,
          left: '50%',
          width: 860,
          height: 580,
          transform: `translateX(-50%) scale(${0.96 + enter * 0.04})`,
        }}
      >
        <MetaphorStage metaphor={p.metaphor} accent={accent} />
      </div>

      {/* 中下部安全区：严格位于底部字幕区 (top: 1260) 之上 */}
      <div
        style={{
          position: 'absolute',
          top: 1060,
          height: 180,
          left: 72,
          right: 72,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        {beatBlock}
      </div>
    </div>
  );
};
