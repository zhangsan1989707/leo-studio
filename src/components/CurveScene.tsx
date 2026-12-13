import React, { useId } from 'react';
import { interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { CurveConfig, CurveStage, SceneVisual } from '../types';
import { FONT, MONO, SERIF_FONT, useTheme } from './Theme';
import { LottieBadge, gsapEase, useGsapProgress } from './fx';

const clamp = (v: number, min: number, max: number) => Math.max(min, Math.min(max, v));

interface CurveSample {
  u: number; // 0..1 across full curve
  x: number;
  perceivedVal: number;
  actualVal: number;
  perceivedY: number;
  actualY: number;
}

const RIBBON_PALETTE = [
  'rgba(56, 189, 248, 0.16)',  // cyan
  'rgba(168, 85, 247, 0.14)',  // violet
  'rgba(251, 191, 36, 0.13)',  // amber
  'rgba(255, 59, 48, 0.14)',   // crimson
];

/**
 * Fritsch-Carlson monotone cubic Hermite interpolation:
 * Guarantees C1 smoothness without wild overshoots at sharp peaks or valleys.
 */
const buildMonotoneEvaluator = (xs: number[], ys: number[]) => {
  const n = xs.length;
  if (n === 0) return () => 0;
  if (n === 1) return () => ys[0];

  const d: number[] = [];
  const dx: number[] = [];
  for (let i = 0; i < n - 1; i++) {
    const h = Math.max(1e-6, xs[i + 1] - xs[i]);
    dx.push(h);
    d.push((ys[i + 1] - ys[i]) / h);
  }

  const m: number[] = new Array(n).fill(0);
  m[0] = d[0];
  m[n - 1] = d[n - 2];
  for (let i = 1; i < n - 1; i++) {
    if (d[i - 1] * d[i] <= 0) {
      m[i] = 0;
    } else {
      const w1 = 2 * dx[i] + dx[i - 1];
      const w2 = dx[i] + 2 * dx[i - 1];
      m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]);
    }
  }

  return (x: number): number => {
    if (x <= xs[0]) return ys[0];
    if (x >= xs[n - 1]) return ys[n - 1];
    let idx = 0;
    for (let i = 0; i < n - 1; i++) {
      if (x >= xs[i] && x <= xs[i + 1]) {
        idx = i;
        break;
      }
    }
    const h = dx[idx];
    const t = (x - xs[idx]) / h;
    const t2 = t * t;
    const t3 = t2 * t;
    const h00 = 2 * t3 - 3 * t2 + 1;
    const h10 = t3 - 2 * t2 + t;
    const h01 = -2 * t3 + 3 * t2;
    const h11 = t3 - t2;
    return clamp(h00 * ys[idx] + h10 * h * m[idx] + h01 * ys[idx + 1] + h11 * h * m[idx + 1], 0, 100);
  };
};

interface StageSpan {
  stage: CurveStage;
  idx: number;
  uStart: number;
  uEnd: number;
}

const buildStageSpans = (stages: CurveStage[]): StageSpan[] => {
  const weights = stages.map((s) => Math.max(0.6, s.endSec - s.startSec));
  const total = weights.reduce((a, b) => a + b, 0);
  let acc = 0;
  return stages.map((stage, idx) => {
    const uStart = acc / total;
    acc += weights[idx];
    const uEnd = idx === stages.length - 1 ? 1 : acc / total;
    return { stage, idx, uStart, uEnd };
  });
};

const createCurveEvaluator = (
  spans: StageSpan[],
  pickStart: (s: CurveStage) => number,
  pickEnd: (s: CurveStage) => number
) => {
  const stages = spans.map((sp) => sp.stage);
  const continuous = stages.every(
    (s, i) => i === 0 || Math.abs(pickStart(s) - pickEnd(stages[i - 1])) <= 1.2
  );

  if (continuous) {
    const xs = [0, ...spans.map((sp) => sp.uEnd)];
    const ys = [pickStart(stages[0]), ...stages.map((s) => pickEnd(s))];
    return buildMonotoneEvaluator(xs, ys);
  }

  return (u: number): number => {
    const sp = spans.find((s) => u <= s.uEnd) ?? spans[spans.length - 1];
    const localT = clamp((u - sp.uStart) / Math.max(1e-6, sp.uEnd - sp.uStart), 0, 1);
    const eased = localT * localT * (3 - 2 * localT);
    return pickStart(sp.stage) + (pickEnd(sp.stage) - pickStart(sp.stage)) * eased;
  };
};

