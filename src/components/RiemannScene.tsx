import React from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { SceneVisual } from '../types';
import { FONT, MONO, useTheme } from './Theme';
import { Kicker, LightSweep, Pop, TitleReveal, useCue } from './fx';
import { Sfx } from './Sfx';

const PRIMES = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29];

// 真实的黎曼 Zeta 函数前 8 个非平凡零点虚部（全部落在 Re(s) = 1/2 临界线上！）
const ZETA_ZEROS = [
  { label: '14.13i', y: 120, startX: 185 },
  { label: '21.02i', y: 195, startX: 790 },
  { label: '25.01i', y: 265, startX: 250 },
  { label: '30.42i', y: 340, startX: 730 },
  { label: '32.93i', y: 405, startX: 210 },
  { label: '37.58i', y: 475, startX: 770 },
  { label: '40.91i', y: 540, startX: 280 },
  { label: '43.32i', y: 605, startX: 710 },
];

/**
 * 黎曼猜想专属科普可视化动效组件
 * 4 阶段声画同步：
 * 1. 素数星点亮起（看似随机散落）
 * 2. 转化为黎曼波浪（ζ(s) 复平面波动）
 * 3. 金色 Re(s)=1/2 临界线劈开屏幕
 * 4. 真实零点光球从两侧磁力吸附到 1/2 直线上 + 10万亿计数震撼卡
 */
