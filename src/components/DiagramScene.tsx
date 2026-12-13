import React, { useContext } from 'react';
import { interpolate, useCurrentFrame, useVideoConfig } from 'remotion';
import { evolvePath } from '@remotion/paths';
import { DiagramLane, SceneVisual } from '../types';
import { FONT, MONO, toneColor, useTheme } from './Theme';
import { BorderBeam, Kicker, LightSweep, SceneCtx, SpotlightOverlay, TitleReveal, resolveCue } from './fx';
import { GsapReveal, gsapEase, useGsapProgress } from './gsapMotion';
import { LottieBadge, LottiePresetName } from './LottieBadge';
import { Sfx } from './Sfx';

const lanePalette = (tone: DiagramLane['tone'], accent: string, accentGlow: string) => {
  switch (tone) {
    case 'red':
      return {
        color: '#F87171',
        border: 'rgba(248, 113, 113, 0.72)',
        glow: 'rgba(239, 68, 68, 0.36)',
        pillBg: 'rgba(239, 68, 68, 0.16)',
        cardBg: 'linear-gradient(145deg, rgba(44, 16, 22, 0.90) 0%, rgba(16, 12, 18, 0.94) 100%)',
      };
    case 'green':
      return {
        color: '#4ADE80',
        border: 'rgba(74, 222, 128, 0.78)',
        glow: 'rgba(34, 197, 94, 0.38)',
        pillBg: 'rgba(34, 197, 94, 0.16)',
        cardBg: 'linear-gradient(145deg, rgba(12, 38, 28, 0.92) 0%, rgba(10, 18, 22, 0.96) 100%)',
      };
    case 'cyan':
      return {
        color: '#38BDF8',
        border: 'rgba(56, 189, 248, 0.78)',
        glow: 'rgba(56, 189, 248, 0.38)',
        pillBg: 'rgba(56, 189, 248, 0.16)',
        cardBg: 'linear-gradient(145deg, rgba(12, 30, 48, 0.92) 0%, rgba(10, 15, 24, 0.96) 100%)',
      };
    default:
      return {
        color: accent,
        border: accent,
        glow: accentGlow,
        pillBg: 'rgba(255, 230, 0, 0.15)',
        cardBg: 'linear-gradient(145deg, rgba(34, 30, 14, 0.92) 0%, rgba(14, 14, 18, 0.96) 100%)',
      };
  }
};