const FlowFieldRibbons: React.FC<{
  frame: number;
  w: number;
  h: number;
  uid: string;
}> = ({ frame, w, h, uid }) => {
  const ribbons = new Array(16).fill(0).map((_, i) => {
    const baseY = h * (0.08 + (i / 15) * 0.84);
    const amp = 26 + (i % 4) * 14;
    const freq = 1.2 + (i % 3) * 0.45;
    const speed = (i % 2 === 0 ? 1 : -1) * (0.018 + (i % 5) * 0.005);
    const phase = i * 0.85 + frame * speed;
    const y0 = baseY + Math.sin(phase) * amp;
    const y1 = baseY + Math.cos(phase + freq) * amp * 1.15;
    const y2 = baseY + Math.sin(phase + freq * 2.1) * amp * 1.1;
    const y3 = baseY + Math.cos(phase + freq * 3.0) * amp;
    const x1 = w * 0.33;
    const x2 = w * 0.67;
    const stroke = RIBBON_PALETTE[i % RIBBON_PALETTE.length];
    const strokeWidth = 1.2 + (i % 3) * 0.7;
    const opacity = 0.36 + Math.sin(frame / 45 + i) * 0.14;
    return {
      d: `M -40 ${y0.toFixed(1)} C ${x1.toFixed(1)} ${y1.toFixed(1)}, ${x2.toFixed(1)} ${y2.toFixed(1)}, ${w + 40} ${y3.toFixed(1)}`,
      stroke,
      strokeWidth,
      opacity,
    };
  });

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none' }}
    >
      <defs>
        <filter id={`${uid}-ribbon-blur`} x="-10%" y="-10%" width="120%" height="120%">
          <feGaussianBlur stdDeviation="2.5" />
        </filter>
      </defs>
      <g filter={`url(#${uid}-ribbon-blur)`}>
        {ribbons.map((r, idx) => (
          <path
            key={idx}
            d={r.d}
            fill="none"
            stroke={r.stroke}
            strokeWidth={r.strokeWidth}
            opacity={r.opacity}
          />
        ))}
      </g>
    </svg>
  );
};