export const RiemannScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const cfg = v.riemann ?? {};

  const titleStart = useCue(v.titleAt, 2);
  const primesStart = useCue(cfg.primesAt, 6);
  const waveStart = useCue(cfg.waveAt, 45);
  const lineStart = useCue(cfg.lineAt, 95);
  const zerosStart = useCue(cfg.zerosAt, 125);
  const counterStart = useCue(cfg.counterAt, 195);

  // 舞台尺寸（SVG 坐标系）
  const W = 968;
  const H = 680;
  const centerX = W / 2; // Re(s) = 1/2 的位置
  const stripLeft = centerX - 240; // Re(s) = 0
  const stripRight = centerX + 240; // Re(s) = 1

  // 波浪出现进度
  const waveOpacity = interpolate(frame, [waveStart, waveStart + 18], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // 1/2 临界线劈开进度
  const lineGrow = spring({
    frame: Math.max(0, frame - lineStart),
    fps,
    config: { damping: 14, stiffness: 160, mass: 0.7 },
  });
  const lineActive = frame >= lineStart;

  // 构造动态黎曼波浪路径（多谐波叠加，模拟素数波浪）
  const buildWavePath = (ampScale: number, phaseOffset: number, yBase: number) => {
    const pts: string[] = [];
    const t = frame * 0.09 + phaseOffset;
    for (let x = 24; x <= W - 24; x += 12) {
      const nx = (x - centerX) / 140;
      const y =
        yBase +
        Math.sin(nx * 2.2 + t) * 34 * ampScale +
        Math.sin(nx * 4.7 - t * 1.3) * 16 * ampScale +
        Math.cos(nx * 1.1 + t * 0.7) * 12 * ampScale;
      pts.push(`${x === 24 ? 'M' : 'L'} ${x.toFixed(1)} ${y.toFixed(1)}`);
    }
    return pts.join(' ');
  };

  return (
    <div
      style={{
        position: 'absolute',
        top: 230,
        left: 56,
        right: 56,
        height: 1050,
        fontFamily: FONT,
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      {/* 顶部标题 */}
      <div style={{ marginBottom: 20 }}>
        {v.kicker && <Kicker text={v.kicker} start={0} />}
        {v.title && (
          <div style={{ marginTop: 16 }}>
            <TitleReveal text={v.title} start={titleStart} size={64} />
          </div>
        )}
      </div>

      {/* 主可视化画布 */}
      <div
        style={{
          position: 'relative',
          width: W,
          height: H,
          borderRadius: th.radius + 8,
          background: 'radial-gradient(circle at 50% 45%, #111827 0%, #07090F 100%)',
          border: `3px solid ${lineActive ? th.accent : 'rgba(56,189,248,0.35)'}`,
          boxShadow: lineActive
            ? `0 20px 70px ${th.accentGlow}, inset 0 0 60px rgba(250,204,21,0.08)`
            : '0 20px 50px rgba(0,0,0,0.65)',
          overflow: 'hidden',
        }}
      >
        <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`} style={{ display: 'block' }}>
          <defs>
            <linearGradient id="goldBeam" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#FACC15" stopOpacity="0.1" />
              <stop offset="50%" stopColor="#FACC15" stopOpacity="1" />
              <stop offset="100%" stopColor="#FACC15" stopOpacity="0.2" />
            </linearGradient>
            <linearGradient id="cyanWave" x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#38BDF8" stopOpacity="0.2" />
              <stop offset="50%" stopColor="#38BDF8" stopOpacity="0.95" />
              <stop offset="100%" stopColor="#FACC15" stopOpacity="0.85" />
            </linearGradient>
            <filter id="glowGold">
              <feGaussianBlur stdDeviation="6" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* 细密复平面背景网格 */}
          {Array.from({ length: 13 }).map((_, i) => {
            const x = 64 + i * 70;
            return <line key={`gx-${i}`} x1={x} y1={0} x2={x} y2={H} stroke="rgba(148,163,184,0.08)" strokeWidth={1} />;
          })}
          {Array.from({ length: 10 }).map((_, i) => {
            const y = 40 + i * 68;
            return <line key={`gy-${i}`} x1={0} y1={y} x2={W} y2={y} stroke="rgba(148,163,184,0.08)" strokeWidth={1} />;
          })}

          {/* 临界带阴影 0 < Re(s) < 1 */}
          {lineActive && (
            <g opacity={Math.min(1, lineGrow)}>
              <rect
                x={stripLeft}
                y={40}
                width={stripRight - stripLeft}
                height={H - 80}
                fill="rgba(250,204,21,0.05)"
              />
              <line
                x1={stripLeft}
                y1={40}
                x2={stripLeft}
                y2={H - 40}
                stroke="rgba(148,163,184,0.35)"
                strokeWidth={2}
                strokeDasharray="8 8"
              />
              <line
                x1={stripRight}
                y1={40}
                x2={stripRight}
                y2={H - 40}
                stroke="rgba(148,163,184,0.35)"
                strokeWidth={2}
                strokeDasharray="8 8"
              />
              <text x={stripLeft} y={H - 14} fill="#94A3B8" fontSize={22} fontFamily={MONO} textAnchor="middle">
                Re=0
              </text>
              <text x={stripRight} y={H - 14} fill="#94A3B8" fontSize={22} fontFamily={MONO} textAnchor="middle">
                Re=1
              </text>
            </g>
          )}

          {/* Stage 1: 顶部素数星点带 */}
          <g>
            <text x={32} y={42} fill="#94A3B8" fontSize={24} fontWeight={800} fontFamily={FONT}>
              素数序列（看似随机）：
            </text>
            {PRIMES.map((p, idx) => {
              const pFrame = primesStart + idx * 3;
              const s = spring({
                frame: Math.max(0, frame - pFrame),
                fps,
                config: { damping: 11, stiffness: 200 },
              });
              if (frame < pFrame) return null;
              const px = 290 + idx * 66;
              const py = 35 + Math.sin(idx * 1.9) * 9;
              return (
                <g key={p} transform={`translate(${px}, ${py}) scale(${s})`}>
                  <circle r={22} fill="rgba(250,204,21,0.16)" stroke="#FACC15" strokeWidth={2.5} />
                  <text
                    y={8}
                    fill="#FACC15"
                    fontSize={22}
                    fontWeight={900}
                    fontFamily={MONO}
                    textAnchor="middle"
                  >
                    {p}
                  </text>
                </g>
              );
            })}
          </g>

          {/* Stage 2: 黎曼 ζ(s) 波动曲线 */}
          {waveOpacity > 0 && (
            <g opacity={waveOpacity}>
              <path
                d={buildWavePath(1.0, 0, H * 0.52)}
                fill="none"
                stroke="url(#cyanWave)"
                strokeWidth={5}
                filter="url(#glowGold)"
              />
              <path
                d={buildWavePath(0.65, 2.2, H * 0.52)}
                fill="none"
                stroke="rgba(56,189,248,0.4)"
                strokeWidth={2.5}
              />
              <text x={36} y={H - 58} fill="#38BDF8" fontSize={26} fontWeight={900} fontFamily={MONO}>
                ζ(s) 黎曼波浪函数
              </text>
            </g>
          )}

          {/* Stage 3: 金色 1/2 临界线劈开屏幕 */}
          {lineActive && (
            <g>
              {/* 外层光晕 */}
              <line
                x1={centerX}
                y1={70}
                x2={centerX}
                y2={70 + (H - 125) * lineGrow}
                stroke="rgba(250,204,21,0.45)"
                strokeWidth={18}
                filter="url(#glowGold)"
              />
              {/* 锐利核心金线 */}
              <line
                x1={centerX}
                y1={70}
                x2={centerX}
                y2={70 + (H - 125) * lineGrow}
                stroke="#FACC15"
                strokeWidth={5}
              />
              {/* 顶部标签 */}
              <g transform={`translate(${centerX}, 94) scale(${Math.min(1, lineGrow)})`}>
                <rect x={-135} y={-24} width={270} height={44} rx={22} fill="#FACC15" />
                <text
                  y={6}
                  fill="#0A0A0B"
                  fontSize={25}
                  fontWeight={900}
                  fontFamily={MONO}
                  textAnchor="middle"
                >
                  Re(s) = 1/2 临界线
                </text>
              </g>
            </g>
          )}

          {/* Stage 4: 非平凡零点磁力吸附到 1/2 直线 */}
          {ZETA_ZEROS.map((z, idx) => {
            const zStart = zerosStart + idx * 8;
            if (frame < zStart) return null;
            const snap = spring({
              frame: frame - zStart,
              fps,
              config: { damping: 12, stiffness: 150, mass: 0.8 },
            });
            const cx = interpolate(snap, [0, 1], [z.startX, centerX]);
            const ripple = interpolate(frame - zStart, [8, 28], [0, 1], {
              extrapolateLeft: 'clamp',
              extrapolateRight: 'clamp',
            });
            const isLeft = idx % 2 === 0;
            return (
              <g key={z.label}>
                {/* 磁力轨迹虚线 */}
                <line
                  x1={z.startX}
                  y1={z.y}
                  x2={cx}
                  y2={z.y}
                  stroke="rgba(250,204,21,0.28)"
                  strokeWidth={2}
                  strokeDasharray="4 6"
                />
                {/* 落线瞬间扩散光环 */}
                {ripple > 0 && ripple < 1 && (
                  <circle
                    cx={centerX}
                    cy={z.y}
                    r={12 + ripple * 34}
                    fill="none"
                    stroke="#FACC15"
                    strokeWidth={3 * (1 - ripple)}
                    opacity={1 - ripple}
                  />
                )}
                {/* 零点发光核心 */}
                <circle cx={cx} cy={z.y} r={14} fill="#FFFFFF" stroke="#FACC15" strokeWidth={5} filter="url(#glowGold)" />
                {/* 零点坐标读数 */}
                <text
                  x={isLeft ? cx - 26 : cx + 26}
                  y={z.y + 8}
                  fill="#F8FAFC"
                  fontSize={22}
                  fontWeight={800}
                  fontFamily={MONO}
                  textAnchor={isLeft ? 'end' : 'start'}
                  opacity={Math.min(1, snap * 1.4)}
                >
                  ½ + {z.label}
                </text>
              </g>
            );
          })}
        </svg>

        {/* 音效触发 */}
        <Sfx kind="whoosh" at={waveStart} volume={0.45} />
        <Sfx kind="hit" at={lineStart} volume={0.7} />
        <Sfx kind="ding" at={zerosStart + 8} volume={0.5} />
        <Sfx kind="pop" at={zerosStart + 32} volume={0.45} />
      </div>

      {/* 底部结论冲击条 */}
      {frame >= counterStart && (
        <Pop start={counterStart} from="up" style={{ marginTop: 22 }}>
          <div
            style={{
              position: 'relative',
              background: th.accent,
              color: th.accentText,
              borderRadius: th.radius,
              padding: '22px 30px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              overflow: 'hidden',
              boxShadow: `0 16px 46px ${th.accentGlow}`,
            }}
          >
            <div>
              <div style={{ fontSize: 26, fontWeight: 900, opacity: 0.85 }}>
                人类超算已验算零点 · 0 个跑偏
              </div>
              <div style={{ fontSize: 44, fontWeight: 900, lineHeight: 1.15, marginTop: 4 }}>
                {cfg.counterLabel ?? '10,000,000,000,000+ 全在 1/2 线上！'}
              </div>
            </div>
            <div
              style={{
                background: '#0A0A0B',
                color: '#FACC15',
                padding: '10px 20px',
                borderRadius: 16,
                fontSize: 30,
                fontWeight: 900,
                fontFamily: MONO,
              }}
            >
              100%
            </div>
            <LightSweep start={counterStart + 6} every={55} />
          </div>
          <Sfx kind="hit" at={counterStart} volume={0.6} />
        </Pop>
      )}
    </div>
  );
};