const EnergyLink: React.FC<{
  start: number;
  color: string;
  glow: string;
  isDanger?: boolean;
  dimmed?: boolean;
}> = ({ start, color, glow, isDanger, dimmed }) => {
  const frame = useCurrentFrame();
  const drawP = interpolate(frame - start, [0, 18], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const path = 'M 4 22 L 74 22';
  const ev = evolvePath(drawP, path);
  const pulse1 = ((frame - start) % 28) / 28;
  const pulse2 = ((frame - start + 14) % 28) / 28;
  const showPackets = frame >= start + 10 && !dimmed;

  return (
    <svg width={80} height={44} style={{ flexShrink: 0, overflow: 'visible' }}>
      <path d={path} stroke="rgba(255,255,255,0.14)" strokeWidth={4} strokeDasharray="6 6" fill="none" />
      <path
        d={path}
        stroke={color}
        strokeWidth={4.5}
        strokeLinecap="round"
        fill="none"
        strokeDasharray={ev.strokeDasharray}
        strokeDashoffset={ev.strokeDashoffset}
        style={{ filter: `drop-shadow(0 0 8px ${glow})` }}
      />
      {/* 箭头尖 */}
      {drawP > 0.75 && (
        <path
          d="M 65 13 L 76 22 L 65 31"
          stroke={color}
          strokeWidth={4}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
        />
      )}
      {/* 连续流动的能量光点 */}
      {showPackets && (
        <>
          <circle
            cx={6 + pulse1 * 68}
            cy={22}
            r={6}
            fill={isDanger ? '#FCA5A5' : '#FFFFFF'}
            style={{ filter: `drop-shadow(0 0 10px ${color})` }}
          />
          <circle
            cx={6 + pulse2 * 68}
            cy={22}
            r={4.5}
            fill={color}
            opacity={0.85}
            style={{ filter: `drop-shadow(0 0 8px ${color})` }}
          />
        </>
      )}
    </svg>
  );
};

const laneLottiePreset = (tone: DiagramLane['tone']): LottiePresetName => {
  if (tone === 'green') return 'check';
  if (tone === 'red') return 'alert';
  if (tone === 'cyan') return 'pulse';
  return 'sparkle';
};

const DiagramLaneCard: React.FC<{
  lane: DiagramLane;
  start: number;
  dimmed: boolean;
  idx: number;
}> = ({ lane, start, dimmed, idx }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const pal = lanePalette(lane.tone, th.accent, th.accentGlow);

  const enter = useGsapProgress(start, 18, 'power4.out');
  const enterOpacity = Math.min(1, Math.max(0, (frame - start) / 6));
  const isDanger = lane.tone === 'red';
  const dimFactor = dimmed ? 0.5 : 1;
  const cardScale = dimmed ? 0.965 : 0.93 + enter * 0.07;
  const translateY = (1 - enter) * 38;
  const nodeCount = lane.nodes.length;

  if (frame < start) return null;

  return (
    <div
      style={{
        position: 'relative',
        background: pal.cardBg,
        border: `3px solid ${dimmed ? 'rgba(255,255,255,0.14)' : pal.border}`,
        borderRadius: 28,
        padding: '24px 26px 26px',
        boxShadow: dimmed ? '0 10px 30px rgba(0,0,0,0.4)' : `0 22px 54px ${pal.glow}, inset 0 1px 0 rgba(255,255,255,0.12)`,
        opacity: enterOpacity * dimFactor,
        transform: `translateY(${translateY}px) scale(${cardScale})`,
        overflow: 'hidden',
      }}
    >
      {/* 顶部微发光光条 */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 32,
          right: 32,
          height: 3,
          background: `linear-gradient(90deg, transparent, ${pal.color}, transparent)`,
          opacity: dimmed ? 0.25 : 0.95,
        }}
      />

      {/* 链路标题栏 */}
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 22 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          {dimmed ? (
            <div
              style={{
                width: 14,
                height: 14,
                borderRadius: '50%',
                background: pal.color,
                opacity: 0.5,
              }}
            />
          ) : (
            <LottieBadge
              preset={laneLottiePreset(lane.tone)}
              size={38}
              start={start}
              loop={lane.tone !== 'green'}
              style={{ flexShrink: 0 }}
            />
          )}
          <span style={{ color: '#FFFFFF', fontSize: 34, fontWeight: 900, letterSpacing: 0.5 }}>{lane.label}</span>
        </div>
        {lane.status && (
          <div
            style={{
              background: pal.pillBg,
              border: `2px solid ${pal.border}`,
              color: pal.color,
              padding: '6px 18px',
              borderRadius: 999,
              fontSize: 24,
              fontWeight: 900,
              fontFamily: MONO,
            }}
          >
            {lane.status}
          </div>
        )}
      </div>

      {/* 节点 + SVG 光流连接 */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 6,
        }}
      >
        {lane.nodes.map((nd, nIdx) => {
          const nStart = start + 3 + nIdx * 6;
          const nRaw = Math.max(0, Math.min(1, (frame - nStart) / 16));
          const nPop = frame < nStart ? 0 : gsapEase('back.out(1.7)', nRaw);
          const nOpacity = frame < nStart ? 0 : Math.min(1, (frame - nStart) / 5);
          const nY = (1 - nPop) * 26;
          const pulse = !dimmed && nIdx === nodeCount - 1 ? 1 + Math.sin(frame * 0.14) * 0.025 : 1;
          return (
            <React.Fragment key={nIdx}>
              {nIdx > 0 && (
                <EnergyLink
                  start={nStart - 4}
                  color={pal.color}
                  glow={pal.glow}
                  isDanger={isDanger}
                  dimmed={dimmed}
                />
              )}
              <div
                style={{
                  flex: 1,
                  minHeight: 176,
                  background: 'rgba(8, 12, 22, 0.78)',
                  border: `2px solid ${nIdx === nodeCount - 1 && !dimmed ? pal.border : 'rgba(255,255,255,0.12)'}`,
                  borderRadius: 20,
                  padding: '18px 14px',
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  justifyContent: 'center',
                  textAlign: 'center',
                  gap: 8,
                  opacity: nOpacity,
                  transform: `translateY(${nY}px) scale(${(0.84 + nPop * 0.16) * pulse})`,
                  boxShadow:
                    nIdx === nodeCount - 1 && !dimmed
                      ? `0 0 28px ${pal.glow}`
                      : 'inset 0 1px 0 rgba(255,255,255,0.06)',
                }}
              >
                <div style={{ fontSize: 52, lineHeight: 1 }}>{nd.icon}</div>
                <div style={{ color: '#F8FAFC', fontSize: 28, fontWeight: 900, lineHeight: 1.2 }}>{nd.label}</div>
                {nd.sub && (
                  <div style={{ color: pal.color, fontSize: 21, fontWeight: 800, lineHeight: 1.25 }}>{nd.sub}</div>
                )}
              </div>
            </React.Fragment>
          );
        })}
      </div>

      {/* 底部指标胶囊 */}
      {lane.metrics && lane.metrics.length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, marginTop: 18 }}>
          {lane.metrics.map((m, mIdx) => (
            <div
              key={mIdx}
              style={{
                background: 'rgba(255,255,255,0.05)',
                border: `1.5px solid ${dimmed ? 'rgba(255,255,255,0.1)' : pal.border}`,
                color: dimmed ? '#94A3B8' : '#F1F5F9',
                padding: '7px 16px',
                borderRadius: 12,
                fontSize: 24,
                fontWeight: 800,
              }}
            >
              {m}
            </div>
          ))}
        </div>
      )}

      {/* 淘汰/拦截印章（当下一阶段亮起且本条标记 blocked 时） */}
      {dimmed && lane.blocked && (
        <div
          style={{
            position: 'absolute',
            right: 26,
            bottom: 20,
            transform: 'rotate(-8deg)',
            border: '4px solid #EF4444',
            color: '#FCA5A5',
            background: 'rgba(69, 10, 10, 0.85)',
            padding: '4px 16px',
            borderRadius: 10,
            fontSize: 28,
            fontWeight: 900,
          }}
        >
          已淘汰 ✗
        </div>
      )}

      {!dimmed && <SpotlightOverlay color={pal.color} opacity={0.18} radius={460} />}
      {!dimmed && <LightSweep start={start + 12} every={70} />}
      {!dimmed && <BorderBeam color={pal.color} borderRadius={28} strokeWidth={3.5} durationFrames={88} delay={start} />}
      <Sfx kind={idx === 0 ? 'whoosh' : 'ding'} at={start} volume={0.5} />
    </div>
  );
};