export const CurveScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isLandscape = width > height;
  const th = useTheme();
  const rawUid = useId();
  const uid = rawUid.replace(/:/g, '');

  const c: CurveConfig | undefined = v.curve;
  if (!c || !c.stages || c.stages.length === 0) return null;

  const stages = c.stages;
  const spans = buildStageSpans(stages);
  const tSec = frame / fps;

  const evalPerceived = createCurveEvaluator(
    spans,
    (s) => s.perceivedStart,
    (s) => s.perceivedEnd
  );
  const evalActual = createCurveEvaluator(
    spans,
    (s) => s.actualStart,
    (s) => s.actualEnd
  );

  const lastStageEnd = stages[stages.length - 1].endSec;
  const closingStart = c.closingStartSec ?? lastStageEnd;
  const isClosing = tSec >= closingStart;

  let activeIdx = 0;
  for (let i = 0; i < stages.length; i++) {
    if (tSec >= stages[i].startSec) activeIdx = i;
  }
  const activeStage = stages[activeIdx];
  const activeSpan = spans[activeIdx];

  // Progress along curve [0..1]
  let headU = 0.02;
  if (isClosing || tSec >= lastStageEnd) {
    headU = 1;
  } else if (tSec > stages[0].startSec) {
    const localT = clamp(
      (tSec - activeStage.startSec) / Math.max(0.05, activeStage.endSec - activeStage.startSec),
      0,
      1
    );
    headU = clamp(activeSpan.uStart + (activeSpan.uEnd - activeSpan.uStart) * localT, 0.02, 1);
  }

  // Stage SVG coordinates
  const svgW = 1080;
  const svgH = isLandscape ? 660 : 860;
  const xLeft = 80;
  const xRight = 1000;
  const yTop = isLandscape ? 70 : 100;
  const yBottom = isLandscape ? 540 : 690;

  const toX = (u: number) => xLeft + u * (xRight - xLeft);
  const toY = (val: number) => yBottom - (clamp(val, 0, 100) / 100) * (yBottom - yTop);

  const totalSamples = 180;
  const allSamples: CurveSample[] = [];
  for (let i = 0; i <= totalSamples; i++) {
    const u = i / totalSamples;
    const pVal = evalPerceived(u);
    const aVal = evalActual(u);
    allSamples.push({
      u,
      x: toX(u),
      perceivedVal: pVal,
      actualVal: aVal,
      perceivedY: toY(pVal),
      actualY: toY(aVal),
    });
  }

  const headPVal = evalPerceived(headU);
  const headAVal = evalActual(headU);
  const headX = toX(headU);
  const headPY = toY(headPVal);
  const headAY = toY(headAVal);

  const revealedSamples = allSamples.filter((s) => s.u < headU);
  revealedSamples.push({
    u: headU,
    x: headX,
    perceivedVal: headPVal,
    actualVal: headAVal,
    perceivedY: headPY,
    actualY: headAY,
  });

  const buildLinePath = (pts: { x: number; y: number }[]) =>
    pts.map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');

  const fullPerceivedPath = buildLinePath(allSamples.map((s) => ({ x: s.x, y: s.perceivedY })));
  const fullActualPath = buildLinePath(allSamples.map((s) => ({ x: s.x, y: s.actualY })));
  const revPerceivedPath = buildLinePath(revealedSamples.map((s) => ({ x: s.x, y: s.perceivedY })));
  const revActualPath = buildLinePath(revealedSamples.map((s) => ({ x: s.x, y: s.actualY })));

  const gapPolygonPath = (() => {
    if (revealedSamples.length < 2) return '';
    const topPts = revealedSamples.map((s, idx) => `${idx === 0 ? 'M' : 'L'} ${s.x.toFixed(1)} ${s.perceivedY.toFixed(1)}`);
    const botPts = [...revealedSamples]
      .reverse()
      .map((s) => `L ${s.x.toFixed(1)} ${s.actualY.toFixed(1)}`);
    return `${topPts.join(' ')} ${botPts.join(' ')} Z`;
  })();

  // Header & Closing GSAP curves
  const stageEnterFrame = Math.round(activeStage.startSec * fps);
  const stageEnter = useGsapProgress(stageEnterFrame, 18, 'expo.out');

  const closingEnterFrame = Math.round(closingStart * fps);
  const closingP = isClosing ? useGsapProgress(closingEnterFrame, 24, 'power4.out') : 0;

  const headerOpacity = isClosing ? Math.max(0, 1 - closingP * 1.4) : 1;
  const stageZoom = isClosing ? interpolate(closingP, [0, 1], [1, 0.92]) : 1;
  const stageShiftY = isClosing ? interpolate(closingP, [0, 1], [0, isLandscape ? 16 : 36]) : 0;

  // Gap coloration
  const diff = Math.round(headPVal - headAVal);
  const isOver = diff >= 0;
  const diffColor = isOver ? '#FF453A' : '#A855F7';
  const diffLabel = isOver ? `高估 ${diff}` : `低估 ${Math.abs(diff)}`;

  // Stage-specific visual effect intensity
  const stageLocalT = clamp(
    (tSec - activeStage.startSec) / Math.max(0.2, activeStage.endSec - activeStage.startSec),
    0,
    1
  );
  const effectFade = isClosing
    ? Math.max(0, 1 - closingP * 1.5)
    : interpolate(stageLocalT, [0, 0.14, 0.88, 1], [0.25, 1, 1, 0.9], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });

  // Precompute landmark pill positions for any stage with stageBadge
  const landmarkBadges = spans
    .filter((sp) => Boolean(sp.stage.stageBadge))
    .map((sp) => {
      const s = sp.stage;
      const isPeak = s.effect === 'peak' || (s.perceivedEnd >= 75 && s.perceivedEnd >= s.perceivedStart);
      const isValley = s.perceivedEnd <= 25 && s.perceivedEnd <= s.perceivedStart;
      // Search extremum sample inside span for precise placement
      let anchorU = sp.uStart + (sp.uEnd - sp.uStart) * 0.88;
      if (isPeak) {
        let bestV = -1;
        for (let k = 0; k <= 24; k++) {
          const uu = sp.uStart + ((sp.uEnd - sp.uStart) * k) / 24;
          const v2 = evalPerceived(uu);
          if (v2 > bestV) {
            bestV = v2;
            anchorU = uu;
          }
        }
      } else if (isValley) {
        let bestV = 101;
        for (let k = 0; k <= 24; k++) {
          const uu = sp.uStart + ((sp.uEnd - sp.uStart) * k) / 24;
          const v2 = evalPerceived(uu);
          if (v2 < bestV) {
            bestV = v2;
            anchorU = uu;
          }
        }
      } else {
        anchorU = sp.uStart + (sp.uEnd - sp.uStart) * 0.65;
      }

      const triggerSec = s.startSec + (s.endSec - s.startSec) * 0.48;
      const visible = tSec >= triggerSec || isClosing;
      const trigF = Math.round(triggerSec * fps);
      const popRaw = Math.max(0, Math.min(1, (frame - trigF) / 16));
      const pop = visible ? gsapEase('back.out(1.85)', popRaw) : 0;
      const anchorVal = evalPerceived(anchorU);
      return {
        label: s.stageBadge!,
        color: s.badgeColor ?? '#FBBF24',
        x: clamp(toX(anchorU), 160, 920),
        y: toY(anchorVal),
        above: !isValley,
        pop,
        visible,
      };
    });

  // Render stage-specific overlay inside SVG
  const renderStageEffect = () => {
    const eff = activeStage.effect;
    if (!eff || isClosing) return null;

    if (eff === 'peak') {
      const pulse = 1 + Math.sin(frame / 10) * 0.14;
      return (
        <g opacity={effectFade}>
          <line
            x1={headX}
            y1={headPY}
            x2={headX}
            y2={headAY}
            stroke="#FBBF24"
            strokeWidth="2"
            strokeDasharray="6 6"
            opacity="0.7"
          />
          <circle cx={headX} cy={headPY} r={28 * pulse} fill="rgba(251,191,36,0.18)" />
          <circle cx={headX} cy={headPY} r={46 * pulse} fill="none" stroke="rgba(251,191,36,0.35)" strokeWidth="1.5" />
        </g>
      );
    }

    if (eff === 'crowd_waves') {
      // 12 glowing blue competitor waves sweeping above the declining curve
      const waves = new Array(12).fill(0).map((_, idx) => {
        const yOff = 12 + idx * 24;
        const drift = Math.sin(frame / 18 + idx * 0.6) * 14;
        const pts: string[] = [];
        for (let step = 0; step <= 24; step++) {
          const uu = step / 24;
          const px = xLeft + uu * (xRight - xLeft);
          const py =
            yTop +
            45 +
            yOff +
            Math.sin(uu * Math.PI * 2.5 + frame * 0.045 + idx * 0.55) * (16 + (idx % 3) * 6) +
            drift * 0.35;
          pts.push(`${step === 0 ? 'M' : 'L'} ${px.toFixed(1)} ${py.toFixed(1)}`);
        }
        return {
          d: pts.join(' '),
          opacity: 0.18 + (idx % 4) * 0.08,
          width: idx % 3 === 0 ? 2.4 : 1.5,
        };
      });
      return (
        <g opacity={effectFade}>
          {waves.map((w, idx) => (
            <path
              key={idx}
              d={w.d}
              fill="none"
              stroke={idx % 2 === 0 ? '#38BDF8' : '#60A5FA'}
              strokeWidth={w.width}
              opacity={w.opacity}
              filter={`url(#${uid}-glow)`}
            />
          ))}
        </g>
      );
    }

    if (eff === 'mirrors') {
      const labels =
        activeStage.mirrorLabels && activeStage.mirrorLabels.length > 0
          ? activeStage.mirrorLabels
          : ['爸妈眼里的我', '老师眼里的我', '喜欢的人眼里的我', '同事眼里的我'];
      const planes = [
        { cx: 230, cy: 250, rot: -12, w: 185, h: 112 },
        { cx: 790, cy: 230, rot: 10, w: 185, h: 112 },
        { cx: 255, cy: 505, rot: 8, w: 195, h: 112 },
        { cx: 780, cy: 485, rot: -9, w: 195, h: 112 },
      ];
      return (
        <g opacity={effectFade}>
          {planes.map((pl, idx) => {
            const label = labels[idx % labels.length];
            const bob = Math.sin(frame / 22 + idx * 1.4) * 6;
            const starPulse = 0.7 + Math.sin(frame / 12 + idx) * 0.3;
            return (
              <g key={idx} transform={`translate(${pl.cx}, ${pl.cy + bob}) rotate(${pl.rot})`}>
                <line
                  x1="0"
                  y1="0"
                  x2={headX - pl.cx}
                  y2={headPY - (pl.cy + bob)}
                  stroke="rgba(255,255,255,0.12)"
                  strokeWidth="1.2"
                  strokeDasharray="4 6"
                />
                <rect
                  x={-pl.w / 2}
                  y={-pl.h / 2}
                  width={pl.w}
                  height={pl.h}
                  rx="16"
                  fill="rgba(16, 18, 28, 0.78)"
                  stroke="rgba(255,255,255,0.34)"
                  strokeWidth="1.8"
                />
                <polygon
                  points={`-${pl.w / 2 - 12},-${pl.h / 2 - 6} ${pl.w / 2 - 36},-${pl.h / 2 - 6} -${pl.w / 2 - 12},${pl.h / 2 - 22}`}
                  fill="rgba(255,255,255,0.06)"
                />
                {/* Glowing mirror star */}
                <circle cx="0" cy="-16" r={10 * starPulse} fill="rgba(168,85,247,0.35)" />
                <path
                  d="M 0 -28 L 4 -19 L 13 -16 L 4 -13 L 0 -4 L -4 -13 L -13 -16 L -4 -19 Z"
                  fill="#F5F5F7"
                  filter={`url(#${uid}-glow)`}
                />
                <text
                  x="0"
                  y="28"
                  textAnchor="middle"
                  fill="#E5E7EB"
                  fontSize="20"
                  fontWeight="700"
                  fontFamily={FONT}
                >
                  {label}
                </text>
              </g>
            );
          })}
        </g>
      );
    }

    if (eff === 'impostor_ring') {
      const rings = [58, 96, 136, 178];
      const text = activeStage.ringText ?? '都是装出来的';
      return (
        <g opacity={effectFade}>
          {rings.map((r, idx) => {
            const pulse = r + Math.sin(frame / 14 - idx * 0.7) * 7;
            const op = 0.75 - idx * 0.16;
            return (
              <circle
                key={idx}
                cx={headX}
                cy={headPY}
                r={pulse}
                fill="none"
                stroke={idx % 2 === 0 ? '#A855F7' : '#F5F5F7'}
                strokeWidth={idx === 0 ? 3 : 1.8}
                strokeDasharray={idx % 2 === 1 ? '8 7' : undefined}
                opacity={op}
                filter={`url(#${uid}-glow)`}
              />
            );
          })}
          <g transform={`translate(${clamp(headX, 190, 890)}, ${Math.max(yTop + 26, headPY - 108)})`}>
            <rect
              x="-126"
              y="-26"
              width="252"
              height="46"
              rx="23"
              fill="rgba(24, 16, 40, 0.9)"
              stroke="#A855F7"
              strokeWidth="2"
            />
            <text
              x="0"
              y="4"
              textAnchor="middle"
              fill="#F5F3FF"
              fontSize="24"
              fontWeight="800"
              fontFamily={FONT}
            >
              {text}
            </text>
          </g>
        </g>
      );
    }

    if (eff === 'helix') {
      // Rainbow dual-helix intertwining smoothly along the rising slope up to headU
      const startU = Math.max(0.35, activeSpan.uStart - 0.12);
      const endU = headU;
      const steps = 48;
      const strandA: string[] = [];
      const strandB: string[] = [];
      const rungs: { x1: number; y1: number; x2: number; y2: number; op: number }[] = [];

      for (let i = 0; i <= steps; i++) {
        const frac = i / steps;
        const uu = startU + (endU - startU) * frac;
        const cx = toX(uu);
        const cy = toY(evalPerceived(uu));
        const theta = frac * Math.PI * 5 - frame * 0.08;
        const amp = 22 * Math.sin(frac * Math.PI);
        const y1 = cy + Math.sin(theta) * amp;
        const y2 = cy - Math.sin(theta) * amp;
        strandA.push(`${i === 0 ? 'M' : 'L'} ${cx.toFixed(1)} ${y1.toFixed(1)}`);
        strandB.push(`${i === 0 ? 'M' : 'L'} ${cx.toFixed(1)} ${y2.toFixed(1)}`);
        if (i % 4 === 0 && i > 0 && i < steps) {
          rungs.push({ x1: cx, y1, x2: cx, y2, op: 0.35 });
        }
      }

      return (
        <g opacity={effectFade}>
          {rungs.map((r, idx) => (
            <line
              key={idx}
              x1={r.x1}
              y1={r.y1}
              x2={r.x2}
              y2={r.y2}
              stroke="rgba(255,255,255,0.45)"
              strokeWidth="1.5"
              opacity={r.op}
            />
          ))}
          <path
            d={strandA.join(' ')}
            fill="none"
            stroke={`url(#${uid}-rainbow)`}
            strokeWidth="3.5"
            filter={`url(#${uid}-glow)`}
          />
          <path
            d={strandB.join(' ')}
            fill="none"
            stroke="#34D399"
            strokeWidth="2.8"
            opacity="0.85"
            filter={`url(#${uid}-glow)`}
          />
        </g>
      );
    }

    return null;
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
      {/* Subtle dark ambient gradient + 16 flow-field ribbons */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(ellipse 75% 55% at 50% 45%, rgba(30, 32, 48, 0.32) 0%, rgba(5, 5, 7, 0.96) 76%)',
        }}
      />
      <FlowFieldRibbons frame={frame} w={width} h={height} uid={uid} />

      {/* Top Typography Zone (y=150..460 in portrait, compact in landscape) */}
      <div
        style={{
          position: 'absolute',
          top: isLandscape ? 42 : 148,
          left: isLandscape ? 88 : 64,
          right: isLandscape ? 88 : 64,
          opacity: headerOpacity,
          transform: `translateY(${(1 - stageEnter) * 14}px)`,
          display: 'flex',
          flexDirection: 'column',
          alignItems: isLandscape ? 'flex-start' : 'center',
          textAlign: isLandscape ? 'left' : 'center',
        }}
      >
        {(c.topLabel || activeStage.tag) && (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 12,
              fontFamily: FONT,
              fontSize: isLandscape ? 20 : 24,
              fontWeight: 700,
              letterSpacing: 3,
              color: th.muted,
              marginBottom: 10,
            }}
          >
            <LottieBadge
              preset={activeStage.effect === 'peak' ? 'sparkle' : activeStage.effect === 'impostor_ring' ? 'alert' : 'pulse'}
              size={28}
              start={stageEnterFrame}
              style={{ flexShrink: 0 }}
            />
            {c.topLabel && <span style={{ color: 'rgba(255,255,255,0.45)' }}>{c.topLabel}</span>}
            {c.topLabel && activeStage.tag && <span style={{ opacity: 0.35 }}>·</span>}
            {activeStage.tag && <span>{activeStage.tag}</span>}
          </div>
        )}
        <div
          style={{
            fontFamily: SERIF_FONT,
            fontSize: isLandscape ? 54 : 72,
            fontWeight: 900,
            lineHeight: 1.14,
            color: '#FFFFFF',
            letterSpacing: 2,
            textShadow: '0 10px 30px rgba(0,0,0,0.85)',
          }}
        >
          {activeStage.title}
        </div>
        {activeStage.citation && (
          <div
            style={{
              marginTop: 12,
              paddingTop: 10,
              borderTop: '1px solid rgba(255,255,255,0.16)',
              fontFamily: FONT,
              fontSize: isLandscape ? 18 : 22,
              fontWeight: 600,
              color: 'rgba(255,255,255,0.58)',
              letterSpacing: 1.5,
            }}
          >
            {activeStage.citation}
          </div>
        )}
        {activeStage.headline && (
          <div
            style={{
              marginTop: isLandscape ? 12 : 20,
              fontFamily: FONT,
              fontSize: isLandscape ? 30 : 44,
              fontWeight: 800,
              lineHeight: 1.32,
              color: '#F5F5F7',
              maxWidth: isLandscape ? 1100 : 940,
              textShadow: '0 4px 20px rgba(0,0,0,0.85)',
            }}
          >
            {activeStage.headline}
          </div>
        )}
      </div>

      {/* Closing Giant Question (y=260 in portrait) */}
      {isClosing && (
        <div
          style={{
            position: 'absolute',
            top: isLandscape ? 72 : 240,
            left: 64,
            right: 64,
            textAlign: 'center',
            opacity: closingP,
            transform: `translateY(${(1 - closingP) * 20}px)`,
          }}
        >
          <div
            style={{
              fontFamily: SERIF_FONT,
              fontSize: isLandscape ? 58 : 74,
              fontWeight: 900,
              lineHeight: 1.24,
              color: '#FFFFFF',
              letterSpacing: 2,
              textShadow: '0 0 42px rgba(255,255,255,0.34), 0 12px 34px rgba(0,0,0,0.9)',
            }}
          >
            {c.closingQuestion}
          </div>
        </div>
      )}

      {/* Main Curve Visual Stage (y=500..1360 in portrait) */}
      <div
        style={{
          position: 'absolute',
          top: isLandscape ? 235 : 500,
          left: '50%',
          width: isLandscape ? 1480 : 1080,
          height: isLandscape ? 660 : 860,
          transform: `translateX(-50%) translateY(${stageShiftY}px) scale(${stageZoom})`,
          transformOrigin: 'center center',
        }}
      >
        <svg viewBox={`0 0 ${svgW} ${svgH}`} style={{ width: '100%', height: '100%', overflow: 'visible' }}>
          <defs>
            <linearGradient id={`${uid}-gap-over`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={isOver ? '#FF453A' : '#A855F7'} stopOpacity="0.34" />
              <stop offset="100%" stopColor={isOver ? '#FBBF24' : '#38BDF8'} stopOpacity="0.06" />
            </linearGradient>
            <linearGradient id={`${uid}-rainbow`} x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#A855F7" />
              <stop offset="50%" stopColor="#38BDF8" />
              <stop offset="100%" stopColor="#34D399" />
            </linearGradient>
            <linearGradient id={`${uid}-perceived-grad`} x1="0" y1="0" x2="1" y2="0">
              <stop offset="0%" stopColor="#FBBF24" />
              <stop offset="48%" stopColor="#A855F7" />
              <stop offset="100%" stopColor="#34D399" />
            </linearGradient>
            <radialGradient id={`${uid}-spark`} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#FFFFFF" stopOpacity="1" />
              <stop offset="45%" stopColor="#FFFFFF" stopOpacity="0.45" />
              <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
            </radialGradient>
            <filter id={`${uid}-glow`} x="-35%" y="-35%" width="170%" height="170%">
              <feGaussianBlur stdDeviation="5" result="b" />
              <feMerge>
                <feMergeNode in="b" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Subtle horizontal coordinate grid */}
          {[0, 25, 50, 75, 100].map((v2) => {
            const yy = toY(v2);
            return (
              <g key={v2}>
                <line
                  x1={xLeft}
                  y1={yy}
                  x2={xRight}
                  y2={yy}
                  stroke="rgba(255,255,255,0.07)"
                  strokeWidth="1.2"
                  strokeDasharray={v2 === 0 ? undefined : '4 8'}
                />
                <text
                  x={xLeft - 14}
                  y={yy + 6}
                  textAnchor="end"
                  fill="rgba(255,255,255,0.28)"
                  fontSize="18"
                  fontFamily={MONO}
                >
                  {v2}
                </text>
              </g>
            );
          })}

          {/* Ghosted baseline preview of full curves */}
          <path d={fullActualPath} fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth="2.5" strokeDasharray="7 7" />
          <path d={fullPerceivedPath} fill="none" stroke="rgba(255,255,255,0.09)" strokeWidth="3" />

          {/* Shaded gap polygon between perceived & actual */}
          {gapPolygonPath && <path d={gapPolygonPath} fill={`url(#${uid}-gap-over)`} />}

          {/* Stage-specific overlay (crowd_waves / mirrors / impostor_ring / helix / peak) */}
          {renderStageEffect()}

          {/* Revealed actual curve (dashed luminous line) */}
          <path
            d={revActualPath}
            fill="none"
            stroke="rgba(226, 232, 240, 0.72)"
            strokeWidth="3.5"
            strokeDasharray="10 8"
            strokeLinecap="round"
          />

          {/* Revealed perceived curve (thick glowing gradient line) */}
          <path
            d={revPerceivedPath}
            fill="none"
            stroke={`url(#${uid}-perceived-grad)`}
            strokeWidth="6"
            strokeLinecap="round"
            strokeLinejoin="round"
            filter={`url(#${uid}-glow)`}
          />

          {/* Vertical gap indicator line at leading tip */}
          <line
            x1={headX}
            y1={headPY}
            x2={headX}
            y2={headAY}
            stroke={diffColor}
            strokeWidth="2.2"
            strokeDasharray="4 4"
            opacity={0.78}
          />

          {/* Leading tip glowing sparks */}
          <circle cx={headX} cy={headAY} r="6" fill="#E2E8F0" opacity="0.9" />
          <circle cx={headX} cy={headPY} r={26 + Math.sin(frame / 8) * 4} fill={`url(#${uid}-spark)`} />
          <circle cx={headX} cy={headPY} r="8" fill="#FFFFFF" filter={`url(#${uid}-glow)`} />

          {/* Persistent Landmark Stage Pill Badges */}
          {landmarkBadges.map((b, idx) => {
            if (!b.visible) return null;
            const pillY = b.above ? Math.max(36, b.y - 46) : Math.min(svgH - 96, b.y + 48);
            const pillW = Math.max(128, Array.from(b.label).length * 26 + 34);
            return (
              <g
                key={idx}
                transform={`translate(${b.x}, ${pillY}) scale(${0.75 + b.pop * 0.25})`}
                opacity={b.pop}
              >
                <line
                  x1="0"
                  y1={b.above ? 22 : -22}
                  x2="0"
                  y2={b.y - pillY}
                  stroke={b.color}
                  strokeWidth="1.8"
                  strokeDasharray="3 4"
                  opacity="0.7"
                />
                <rect
                  x={-pillW / 2}
                  y="-22"
                  width={pillW}
                  height="44"
                  rx="22"
                  fill="rgba(12, 13, 18, 0.92)"
                  stroke={b.color}
                  strokeWidth="2.2"
                  filter={`url(#${uid}-glow)`}
                />
                <text
                  x="0"
                  y="7"
                  textAnchor="middle"
                  fill={b.color}
                  fontSize="24"
                  fontWeight="800"
                  fontFamily={FONT}
                >
                  {b.label}
                </text>
              </g>
            );
          })}

          {/* Bottom live animated telemetry strip inside stage */}
          <g transform={`translate(540, ${svgH - 58})`}>
            <rect
              x="-445"
              y="-36"
              width="890"
              height="72"
              rx="18"
              fill="rgba(14, 15, 22, 0.86)"
              stroke="rgba(255,255,255,0.12)"
              strokeWidth="1.5"
            />
            <text
              x="-300"
              y="8"
              textAnchor="middle"
              fill="#F5F5F7"
              fontSize="26"
              fontWeight="700"
              fontFamily={FONT}
            >
              我眼中的自己{' '}
              <tspan fill="#FBBF24" fontFamily={MONO} fontWeight="900" fontSize="30">
                {Math.round(headPVal)}
              </tspan>
            </text>
            <line x1="-115" y1="-18" x2="-115" y2="18" stroke="rgba(255,255,255,0.14)" strokeWidth="1.5" />
            <text
              x="25"
              y="8"
              textAnchor="middle"
              fill="#CBD5E1"
              fontSize="26"
              fontWeight="700"
              fontFamily={FONT}
            >
              实际水平{' '}
              <tspan fill="#E2E8F0" fontFamily={MONO} fontWeight="900" fontSize="30">
                {Math.round(headAVal)}
              </tspan>
            </text>
            <line x1="165" y1="-18" x2="165" y2="18" stroke="rgba(255,255,255,0.14)" strokeWidth="1.5" />
            <text
              x="310"
              y="8"
              textAnchor="middle"
              fill={diffColor}
              fontSize="28"
              fontWeight="900"
              fontFamily={FONT}
            >
              {diffLabel}
            </text>
          </g>
        </svg>
      </div>
    </div>
  );
};
