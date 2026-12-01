import React, { useContext } from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { evolvePath } from '@remotion/paths';
import { SceneItem, SceneVisual, CueText } from '../types';
import { FONT, MONO, SERIF_FONT, STROKE, toneColor, useTheme } from './Theme';
import {
  CountUp,
  Kicker,
  LightSweep,
  Marker,
  Pop,
  SceneCtx,
  Slam,
  Sticker,
  TitleReveal,
  resolveCue,
  useCue,
  usePop,
} from './fx';
import { Sfx } from './Sfx';
import { StickmanScene } from './StickmanScene';
import { DiagramScene } from './DiagramScene';
import { RiemannScene } from './RiemannScene';
import { VideoScene } from './VideoScene';

const shakeOf = (frame: number, start: number, strength = 16, n = 12) => {
  const t = frame - start;
  if (t < 0 || t > n) return { x: 0, y: 0 };
  const d = 1 - t / n;
  return { x: Math.sin(t * 2.7) * strength * d, y: Math.cos(t * 3.3) * strength * 0.7 * d };
};

const Box: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <div
    style={{
      position: 'absolute',
      top: 240,
      left: 56,
      right: 56,
      height: 1000,
      fontFamily: FONT,
      display: 'flex',
      flexDirection: 'column',
      ...style,
    }}
  >
    {children}
  </div>
);

const Header: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const titleStart = useCue(v.titleAt, 4);
  return (
    <div style={{ marginBottom: 34 }}>
      {v.kicker && <Kicker text={v.kicker} start={0} />}
      {v.title && (
        <div style={{ marginTop: 22 }}>
          <TitleReveal text={v.title} start={titleStart} size={70} />
        </div>
      )}
    </div>
  );
};

const StickerLayer: React.FC<{ v: SceneVisual; fallback: number; style?: React.CSSProperties }> = ({
  v,
  fallback,
  style,
}) => {
  const at = useCue(v.sticker?.at, fallback);
  if (!v.sticker) return null;
  return (
    <>
      <Sticker start={at} emoji={v.sticker.emoji} text={v.sticker.text} style={{ right: -10, top: -40, ...style }} />
      <Sfx kind="pop" at={at} volume={0.55} />
    </>
  );
};

/* ============ 1. HOOK：大字砸屏 ============ */
const HookLine: React.FC<{ line: CueText; start: number }> = ({ line, start }) => {
  const th = useTheme();
  return (
    <>
      <Slam start={start} style={{ textAlign: 'center' }}>
        <span
          style={{
            fontFamily: th.serifTitle ? SERIF_FONT : FONT,
            fontSize: line.tone === 'yellow' || line.tone === 'red' ? 114 : 92,
            fontWeight: 900,
            lineHeight: 1.15,
            color: toneColor(line.tone ?? 'white', th),
            ...(th.isLight ? {} : STROKE(10, th.captionStroke)),
            textShadow: th.isLight ? '0 8px 24px rgba(0,0,0,0.08)' : '0 12px 30px rgba(0,0,0,0.8)',
          }}
        >
          {line.text}
        </span>
      </Slam>
      <Sfx kind="hit" at={start} volume={0.6} />
    </>
  );
};

const HookScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v, duration }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const lines = v.lines ?? [];
  // 首帧即高潮：lines[0] 强制第 0 帧立刻砸屏并触发重击音效，避免信息流前 1 秒画面冷启动
  const starts = lines.map((l, i) => (i === 0 ? 0 : resolveCue(words, fps, l.at, 2 + i * 16)));
  const statStart = resolveCue(words, fps, v.stat?.at, 2 + lines.length * 16);
  let sx = 0;
  let sy = 0;
  [...starts, statStart].forEach((s) => {
    const k = shakeOf(frame, s);
    sx += k.x;
    sy += k.y;
  });
  const bgScale = interpolate(frame, [0, Math.max(30, duration)], [1.04, 1.14], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const bgSrc = v.bgImage ? (/^https?:\/\//i.test(v.bgImage) ? v.bgImage : staticFile(v.bgImage)) : null;
  return (
    <>
      {bgSrc && (
        <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', pointerEvents: 'none' }}>
          <Img
            src={bgSrc}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              transform: `scale(${bgScale})`,
              opacity: th.isLight ? 0.22 : 0.30,
              filter: 'saturate(1.15)',
            }}
          />
          <div
            style={{
              position: 'absolute',
              inset: 0,
              background: th.isLight
                ? `radial-gradient(circle at center, rgba(245,245,247,0.45) 0%, ${th.bg} 82%)`
                : `radial-gradient(circle at center, rgba(10,10,11,0.35) 0%, ${th.bg} 85%)`,
            }}
          />
        </div>
      )}
      <Box style={{ justifyContent: 'center', alignItems: 'center', transform: `translate(${sx}px, ${sy}px)` }}>
      {v.kicker && (
        <div style={{ position: 'absolute', top: 10, left: 0 }}>
          <Kicker text={v.kicker} />
        </div>
      )}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18, alignItems: 'center' }}>
        {lines.map((l, i) => (
          <HookLine key={i} line={l} start={starts[i]} />
        ))}
      </div>
      {v.stat && frame >= statStart && (
        <Pop start={statStart} style={{ marginTop: 40, textAlign: 'center' }}>
          <div
            style={{
              position: 'relative',
              background: th.accent,
              color: th.accentText,
              padding: '18px 46px 24px',
              borderRadius: th.radius,
              transform: th.skewKicker ? 'rotate(-2deg)' : 'none',
              boxShadow: `0 20px 60px ${th.accentGlow}`,
              overflow: 'hidden',
            }}
          >
            <CountUp
              start={statStart}
              value={v.stat.value}
              decimals={v.stat.decimals}
              prefix={v.stat.prefix}
              suffix={v.stat.suffix}
              style={{ fontSize: 146, fontWeight: 900, lineHeight: 1 }}
            />
            <div style={{ fontSize: 38, fontWeight: 900, marginTop: 6 }}>{v.stat.label}</div>
            <LightSweep start={statStart + 10} every={60} />
          </div>
          <Sfx kind="hit" at={statStart} volume={0.7} />
        </Pop>
      )}
      <StickerLayer v={v} fallback={30} style={{ top: 60 }} />
    </Box>
    </>
  );
};

