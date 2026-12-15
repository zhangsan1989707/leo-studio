import React from 'react';
import {
  AbsoluteFill,
  Audio,
  Sequence,
  interpolate,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import timelineData from './timeline.json';
import {
  BeatEqualizer,
  Pelican2024Picasso,
  Pelican2025Reasoning,
  Pelican2026AnimatedHTML,
  Pelican2026GPT63Cyber3D,
} from './PelicanStages';

const FONT_STACK =
  '"PingFang SC", "Noto Sans SC", "Hiragino Sans GB", "Microsoft YaHei", -apple-system, sans-serif';

interface CaptionCue {
  text: string;
  startFrame: number;
  endFrame: number;
}

interface SfxCue {
  file: string;
  frame: number;
  volume: number;
}

interface SceneItem {
  id: string;
  era: string;
  title: string;
  subtitleTag: string;
  audioFile: string;
  voStartFrame: number;
  voDurationFrames: number;
  startFrame: number;
  durationInFrames: number;
  highlights: string[];
  captions: CaptionCue[];
  sfx: SfxCue[];
}

export const PELICAN_TIMELINE = timelineData as {
  slug: string;
  fps: number;
  width: number;
  height: number;
  totalDurationInFrames: number;
  totalDurationSec: number;
  bgmFile: string;
  bgmName: string;
  beatFrames: number[];
  energyCurve: number[];
  scenes: SceneItem[];
};

/** Compute 0..1 exponential decay pulse whenever current global frame hits a detected BGM beat */
function useBeatPulse(globalFrame: number): { beatPulse: number; energy: number } {
  const beats = PELICAN_TIMELINE.beatFrames;
  // Find nearest preceding beat
  let dist = 999;
  for (let i = 0; i < beats.length; i++) {
    const d = globalFrame - beats[i];
    if (d >= 0 && d < dist) {
      dist = d;
    }
    if (beats[i] > globalFrame) break;
  }
  const beatPulse = dist <= 10 ? Math.exp(-dist * 0.36) : 0;
  const energy = PELICAN_TIMELINE.energyCurve[Math.min(globalFrame, PELICAN_TIMELINE.energyCurve.length - 1)] ?? 0.5;
  return { beatPulse, energy };
}

/** Highlight keywords in yellow/cyan inside subtitle lines */
const HighlightedCaption: React.FC<{
  text: string;
  highlights: string[];
  localFrame: number;
}> = ({ text, highlights, localFrame }) => {
  const pop = spring({ frame: localFrame, fps: 30, config: { damping: 14, stiffness: 220 } });
  const scale = interpolate(pop, [0, 1], [0.92, 1]);

  // Split by highlight terms
  const escaped = highlights
    .filter(Boolean)
    .sort((a, b) => b.length - a.length)
    .map((h) => h.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  const parts = escaped.length ? text.split(new RegExp(`(${escaped.join('|')})`, 'g')) : [text];

  return (
    <div
      style={{
        position: 'absolute',
        left: 56,
        right: 92,
        bottom: 225,
        display: 'flex',
        justifyContent: 'center',
        transform: `scale(${scale})`,
        zIndex: 40,
      }}
    >
      <div
        style={{
          background: 'rgba(5, 9, 22, 0.84)',
          border: '2px solid rgba(56, 189, 248, 0.35)',
          borderRadius: 22,
          padding: '18px 28px',
          boxShadow: '0 14px 40px rgba(0,0,0,0.65)',
          textAlign: 'center',
          lineHeight: 1.38,
          fontFamily: FONT_STACK,
          fontSize: 44,
          fontWeight: 900,
          color: '#F8FAFC',
          letterSpacing: 1,
          textShadow: '0 3px 12px rgba(0,0,0,0.9)',
        }}
      >
        {parts.map((part, idx) => {
          const isHL = highlights.includes(part);
          return (
            <span
              key={idx}
              style={
                isHL
                  ? {
                      color: '#FFD60A',
                      textShadow: '0 0 18px rgba(255,214,10,0.65), 0 3px 8px rgba(0,0,0,0.9)',
                    }
                  : undefined
              }
            >
              {part}
            </span>
          );
        })}
      </div>
    </div>
  );
};

/** Top Evolution Timeline Bar (2024 -> 2025 -> 2026 -> GPT-6.3) */
const EvolutionTopBar: React.FC<{
  activeStep: number; // 0..3
  era: string;
  beatPulse: number;
}> = ({ activeStep, era, beatPulse }) => {
  const milestones = ['2024 抽象', '2025 推理', '2026 动画', '6.3 登顶'];
  return (
    <div
      style={{
        position: 'absolute',
        top: 118,
        left: 54,
        right: 54,
        zIndex: 30,
        display: 'flex',
        flexDirection: 'column',
        gap: 14,
      }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div
          style={{
            background: 'linear-gradient(90deg, rgba(0,240,255,0.22), rgba(255,214,10,0.22))',
            border: '1.5px solid rgba(0,240,255,0.55)',
            borderRadius: 999,
            padding: '8px 22px',
            fontFamily: FONT_STACK,
            fontSize: 24,
            fontWeight: 800,
            color: '#FFD60A',
            letterSpacing: 1.5,
            transform: `scale(${1 + beatPulse * 0.035})`,
          }}
        >
          {era}
        </div>
        <div
          style={{
            fontFamily: 'monospace',
            fontSize: 22,
            fontWeight: 700,
            color: 'rgba(148,163,184,0.9)',
          }}
        >
          PELICAN BENCHMARK
        </div>
      </div>

      {/* 4-Stage Progress Track */}
      <div style={{ display: 'flex', gap: 10 }}>
        {milestones.map((m, i) => {
          const active = i <= activeStep;
          const current = i === activeStep;
          return (
            <div key={m} style={{ flex: 1, display: 'flex', flexDirection: 'column', gap: 6 }}>
              <div
                style={{
                  height: 6,
                  borderRadius: 99,
                  background: current
                    ? 'linear-gradient(90deg, #00F0FF, #FFD60A)'
                    : active
                    ? '#38BDF8'
                    : 'rgba(255,255,255,0.14)',
                  boxShadow: current ? '0 0 14px rgba(0,240,255,0.85)' : 'none',
                }}
              />
              <span
                style={{
                  fontFamily: FONT_STACK,
                  fontSize: 20,
                  fontWeight: current ? 900 : 600,
                  color: current ? '#FFD60A' : active ? '#E2E8F0' : 'rgba(148,163,184,0.5)',
                  textAlign: 'center',
                }}
              >
                {m}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

/** Scene Header Block */
const SceneTitle: React.FC<{
  title: string;
  subtitleTag: string;
  localFrame: number;
  accent?: string;
}> = ({ title, subtitleTag, localFrame, accent = '#00F0FF' }) => {
  const s = spring({ frame: localFrame, fps: 30, config: { damping: 14, stiffness: 160 } });
  const y = interpolate(s, [0, 1], [34, 0]);
  const op = interpolate(s, [0, 1], [0, 1]);

  return (
    <div
      style={{
        position: 'absolute',
        top: 250,
        left: 54,
        right: 54,
        textAlign: 'center',
        transform: `translateY(${y}px)`,
        opacity: op,
        zIndex: 25,
      }}
    >
      <div
        style={{
          fontFamily: 'monospace',
          fontSize: 22,
          fontWeight: 800,
          color: accent,
          letterSpacing: 3,
          marginBottom: 8,
          textTransform: 'uppercase',
        }}
      >
        {subtitleTag}
      </div>
      <div
        style={{
          fontFamily: FONT_STACK,
          fontSize: 64,
          fontWeight: 900,
          color: '#FFFFFF',
          lineHeight: 1.15,
          textShadow: `0 6px 28px rgba(0,0,0,0.85), 0 0 22px ${accent}55`,
        }}
      >
        {title}
      </div>
    </div>
  );
};

/** Individual Scene Visuals */
const SceneStage: React.FC<{
  scene: SceneItem;
  localFrame: number;
  globalFrame: number;
  beatPulse: number;
  energy: number;
}> = ({ scene, localFrame, globalFrame, beatPulse, energy }) => {
  const progress = localFrame / Math.max(1, scene.durationInFrames);

  // Scene 0: HOOK — Fast 4-era beat-synced montage -> Title Slam
  if (scene.id === 'hook') {
    const phase = Math.floor(localFrame / 42) % 4;
    const slam = spring({ frame: localFrame, fps: 30, config: { damping: 12, stiffness: 180 } });
    return (
      <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center' }}>
        <EvolutionTopBar activeStep={phase} era="2024 → 2026.12 · 史诗演变" beatPulse={beatPulse} />

        {/* Kinetic Hero Title */}
        <div
          style={{
            position: 'absolute',
            top: 268,
            left: 48,
            right: 48,
            textAlign: 'center',
            transform: `scale(${interpolate(slam, [0, 1], [1.22, 1]) * (1 + beatPulse * 0.025)})`,
          }}
        >
          <div
            style={{
              display: 'inline-block',
              background: '#FFD60A',
              color: '#050816',
              fontFamily: FONT_STACK,
              fontSize: 28,
              fontWeight: 900,
              padding: '8px 26px',
              borderRadius: 12,
              marginBottom: 16,
              letterSpacing: 2,
            }}
          >
            GPT-6.3 ASTRA 登顶
          </div>
          <div
            style={{
              fontFamily: FONT_STACK,
              fontSize: 82,
              fontWeight: 900,
              color: '#FFFFFF',
              lineHeight: 1.1,
              textShadow: '0 8px 36px rgba(0,240,255,0.45)',
            }}
          >
            鹈鹕骑车动画
            <br />
            <span style={{ color: '#00F0FF' }}>大模型演变史</span>
          </div>
        </div>

        {/* Rapid Evolution Stage Box */}
        <div
          style={{
            position: 'absolute',
            top: 650,
            width: 920,
            height: 580,
            borderRadius: 32,
            border: '3px solid rgba(0,240,255,0.55)',
            boxShadow: `0 0 ${32 + beatPulse * 35}px rgba(0,240,255,0.35)`,
            overflow: 'hidden',
            background: '#050816',
            transform: `scale(${1 + beatPulse * 0.03})`,
          }}
        >
          {phase === 0 && <Pelican2024Picasso variant="gpt4o" frame={globalFrame} beatPulse={beatPulse} />}
          {phase === 1 && <Pelican2025Reasoning stage="gpt5" frame={globalFrame} beatPulse={beatPulse} />}
          {phase === 2 && <Pelican2026AnimatedHTML frame={globalFrame} beatPulse={beatPulse} />}
          {phase === 3 && <Pelican2026GPT63Cyber3D frame={globalFrame} beatPulse={beatPulse} />}

          {/* Era Stamp */}
          <div
            style={{
              position: 'absolute',
              bottom: 20,
              right: 24,
              background: 'rgba(2,6,23,0.85)',
              border: '2px solid #FFD60A',
              borderRadius: 14,
              padding: '10px 22px',
              fontFamily: FONT_STACK,
              fontSize: 28,
              fontWeight: 900,
              color: '#FFD60A',
            }}
          >
            {['2024 · 抽象碎片', '2025 · 矢量蹬车', '2026 · HTML动画', '2026.12 · GPT-6.3 3D'][phase]}
          </div>
        </div>

        {/* Beat Equalizer */}
        <div style={{ position: 'absolute', top: 1270, left: 0, right: 0 }}>
          <BeatEqualizer frame={globalFrame} energy={energy} beatPulse={beatPulse} />
        </div>
      </AbsoluteFill>
    );
  }

  // Scene 1: 2024.10 Origin — Code terminal + 3 impossible challenges
  if (scene.id === 'origin_2024') {
    const promptText = 'Generate an SVG of a pelican riding a bicycle.';
    const typedCount = Math.min(promptText.length, Math.floor(localFrame * 0.9));
    const cards = [
      { icon: '👁️', title: '盲写 SVG 坐标', desc: '纯文本模型看不见画面，全凭脑内空间计算' },
      { icon: '🚲', title: '自行车几何地狱', desc: '双轮、三角车架、链条、车把极易错位' },
      { icon: '🦩', title: '跨物种反物理', desc: '长喙大喉囊的巨鸟怎么稳稳踩上踏板？' },
    ];
    return (
      <AbsoluteFill>
        <EvolutionTopBar activeStep={0} era={scene.era} beatPulse={beatPulse} />
        <SceneTitle title={scene.title} subtitleTag={scene.subtitleTag} localFrame={localFrame} />

        {/* Terminal Prompt Box */}
        <div
          style={{
            position: 'absolute',
            top: 430,
            left: 56,
            right: 56,
            background: '#0B1120',
            border: '2px solid rgba(56,189,248,0.5)',
            borderRadius: 24,
            padding: '28px 32px',
            boxShadow: '0 20px 50px rgba(0,0,0,0.6)',
          }}
        >
          <div style={{ display: 'flex', gap: 10, marginBottom: 18 }}>
            <div style={{ width: 16, height: 16, borderRadius: 99, background: '#EF4444' }} />
            <div style={{ width: 16, height: 16, borderRadius: 99, background: '#F59E0B' }} />
            <div style={{ width: 16, height: 16, borderRadius: 99, background: '#22C55E' }} />
            <span style={{ marginLeft: 12, color: '#94A3B8', fontFamily: 'monospace', fontSize: 22 }}>
              simonwillison.net · 2024-10-25
            </span>
          </div>
          <div style={{ fontFamily: 'monospace', fontSize: 32, color: '#38BDF8', fontWeight: 700, lineHeight: 1.45 }}>
            <span style={{ color: '#22C55E' }}>$ llm </span>
            "{promptText.slice(0, typedCount)}
            <span style={{ opacity: Math.floor(localFrame / 10) % 2 === 0 ? 1 : 0, color: '#FFD60A' }}>▌</span>"
          </div>
          <div style={{ marginTop: 18, fontFamily: 'monospace', fontSize: 22, color: '#64748B' }}>
            {'<svg viewBox="0 0 500 400"> <!-- 盲写坐标开始... --> </svg>'}
          </div>
        </div>

        {/* 3 Hell-Mode Challenge Cards */}
        <div
          style={{
            position: 'absolute',
            top: 740,
            left: 56,
            right: 56,
            display: 'flex',
            flexDirection: 'column',
            gap: 24,
          }}
        >
          {cards.map((c, idx) => {
            const appear = spring({ frame: Math.max(0, localFrame - 70 - idx * 45), fps: 30, config: { damping: 14 } });
            return (
              <div
                key={c.title}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 26,
                  background: 'rgba(15, 23, 42, 0.88)',
                  border: '2px solid rgba(255,214,10,0.35)',
                  borderRadius: 24,
                  padding: '26px 30px',
                  transform: `translateX(${interpolate(appear, [0, 1], [-80, 0])}px) scale(${1 + beatPulse * 0.018})`,
                  opacity: appear,
                }}
              >
                <div style={{ fontSize: 56 }}>{c.icon}</div>
                <div>
                  <div style={{ fontFamily: FONT_STACK, fontSize: 36, fontWeight: 900, color: '#FFD60A' }}>{c.title}</div>
                  <div style={{ fontFamily: FONT_STACK, fontSize: 27, color: '#CBD5E1', marginTop: 6 }}>{c.desc}</div>
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    );
  }

  // Scene 2: 2024 Picasso Disaster 2x2 Grid
  if (scene.id === 'era_2024_picasso') {
    const items: Array<{
      variant: 'gpt4o' | 'claude35' | 'gemini15' | 'llama3';
      name: string;
      roast: string;
      delay: number;
    }> = [
      { variant: 'gpt4o', name: 'GPT-4o', roast: '车轮离家出走', delay: 10 },
      { variant: 'claude35', name: 'Claude 3.5', roast: '注释很稳·鸟车分离', delay: 80 },
      { variant: 'gemini15', name: 'Gemini 1.5', roast: '车把飞向太空', delay: 165 },
      { variant: 'llama3', name: 'Llama 3', roast: '毕加索抽象派', delay: 230 },
    ];
    return (
      <AbsoluteFill>
        <EvolutionTopBar activeStep={0} era={scene.era} beatPulse={beatPulse} />
        <SceneTitle title={scene.title} subtitleTag={scene.subtitleTag} localFrame={localFrame} accent="#F87171" />

        <div
          style={{
            position: 'absolute',
            top: 430,
            left: 50,
            right: 50,
            display: 'grid',
            gridTemplateColumns: '1fr 1fr',
            gap: 24,
          }}
        >
          {items.map((it) => {
            const sp = spring({ frame: Math.max(0, localFrame - it.delay), fps: 30, config: { damping: 13 } });
            return (
              <div
                key={it.variant}
                style={{
                  background: '#0F172A',
                  borderRadius: 24,
                  border: '2px solid rgba(248,113,113,0.45)',
                  padding: 16,
                  transform: `scale(${interpolate(sp, [0, 1], [0.75, 1])})`,
                  opacity: sp,
                }}
              >
                <div style={{ height: 310 }}>
                  <Pelican2024Picasso variant={it.variant} frame={globalFrame} beatPulse={beatPulse} />
                </div>
                <div
                  style={{
                    marginTop: 14,
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    padding: '0 6px',
                  }}
                >
                  <span style={{ fontFamily: 'monospace', fontSize: 28, fontWeight: 900, color: '#FFF' }}>{it.name}</span>
                  <span
                    style={{
                      background: 'rgba(239,68,68,0.2)',
                      border: '1.5px solid #F87171',
                      color: '#FCA5A5',
                      borderRadius: 10,
                      padding: '4px 12px',
                      fontFamily: FONT_STACK,
                      fontSize: 20,
                      fontWeight: 800,
                    }}
                  >
                    {it.roast}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    );
  }

  // Scene 3: 2025 Reasoning Awakening (DeepSeek-R1 -> Claude 3.7 -> GPT-5 + POV-Ray 3D)
  if (scene.id === 'era_2025_reasoning') {
    const stage: 'deepseek' | 'claude37' | 'gpt5' =
      progress < 0.30 ? 'deepseek' : progress < 0.56 ? 'claude37' : 'gpt5';
    const meta = {
      deepseek: { badge: '2025.01 · DeepSeek-R1', desc: '开源推理觉醒 · 车架首次清晰成形，鸟还站在旁边', color: '#38BDF8' },
      claude37: { badge: '2025.02 · Claude 3.7 Sonnet', desc: '脑洞叠出“大小双车”强行解决比例难题', color: '#C084FC' },
      gpt5: { badge: '2025.08 · GPT-5 里程碑', desc: '链条车架齐全 · 鹈鹕第一次真正踩上踏板开蹬！', color: '#FACC15' },
    }[stage];

    return (
      <AbsoluteFill>
        <EvolutionTopBar activeStep={1} era={scene.era} beatPulse={beatPulse} />
        <SceneTitle title={scene.title} subtitleTag={scene.subtitleTag} localFrame={localFrame} accent={meta.color} />

        {/* Main animated 2025 SVG stage */}
        <div
          style={{
            position: 'absolute',
            top: 440,
            left: 56,
            right: 56,
            height: 610,
            transform: `scale(${1 + beatPulse * 0.02})`,
          }}
        >
          <Pelican2025Reasoning stage={stage} frame={globalFrame} beatPulse={beatPulse} />
        </div>

        {/* Dynamic Milestone Card */}
        <div
          style={{
            position: 'absolute',
            top: 1085,
            left: 56,
            right: 56,
            background: 'rgba(15,23,42,0.9)',
            border: `2.5px solid ${meta.color}`,
            borderRadius: 24,
            padding: '24px 30px',
          }}
        >
          <div style={{ fontFamily: FONT_STACK, fontSize: 34, fontWeight: 900, color: meta.color }}>{meta.badge}</div>
          <div style={{ fontFamily: FONT_STACK, fontSize: 28, color: '#E2E8F0', marginTop: 8 }}>{meta.desc}</div>
        </div>

        {/* 2025.10 POV-Ray 3D Bonus Tag */}
        {progress > 0.78 && (
          <div
            style={{
              position: 'absolute',
              top: 1265,
              left: 56,
              right: 56,
              background: 'linear-gradient(90deg, rgba(168,85,247,0.3), rgba(56,189,248,0.3))',
              border: '2px solid #A855F7',
              borderRadius: 20,
              padding: '18px 26px',
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
            }}
          >
            <span style={{ fontFamily: FONT_STACK, fontSize: 28, fontWeight: 900, color: '#FFF' }}>
              🌐 2025.10 社区开卷 POV-Ray 3D 光追
            </span>
            <span style={{ fontFamily: 'monospace', fontSize: 22, color: '#E879F9', fontWeight: 800 }}>
              Opus 4.5 / GPT-5.2
            </span>
          </div>
        )}
      </AbsoluteFill>
    );
  }

  // Scene 4: 2026 Animated HTML & GPT-6 Astra + Rivals
  if (scene.id === 'era_2026_animation') {
    const rivals = [
      { name: 'GPT-6 Astra (Max)', score: 94, note: '双腿稳跨车架 · Low档<$0.10', color: '#FFD60A' },
      { name: 'DeepSeek-V4.1-Flash', score: 86, note: '真正流畅上路骑行', color: '#38BDF8' },
      { name: 'Claude Opus 5.5', score: 89, note: '精致构图与结构稳健', color: '#C084FC' },
      { name: 'Gemini 4 Neon', score: 85, note: '多帧动画与色彩出众', color: '#34D399' },
    ];
    return (
      <AbsoluteFill>
        <EvolutionTopBar activeStep={2} era={scene.era} beatPulse={beatPulse} />
        <SceneTitle title={scene.title} subtitleTag={scene.subtitleTag} localFrame={localFrame} accent="#38BDF8" />

        {/* Live 60fps Parallax Animated HTML Pelican */}
        <div
          style={{
            position: 'absolute',
            top: 430,
            left: 54,
            right: 54,
            height: 580,
            borderRadius: 28,
            boxShadow: '0 20px 60px rgba(14,165,233,0.35)',
            border: '3px solid rgba(56,189,248,0.65)',
          }}
        >
          <Pelican2026AnimatedHTML frame={globalFrame} beatPulse={beatPulse} />
        </div>

        {/* 2026 Model Arena Bars */}
        <div
          style={{
            position: 'absolute',
            top: 1040,
            left: 56,
            right: 56,
            display: 'flex',
            flexDirection: 'column',
            gap: 16,
          }}
        >
          {rivals.map((r, i) => {
            const barSp = spring({ frame: Math.max(0, localFrame - 80 - i * 32), fps: 30, config: { damping: 16 } });
            return (
              <div
                key={r.name}
                style={{
                  background: 'rgba(15,23,42,0.88)',
                  borderRadius: 18,
                  padding: '14px 22px',
                  border: `1.5px solid ${r.color}66`,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
                  <span style={{ fontFamily: 'monospace', fontSize: 25, fontWeight: 900, color: '#FFF' }}>{r.name}</span>
                  <span style={{ fontFamily: FONT_STACK, fontSize: 22, fontWeight: 700, color: r.color }}>{r.note}</span>
                </div>
                <div style={{ height: 10, borderRadius: 99, background: 'rgba(255,255,255,0.1)', overflow: 'hidden' }}>
                  <div
                    style={{
                      width: `${r.score * barSp}%`,
                      height: '100%',
                      borderRadius: 99,
                      background: r.color,
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    );
  }

  // Scene 5: 2026.12.11 GPT-6.3 Astra Part 1 — Beat Drop + 20 Art Styles + Time Travel
  if (scene.id === 'era_2026_gpt63_part1') {
    const artMode = Math.floor(localFrame / 75) % 4;
    const artLabels = ['赛博霓虹 3D', '东方水墨丹青', '汉画像石拓片', '电影级黄金光影'];
    const stats = [
      { k: '24 小时', v: '持续深度推理' },
      { k: '原生音视频', v: '非字幕直读理解' },
      { k: 'WebDev #1', v: 'LMArena 登顶' },
    ];
    return (
      <AbsoluteFill>
        <EvolutionTopBar activeStep={3} era={scene.era} beatPulse={beatPulse} />
        <SceneTitle title={scene.title} subtitleTag={scene.subtitleTag} localFrame={localFrame} accent="#FFD60A" />

        {/* Hero Cyber 3D Pelican cycling through Art Styles */}
        <div
          style={{
            position: 'absolute',
            top: 430,
            left: 52,
            right: 52,
            height: 615,
            borderRadius: 30,
            border: `3px solid ${beatPulse > 0.4 ? '#FFD60A' : '#00F0FF'}`,
            boxShadow: `0 0 ${35 + beatPulse * 45}px rgba(255,214,10,0.4)`,
            transform: `scale(${1 + beatPulse * 0.028})`,
          }}
        >
          <Pelican2026GPT63Cyber3D frame={globalFrame} beatPulse={beatPulse} artModeIndex={artMode} />
          <div
            style={{
              position: 'absolute',
              bottom: 20,
              left: 24,
              background: 'rgba(2,6,23,0.86)',
              border: '2px solid #FFD60A',
              borderRadius: 14,
              padding: '8px 20px',
              fontFamily: FONT_STACK,
              fontSize: 26,
              fontWeight: 900,
              color: '#FFD60A',
            }}
          >
            🎨 20种艺术史风格切换：{artLabels[artMode]}
          </div>
        </div>

        {/* 3 Spec Pillars */}
        <div
          style={{
            position: 'absolute',
            top: 1085,
            left: 52,
            right: 52,
            display: 'grid',
            gridTemplateColumns: '1fr 1fr 1fr',
            gap: 18,
          }}
        >
          {stats.map((st, idx) => {
            const sp = spring({ frame: Math.max(0, localFrame - 35 - idx * 24), fps: 30, config: { damping: 14 } });
            return (
              <div
                key={st.k}
                style={{
                  background: 'rgba(15,23,42,0.9)',
                  border: '2px solid rgba(255,214,10,0.45)',
                  borderRadius: 22,
                  padding: '22px 14px',
                  textAlign: 'center',
                  transform: `scale(${interpolate(sp, [0, 1], [0.8, 1])})`,
                  opacity: sp,
                }}
              >
                <div style={{ fontFamily: FONT_STACK, fontSize: 34, fontWeight: 900, color: '#FFD60A' }}>{st.k}</div>
                <div style={{ fontFamily: FONT_STACK, fontSize: 22, color: '#CBD5E1', marginTop: 8 }}>{st.v}</div>
              </div>
            );
          })}
        </div>

        <div style={{ position: 'absolute', top: 1268, left: 0, right: 0 }}>
          <BeatEqualizer frame={globalFrame} energy={energy} beatPulse={beatPulse} color="#FFD60A" />
        </div>
      </AbsoluteFill>
    );
  }

  // Scene 6: 2026.12 GPT-6.3 Astra Part 2 — Blender 5.2 + 1,635-line C++ Engine + Pelican GTA
  if (scene.id === 'era_2026_gpt63_part2') {
    const feats = [
      {
        tag: 'BLENDER 5.2 CYCLES · 全3D渲染',
        title: '77次工具调用 · 252帧 1080p 海滨动画',
        detail: '单次 Codex 运行 61.6 分钟，build.py 全自动生成羽毛、链条与光照',
        color: '#38BDF8',
        delay: 15,
      },
      {
        tag: 'SIMON WILLISON 实测 · 代码造视频',
        title: '手搓 1,635 行 C++ 定制动画引擎',
        detail: 'tears.h 流体模拟 + cycling.h 腿部形变 + 660 行 Python 作曲配音',
        color: '#FFD60A',
        delay: 185,
      },
      {
        tag: 'THREE.JS · 浏览器开放世界',
        title: '一句话跑出「鹈鹕版 GTA」',
        detail: '48 辆车同屏穿梭、昼夜切换与触控操作，浏览器直接开玩！',
        color: '#F472B6',
        delay: 390,
      },
    ];
    return (
      <AbsoluteFill>
        <EvolutionTopBar activeStep={3} era={scene.era} beatPulse={beatPulse} />
        <SceneTitle title={scene.title} subtitleTag={scene.subtitleTag} localFrame={localFrame} accent="#00F0FF" />

        {/* Compact Cyber Pelican Header Preview */}
        <div
          style={{
            position: 'absolute',
            top: 418,
            left: 54,
            right: 54,
            height: 330,
            borderRadius: 24,
            overflow: 'hidden',
            border: '2.5px solid rgba(0,240,255,0.55)',
          }}
        >
          <Pelican2026GPT63Cyber3D frame={globalFrame} beatPulse={beatPulse} artModeIndex={3} />
        </div>

        {/* 3 Mind-Blowing Proof Cards */}
        <div
          style={{
            position: 'absolute',
            top: 778,
            left: 54,
            right: 54,
            display: 'flex',
            flexDirection: 'column',
            gap: 22,
          }}
        >
          {feats.map((f) => {
            const sp = spring({ frame: Math.max(0, localFrame - f.delay), fps: 30, config: { damping: 14 } });
            return (
              <div
                key={f.title}
                style={{
                  background: 'rgba(9,14,32,0.92)',
                  border: `2.5px solid ${f.color}`,
                  borderRadius: 24,
                  padding: '22px 28px',
                  boxShadow: `0 12px 32px ${f.color}28`,
                  transform: `translateY(${interpolate(sp, [0, 1], [45, 0])}px) scale(${1 + beatPulse * 0.015})`,
                  opacity: sp,
                }}
              >
                <div style={{ fontFamily: 'monospace', fontSize: 21, fontWeight: 800, color: f.color, letterSpacing: 1.5 }}>
                  {f.tag}
                </div>
                <div style={{ fontFamily: FONT_STACK, fontSize: 34, fontWeight: 900, color: '#FFFFFF', marginTop: 6 }}>
                  {f.title}
                </div>
                <div style={{ fontFamily: FONT_STACK, fontSize: 24, color: '#CBD5E1', marginTop: 6 }}>{f.detail}</div>
              </div>
            );
          })}
        </div>
      </AbsoluteFill>
    );
  }

  // Scene 7: Outro — 4-Era Side-by-Side Evolution Strip + CTA
  return (
    <AbsoluteFill>
      <EvolutionTopBar activeStep={3} era={scene.era} beatPulse={beatPulse} />
      <SceneTitle title={scene.title} subtitleTag={scene.subtitleTag} localFrame={localFrame} accent="#FFD60A" />

      {/* 2x2 Full-History Comparison Grid */}
      <div
        style={{
          position: 'absolute',
          top: 430,
          left: 50,
          right: 50,
          display: 'grid',
          gridTemplateColumns: '1fr 1fr',
          gap: 20,
        }}
      >
        {[
          { label: '2024 · 抽象碎片', comp: <Pelican2024Picasso variant="gpt4o" frame={globalFrame} beatPulse={beatPulse} />, c: '#F87171' },
          { label: '2025 · 矢量蹬车', comp: <Pelican2025Reasoning stage="gpt5" frame={globalFrame} beatPulse={beatPulse} />, c: '#38BDF8' },
          { label: '2026 · 动态HTML', comp: <Pelican2026AnimatedHTML frame={globalFrame} beatPulse={beatPulse} />, c: '#34D399' },
          { label: 'GPT-6.3 · 代码造世界', comp: <Pelican2026GPT63Cyber3D frame={globalFrame} beatPulse={beatPulse} />, c: '#FFD60A' },
        ].map((item) => (
          <div
            key={item.label}
            style={{
              background: '#0B1120',
              borderRadius: 22,
              border: `2.5px solid ${item.c}`,
              padding: 12,
              boxShadow: item.c === '#FFD60A' ? `0 0 ${24 + beatPulse * 25}px rgba(255,214,10,0.45)` : 'none',
            }}
          >
            <div style={{ height: 270 }}>{item.comp}</div>
            <div
              style={{
                textAlign: 'center',
                marginTop: 10,
                fontFamily: FONT_STACK,
                fontSize: 26,
                fontWeight: 900,
                color: item.c,
              }}
            >
              {item.label}
            </div>
          </div>
        ))}
      </div>

      {/* Interactive CTA Pill */}
      <div
        style={{
          position: 'absolute',
          top: 1180,
          left: 64,
          right: 64,
          background: 'linear-gradient(90deg, #00F0FF, #FFD60A)',
          borderRadius: 999,
          padding: '22px 36px',
          textAlign: 'center',
          transform: `scale(${1 + beatPulse * 0.04})`,
          boxShadow: '0 14px 40px rgba(0,240,255,0.4)',
        }}
      >
        <span style={{ fontFamily: FONT_STACK, fontSize: 34, fontWeight: 900, color: '#050816' }}>
          💬 评论区聊聊：下一代 AI 还能怎么玩？ · 关注我
        </span>
      </div>
    </AbsoluteFill>
  );
};

/** Main 2-Minute Composition */
export const PelicanEvolutionVideo: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { beatPulse, energy } = useBeatPulse(frame);

  // Determine active scene for smart BGM auto-ducking
  const activeScene =
    PELICAN_TIMELINE.scenes.find(
      (s) => frame >= s.startFrame && frame < s.startFrame + s.durationInFrames
    ) ?? PELICAN_TIMELINE.scenes[0];

  const sceneLocal = frame - activeScene.startFrame;
  const isSpeaking =
    sceneLocal >= activeScene.voStartFrame &&
    sceneLocal <= activeScene.voStartFrame + activeScene.voDurationFrames;

  // Dynamic BGM volume: punchier on transitions/hook, cleanly ducked under voiceover
  const fadeOut = interpolate(
    frame,
    [PELICAN_TIMELINE.totalDurationInFrames - 45, PELICAN_TIMELINE.totalDurationInFrames],
    [1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );
  const bgmVolume = (isSpeaking ? 0.14 : 0.30) * fadeOut;

  // Flash transition at the start of every scene (beat-synced punch)
  const flashOpacity = interpolate(sceneLocal, [0, 8], [0.55, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill
      style={{
        background: 'radial-gradient(circle at 50% 25%, #111D3B 0%, #050816 70%, #02040C 100%)',
        overflow: 'hidden',
      }}
    >
      {/* Subtle Beat-Reactive Ambient Glow */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background:
            'radial-gradient(circle at 50% 45%, rgba(0,240,255,0.12) 0%, rgba(255,214,10,0.06) 35%, transparent 72%)',
          opacity: 0.45 + beatPulse * 0.55,
          pointerEvents: 'none',
        }}
      />

      {/* Douyin BGM Track ([抖音]_013_Timeisbroken宿命感Phonk(chihiro版).m4a) */}
      <Audio src={staticFile(PELICAN_TIMELINE.bgmFile)} volume={bgmVolume} />

      {/* Render All 8 Scenes */}
      {PELICAN_TIMELINE.scenes.map((sc) => (
        <Sequence key={sc.id} from={sc.startFrame} durationInFrames={sc.durationInFrames}>
          {/* Scene Voiceover */}
          <Sequence from={sc.voStartFrame} durationInFrames={sc.voDurationFrames + 15}>
            <Audio src={staticFile(sc.audioFile)} volume={1.0} />
          </Sequence>

          {/* Scene SFX Cues */}
          {sc.sfx.map((sfx, sIdx) => (
            <Sequence key={sIdx} from={sfx.frame} durationInFrames={60}>
              <Audio src={staticFile(sfx.file)} volume={sfx.volume} />
            </Sequence>
          ))}

          {/* Visual Stage */}
          <SceneStage
            scene={sc}
            localFrame={frame - sc.startFrame}
            globalFrame={frame}
            beatPulse={beatPulse}
            energy={energy}
          />

          {/* Synced Kinetic Captions */}
          {sc.captions.map((cap, cIdx) => {
            const lf = frame - sc.startFrame;
            if (lf < cap.startFrame || lf >= cap.endFrame) return null;
            return (
              <HighlightedCaption
                key={cIdx}
                text={cap.text}
                highlights={sc.highlights}
                localFrame={lf - cap.startFrame}
              />
            );
          })}
        </Sequence>
      ))}

      {/* Transition Flash Overlay */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: '#FFFFFF',
          opacity: flashOpacity,
          pointerEvents: 'none',
          zIndex: 90,
        }}
      />

      {/* Bottom Progress Bar */}
      <div
        style={{
          position: 'absolute',
          bottom: 42,
          left: 56,
          right: 56,
          height: 6,
          borderRadius: 99,
          background: 'rgba(255,255,255,0.14)',
          overflow: 'hidden',
          zIndex: 80,
        }}
      >
        <div
          style={{
            width: `${(frame / Math.max(1, PELICAN_TIMELINE.totalDurationInFrames)) * 100}%`,
            height: '100%',
            background: 'linear-gradient(90deg, #00F0FF, #FFD60A)',
          }}
        />
      </div>
    </AbsoluteFill>
  );
};

/** 3:4 High-Impact Douyin Cover (1080×1440) */
export const PelicanEvolutionCover: React.FC = () => {
  return (
    <AbsoluteFill
      style={{
        background: 'radial-gradient(circle at 50% 35%, #1A1744 0%, #050816 75%)',
        padding: 56,
        justifyContent: 'space-between',
      }}
    >
      {/* Top Badge */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <div
          style={{
            background: '#FFD60A',
            color: '#050816',
            fontFamily: FONT_STACK,
            fontSize: 34,
            fontWeight: 900,
            padding: '10px 28px',
            borderRadius: 14,
          }}
        >
          2024 → 2026.12 史诗演变
        </div>
        <div style={{ fontFamily: 'monospace', fontSize: 30, fontWeight: 900, color: '#00F0FF' }}>
          GPT-6.3 ASTRA
        </div>
      </div>

      {/* Giant Two-Line Cover Headline */}
      <div style={{ textAlign: 'center', marginTop: 10 }}>
        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: 108,
            fontWeight: 900,
            color: '#FFFFFF',
            lineHeight: 1.08,
            WebkitTextStroke: '4px #020617',
            textShadow: '0 10px 30px rgba(0,0,0,0.9)',
          }}
        >
          鹈鹕骑车演变史
        </div>
        <div
          style={{
            fontFamily: FONT_STACK,
            fontSize: 96,
            fontWeight: 900,
            color: '#FFD60A',
            lineHeight: 1.12,
            marginTop: 8,
            WebkitTextStroke: '3px #020617',
            textShadow: '0 0 36px rgba(255,214,10,0.65)',
          }}
        >
          GPT-6.3 登顶！
        </div>
      </div>

      {/* Split Visual Comparison: 2024 vs GPT-6.3 */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 22, height: 560 }}>
        <div style={{ border: '4px solid #F87171', borderRadius: 26, overflow: 'hidden', position: 'relative' }}>
          <Pelican2024Picasso variant="gpt4o" frame={30} beatPulse={0.4} />
          <div
            style={{
              position: 'absolute',
              bottom: 16,
              left: 16,
              background: '#EF4444',
              color: '#FFF',
              fontFamily: FONT_STACK,
              fontSize: 30,
              fontWeight: 900,
              padding: '6px 18px',
              borderRadius: 10,
            }}
          >
            2024 · 抽象碎片
          </div>
        </div>
        <div style={{ border: '4px solid #FFD60A', borderRadius: 26, overflow: 'hidden', position: 'relative' }}>
          <Pelican2026GPT63Cyber3D frame={90} beatPulse={0.8} artModeIndex={0} />
          <div
            style={{
              position: 'absolute',
              bottom: 16,
              left: 16,
              background: '#FFD60A',
              color: '#050816',
              fontFamily: FONT_STACK,
              fontSize: 30,
              fontWeight: 900,
              padding: '6px 18px',
              borderRadius: 10,
            }}
          >
            GPT-6.3 · 代码造3D
          </div>
        </div>
      </div>

      {/* Bottom 3-Fact Strip */}
      <div
        style={{
          display: 'flex',
          justifyContent: 'space-between',
          background: 'rgba(15,23,42,0.9)',
          border: '2px solid rgba(0,240,255,0.45)',
          borderRadius: 20,
          padding: '20px 32px',
          fontFamily: FONT_STACK,
          fontSize: 30,
          fontWeight: 900,
          color: '#E2E8F0',
        }}
      >
        <span>⚡ 1635行C++引擎</span>
        <span style={{ color: '#FFD60A' }}>🎬 Blender 252帧</span>
        <span style={{ color: '#00F0FF' }}>🎮 鹈鹕版GTA</span>
      </div>
    </AbsoluteFill>
  );
};
