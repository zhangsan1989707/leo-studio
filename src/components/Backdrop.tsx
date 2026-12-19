import React from 'react';
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { noise2D } from '@remotion/noise';
import { EpisodeScript } from '../types';
import { FONT, MONO, useCinematicPreset, useTheme } from './Theme';
import { useVibeMotion, vibeDriftOffset } from './vibeMotion';

const microDrift = (frame: number) => {
  const pulse = 14 * (0.5 + 0.5 * Math.tanh((frame - 5) / 3.2));
  return frame * 0.45 + pulse;
};

/** 多主题动态背景：按 theme 呈现 6 种迥异视觉气质 */
export const Backdrop: React.FC<{ seed?: string }> = ({ seed = 'kepu' }) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const th = useTheme();
  const vm = useVibeMotion();
  const cinematicPreset = useCinematicPreset();
  const drift = vm.enabled ? vibeDriftOffset(frame, fps, vm.bgDriftPxPerSec) : microDrift(frame);
  const gridShift = vm.enabled ? (drift * 1.0) % 90 : (frame * 1.2 + drift * 0.6) % 90;

  // -1. 科技纪录片预设 (tech_docu)：深邃曜石影调 + 顶置柔光 + 极微建筑网格 + 电影暗角（无霓虹3D地面）
  if (cinematicPreset === 'tech_docu') {
    const keyX = 50 + Math.sin(frame / 85) * 6;
    const keyY = 18 + Math.cos(frame / 95) * 4;
    const motes = new Array(14).fill(0).map((_, i) => {
      const bx = noise2D(seed + 'tdx', i * 0.47, 0) * 0.5 + 0.5;
      const by = noise2D(seed + 'tdy', 0, i * 0.59) * 0.5 + 0.5;
      const left = ((bx * width + drift * (0.22 + (i % 3) * 0.08) + width) % width);
      const top = ((by * height - drift * (0.35 + (i % 3) * 0.1) + height) % height);
      const size = 1.5 + (i % 3) * 0.7;
      const isGold = i % 5 === 0;
      return {
        left,
        top,
        size,
        color: isGold ? 'rgba(212, 175, 55, 0.55)' : 'rgba(226, 232, 240, 0.35)',
        opacity: isGold ? 0.24 : 0.1,
      };
    });
    return (
      <AbsoluteFill style={{ backgroundColor: '#070B14', overflow: 'hidden' }}>
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background: `radial-gradient(ellipse 68% 46% at ${keyX}% ${keyY}%, rgba(212, 175, 55, 0.075) 0%, rgba(30, 41, 59, 0.18) 46%, rgba(7, 11, 20, 0) 78%)`,
            pointerEvents: 'none',
          }}
        />
        <AbsoluteFill
          style={{
            backgroundImage:
              'linear-gradient(rgba(255, 255, 255, 0.024) 1px, transparent 1px), linear-gradient(90deg, rgba(255, 255, 255, 0.024) 1px, transparent 1px)',
            backgroundSize: '96px 96px',
            backgroundPosition: `${(drift * 0.28) % 96}px ${(drift * 0.28) % 96}px`,
            pointerEvents: 'none',
          }}
        />
        {motes.map((m, i) => (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: m.left,
              top: m.top,
              width: m.size,
              height: m.size,
              borderRadius: '50%',
              background: m.color,
              opacity: m.opacity,
              pointerEvents: 'none',
            }}
          />
        ))}
        <AbsoluteFill style={{ background: th.vignette, pointerEvents: 'none' }} />
      </AbsoluteFill>
    );
  }

  // 0. 极简暗黑心理风 (dark_psych)：纯黑剧场暗房 + 顶部聚光锥 + 深红呼吸微光 + 22 颗极微漂浮尘埃
  if (th.id === 'dark_psych') {
    const breath = 0.5 + 0.5 * Math.sin(frame / 42);
    const dustMotes = new Array(22).fill(0).map((_, i) => {
      const bx = noise2D(seed + 'px', i * 0.53, 0) * 0.5 + 0.5;
      const by = noise2D(seed + 'py', 0, i * 0.61) * 0.5 + 0.5;
      const speed = 0.34 + (i % 4) * 0.04; // ~12px/s @ 30fps
      const wobble = noise2D(seed + 'pw', i * 0.7, frame / 220) * 28;
      const vDrift = vm.enabled ? drift * (0.75 + (i % 3) * 0.12) : frame * speed;
      const left = ((bx * width + vDrift * 0.7 + wobble + width) % width);
      const top = ((by * height - vDrift + height) % height);
      const size = 1.6 + (i % 3) * 0.9;
      const isCrimson = i % 6 === 0;
      return {
        left,
        top,
        size,
        color: isCrimson ? 'rgba(255,59,48,0.65)' : 'rgba(245,245,247,0.45)',
        opacity: isCrimson ? 0.22 + breath * 0.14 : 0.08 + (i % 3) * 0.04,
      };
    });

    return (
      <AbsoluteFill style={{ backgroundColor: '#050507', overflow: 'hidden' }}>
        {/* 顶部柔和聚光锥 */}
        <div
          style={{
            position: 'absolute',
            top: -height * 0.12,
            left: '50%',
            width: width * 1.15,
            height: height * 0.85,
            transform: `translateX(calc(-50% + ${Math.sin(frame / 70) * 18}px))`,
            background:
              'radial-gradient(ellipse 52% 68% at 50% 10%, rgba(255,255,255,0.05) 0%, rgba(255,255,255,0.018) 42%, rgba(5,5,7,0) 75%)',
            pointerEvents: 'none',
          }}
        />
        {/* 极弱深红呼吸微光 */}
        <div
          style={{
            position: 'absolute',
            top: height * 0.06,
            left: '50%',
            width: width * 0.9,
            height: width * 0.9,
            transform: 'translateX(-50%)',
            borderRadius: '50%',
            background: `radial-gradient(circle, rgba(255,59,48,${(0.08 + breath * 0.05).toFixed(3)}) 0%, rgba(255,59,48,0.03) 45%, rgba(5,5,7,0) 72%)`,
            pointerEvents: 'none',
          }}
        />
        {/* 22 颗缓慢斜向漂浮微尘 */}
        {dustMotes.map((m, i) => (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: m.left,
              top: m.top,
              width: m.size,
              height: m.size,
              borderRadius: '50%',
              background: m.color,
              opacity: m.opacity,
              pointerEvents: 'none',
            }}
          />
        ))}
        <AbsoluteFill style={{ background: th.vignette, pointerEvents: 'none' }} />
      </AbsoluteFill>
    );
  }

  // 1. Apple 极简银白发布会风：柔和 Apple Intelligence 流光球 + 极简浅灰白（支持 Vibe Motion 14px/s 对角微漂移）
  if (th.id === 'apple') {
    const driftShift = vm.enabled ? (drift * 0.45) % 48 : 0;
    const x1 = 120 + Math.sin(frame / 45) * 90 + driftShift;
    const y1 = 180 + Math.cos(frame / 55) * 70 + driftShift * 0.7;
    const x2 = 620 + Math.cos(frame / 40) * 100 - driftShift * 0.6;
    const y2 = 1280 + Math.sin(frame / 50) * 80 - driftShift * 0.5;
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
        {vm.enabled && (
          <AbsoluteFill
            style={{
              backgroundImage: 'radial-gradient(rgba(15,23,42,0.055) 1.2px, transparent 1.2px)',
              backgroundSize: '44px 44px',
              backgroundPosition: `${(drift * 0.55) % 44}px ${(drift * 0.75) % 44}px`,
              pointerEvents: 'none',
            }}
          />
        )}
        <AbsoluteFill style={{ background: th.vignette }} />
      </AbsoluteFill>
    );
  }

  // 2. Claude 暖米人文书卷风：羊皮纸暖底 + 细微点阵 + 陶土暖光 + 平滑微漂移
  if (th.id === 'claude') {
    const ox = 160 + Math.sin(frame / 55) * 70 + (drift % 30) * 0.25;
    return (
      <AbsoluteFill style={{ backgroundColor: th.bg, overflow: 'hidden' }}>
        <div
          style={{
            position: 'absolute',
            top: -260 + Math.cos(frame / 65) * 18,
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
        {/* 极简纸张点阵（对角微漂移 + 切场高斯脉冲） */}
        <AbsoluteFill
          style={{
            backgroundImage: 'radial-gradient(rgba(25,25,24,0.09) 1.5px, transparent 1.5px)',
            backgroundSize: '42px 42px',
            backgroundPosition: `${(drift * 0.55) % 42}px ${(drift * 0.8) % 42}px`,
          }}
        />
        <AbsoluteFill style={{ background: th.vignette }} />
      </AbsoluteFill>
    );
  }

  // 3. 深色系主题 (dark_yellow / financial / terminal)：动态粒子 + 特色网格 + 主题光晕 + 平滑微漂移
  const particles = new Array(34).fill(0).map((_, i) => {
    const bx = noise2D(seed + 'x', i * 0.37, 0) * 0.5 + 0.5;
    const by = noise2D(seed + 'y', 0, i * 0.41) * 0.5 + 0.5;
    const dx = noise2D(seed + 'dx', i, frame / 160) * 60 + drift * (0.28 + (i % 3) * 0.08);
    const dy = ((frame * (0.4 + (i % 5) * 0.15) + drift * 0.65) % 2100) - 100;
    const size = 2 + (i % 4) * 1.6;
    const accentDot = i % 5 === 0;
    return {
      left: (bx * 1080 + dx) % 1080,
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
            backgroundPosition: `${(drift * 0.45) % 80}px ${(drift * 0.45) % 80}px`,
          }}
        />
      )}

      {/* terminal 专属：细微 CRT 扫描线 */}
      {th.id === 'terminal' && (
        <AbsoluteFill
          style={{
            backgroundImage: 'repeating-linear-gradient(0deg, rgba(0,255,136,0.04) 0 2px, transparent 2px 6px)',
            backgroundPosition: `0 ${(drift * 0.4) % 6}px`,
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
          backgroundPosition: `${(drift * 0.35) % 90}px ${gridShift}px`,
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

/** 顶部品牌条 + 章节进度（支持风格 C、全局步骤胶囊条与极简视频号模式） */
export const BrandHud: React.FC<{
  accountName: string;
  accountTag: string;
  chapters: string[];
  activeIndex: number;
  progress: number;
  onDarkBg?: boolean;
  styleC?: EpisodeScript['styleC'];
  hideBrandLogo?: boolean;
  progressSteps?: string[];
  minimalChannelsMode?: boolean;
}> = ({
  accountName,
  accountTag,
  chapters,
  activeIndex,
  progress,
  onDarkBg = false,
  styleC,
  hideBrandLogo = false,
  progressSteps,
  minimalChannelsMode = false,
}) => {
  const th = useTheme();
  const cinematicPreset = useCinematicPreset();
  const { width, height } = useVideoConfig();
  const isLandscape = width > height;
  const nameColor = onDarkBg ? '#FFFFFF' : th.text;
  const tagColor = onDarkBg ? th.accent : th.isLight ? th.accent : th.cyan;
  const hidePersonalBadge = minimalChannelsMode || hideBrandLogo;

  if (cinematicPreset === 'tech_docu') {
    return (
      <div style={{ position: 'absolute', top: isLandscape ? 20 : 88, left: 52, right: 52, zIndex: 50, fontFamily: FONT, pointerEvents: 'none' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <div style={{ width: 7, height: 7, borderRadius: '50%', background: th.accent, boxShadow: `0 0 10px ${th.accent}` }} />
            <span style={{ color: '#CBD5E1', fontSize: isLandscape ? 16 : 20, fontWeight: 700, letterSpacing: 2.5 }}>
              {hidePersonalBadge ? accountTag : `${accountName} · ${accountTag}`}
            </span>
          </div>
          <div style={{ color: '#94A3B8', fontFamily: MONO, fontSize: isLandscape ? 16 : 20, fontWeight: 700, letterSpacing: 1.5 }}>
            {String(activeIndex + 1).padStart(2, '0')} / {String(chapters.length).padStart(2, '0')}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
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
                  height: 2.5,
                  borderRadius: 2,
                  background: 'rgba(255,255,255,0.14)',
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
  }

  const renderProgressSegments = (heightPx = 7, marginTop = isLandscape ? 10 : 18) => (
    <div style={{ display: 'flex', gap: 8, marginTop }}>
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
              height: heightPx,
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
  );

  if (progressSteps && progressSteps.length > 0) {
    const activeStepIdx =
      progressSteps.length === chapters.length
        ? Math.min(progressSteps.length - 1, Math.max(0, activeIndex))
        : Math.min(
            progressSteps.length - 1,
            Math.max(0, Math.floor(((activeIndex + 0.001) / Math.max(1, chapters.length)) * progressSteps.length))
          );

    return (
      <div style={{ position: 'absolute', top: isLandscape ? 20 : 84, left: 36, right: 36, zIndex: 50, fontFamily: FONT }}>
        {!hidePersonalBadge && (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12, padding: '0 12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: isLandscape ? 12 : 14 }}>
              <div
                style={{
                  width: isLandscape ? 42 : 52,
                  height: isLandscape ? 42 : 52,
                  borderRadius: '50%',
                  overflow: 'hidden',
                  border: `2.5px solid ${th.isLight ? th.accent : th.cyan}`,
                  boxShadow: `0 4px 16px ${th.accentGlow}`,
                }}
              >
                <Img src={staticFile('brand/logo.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
              </div>
              <div>
                <div style={{ color: nameColor, fontSize: isLandscape ? 22 : 28, fontWeight: 900, lineHeight: 1.1 }}>
                  {accountName}
                </div>
                <div style={{ color: tagColor, fontSize: isLandscape ? 13 : 16, fontWeight: 800, letterSpacing: 2.5 }}>
                  {accountTag}
                </div>
              </div>
            </div>
            <div
              style={{
                color: th.accentText,
                background: th.accent,
                fontWeight: 900,
                fontSize: isLandscape ? 18 : 22,
                padding: isLandscape ? '4px 12px' : '5px 14px',
                borderRadius: th.isLight ? 999 : 8,
              }}
            >
              {String(activeIndex + 1).padStart(2, '0')} / {String(chapters.length).padStart(2, '0')}
            </div>
          </div>
        )}

        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          {progressSteps.map((step, i) => {
            const isActive = i === activeStepIdx;
            const isDone = i < activeStepIdx;
            return (
              <div
                key={i}
                style={{
                  flex: 1,
                  minWidth: 0,
                  height: isLandscape ? 38 : 44,
                  padding: '0 10px',
                  borderRadius: 999,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  background: isActive
                    ? th.accent
                    : isDone
                      ? th.isLight
                        ? 'rgba(0,0,0,0.08)'
                        : 'rgba(255,255,255,0.10)'
                      : th.isLight
                        ? 'rgba(0,0,0,0.04)'
                        : 'rgba(255,255,255,0.04)',
                  border: isActive
                    ? `1.5px solid ${th.accent}`
                    : isDone
                      ? `1.5px solid ${th.isLight ? 'rgba(0,0,0,0.22)' : 'rgba(255,255,255,0.34)'}`
                      : `1px solid ${th.isLight ? 'rgba(0,0,0,0.08)' : 'rgba(255,255,255,0.10)'}`,
                  color: isActive
                    ? th.accentText
                    : isDone
                      ? th.text
                      : th.muted,
                  fontSize: isLandscape ? 18 : 22,
                  fontWeight: isActive ? 900 : 700,
                  whiteSpace: 'nowrap',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  boxShadow: isActive ? `0 6px 18px ${th.accentGlow}` : 'none',
                  backdropFilter: 'blur(8px)',
                }}
              >
                {step}
              </div>
            );
          })}
        </div>
        {renderProgressSegments(5, 10)}
      </div>
    );
  }

  if (minimalChannelsMode) {
    return (
      <div style={{ position: 'absolute', top: isLandscape ? 16 : 82, left: 48, right: 48, zIndex: 50, fontFamily: FONT }}>
        {renderProgressSegments(5, 0)}
      </div>
    );
  }

  if (styleC) {
    const avatarSrc = styleC.avatar ?? 'brand/logo.jpg';
    return (
      <div style={{ position: 'absolute', top: isLandscape ? 20 : 88, left: 44, right: 44, zIndex: 50, fontFamily: FONT }}>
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
    <div style={{ position: 'absolute', top: isLandscape ? 22 : 96, left: 48, right: 48, zIndex: 50, fontFamily: FONT }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        {hideBrandLogo ? (
          <div />
        ) : (
          <div style={{ display: 'flex', alignItems: 'center', gap: isLandscape ? 12 : 14 }}>
            <div
              style={{
                width: isLandscape ? 46 : 64,
                height: isLandscape ? 46 : 64,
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
                  fontSize: isLandscape ? 24 : 32,
                  fontWeight: 900,
                  lineHeight: 1.1,
                  textShadow: onDarkBg ? '0 2px 10px rgba(0,0,0,0.65)' : 'none',
                }}
              >
                {accountName}
              </div>
              <div style={{ color: tagColor, fontSize: isLandscape ? 14 : 18, fontWeight: 800, letterSpacing: 3 }}>{accountTag}</div>
            </div>
          </div>
        )}
        <div
          style={{
            color: th.accentText,
            background: th.accent,
            fontWeight: 900,
            fontSize: isLandscape ? 20 : 24,
            padding: isLandscape ? '4px 14px' : '6px 16px',
            borderRadius: th.isLight ? 999 : 8,
            boxShadow: th.isLight ? `0 4px 14px ${th.accentGlow}` : 'none',
          }}
        >
          {String(activeIndex + 1).padStart(2, '0')} / {String(chapters.length).padStart(2, '0')}
        </div>
      </div>
      {/* 分段进度条 */}
      <div style={{ display: 'flex', gap: 8, marginTop: isLandscape ? 10 : 18 }}>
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

/** 转场白闪（在 Vibe Motion noBombardFx 模式下自动静默禁止闪白轰炸） */
export const Flash: React.FC<{ at?: number; len?: number; color?: string }> = ({ at = 0, len = 6, color = '#fff' }) => {
  const frame = useCurrentFrame();
  const vm = useVibeMotion();
  if (vm.enabled && vm.noBombardFx) return null;
  const op = interpolate(frame - at, [0, 1, len], [0, 0.55, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  if (op <= 0) return null;
  return <AbsoluteFill style={{ background: color, opacity: op, zIndex: 80, pointerEvents: 'none' }} />;
};
