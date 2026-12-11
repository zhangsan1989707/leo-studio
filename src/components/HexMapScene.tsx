import React, { useId } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { HexMapConfig, HexMapNode, SceneVisual } from '../types';
import { FONT, SERIF_FONT } from './Theme';

const SPRING_CFG = { damping: 14, stiffness: 150, mass: 0.85 };

const MonolithBackdrop: React.FC<{ w: number; h: number; frame: number; uid: string }> = ({
  w,
  h,
  frame,
  uid,
}) => {
  const beamShift = Math.sin(frame / 60) * 18;
  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}
    >
      <defs>
        <linearGradient id={`${uid}-beam1`} x1="0" y1="0" x2="0.6" y2="1">
          <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.065" />
          <stop offset="65%" stopColor="#FFFFFF" stopOpacity="0.015" />
          <stop offset="100%" stopColor="#050507" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={`${uid}-beam2`} x1="1" y1="0" x2="0.3" y2="1">
          <stop offset="0%" stopColor="#FBBF24" stopOpacity="0.045" />
          <stop offset="70%" stopColor="#050507" stopOpacity="0" />
        </linearGradient>
        <linearGradient id={`${uid}-plinth-top`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#1B1D26" />
          <stop offset="100%" stopColor="#0D0E13" />
        </linearGradient>
        <linearGradient id={`${uid}-plinth-side`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#12141B" />
          <stop offset="100%" stopColor="#07080B" />
        </linearGradient>
      </defs>

      {/* Deep dark base */}
      <rect width={w} height={h} fill="#050507" />

      {/* Architectural 3D stepped monolith plinths */}
      <g opacity="0.88">
        {/* Outer stepped architectural frame */}
        <polygon
          points={`0,${h * 0.72} ${w * 0.24},${h * 0.64} ${w * 0.76},${h * 0.64} ${w},${h * 0.72} ${w},${h} 0,${h}`}
          fill={`url(#${uid}-plinth-side)`}
          stroke="rgba(255,255,255,0.06)"
          strokeWidth="1.5"
        />
        {/* Mid stepped terrace */}
        <polygon
          points={`${w * 0.08},${h * 0.78} ${w * 0.28},${h * 0.70} ${w * 0.72},${h * 0.70} ${w * 0.92},${h * 0.78} ${w * 0.92},${h} ${w * 0.08},${h}`}
          fill="#0E0F14"
          stroke="rgba(255,255,255,0.08)"
          strokeWidth="1.5"
        />
        {/* Upper monolith slab behind hexagon */}
        <polygon
          points={`${w * 0.16},${h * 0.34} ${w * 0.5},${h * 0.27} ${w * 0.84},${h * 0.34} ${w * 0.84},${h * 0.68} ${w * 0.5},${h * 0.74} ${w * 0.16},${h * 0.68}`}
          fill={`url(#${uid}-plinth-top)`}
          opacity="0.62"
          stroke="rgba(255,255,255,0.07)"
          strokeWidth="1.5"
        />
        {/* Subtle vertical monolith pillars left & right */}
        <rect
          x={w * 0.03}
          y={h * 0.16}
          width={w * 0.06}
          height={h * 0.76}
          fill="#0E0F14"
          stroke="rgba(255,255,255,0.045)"
          strokeWidth="1"
          opacity="0.65"
        />
        <rect
          x={w * 0.91}
          y={h * 0.16}
          width={w * 0.06}
          height={h * 0.76}
          fill="#0E0F14"
          stroke="rgba(255,255,255,0.045)"
          strokeWidth="1"
          opacity="0.65"
        />
        {/* Crisp architectural rim hairlines */}
        <line
          x1={w * 0.16}
          y1={h * 0.34}
          x2={w * 0.5}
          y2={h * 0.27}
          stroke="rgba(255,255,255,0.14)"
          strokeWidth="1.5"
        />
        <line
          x1={w * 0.5}
          y1={h * 0.27}
          x2={w * 0.84}
          y2={h * 0.34}
          stroke="rgba(255,255,255,0.09)"
          strokeWidth="1.5"
        />
      </g>

      {/* Dramatic diagonal volumetric light beams */}
      <polygon
        points={`${w * 0.05 + beamShift},0 ${w * 0.34 + beamShift},0 ${w * 0.72},${h} ${w * 0.24},${h}`}
        fill={`url(#${uid}-beam1)`}
      />
      <polygon
        points={`${w * 0.68 - beamShift},0 ${w * 0.94 - beamShift},0 ${w * 0.68},${h} ${w * 0.36},${h}`}
        fill={`url(#${uid}-beam2)`}
      />
    </svg>
  );
};