/**
 * Motion Canvas 风格高级 MG 动态架构/原理对比分镜（取代低质感火柴人）
 * 特点：科技蓝图网格 + 毛玻璃发光节点 + SVG 能量光流数据包 + 逐词卡点切换高亮
 */
export const DiagramScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const cfg = v.diagram;
  if (!cfg || !cfg.lanes || cfg.lanes.length === 0) return null;

  // 首帧即高潮：标题和第 1 条链路强制第 0 帧立刻出现，彻底解决配音前几秒黑屏留白
  const titleStart = 0;
  const laneStarts = cfg.lanes.map((ln, i) =>
    i === 0 ? 0 : resolveCue(words, fps, ln.at, 46 + (i - 1) * 48)
  );
  const summaryStart = resolveCue(words, fps, cfg.summary?.at, (laneStarts[laneStarts.length - 1] ?? 40) + 22);

  let activeIdx = 0;
  laneStarts.forEach((s, i) => {
    if (frame >= s) activeIdx = i;
  });

  const gridShift = (frame * 0.7) % 48;
  const { width, height } = useVideoConfig();
  const isLandscape = width > height;

  return (
    <div
      style={{
        position: 'absolute',
        top: isLandscape ? 105 : 230,
        left: isLandscape ? 110 : 52,
        right: isLandscape ? 110 : 52,
        height: isLandscape ? 785 : 1050,
        fontFamily: FONT,
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      {/* 科技蓝图流动网格背景卡片 */}
      <div
        style={{
          position: 'absolute',
          inset: '-14px -12px',
          borderRadius: 34,
          backgroundImage:
            'linear-gradient(rgba(148,163,184,0.07) 1px, transparent 1px), linear-gradient(90deg, rgba(148,163,184,0.07) 1px, transparent 1px)',
          backgroundSize: '48px 48px',
          backgroundPosition: `0px ${gridShift}px`,
          pointerEvents: 'none',
          maskImage: 'radial-gradient(ellipse at center, black 55%, transparent 100%)',
        }}
      />

      {/* 顶部标题区 + 科技角标 */}
      <div style={{ position: 'relative', marginBottom: isLandscape ? 12 : 24 }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 14 }}>
          {v.kicker ? <Kicker text={v.kicker} start={0} /> : <div />}
          {cfg.stageTag && (
            <div
              style={{
                padding: '7px 18px',
                borderRadius: 999,
                background: 'rgba(15, 23, 42, 0.85)',
                border: `2px solid ${th.cardBorder}`,
                color: th.accent,
                fontFamily: MONO,
                fontSize: 22,
                fontWeight: 900,
                letterSpacing: 1,
              }}
            >
              {cfg.stageTag}
            </div>
          )}
        </div>
        {v.title && (
          <div style={{ marginTop: isLandscape ? 10 : 16 }}>
            <TitleReveal text={v.title} start={titleStart} size={isLandscape ? 44 : 62} />
          </div>
        )}
      </div>

      {/* 多链路架构对比流 */}
      <div style={{ position: 'relative', display: 'flex', flexDirection: 'column', gap: isLandscape ? 14 : 22 }}>
        {cfg.lanes.map((lane, i) => (
          <DiagramLaneCard
            key={i}
            lane={lane}
            start={laneStarts[i]}
            dimmed={i < activeIdx}
            idx={i}
          />
        ))}
      </div>

      {/* 底部核心结论条（GSAP punch 弹入 + Lottie 星光微徽章） */}
      {cfg.summary && frame >= summaryStart && (
        <GsapReveal start={summaryStart} preset="punch" durationFrames={16} style={{ marginTop: isLandscape ? 12 : 22 }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 14,
              background: 'rgba(15, 23, 42, 0.92)',
              borderLeft: `12px solid ${toneColor(cfg.summary.tone ?? 'yellow', th)}`,
              borderRadius: 20,
              padding: isLandscape ? '12px 22px' : '18px 26px',
              color: '#FFFFFF',
              fontSize: isLandscape ? 28 : 34,
              fontWeight: 900,
              boxShadow: '0 16px 40px rgba(0,0,0,0.55)',
            }}
          >
            <LottieBadge preset="sparkle" size={40} start={summaryStart} style={{ flexShrink: 0 }} />
            <span>{cfg.summary.text}</span>
          </div>
        </GsapReveal>
      )}
    </div>
  );
};