/* ============ 2. VERSUS：上下对撞 ============ */
const VsCard: React.FC<{
  side: NonNullable<SceneVisual['left']>;
  start: number;
  tone: 'red' | 'yellow';
  from: 'left' | 'right';
  loserStampAt?: number;
}> = ({ side, start, tone, from, loserStampAt }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const color = tone === 'red' ? th.red : th.accent;
  const stampPop = usePop(loserStampAt ?? 0, { damping: 9, stiffness: 240 });
  const stamp = loserStampAt !== undefined ? stampPop : 0;
  return (
    <Pop start={start} from={from}>
      <div
        style={{
          position: 'relative',
          background: th.card,
          border: `${th.isLight ? 3 : 4}px solid ${color}`,
          borderRadius: th.radius,
          padding: '26px 32px',
          boxShadow: tone === 'yellow' ? `0 16px 48px ${th.accentGlow}` : th.cardShadow,
          overflow: 'hidden',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div>
            {side.tag && <div style={{ color, fontSize: 28, fontWeight: 900 }}>{side.tag}</div>}
            <div style={{ color: th.text, fontSize: 48, fontWeight: 900 }}>{side.name}</div>
          </div>
          {side.badge && (
            <div
              style={{
                background: color,
                color: tone === 'red' ? '#fff' : th.accentText,
                fontSize: 32,
                fontWeight: 900,
                padding: '8px 18px',
                borderRadius: th.isLight ? 999 : 14,
              }}
            >
              {side.badge}
            </div>
          )}
        </div>
        <div style={{ marginTop: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          {side.points.map((p, i) => (
            <VsPoint key={i} p={p} fallback={start + 10 + i * 12} tone={tone} />
          ))}
        </div>
        {tone === 'yellow' && <LightSweep start={start + 12} every={70} />}
        {loserStampAt !== undefined && frame >= loserStampAt && (
          <div
            style={{
              position: 'absolute',
              right: 30,
              bottom: 20,
              transform: `rotate(-14deg) scale(${interpolate(stamp, [0, 1], [2.4, 1])})`,
              opacity: stamp,
              border: `6px solid ${th.red}`,
              color: th.red,
              fontSize: 54,
              fontWeight: 900,
              padding: '2px 18px',
              borderRadius: 12,
              background: th.stampBg,
            }}
          >
            淘汰
          </div>
        )}
      </div>
    </Pop>
  );
};

const VsPoint: React.FC<{ p: CueText; fallback: number; tone: 'red' | 'yellow' }> = ({ p, fallback, tone }) => {
  const th = useTheme();
  const at = useCue(p.at, fallback);
  return (
    <Pop start={at} from="up">
      <div
        style={{
          display: 'flex',
          gap: 14,
          alignItems: 'flex-start',
          color: th.pointText,
          fontSize: 35,
          fontWeight: 700,
          lineHeight: 1.35,
        }}
      >
        <span style={{ color: tone === 'red' ? th.red : th.accent, fontWeight: 900 }}>
          {tone === 'red' ? '✗' : '✓'}
        </span>
        <span>{p.text}</span>
      </div>
    </Pop>
  );
};

const VersusScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const lStart = useCue(v.left?.at, 8);
  const rStart = useCue(v.right?.at, 60);
  const vStart = useCue(v.verdict?.at, rStart + 40);
  const vs = usePop(rStart - 4, { damping: 8, stiffness: 260 });
  const sh = shakeOf(frame, rStart - 4, 20);
  return (
    <Box style={{ transform: `translate(${sh.x}px, ${sh.y}px)` }}>
      <Header v={v} />
      {v.left && <VsCard side={v.left} start={lStart} tone="red" from="left" loserStampAt={vStart} />}
      <div style={{ height: 70, display: 'flex', justifyContent: 'center', alignItems: 'center', zIndex: 5 }}>
        {frame >= rStart - 4 && (
          <div
            style={{
              width: 116,
              height: 116,
              borderRadius: '50%',
              background: th.accent,
              color: th.accentText,
              fontSize: 56,
              fontWeight: 900,
              fontStyle: 'italic',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              transform: `scale(${interpolate(vs, [0, 1], [3, 1])}) rotate(${interpolate(vs, [0, 1], [-90, -8])}deg)`,
              boxShadow: `0 0 36px ${th.accentGlow}`,
              border: `6px solid ${th.bg}`,
            }}
          >
            VS
          </div>
        )}
      </div>
      <Sfx kind="hit" at={rStart - 4} volume={0.7} />
      {v.right && <VsCard side={v.right} start={rStart} tone="yellow" from="right" />}
      {v.verdict && frame >= vStart && (
        <Pop start={vStart} from="up" style={{ marginTop: 30, textAlign: 'center' }}>
          <div style={{ fontSize: 42, fontWeight: 900, color: th.text }}>
            <Marker start={vStart + 2}>{v.verdict.text}</Marker>
          </div>
          <Sfx kind="ding" at={vStart} volume={0.5} />
        </Pop>
      )}
      <StickerLayer v={v} fallback={rStart + 20} style={{ top: 160 }} />
    </Box>
  );
};

/* ============ 3. FLOW：连线生长 + 光点流动 ============ */
const FlowNode: React.FC<{
  node: NonNullable<SceneVisual['nodes']>[number];
  start: number;
  active: boolean;
  idx: number;
}> = ({ node, start, active, idx }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const glow = active ? 0.6 + Math.sin(frame / 5) * 0.25 : 0;
  return (
    <Pop start={start} from={idx % 2 === 0 ? 'left' : 'right'}>
      <div
        style={{
          position: 'relative',
          display: 'flex',
          alignItems: 'center',
          gap: 26,
          background: active ? th.cardActive : th.card,
          border: `${th.isLight ? 3 : 4}px solid ${active ? th.accent : th.cardBorder}`,
          borderRadius: th.radius,
          padding: '22px 28px',
          boxShadow: active ? `0 12px ${38 * glow}px ${th.accentGlow}` : th.cardShadow,
          overflow: 'hidden',
        }}
      >
        <div
          style={{
            width: 100,
            height: 100,
            borderRadius: th.isLight ? 26 : 22,
            background: active ? th.accent : th.bg2,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: 56,
            flexShrink: 0,
          }}
        >
          {node.icon}
        </div>
        <div>
          <div style={{ color: active ? th.accent : th.text, fontSize: 44, fontWeight: 900 }}>{node.title}</div>
          {node.desc && <div style={{ color: th.muted, fontSize: 31, fontWeight: 700, marginTop: 6 }}>{node.desc}</div>}
        </div>
        {active && <LightSweep start={start} every={50} />}
      </div>
      <Sfx kind="pop" at={start} volume={0.45} />
    </Pop>
  );
};

const Connector: React.FC<{ from: number; to: number }> = ({ from, to }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const p = interpolate(frame, [from, Math.max(from + 6, to)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const path = 'M 60 0 L 60 70';
  const ev = evolvePath(p, path);
  const dotY = 70 * p;
  return (
    <svg width={120} height={70} style={{ marginLeft: 50, overflow: 'visible' }}>
      <path d={path} stroke={th.line} strokeWidth={8} strokeDasharray="10 10" fill="none" />
      <path
        d={path}
        stroke={th.accent}
        strokeWidth={8}
        strokeLinecap="round"
        fill="none"
        strokeDasharray={ev.strokeDasharray}
        strokeDashoffset={ev.strokeDashoffset}
      />
      {p > 0 && p < 1 && (
        <circle cx={60} cy={dotY} r={14} fill={th.accent} style={{ filter: `drop-shadow(0 0 12px ${th.accent})` }} />
      )}
    </svg>
  );
};

const FlowScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const nodes = v.nodes ?? [];
  const starts = nodes.map((n, i) => resolveCue(words, fps, n.at, 14 + i * 40));
  let activeIdx = -1;
  starts.forEach((s, i) => {
    if (frame >= s) activeIdx = i;
  });
  return (
    <Box>
      <Header v={v} />
      {nodes.map((n, i) => (
        <React.Fragment key={i}>
          {i > 0 && <Connector from={starts[i - 1] + 6} to={starts[i]} />}
          <FlowNode node={n} start={starts[i]} active={i === activeIdx} idx={i} />
        </React.Fragment>
      ))}
      <StickerLayer v={v} fallback={starts[starts.length - 1] ?? 40} style={{ top: 120 }} />
    </Box>
  );
};

/* ============ 4. BIG NUMBER：环形仪表 ============ */
const BigNumberScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const n = v.number ?? { value: 0, label: '' };
  const start = useCue(v.number?.at, 10);
  const capStart = useCue(v.caption?.at, start + 40);
  if (!v.number) return null;
  const R = 250;
  const circ = 2 * Math.PI * R;
  const t = interpolate(frame - start, [0, 34], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const ringP = ((n.ring ?? 100) / 100) * (1 - Math.pow(1 - t, 3));
  const sh = shakeOf(frame, start + 34, 12);
  const fullLen = `${n.prefix ?? ''}${n.value.toLocaleString('en-US')}${n.suffix ?? ''}`.length;
  const numSize = fullLen >= 7 ? 88 : fullLen >= 5 ? 112 : 144;
  return (
    <Box style={{ alignItems: 'center' }}>
      <div style={{ alignSelf: 'stretch' }}>
        <Header v={v} />
      </div>
      <Pop start={start} style={{ position: 'relative', width: 600, height: 600, transform: `translate(${sh.x}px,${sh.y}px)` }}>
        <svg width={600} height={600} style={{ position: 'absolute', inset: 0, transform: 'rotate(-90deg)' }}>
          <circle cx={300} cy={300} r={R} stroke={th.line} strokeWidth={40} fill="none" />
          <circle
            cx={300}
            cy={300}
            r={R}
            stroke={th.accent}
            strokeWidth={40}
            strokeLinecap="round"
            fill="none"
            strokeDasharray={circ}
            strokeDashoffset={circ * (1 - ringP)}
            style={{ filter: `drop-shadow(0 0 18px ${th.accentGlow})` }}
          />
        </svg>
        <div
          style={{
            position: 'absolute',
            inset: 0,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <CountUp
            start={start}
            value={n.value}
            decimals={n.decimals}
            prefix={n.prefix}
            suffix={n.suffix}
            duration={34}
            style={{
              fontSize: numSize,
              fontWeight: 900,
              whiteSpace: 'nowrap',
              color: th.accent,
              ...(th.isLight ? {} : STROKE(6, th.captionStroke)),
            }}
          />
          <div style={{ fontSize: 38, fontWeight: 900, color: th.text, marginTop: 4, textAlign: 'center', maxWidth: 420 }}>
            {n.label}
          </div>
        </div>
      </Pop>
      <Sfx kind="ding" at={start + 34} volume={0.55} />
      {v.caption && frame >= capStart && (
        <Pop start={capStart} from="up" style={{ marginTop: 40, textAlign: 'center' }}>
          <div style={{ fontSize: 44, fontWeight: 900, color: th.text }}>
            <Marker start={capStart + 2}>{v.caption.text}</Marker>
          </div>
        </Pop>
      )}
      <StickerLayer v={v} fallback={capStart} style={{ top: 200 }} />
    </Box>
  );
};

/* ============ 5. BARS：数据对比 ============ */
const BarRow: React.FC<{ bar: NonNullable<SceneVisual['bars']>[number]; start: number; max: number }> = ({
  bar,
  start,
  max,
}) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const p = interpolate(frame - start, [0, 26], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const eased = 1 - Math.pow(1 - p, 3);
  const color = toneColor(bar.tone ?? 'yellow', th);
  const w = Math.max(3, (bar.value / max) * 100 * eased);
  return (
    <Pop start={start} from="left">
      <div style={{ marginBottom: 34 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 12 }}>
          <span style={{ color: th.text, fontSize: 38, fontWeight: 900 }}>{bar.label}</span>
          {bar.display ? (
            <span style={{ color, fontSize: 60, fontWeight: 900, opacity: eased }}>{bar.display}</span>
          ) : (
            <CountUp
              start={start}
              value={bar.value}
              decimals={bar.decimals}
              suffix={bar.suffix}
              duration={26}
              style={{ color, fontSize: 60, fontWeight: 900 }}
            />
          )}
        </div>
        <div
          style={{
            height: 54,
            borderRadius: th.isLight ? 999 : 14,
            background: th.line,
            overflow: 'hidden',
            position: 'relative',
          }}
        >
          <div
            style={{
              width: `${w}%`,
              height: '100%',
              background: color,
              borderRadius: th.isLight ? 999 : 14,
              boxShadow: th.isLight ? 'none' : `0 0 24px ${color}`,
              position: 'relative',
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                position: 'absolute',
                inset: 0,
                backgroundImage: 'repeating-linear-gradient(-45deg, rgba(255,255,255,0.16) 0 14px, transparent 14px 28px)',
                backgroundPosition: `${frame * 2}px 0`,
              }}
            />
          </div>
        </div>
      </div>
      <Sfx kind="pop" at={start} volume={0.4} />
    </Pop>
  );
};

const BarsScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const bars = v.bars ?? [];
  const max = Math.max(...bars.map((b) => b.value), 1);
  const starts = bars.map((b, i) => resolveCue(words, fps, b.at, 12 + i * 22));
  const capStart = resolveCue(words, fps, v.caption?.at, (starts[starts.length - 1] ?? 30) + 36);
  return (
    <Box>
      <Header v={v} />
      <div style={{ marginTop: 10 }}>
        {bars.map((b, i) => (
          <BarRow key={i} bar={b} start={starts[i]} max={max} />
        ))}
      </div>
      {v.caption && frame >= capStart && (
        <Pop start={capStart} from="up" style={{ marginTop: 10, textAlign: 'center' }}>
          <div style={{ fontSize: 44, fontWeight: 900, color: th.text }}>
            <Marker start={capStart + 2}>{v.caption.text}</Marker>
          </div>
          <Sfx kind="ding" at={capStart} volume={0.5} />
        </Pop>
      )}
      <StickerLayer v={v} fallback={capStart} style={{ top: 140 }} />
    </Box>
  );
};

/* ============ 6. ANALOGY：人话翻译 ============ */
const AnalogyScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const fStart = useCue(v.from?.at, 10);
  const tStart = useCue(v.to?.at, fStart + 40);
  const eStart = useCue(v.explain?.at, tStart + 30);
  const arrowP = interpolate(frame, [fStart + 8, Math.max(fStart + 14, tStart)], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const bob = Math.sin(frame / 8) * 10;
  const card = (emoji: string, label: string, color: string, extra: React.CSSProperties = {}) => (
    <div
      style={{
        width: 380,
        height: 400,
        borderRadius: th.radius + 6,
        background: th.card,
        border: `${th.isLight ? 3 : 5}px solid ${color}`,
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        gap: 18,
        position: 'relative',
        overflow: 'hidden',
        boxShadow: th.cardShadow,
        ...extra,
      }}
    >
      <div style={{ fontSize: 170, lineHeight: 1, transform: `translateY(${bob}px)` }}>{emoji}</div>
      <div style={{ color, fontSize: 40, fontWeight: 900, textAlign: 'center', padding: '0 16px' }}>{label}</div>
    </div>
  );
  return (
    <Box>
      <Header v={v} />
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 10 }}>
        {v.from && <Pop start={fStart} from="left">{card(v.from.emoji, v.from.label, th.muted)}</Pop>}
        <svg width={110} height={80} style={{ overflow: 'visible' }}>
          <path
            d="M 5 40 L 90 40 M 65 15 L 95 40 L 65 65"
            stroke={th.accent}
            strokeWidth={12}
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
            strokeDasharray={260}
            strokeDashoffset={260 * (1 - arrowP)}
          />
        </svg>
        {v.to && (
          <Slam start={tStart}>
            {card(v.to.emoji, v.to.label, th.accent, { boxShadow: `0 16px 50px ${th.accentGlow}` })}
          </Slam>
        )}
      </div>
      <Sfx kind="whoosh" at={fStart + 8} volume={0.35} />
      <Sfx kind="hit" at={tStart} volume={0.6} />
      {v.explain && frame >= eStart && (
        <Pop start={eStart} from="up" style={{ marginTop: 44 }}>
          <div
            style={{
              background: th.cardActive,
              borderLeft: `14px solid ${th.accent}`,
              borderRadius: th.radius,
              padding: '26px 30px',
              color: th.text,
              fontSize: 42,
              fontWeight: 900,
              lineHeight: 1.4,
              boxShadow: th.cardShadow,
            }}
          >
            {v.explain.text}
          </div>
        </Pop>
      )}
      <StickerLayer v={v} fallback={eStart} style={{ top: 100 }} />
    </Box>
  );
};

/* ============ 7. CODE：打字机终端 ============ */
const CodeScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const lines = v.code ?? [];
  const start = 10;
  const typed = Math.max(0, (frame - start) * 1.6);
  let remain = typed;
  const eStart = useCue(v.explain?.at, 90);
  return (
    <Box>
      <Header v={v} />
      <Pop start={4} from="up">
        <div
          style={{
            background: '#0F1117',
            border: `3px solid ${th.isLight ? 'rgba(0,0,0,0.12)' : th.cardBorder}`,
            borderRadius: th.radius,
            overflow: 'hidden',
            boxShadow: th.cardShadow,
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '16px 22px', background: '#1B1E28' }}>
            {['#FF5F57', '#FEBC2E', '#28C840'].map((c) => (
              <div key={c} style={{ width: 18, height: 18, borderRadius: '50%', background: c }} />
            ))}
            <span style={{ marginLeft: 16, color: '#9A9AA2', fontFamily: MONO, fontSize: 26 }}>{v.file ?? 'main.py'}</span>
          </div>
          <div style={{ padding: '24px 28px', fontFamily: MONO, fontSize: 32, lineHeight: 1.6, minHeight: 300 }}>
            {lines.map((ln, i) => {
              const show = Math.max(0, Math.min(ln.length, Math.floor(remain)));
              const isTyping = remain > 0 && remain < ln.length;
              remain -= ln.length + 4;
              const isComment = ln.trim().startsWith('#') || ln.trim().startsWith('//');
              return (
                <div
                  key={i}
                  style={{
                    color: isComment ? '#7A869A' : ln.includes('=') ? th.accent : '#F1F5F9',
                    whiteSpace: 'pre-wrap',
                    minHeight: 50,
                  }}
                >
                  {ln.slice(0, show)}
                  {isTyping && Math.floor(frame / 8) % 2 === 0 && (
                    <span style={{ background: th.accent, color: th.accentText }}> </span>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </Pop>
      {v.explain && frame >= eStart && (
        <Pop start={eStart} from="up" style={{ marginTop: 34 }}>
          <div
            style={{
              background: th.accent,
              color: th.accentText,
              borderRadius: th.radius,
              padding: '24px 30px',
              fontSize: 42,
              fontWeight: 900,
              lineHeight: 1.4,
              position: 'relative',
              overflow: 'hidden',
              boxShadow: `0 16px 40px ${th.accentGlow}`,
            }}
          >
            💡 {v.explain.text}
            <LightSweep start={eStart + 6} every={70} />
          </div>
          <Sfx kind="ding" at={eStart} volume={0.5} />
        </Pop>
      )}
      <StickerLayer v={v} fallback={eStart} style={{ top: 120 }} />
    </Box>
  );
};

/* ============ 8. OUTRO：清单 + 关注 ============ */
const CheckItem: React.FC<{ item: CueText; fallback: number; idx: number }> = ({ item, fallback, idx }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const at = useCue(item.at, fallback);
  const p = interpolate(frame - at, [0, 10], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  return (
    <Pop start={at} from="left">
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 22,
          background: th.card,
          borderRadius: th.radius,
          padding: '22px 26px',
          border: `2px solid ${th.cardBorder}`,
          boxShadow: th.cardShadow,
        }}
      >
        <svg width={64} height={64}>
          <rect
            x={3}
            y={3}
            width={58}
            height={58}
            rx={14}
            fill={p > 0.2 ? th.accent : 'transparent'}
            stroke={th.accent}
            strokeWidth={5}
          />
          <path
            d="M 16 33 L 28 45 L 49 20"
            stroke={th.accentText}
            strokeWidth={8}
            fill="none"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeDasharray={60}
            strokeDashoffset={60 * (1 - p)}
          />
        </svg>
        <span style={{ color: th.text, fontSize: 38, fontWeight: 900 }}>
          <span style={{ color: th.accent }}>{idx + 1}.</span> {item.text}
        </span>
      </div>
      <Sfx kind="pop" at={at} volume={0.45} />
    </Pop>
  );
};

const OutroScene: React.FC<{ v: SceneVisual; accountName: string; duration: number }> = ({
  v,
  accountName,
  duration,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const items = v.checklist ?? [];
  const qStart = useCue(v.question, Math.max(40, duration - 150));
  const ctaStart = Math.max(qStart + 20, duration - 110);
  const pulse = 1 + Math.sin(frame / 4) * 0.04;
  const tap = spring({ frame: (frame - ctaStart) % 30, fps, config: { damping: 10 } });
  const bubbleBg = th.isLight ? th.text : '#FFFFFF';
  const bubbleFg = th.isLight ? th.bg : '#000000';
  return (
    <Box>
      <Header v={v} />
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
        {items.map((it, i) => (
          <CheckItem key={i} item={it} fallback={14 + i * 24} idx={i} />
        ))}
      </div>
      {v.question && frame >= qStart && (
        <Pop start={qStart} from="up" style={{ marginTop: 34 }}>
          <div
            style={{
              position: 'relative',
              background: bubbleBg,
              color: bubbleFg,
              borderRadius: th.radius,
              padding: '22px 30px',
              fontSize: 40,
              fontWeight: 900,
              lineHeight: 1.35,
              boxShadow: th.cardShadow,
            }}
          >
            💬 {v.question}
            <div
              style={{
                position: 'absolute',
                left: 60,
                bottom: -24,
                width: 0,
                height: 0,
                borderLeft: '22px solid transparent',
                borderRight: '22px solid transparent',
                borderTop: `26px solid ${bubbleBg}`,
              }}
            />
          </div>
        </Pop>
      )}
      {frame >= ctaStart && (
        <Pop start={ctaStart} from="up" style={{ marginTop: 50 }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 22,
              background: th.accent,
              borderRadius: 999,
              padding: '16px 18px',
              transform: `scale(${pulse})`,
              position: 'relative',
              boxShadow: `0 16px 40px ${th.accentGlow}`,
            }}
          >
            <div
              style={{
                width: 92,
                height: 92,
                borderRadius: '50%',
                overflow: 'hidden',
                border: `4px solid ${th.accentText}`,
                flexShrink: 0,
              }}
            >
              <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
            </div>
            <div style={{ flex: 1, color: th.accentText, fontSize: 38, fontWeight: 900 }}>
              {v.cta ?? `关注@${accountName} 每天看懂一个AI真相`}
            </div>
            <div
              style={{
                background: th.red,
                color: '#fff',
                fontSize: 38,
                fontWeight: 900,
                padding: '14px 28px',
                borderRadius: 999,
              }}
            >
              +关注
            </div>
            <div
              style={{
                position: 'absolute',
                right: 30,
                bottom: -70,
                fontSize: 90,
                transform: `translateY(${interpolate(tap, [0, 1], [24, 0])}px) rotate(-15deg)`,
              }}
            >
              👆
            </div>
          </div>
          <Sfx kind="ding" at={ctaStart} volume={0.55} />
        </Pop>
      )}
    </Box>
  );
};

/* ============ 9. TIMELINE：技术演进时间轴 ============ */
const TimelineScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const events = v.events ?? [];
  const starts = events.map((ev, i) => resolveCue(words, fps, ev.at, 10 + i * 32));
  const lastStart = starts[starts.length - 1] ?? 10;
  const lineEnd = Math.max(24, lastStart + 16);
  const lineP = interpolate(frame, [6, lineEnd], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  return (
    <Box>
      <Header v={v} />
      <div style={{ position: 'relative', paddingLeft: 66, display: 'flex', flexDirection: 'column', gap: 22, marginTop: 8 }}>
        {/* 背景虚线轨 */}
        <div
          style={{
            position: 'absolute',
            left: 24,
            top: 24,
            bottom: 24,
            width: 6,
            background: th.line,
            borderRadius: 4,
          }}
        />
        {/* 生长主轴 */}
        <div
          style={{
            position: 'absolute',
            left: 24,
            top: 24,
            bottom: 24,
            width: 6,
            background: th.accent,
            borderRadius: 4,
            transformOrigin: 'top',
            transform: `scaleY(${lineP})`,
            boxShadow: `0 0 18px ${th.accentGlow}`,
          }}
        />
        {events.map((ev, i) => {
          const st = starts[i];
          const active = frame >= st;
          const isHl = ev.highlight ?? i === events.length - 1;
          return (
            <div key={i} style={{ position: 'relative' }}>
              {/* 节点圆点 */}
              <div
                style={{
                  position: 'absolute',
                  left: -53,
                  top: 28,
                  width: 28,
                  height: 28,
                  borderRadius: '50%',
                  background: active ? (isHl ? th.accent : th.text) : th.bg2,
                  border: `5px solid ${active ? th.accent : th.line}`,
                  boxShadow: active && isHl ? `0 0 20px ${th.accentGlow}` : 'none',
                }}
              />
              <Pop start={st} from="right">
                <div
                  style={{
                    position: 'relative',
                    background: isHl ? th.cardActive : th.card,
                    border: `${th.isLight ? 3 : 3}px solid ${isHl ? th.accent : th.cardBorder}`,
                    borderRadius: th.radius,
                    padding: '20px 26px',
                    boxShadow: isHl ? `0 14px 40px ${th.accentGlow}` : th.cardShadow,
                    overflow: 'hidden',
                  }}
                >
                  <div style={{ display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
                    <span
                      style={{
                        background: isHl ? th.accent : th.bg2,
                        color: isHl ? th.accentText : th.accent,
                        fontFamily: MONO,
                        fontSize: 28,
                        fontWeight: 900,
                        padding: '4px 14px',
                        borderRadius: th.isLight ? 999 : 8,
                        border: isHl ? 'none' : `2px solid ${th.cardBorder}`,
                      }}
                    >
                      {ev.year}
                    </span>
                    <span style={{ color: th.text, fontSize: 38, fontWeight: 900 }}>{ev.title}</span>
                  </div>
                  {ev.desc && (
                    <div style={{ color: th.muted, fontSize: 30, fontWeight: 700, marginTop: 8, lineHeight: 1.35 }}>
                      {ev.desc}
                    </div>
                  )}
                  {isHl && <LightSweep start={st + 8} every={65} />}
                </div>
                <Sfx kind="pop" at={st} volume={0.45} />
              </Pop>
            </div>
          );
        })}
      </div>
      <StickerLayer v={v} fallback={lastStart} style={{ top: 120 }} />
    </Box>
  );
};

/* ============ 10. QUOTE：大字金句卡片 ============ */
const QuoteScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const q = v.quote;
  const qStart = useCue(q?.at, 8);
  const eStart = useCue(v.explain?.at, qStart + 42);
  if (!q) return null;

  return (
    <Box>
      <Header v={v} />
      <Pop start={qStart} from="up" style={{ marginTop: 12 }}>
        <div
          style={{
            position: 'relative',
            background: th.cardActive,
            border: `${th.isLight ? 3 : 4}px solid ${th.accent}`,
            borderRadius: th.radius + 4,
            padding: '44px 40px 38px',
            boxShadow: `0 20px 56px ${th.accentGlow}`,
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              position: 'absolute',
              top: 6,
              left: 24,
              fontSize: 130,
              lineHeight: 1,
              fontFamily: SERIF_FONT,
              color: th.accent,
              opacity: 0.28,
              pointerEvents: 'none',
            }}
          >
            “
          </div>
          {q.badge && (
            <div style={{ marginBottom: 18 }}>
              <span
                style={{
                  background: th.accent,
                  color: th.accentText,
                  fontSize: 26,
                  fontWeight: 900,
                  padding: '6px 18px',
                  borderRadius: th.isLight ? 999 : 8,
                }}
              >
                {q.badge}
              </span>
            </div>
          )}
          <div
            style={{
              position: 'relative',
              fontFamily: th.serifTitle ? SERIF_FONT : FONT,
              fontSize: q.text.length > 44 ? 44 : 52,
              fontWeight: 900,
              lineHeight: 1.4,
              color: th.text,
            }}
          >
            {q.text}
          </div>
          {(q.author || q.role) && (
            <div
              style={{
                marginTop: 28,
                paddingTop: 20,
                borderTop: `2px solid ${th.line}`,
                display: 'flex',
                alignItems: 'baseline',
                justifyContent: 'space-between',
                gap: 16,
              }}
            >
              <span style={{ color: th.accent, fontSize: 36, fontWeight: 900 }}>— {q.author ?? ''}</span>
              {q.role && <span style={{ color: th.muted, fontSize: 28, fontWeight: 700 }}>{q.role}</span>}
            </div>
          )}
          <LightSweep start={qStart + 10} every={75} />
        </div>
        <Sfx kind="hit" at={qStart} volume={0.55} />
      </Pop>
      {v.explain && frame >= eStart && (
        <Pop start={eStart} from="up" style={{ marginTop: 34 }}>
          <div
            style={{
              background: th.card,
              borderLeft: `14px solid ${th.accent}`,
              borderRadius: th.radius,
              padding: '24px 30px',
              color: th.text,
              fontSize: 40,
              fontWeight: 900,
              lineHeight: 1.4,
              boxShadow: th.cardShadow,
            }}
          >
            💡 {v.explain.text}
          </div>
          <Sfx kind="ding" at={eStart} volume={0.5} />
        </Pop>
      )}
      <StickerLayer v={v} fallback={eStart} style={{ top: 120 }} />
    </Box>
  );
};

/* ============ 11. MEDIA：图文 / 截图 / AI配图展示 ============ */
const MediaScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v, duration }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const m = v.media;
  const mStart = useCue(m?.at, 8);
  const eStart = useCue(v.explain?.at, mStart + 42);
  if (!m) return null;

  const isRemote = /^https?:\/\//i.test(m.src);
  const imgSrc = isRemote ? m.src : staticFile(m.src);
  const heightMap = { '16:9': 540, '4:3': 660, '1:1': 760 } as const;
  const boxHeight = heightMap[m.aspect ?? '16:9'];
  const endF = Math.max(mStart + 30, duration);
  const prog = interpolate(frame, [mStart, endF], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const panMode = m.zoom === false ? 'none' : (m.pan ?? 'zoom-in');
  let imgTransform = 'scale(1)';
  if (panMode === 'zoom-in') {
    imgTransform = `scale(${1 + prog * 0.12})`;
  } else if (panMode === 'zoom-out') {
    imgTransform = `scale(${1.14 - prog * 0.12})`;
  } else if (panMode === 'pan-left') {
    imgTransform = `scale(1.12) translateX(${24 - prog * 48}px)`;
  } else if (panMode === 'pan-right') {
    imgTransform = `scale(1.12) translateX(${-24 + prog * 48}px)`;
  }

  return (
    <Box>
      <Header v={v} />
      <Pop start={mStart} from="up">
        <div
          style={{
            position: 'relative',
            height: boxHeight,
            borderRadius: th.radius,
            border: `${th.isLight ? 4 : 4}px solid ${th.accent}`,
            background: th.card,
            overflow: 'hidden',
            boxShadow: `0 22px 58px ${th.accentGlow}, ${th.cardShadow}`,
          }}
        >
          <Img
            src={imgSrc}
            style={{
              width: '100%',
              height: '100%',
              objectFit: 'cover',
              transform: imgTransform,
            }}
          />
          <LightSweep start={mStart + 12} every={80} />
          {m.badge && (
            <div
              style={{
                position: 'absolute',
                top: 20,
                left: 20,
                background: th.accent,
                color: th.accentText,
                fontSize: 28,
                fontWeight: 900,
                padding: '6px 18px',
                borderRadius: th.isLight ? 999 : 8,
                boxShadow: '0 8px 24px rgba(0,0,0,0.35)',
              }}
            >
              {m.badge}
            </div>
          )}
          {m.caption && (
            <div
              style={{
                position: 'absolute',
                left: 0,
                right: 0,
                bottom: 0,
                padding: '28px 24px 18px',
                background: 'linear-gradient(to top, rgba(0,0,0,0.82), rgba(0,0,0,0))',
                color: '#FFFFFF',
                fontSize: 32,
                fontWeight: 800,
              }}
            >
              {m.caption}
            </div>
          )}
        </div>
        <Sfx kind="pop" at={mStart} volume={0.5} />
      </Pop>
      {v.explain && frame >= eStart && (
        <Pop start={eStart} from="up" style={{ marginTop: 32 }}>
          <div
            style={{
              background: th.cardActive,
              borderLeft: `14px solid ${th.accent}`,
              borderRadius: th.radius,
              padding: '22px 28px',
              color: th.text,
              fontSize: 40,
              fontWeight: 900,
              lineHeight: 1.4,
              boxShadow: th.cardShadow,
            }}
          >
            {v.explain.text}
          </div>
          <Sfx kind="ding" at={eStart} volume={0.5} />
        </Pop>
      )}
      <StickerLayer v={v} fallback={eStart} style={{ top: 120 }} />
    </Box>
  );
};

/* ============ 入口 ============ */
export const SceneRenderer: React.FC<{ scene: SceneItem; accountName: string; duration: number }> = ({
  scene,
  accountName,
  duration,
}) => {
  const v = scene.visual;
  switch (scene.type) {
    case 'hook':
      return <HookScene v={v} duration={duration} />;
    case 'versus':
      return <VersusScene v={v} />;
    case 'flow':
      return <FlowScene v={v} />;
    case 'bignumber':
      return <BigNumberScene v={v} />;
    case 'bars':
      return <BarsScene v={v} />;
    case 'analogy':
      return <AnalogyScene v={v} />;
    case 'code':
      return <CodeScene v={v} />;
    case 'timeline':
      return <TimelineScene v={v} />;
    case 'quote':
      return <QuoteScene v={v} />;
    case 'media':
      return <MediaScene v={v} duration={duration} />;
    case 'video':
      return <VideoScene v={v} duration={duration} />;
    case 'stickman':
      return <StickmanScene v={v} />;
    case 'diagram':
      return <DiagramScene v={v} duration={duration} />;
    case 'riemann':
      return <RiemannScene v={v} />;
    case 'outro':
      return <OutroScene v={v} accountName={accountName} duration={duration} />;
    default:
      return null;
  }
};