export const HexMapScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isLandscape = width > height;
  const rawUid = useId();
  const uid = rawUid.replace(/:/g, '');

  const h: HexMapConfig | undefined = v.hexmap;
  if (!h) return null;

  const tSec = frame / fps;
  const nodes: HexMapNode[] = (h.nodes ?? []).slice(0, 6);

  // Geometry
  const cx = isLandscape ? 1280 : 540;
  const cy = isLandscape ? 545 : 1000;
  const R = isLandscape ? 235 : 244;

  // 6 clockwise vertices starting at top (-90 deg)
  const vertices = new Array(6).fill(0).map((_, i) => {
    const angle = -Math.PI / 2 + (i * Math.PI) / 3;
    return {
      x: cx + Math.cos(angle) * R,
      y: cy + Math.sin(angle) * R,
      angle,
    };
  });

  const titleEnter = spring({ frame, fps, config: SPRING_CFG });

  // Convergence rays animation
  const convergeFrame = Math.round(h.convergeSec * fps);
  const isConverging = tSec >= h.convergeSec;
  const rayProg = isConverging
    ? interpolate(tSec - h.convergeSec, [0, 0.48], [0, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      })
    : 0;
  const centerBurst = isConverging
    ? spring({
        frame: Math.max(0, frame - (convergeFrame + Math.round(0.28 * fps))),
        fps,
        config: { damping: 14, stiffness: 140, mass: 0.9 },
      })
    : 0;

  // Node reveal state
  const nodeStates = vertices.map((pt, i) => {
    const node = nodes[i];
    if (!node) {
      return { pt, node: null, visible: false, pop: 0, pulseR: 0, pulseOp: 0 };
    }
    const rFrame = Math.round(node.revealSec * fps);
    const visible = tSec >= node.revealSec;
    const pop = visible
      ? spring({ frame: Math.max(0, frame - rFrame), fps, config: SPRING_CFG })
      : 0;
    const elapsed = Math.max(0, frame - rFrame);
    const pulseR = visible ? interpolate(elapsed, [0, 26], [10, 56], { extrapolateRight: 'clamp' }) : 0;
    const pulseOp = visible ? interpolate(elapsed, [0, 26], [0.78, 0], { extrapolateRight: 'clamp' }) : 0;
    return { pt, node, visible, pop, pulseR, pulseOp };
  });

  // Edge reveal state (edge i connects vertex i -> (i+1)%6)
  const edgeStates = vertices.map((pt, i) => {
    const nextIdx = (i + 1) % 6;
    const targetNode = i < 5 ? nodes[nextIdx] : nodes[5];
    const startSec = targetNode
      ? i < 5
        ? targetNode.revealSec
        : Math.min(targetNode.revealSec + 0.25, Math.max(targetNode.revealSec, h.convergeSec - 0.3))
      : 999;
    const prog =
      tSec >= startSec
        ? interpolate(tSec - startSec, [0, 0.38], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
          })
        : 0;
    return {
      from: pt,
      to: vertices[nextIdx],
      prog,
      accent: nodes[nextIdx]?.accent ?? '#FBBF24',
    };
  });

  // Position text labels cleanly around hexagon with zero clipping
  const renderNodeLabel = (i: number) => {
    const st = nodeStates[i];
    if (!st.node || !st.visible) return null;
    const { pt, node, pop } = st;
    const accent = node.accent ?? '#FBBF24';

    const commonStyle: React.CSSProperties = {
      position: 'absolute',
      opacity: pop,
      pointerEvents: 'none',
    };

    let boxStyle: React.CSSProperties;
    if (i === 0) {
      // Top: centered above vertex
      boxStyle = {
        left: pt.x - 210,
        width: 420,
        top: pt.y - 134,
        textAlign: 'center',
        transform: `translateY(${(1 - pop) * 16}px)`,
      };
    } else if (i === 3) {
      // Bottom: centered below vertex
      boxStyle = {
        left: pt.x - 210,
        width: 420,
        top: pt.y + 34,
        textAlign: 'center',
        transform: `translateY(${(1 - pop) * -16}px)`,
      };
    } else if (i === 1 || i === 2) {
      // Right side (Upper-Right / Lower-Right): left-aligned outside hexagon
      const left = pt.x + 26;
      const maxW = Math.max(200, width - left - 34);
      boxStyle = {
        left,
        width: maxW,
        top: pt.y - (i === 1 ? 58 : 34),
        textAlign: 'left',
        transform: `translateX(${(1 - pop) * -18}px)`,
      };
    } else {
      // Left side (Lower-Left i=4 / Upper-Left i=5): right-aligned outside hexagon
      const rightEdge = pt.x - 26;
      const left = isLandscape ? Math.max(660, rightEdge - 280) : 34;
      const boxW = Math.max(200, rightEdge - left);
      boxStyle = {
        left,
        width: boxW,
        top: pt.y - (i === 5 ? 58 : 34),
        textAlign: 'right',
        transform: `translateX(${(1 - pop) * 18}px)`,
      };
    }

    return (
      <div key={i} style={{ ...commonStyle, ...boxStyle }}>
        <div
          style={{
            fontFamily: FONT,
            fontSize: isLandscape ? 36 : 40,
            fontWeight: 900,
            lineHeight: 1.18,
            color: '#FFFFFF',
            textShadow: '0 4px 18px rgba(0,0,0,0.9)',
          }}
        >
          {node.type}
        </div>
        <div
          style={{
            marginTop: 6,
            fontFamily: FONT,
            fontSize: isLandscape ? 26 : 30,
            fontWeight: 800,
            lineHeight: 1.25,
            color: accent,
            textShadow: `0 0 18px ${accent}55, 0 4px 14px rgba(0,0,0,0.9)`,
          }}
        >
          {node.method}
        </div>
      </div>
    );
  };

  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        backgroundColor: '#050507',
        overflow: 'hidden',
        pointerEvents: 'none',
      }}
    >
      <MonolithBackdrop w={width} h={height} frame={frame} uid={uid} />

      {/* Top Giant Bold Title (or left-column editorial header in landscape) */}
      <div
        style={{
          position: 'absolute',
          top: isLandscape ? 190 : 185,
          left: isLandscape ? 92 : 56,
          right: isLandscape ? undefined : 56,
          width: isLandscape ? 540 : undefined,
          textAlign: isLandscape ? 'left' : 'center',
          transform: `translateY(${(1 - titleEnter) * 14}px)`,
        }}
      >
        <div
          style={{
            fontFamily: SERIF_FONT,
            fontSize: isLandscape ? 72 : 84,
            fontWeight: 900,
            lineHeight: 1.15,
            color: '#FFFFFF',
            letterSpacing: 3,
            textShadow: '0 0 36px rgba(255,255,255,0.22), 0 12px 32px rgba(0,0,0,0.9)',
          }}
        >
          {h.title}
        </div>
        {h.subtitle && (
          <div
            style={{
              marginTop: 18,
              fontFamily: FONT,
              fontSize: isLandscape ? 28 : 32,
              fontWeight: 600,
              color: '#9CA3AF',
              letterSpacing: 2,
            }}
          >
            {h.subtitle}
          </div>
        )}
      </div>

      {/* Center Hexagon SVG Stage */}
      <svg
        viewBox={`0 0 ${width} ${height}`}
        style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', overflow: 'visible' }}
      >
        <defs>
          <radialGradient id={`${uid}-center-burst`} cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.65" />
            <stop offset="45%" stopColor="#FBBF24" stopOpacity="0.22" />
            <stop offset="100%" stopColor="#050507" stopOpacity="0" />
          </radialGradient>
          <filter id={`${uid}-glow`} x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="5" result="b" />
            <feMerge>
              <feMergeNode in="b" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        {/* Faint blueprint ghost hexagon visible from frame 0 */}
        <polygon
          points={vertices.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ')}
          fill="rgba(255,255,255,0.015)"
          stroke="rgba(255,255,255,0.10)"
          strokeWidth="1.5"
          strokeDasharray="6 8"
        />
        <circle
          cx={cx}
          cy={cy}
          r={R * 0.56}
          fill="none"
          stroke="rgba(255,255,255,0.06)"
          strokeWidth="1.2"
        />

        {/* Progressive perimeter edges */}
        {edgeStates.map((e, i) => {
          if (e.prog <= 0) return null;
          const x2 = e.from.x + (e.to.x - e.from.x) * e.prog;
          const y2 = e.from.y + (e.to.y - e.from.y) * e.prog;
          return (
            <line
              key={i}
              x1={e.from.x}
              y1={e.from.y}
              x2={x2}
              y2={y2}
              stroke="rgba(255,255,255,0.72)"
              strokeWidth="2.8"
              strokeLinecap="round"
              filter={`url(#${uid}-glow)`}
            />
          );
        })}

        {/* Converging rays shooting inward from all 6 vertices */}
        {rayProg > 0 &&
          vertices.map((pt, i) => {
            const x2 = pt.x + (cx - pt.x) * rayProg;
            const y2 = pt.y + (cy - pt.y) * rayProg;
            return (
              <line
                key={`ray-${i}`}
                x1={pt.x}
                y1={pt.y}
                x2={x2}
                y2={y2}
                stroke="#FFFFFF"
                strokeWidth="2.4"
                opacity={0.78}
                filter={`url(#${uid}-glow)`}
              />
            );
          })}

        {/* Center radial burst glow */}
        {centerBurst > 0 && (
          <circle
            cx={cx}
            cy={cy}
            r={138 * centerBurst + Math.sin(frame / 10) * 6}
            fill={`url(#${uid}-center-burst)`}
          />
        )}

        {/* 6 Vertices with spring pop + expanding pulse ring */}
        {nodeStates.map((st, i) => {
          if (!st.visible || !st.node) return null;
          const accent = st.node.accent ?? '#FBBF24';
          return (
            <g key={`v-${i}`}>
              {st.pulseOp > 0 && (
                <circle
                  cx={st.pt.x}
                  cy={st.pt.y}
                  r={st.pulseR}
                  fill="none"
                  stroke={accent}
                  strokeWidth="2"
                  opacity={st.pulseOp}
                />
              )}
              <circle
                cx={st.pt.x}
                cy={st.pt.y}
                r={14 * st.pop}
                fill="#0D0E13"
                stroke={accent}
                strokeWidth="3"
                filter={`url(#${uid}-glow)`}
              />
              <circle cx={st.pt.x} cy={st.pt.y} r={5.5 * st.pop} fill="#FFFFFF" />
            </g>
          );
        })}
      </svg>

      {/* Crisp Typography for the 6 Nodes */}
      {vertices.map((_, i) => renderNodeLabel(i))}

      {/* Centered Converged Badge */}
      {centerBurst > 0 && (
        <div
          style={{
            position: 'absolute',
            left: cx,
            top: cy,
            transform: `translate(-50%, -50%) scale(${0.65 + centerBurst * 0.35})`,
            opacity: centerBurst,
            width: 244,
            height: 244,
            borderRadius: '50%',
            background: 'radial-gradient(circle at 35% 30%, rgba(28,30,40,0.96), rgba(9,10,14,0.98))',
            border: '2.5px solid rgba(255,255,255,0.68)',
            boxShadow: '0 0 54px rgba(251,191,36,0.34), 0 18px 46px rgba(0,0,0,0.9)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            textAlign: 'center',
            padding: 18,
          }}
        >
          <div
            style={{
              fontFamily: SERIF_FONT,
              fontSize: 46,
              fontWeight: 900,
              lineHeight: 1.2,
              color: '#FFFFFF',
              whiteSpace: 'pre-line',
              textShadow: '0 0 22px rgba(255,255,255,0.35)',
            }}
          >
            {h.centerLabel}
          </div>
        </div>
      )}
    </div>
  );
};
