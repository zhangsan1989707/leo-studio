import React from 'react';
import {
  AbsoluteFill,
  interpolate,
  spring,
  useCurrentFrame,
  useVideoConfig,
  Easing,
} from 'remotion';

const PALETTE = {
  bg: '#0F0D0B',
  bgGrad: 'radial-gradient(circle at 50% 42%, #1E1915 0%, #0F0D0B 72%)',
  surface: '#1A1613',
  surfaceBorder: 'rgba(229, 169, 60, 0.24)',
  text: '#F4EDE2',
  muted: '#A3988C',
  elapsed: '#D9534F',
  remaining: '#E5A93C',
  sage: '#5FA89D',
  sleep: '#4A5568',
  work: '#8C6244',
};

const FONT_STACK = "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', sans-serif";

interface BeatCaption {
  start: number;
  end: number;
  line1: string;
  highlight?: string;
  line2?: string;
}

const CAPTIONS: BeatCaption[] = [
  {
    start: 0,
    end: 105,
    line1: '30岁那年，我们总以为人生才刚过三分之一',
    line2: '直到把80年折算成星期，才看清真正的余额',
  },
  {
    start: 105,
    end: 270,
    line1: '按80岁算，人生满打满算也就 4,160 周',
    line2: '作家 Burkeman 称之为「四千周」的有限人生',
  },
  {
    start: 270,
    end: 480,
    line1: '走到 30 岁，前 1,560 周已经翻篇',
    line2: '账面上还剩 2,600 周——听起来好像还很充裕',
  },
  {
    start: 480,
    end: 750,
    line1: '扣掉睡觉 867 周、谋生与琐事 780 周',
    line2: '真正可自由支配的深度清醒时间，只剩 953 周',
  },
  {
    start: 750,
    end: 1080,
    line1: '换算成真实体验，时间立刻变得触手可及',
    line2: '50 个盛夏 · 200 本深读好书 · 3 到 4 次全力转身',
  },
  {
    start: 1080,
    end: 1380,
    line1: '焦虑从不是因为时间太少，而是想把一切都塞进清单',
    line2: '试图「全部做完」，反而把人生过成了无尽的彩排',
  },
  {
    start: 1380,
    end: 1650,
    line1: '承认有限，反而是清醒与自由的起点',
    line2: '这一周，先留给一件真正值得花掉 1/2600 的事',
  },
];

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

const fadeWindow = (frame: number, start: number, end: number, pad = 12) => {
  const fadeIn = interpolate(frame, [start, start + pad], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const fadeOut = interpolate(frame, [end - pad, end], [1, 0], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  return Math.min(fadeIn, fadeOut);
};

/**
 * Circular 80-Year Brass Chronos Dial (Original Visual Metaphor)
 * 80 radial ticks = 80 years (4,160 weeks). Age 30 = 37.5% elapsed (135 deg).
 */
const ChronosDial: React.FC<{
  frame: number;
  revealProgress: number;
  splitProgress: number;
  scale?: number;
}> = ({ frame, revealProgress, splitProgress, scale = 1 }) => {
  const cx = 220;
  const cy = 220;
  const rOuter = 178;
  const rInner = 136;
  const ticks = 80;

  return (
    <svg
      width={440}
      height={440}
      viewBox="0 0 440 440"
      style={{
        transform: `scale(${scale})`,
        overflow: 'visible',
      }}
    >
      {/* Ambient brass ring glow */}
      <circle
        cx={cx}
        cy={cy}
        r={156}
        fill="none"
        stroke="rgba(229, 169, 60, 0.12)"
        strokeWidth={46}
      />
      {/* Outer hairline compass circle */}
      <circle
        cx={cx}
        cy={cy}
        r={194}
        fill="none"
        stroke="rgba(244, 237, 226, 0.14)"
        strokeWidth={1.2}
        strokeDasharray="4 6"
      />
      {/* 80 year radial ticks */}
      {Array.from({ length: ticks }).map((_, i) => {
        const frac = i / ticks;
        if (frac > revealProgress) return null;
        const angle = -Math.PI / 2 + frac * Math.PI * 2;
        const isMajor = i % 10 === 0;
        const r0 = isMajor ? rInner - 8 : rInner;
        const r1 = isMajor ? rOuter + 6 : rOuter;
        const x1 = cx + Math.cos(angle) * r0;
        const y1 = cy + Math.sin(angle) * r0;
        const x2 = cx + Math.cos(angle) * r1;
        const y2 = cy + Math.sin(angle) * r1;

        const isElapsed = i < 30 && i / 30 <= splitProgress;
        const strokeColor = isElapsed
          ? PALETTE.elapsed
          : splitProgress > 0.05 && i >= 30
          ? PALETTE.remaining
          : 'rgba(244, 237, 226, 0.65)';

        return (
          <line
            key={i}
            x1={x1}
            y1={y1}
            x2={x2}
            y2={y2}
            stroke={strokeColor}
            strokeWidth={isMajor ? 3.4 : 2.1}
            strokeLinecap="round"
            opacity={isElapsed ? 0.92 : 0.88}
          />
        );
      })}

      {/* Age 30 marker needle */}
      {splitProgress > 0.2 && (
        <g opacity={clamp01((splitProgress - 0.2) * 2.2)}>
          {(() => {
            const angle = -Math.PI / 2 + (30 / 80) * Math.PI * 2;
            const x1 = cx + Math.cos(angle) * 112;
            const y1 = cy + Math.sin(angle) * 112;
            const x2 = cx + Math.cos(angle) * 204;
            const y2 = cy + Math.sin(angle) * 204;
            return (
              <>
                <line
                  x1={x1}
                  y1={y1}
                  x2={x2}
                  y2={y2}
                  stroke={PALETTE.text}
                  strokeWidth={2.5}
                />
                <circle cx={x2} cy={y2} r={5} fill={PALETTE.remaining} />
              </>
            );
          })()}
        </g>
      )}

      {/* Center readout */}
      <circle
        cx={cx}
        cy={cy}
        r={104}
        fill={PALETTE.surface}
        stroke={PALETTE.surfaceBorder}
        strokeWidth={1.5}
      />
      <text
        x={cx}
        y={cy - 18}
        textAnchor="middle"
        fill={PALETTE.muted}
        fontSize={16}
        fontWeight={700}
        fontFamily={FONT_STACK}
      >
        {splitProgress > 0.1 ? '30 岁时间坐标' : '80 年人生总盘'}
      </text>
      <text
        x={cx}
        y={cy + 26}
        textAnchor="middle"
        fill={splitProgress > 0.1 ? PALETTE.remaining : PALETTE.text}
        fontSize={44}
        fontWeight={900}
        fontFamily={FONT_STACK}
        style={{ fontVariantNumeric: 'tabular-nums' }}
      >
        {splitProgress > 0.1
          ? `${Math.round(interpolate(splitProgress, [0.1, 1], [4160, 2600], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' })).toLocaleString()}`
          : `${Math.round(revealProgress * 4160).toLocaleString()}`}
      </text>
      <text
        x={cx}
        y={cy + 54}
        textAnchor="middle"
        fill={PALETTE.muted}
        fontSize={15}
        fontWeight={700}
        fontFamily={FONT_STACK}
      >
        {splitProgress > 0.1 ? '剩余周数 (62.5%)' : '周 (80 × 52)'}
      </text>
    </svg>
  );
};

export const LifeWeeksOriginal: React.FC = () => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  // Active caption
  const activeCaption = CAPTIONS.find((c) => frame >= c.start && frame < c.end);
  const captionOpacity = activeCaption
    ? activeCaption.end === 1650
      ? interpolate(frame, [activeCaption.start, activeCaption.start + 12], [0, 1], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })
      : fadeWindow(frame, activeCaption.start, activeCaption.end, 10)
    : 0;

  // Scene opacities
  const act1Op = fadeWindow(frame, 0, 115, 10);
  const act23Op = fadeWindow(frame, 100, 490, 14);
  const act4Op = fadeWindow(frame, 475, 760, 14);
  const act5Op = fadeWindow(frame, 745, 1090, 14);
  const act6Op = fadeWindow(frame, 1075, 1390, 14);
  const act7Op = interpolate(frame, [1375, 1405], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Act 1 animations (0..105)
  const hookSpring = spring({ frame, fps, config: { damping: 16, stiffness: 120 } });
  const hookNum = Math.round(
    interpolate(frame, [10, 68], [0, 4000], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );

  // Act 2 & 3 animations (105..480)
  const dialReveal = interpolate(frame, [112, 235], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const dialSplit = interpolate(frame, [278, 375], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.inOut(Easing.cubic),
  });
  const usedCount = Math.round(
    interpolate(frame, [280, 365], [0, 1560], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );
  const remCount = Math.round(
    interpolate(frame, [330, 420], [0, 2600], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );

  // Act 4 animations (480..750): Time Ledger Deductions
  const sleepBar = interpolate(frame, [505, 565], [0, 867 / 2600], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const workBar = interpolate(frame, [565, 625], [0, 780 / 2600], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
    easing: Easing.out(Easing.cubic),
  });
  const freeHighlight = interpolate(frame, [625, 675], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const freeCounter = Math.round(
    interpolate(frame, [505, 650], [2600, 953], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    })
  );

  // Act 5 animations (750..1080): 3 Experience Currency Cards
  const card1 = spring({ frame: Math.max(0, frame - 765), fps, config: { damping: 15 } });
  const card2 = spring({ frame: Math.max(0, frame - 835), fps, config: { damping: 15 } });
  const card3 = spring({ frame: Math.max(0, frame - 905), fps, config: { damping: 15 } });

  // Act 6 animations (1080..1380): Burkeman Efficiency Trap vs 1/2600 Ticket
  const strikeProgress = interpolate(frame, [1130, 1230], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });
  const ticketGlow = interpolate(frame, [1190, 1280], [0, 1], {
    extrapolateLeft: 'clamp',
    extrapolateRight: 'clamp',
  });

  // Act 7 animations (1380..1650): Golden 1/2600 Finale
  const finalePulse = 1 + 0.025 * Math.sin((frame - 1380) * 0.08);

  return (
    <AbsoluteFill
      style={{
        background: PALETTE.bgGrad,
        fontFamily: FONT_STACK,
        color: PALETTE.text,
        overflow: 'hidden',
      }}
    >
      {/* Subtle architectural grid lines in background */}
      <svg
        width={1280}
        height={720}
        style={{ position: 'absolute', inset: 0, opacity: 0.06, pointerEvents: 'none' }}
      >
        {Array.from({ length: 16 }).map((_, i) => (
          <line key={`v-${i}`} x1={i * 80} y1={0} x2={i * 80} y2={720} stroke="#E5A93C" strokeWidth={1} />
        ))}
        {Array.from({ length: 9 }).map((_, i) => (
          <line key={`h-${i}`} x1={0} y1={i * 80} x2={1280} y2={i * 80} stroke="#E5A93C" strokeWidth={1} />
        ))}
      </svg>

      {/* Top minimal series header (inside safe zone) */}
      <div
        style={{
          position: 'absolute',
          top: 28,
          left: 56,
          right: 56,
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          fontSize: 15,
          color: PALETTE.muted,
          letterSpacing: 1.2,
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <span
            style={{
              display: 'inline-block',
              width: 8,
              height: 8,
              borderRadius: 99,
              backgroundColor: PALETTE.remaining,
            }}
          />
          <span style={{ fontWeight: 700, color: '#D6C8B8' }}>时间账本 · 30岁锚点</span>
        </div>
        <div style={{ fontSize: 13, opacity: 0.8 }}>
          来源：Oliver Burkeman《Four Thousand Weeks》(2021)
        </div>
      </div>

      {/* ACT 1: 0-3.5s Hook */}
      {frame < 120 && (
        <AbsoluteFill
          style={{
            opacity: act1Op,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            paddingBottom: 110,
            transform: `scale(${0.94 + 0.06 * hookSpring})`,
          }}
        >
          <div
            style={{
              padding: '8px 22px',
              borderRadius: 999,
              border: `1px solid ${PALETTE.surfaceBorder}`,
              backgroundColor: 'rgba(229, 169, 60, 0.10)',
              color: PALETTE.remaining,
              fontSize: 20,
              fontWeight: 700,
              marginBottom: 22,
              letterSpacing: 2,
            }}
          >
            30 岁的人生余额体检
          </div>
          <div
            style={{
              display: 'flex',
              alignItems: 'baseline',
              gap: 14,
              lineHeight: 1,
            }}
          >
            <span
              style={{
                fontSize: 148,
                fontWeight: 900,
                color: PALETTE.remaining,
                fontVariantNumeric: 'tabular-nums',
                textShadow: '0 10px 40px rgba(229, 169, 60, 0.28)',
              }}
            >
              {hookNum.toLocaleString()}
            </span>
            <span style={{ fontSize: 54, fontWeight: 900, color: PALETTE.text }}>周</span>
          </div>
          <div style={{ marginTop: 18, fontSize: 22, color: PALETTE.muted, letterSpacing: 1 }}>
            Four Thousand Weeks · 80 年满打满算的时间总盘
          </div>
        </AbsoluteFill>
      )}

      {/* ACT 2 & 3: 3.5-16.0s Chronos Dial + 30yo Split */}
      {frame >= 98 && frame < 495 && (
        <AbsoluteFill
          style={{
            opacity: act23Op,
            display: 'flex',
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 72,
            paddingBottom: 100,
            paddingLeft: 64,
            paddingRight: 64,
          }}
        >
          <ChronosDial frame={frame} revealProgress={dialReveal} splitProgress={dialSplit} />

          <div style={{ width: 470, display: 'flex', flexDirection: 'column', gap: 22 }}>
            <div style={{ fontSize: 18, color: PALETTE.muted, fontWeight: 700, letterSpacing: 1.5 }}>
              LIFE LEDGER · 80 YEARS × 52 WEEKS = 4,160
            </div>

            {/* Elapsed Card */}
            <div
              style={{
                backgroundColor: PALETTE.surface,
                border: `1px solid ${dialSplit > 0.1 ? 'rgba(217,83,79,0.48)' : 'rgba(255,255,255,0.08)'}`,
                borderRadius: 16,
                padding: '20px 26px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                opacity: interpolate(frame, [265, 295], [0.35, 1], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                }),
              }}
            >
              <div>
                <div style={{ fontSize: 16, color: PALETTE.muted }}>0 – 30 岁 · 已使用</div>
                <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: PALETTE.text }}>
                  占 80 年总盘 37.5%
                </div>
              </div>
              <div
                style={{
                  fontSize: 48,
                  fontWeight: 900,
                  color: PALETTE.elapsed,
                  fontVariantNumeric: 'tabular-nums',
                }}
              >
                {usedCount.toLocaleString()}
                <span style={{ fontSize: 18, marginLeft: 4 }}>周</span>
              </div>
            </div>

            {/* Remaining Card */}
            <div
              style={{
                backgroundColor: PALETTE.surface,
                border: `1px solid ${dialSplit > 0.4 ? 'rgba(229,169,60,0.60)' : 'rgba(255,255,255,0.08)'}`,
                borderRadius: 16,
                padding: '20px 26px',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                opacity: interpolate(frame, [320, 355], [0.35, 1], {
                  extrapolateLeft: 'clamp',
                  extrapolateRight: 'clamp',
                }),
              }}
            >
              <div>
                <div style={{ fontSize: 16, color: PALETTE.muted }}>30 – 80 岁 · 账面余额</div>
                <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: PALETTE.text }}>
                  占 80 年总盘 62.5%
                </div>
              </div>
              <div
                style={{
                  fontSize: 48,
                  fontWeight: 900,
                  color: PALETTE.remaining,
                  fontVariantNumeric: 'tabular-nums',
                }}
              >
                {remCount.toLocaleString()}
                <span style={{ fontSize: 18, marginLeft: 4 }}>周</span>
              </div>
            </div>
          </div>
        </AbsoluteFill>
      )}

      {/* ACT 4: 16.0-25.0s Ledger Deduction Bar (2600 -> 953 free waking weeks) */}
      {frame >= 472 && frame < 765 && (
        <AbsoluteFill
          style={{
            opacity: act4Op,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            paddingBottom: 110,
            paddingLeft: 84,
            paddingRight: 84,
          }}
        >
          <div style={{ width: '100%', maxWidth: 1080 }}>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'flex-end',
                marginBottom: 24,
              }}
            >
              <div>
                <div style={{ fontSize: 17, color: PALETTE.muted, letterSpacing: 1.5, fontWeight: 700 }}>
                  剩余 2,600 周 · 现实扣减账本
                </div>
                <div style={{ fontSize: 34, fontWeight: 900, marginTop: 6 }}>
                  真正由你自由支配的清醒时间
                </div>
              </div>
              <div style={{ textAlign: 'right' }}>
                <span
                  style={{
                    fontSize: 78,
                    fontWeight: 900,
                    color: PALETTE.remaining,
                    fontVariantNumeric: 'tabular-nums',
                    lineHeight: 1,
                  }}
                >
                  {freeCounter.toLocaleString()}
                </span>
                <span style={{ fontSize: 26, fontWeight: 700, marginLeft: 8, color: PALETTE.text }}>周</span>
              </div>
            </div>

            {/* Stacked Horizontal Ribbon */}
            <div
              style={{
                width: '100%',
                height: 86,
                borderRadius: 16,
                backgroundColor: '#241F1B',
                overflow: 'hidden',
                display: 'flex',
                border: `1px solid ${PALETTE.surfaceBorder}`,
              }}
            >
              {/* Sleep 33.3% */}
              <div
                style={{
                  width: `${sleepBar * 100}%`,
                  height: '100%',
                  backgroundColor: PALETTE.sleep,
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'center',
                  alignItems: 'center',
                  overflow: 'hidden',
                }}
              >
                {sleepBar > 0.18 && (
                  <>
                    <div style={{ fontSize: 18, fontWeight: 900 }}>睡眠 ~867 周</div>
                    <div style={{ fontSize: 13, opacity: 0.85 }}>约 1/3 生理必需</div>
                  </>
                )}
              </div>

              {/* Work & Chores 30.0% */}
              <div
                style={{
                  width: `${workBar * 100}%`,
                  height: '100%',
                  backgroundColor: PALETTE.work,
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'center',
                  alignItems: 'center',
                  overflow: 'hidden',
                }}
              >
                {workBar > 0.16 && (
                  <>
                    <div style={{ fontSize: 18, fontWeight: 900 }}>谋生与琐事 ~780 周</div>
                    <div style={{ fontSize: 13, opacity: 0.85 }}>工作 · 通勤 · 家务</div>
                  </>
                )}
              </div>

              {/* Free Waking Time 36.7% */}
              <div
                style={{
                  flex: 1,
                  height: '100%',
                  background: `linear-gradient(90deg, #D99B29 0%, #F4C95D 100%)`,
                  color: '#17120D',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'center',
                  alignItems: 'center',
                  boxShadow: freeHighlight > 0.2 ? 'inset 0 0 28px rgba(255,255,255,0.45)' : 'none',
                }}
              >
                <div style={{ fontSize: 22, fontWeight: 900 }}>自由清醒 953 周</div>
                <div style={{ fontSize: 14, fontWeight: 700, opacity: 0.85 }}>约合 18.3 年纯净时间</div>
              </div>
            </div>

            {/* Footnote */}
            <div
              style={{
                marginTop: 18,
                display: 'flex',
                justifyContent: 'space-between',
                fontSize: 15,
                color: PALETTE.muted,
              }}
            >
              <span>按日均睡眠 8 小时 (33.3%) + 工作通勤琐事约 30% 估算</span>
              <span style={{ color: PALETTE.remaining, fontWeight: 700 }}>
                953 + 780 + 867 = 2,600 周（精确核对）
              </span>
            </div>
          </div>
        </AbsoluteFill>
      )}

      {/* ACT 5: 25.0-36.0s Experience Currency Cards */}
      {frame >= 742 && frame < 1095 && (
        <AbsoluteFill
          style={{
            opacity: act5Op,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            paddingBottom: 105,
            paddingLeft: 72,
            paddingRight: 72,
          }}
        >
          <div style={{ fontSize: 18, color: PALETTE.remaining, fontWeight: 700, letterSpacing: 2, marginBottom: 28 }}>
            把 2,600 周换算成真实的人生体验
          </div>

          <div style={{ display: 'flex', gap: 28, width: '100%', maxWidth: 1120 }}>
            {[
              {
                prog: card1,
                num: '50',
                unit: '个盛夏',
                title: '与 50 次中秋团圆',
                desc: '如果每年见父母 2 次，往后能面对面坐在一起吃饭的机会，大约只有 40–60 次',
                accent: PALETTE.elapsed,
              },
              {
                prog: card2,
                num: '200',
                unit: '本好书',
                title: '按每季度深读 1 本',
                desc: '信息无限，注意力有限。你不可能读完所有热榜，只能精挑细选真正塑造你的书',
                accent: PALETTE.sage,
              },
              {
                prog: card3,
                num: '3–4',
                unit: '次转身',
                title: '全力押注的大选择',
                desc: '每次深耕一个领域至少需要 3–5 年。30 岁后的复利，靠的是敢于放弃次要选项',
                accent: PALETTE.remaining,
              },
            ].map((item, idx) => (
              <div
                key={idx}
                style={{
                  flex: 1,
                  backgroundColor: PALETTE.surface,
                  border: `1px solid ${PALETTE.surfaceBorder}`,
                  borderTop: `4px solid ${item.accent}`,
                  borderRadius: 18,
                  padding: '28px 26px',
                  transform: `translateY(${(1 - item.prog) * 32}px)`,
                  opacity: item.prog,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'baseline', gap: 8 }}>
                  <span
                    style={{
                      fontSize: 64,
                      fontWeight: 900,
                      color: item.accent,
                      lineHeight: 1,
                      fontVariantNumeric: 'tabular-nums',
                    }}
                  >
                    {item.num}
                  </span>
                  <span style={{ fontSize: 22, fontWeight: 700, color: PALETTE.text }}>{item.unit}</span>
                </div>
                <div style={{ fontSize: 20, fontWeight: 700, marginTop: 14, color: PALETTE.text }}>
                  {item.title}
                </div>
                <div style={{ fontSize: 16, lineHeight: 1.6, marginTop: 12, color: PALETTE.muted }}>
                  {item.desc}
                </div>
              </div>
            ))}
          </div>
        </AbsoluteFill>
      )}

      {/* ACT 6: 36.0-46.0s Burkeman's Efficiency Trap */}
      {frame >= 1072 && frame < 1395 && (
        <AbsoluteFill
          style={{
            opacity: act6Op,
            display: 'flex',
            flexDirection: 'row',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 56,
            paddingBottom: 105,
            paddingLeft: 80,
            paddingRight: 80,
          }}
        >
          {/* Left: Endless Todo Trap */}
          <div
            style={{
              width: 440,
              backgroundColor: 'rgba(26, 22, 19, 0.72)',
              border: '1px solid rgba(255,255,255,0.1)',
              borderRadius: 18,
              padding: '26px 28px',
              opacity: 1 - strikeProgress * 0.48,
            }}
          >
            <div style={{ fontSize: 15, color: PALETTE.elapsed, fontWeight: 700, letterSpacing: 1.5 }}>
              效率陷阱 · EFFICIENCY TRAP
            </div>
            <div style={{ fontSize: 24, fontWeight: 900, marginTop: 6, marginBottom: 16 }}>
              以为「清完清单」就能松口气
            </div>
            {[
              '回复完今天所有 64 条消息',
              '追平收藏夹里 300 篇干货',
              '把副业、健身、考证同时拉满',
              '等彻底清闲了，再去过真正的生活',
            ].map((todo, i) => {
              const crossed = strikeProgress > i * 0.22;
              return (
                <div
                  key={i}
                  style={{
                    fontSize: 17,
                    color: crossed ? '#756C63' : PALETTE.text,
                    textDecoration: crossed ? 'line-through' : 'none',
                    padding: '10px 0',
                    borderBottom: '1px solid rgba(255,255,255,0.06)',
                  }}
                >
                  □ {todo}
                </div>
              );
            })}
          </div>

          {/* Right: Illuminated 1/2600 Ticket */}
          <div
            style={{
              width: 470,
              background: 'linear-gradient(145deg, #251E16 0%, #17130F 100%)',
              border: `2px solid rgba(229, 169, 60, ${0.4 + 0.5 * ticketGlow})`,
              boxShadow: `0 18px 55px rgba(229, 169, 60, ${0.18 * ticketGlow})`,
              borderRadius: 20,
              padding: '32px 32px',
            }}
          >
            <div style={{ fontSize: 15, color: PALETTE.remaining, fontWeight: 700, letterSpacing: 1.8 }}>
              BURKEMAN · FOUR THOUSAND WEEKS
            </div>
            <div
              style={{
                fontSize: 54,
                fontWeight: 900,
                color: PALETTE.remaining,
                marginTop: 12,
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              1 / 2,600
            </div>
            <div style={{ fontSize: 24, fontWeight: 900, marginTop: 10, lineHeight: 1.4 }}>
              你永远做不完所有事，
              <br />
              这恰恰是最好的解脱
            </div>
            <div style={{ fontSize: 16, color: PALETTE.muted, marginTop: 14, lineHeight: 1.6 }}>
              放弃「什么都要」的幻觉，才能心安理得地把眼前这一周，花在真正重要的人和事上。
            </div>
          </div>
        </AbsoluteFill>
      )}

      {/* ACT 7: 46.0-55.0s Golden Finale */}
      {frame >= 1372 && (
        <AbsoluteFill
          style={{
            opacity: act7Op,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'center',
            paddingBottom: 112,
          }}
        >
          <div
            style={{
              width: 240,
              height: 240,
              borderRadius: 999,
              border: `2px solid ${PALETTE.remaining}`,
              background: 'radial-gradient(circle, rgba(229,169,60,0.22) 0%, rgba(229,169,60,0.02) 72%)',
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              justifyContent: 'center',
              transform: `scale(${finalePulse})`,
              boxShadow: '0 0 70px rgba(229, 169, 60, 0.24)',
              marginBottom: 28,
            }}
          >
            <div style={{ fontSize: 16, color: PALETTE.muted, letterSpacing: 2 }}>本周额度</div>
            <div
              style={{
                fontSize: 52,
                fontWeight: 900,
                color: PALETTE.remaining,
                marginTop: 6,
                fontVariantNumeric: 'tabular-nums',
              }}
            >
              1 / 2600
            </div>
            <div style={{ fontSize: 15, color: PALETTE.text, marginTop: 6, opacity: 0.9 }}>
              不可续期 · 仅此一次
            </div>
          </div>

          <div style={{ fontSize: 40, fontWeight: 900, letterSpacing: 1.5, color: PALETTE.text }}>
            承认有限，才真正开始活着
          </div>
          <div style={{ fontSize: 18, color: PALETTE.muted, marginTop: 12 }}>
            转发给同样 30 岁左右、总在替未来透支今天的朋友
          </div>
        </AbsoluteFill>
      )}

      {/* Bottom Safe-Zone Subtitle Bar (y = 568..668, 52px above bottom edge) */}
      {activeCaption && (
        <div
          style={{
            position: 'absolute',
            left: 84,
            right: 84,
            bottom: 46,
            opacity: captionOpacity,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            textAlign: 'center',
            pointerEvents: 'none',
          }}
        >
          <div
            style={{
              backgroundColor: 'rgba(15, 13, 11, 0.84)',
              border: '1px solid rgba(229, 169, 60, 0.28)',
              borderRadius: 14,
              padding: '12px 28px',
              boxShadow: '0 8px 28px rgba(0, 0, 0, 0.45)',
            }}
          >
            <div
              style={{
                fontSize: 30,
                fontWeight: 900,
                color: PALETTE.text,
                lineHeight: 1.32,
                letterSpacing: 0.6,
              }}
            >
              {activeCaption.line1}
            </div>
            {activeCaption.line2 && (
              <div
                style={{
                  fontSize: 20,
                  fontWeight: 700,
                  color: PALETTE.remaining,
                  marginTop: 4,
                  lineHeight: 1.35,
                }}
              >
                {activeCaption.line2}
              </div>
            )}
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};
