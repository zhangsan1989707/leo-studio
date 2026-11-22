import React, { useContext } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { SceneVisual, StickmanBeat, StickmanFace, StickmanPose, StickmanProp } from '../types';
import { FONT, SERIF_FONT, toneColor, useTheme } from './Theme';
import { Kicker, Pop, SceneCtx, TitleReveal, resolveCue, useCue } from './fx';
import { Sfx } from './Sfx';

const defaultFaceForPose = (pose: StickmanPose): StickmanFace => {
  switch (pose) {
    case 'shock':
      return 'shock';
    case 'panic':
      return 'sweat';
    case 'think':
      return 'think';
    case 'shrug':
      return 'deadpan';
    case 'facepalm':
      return 'sweat';
    case 'celebrate':
      return 'happy';
    case 'point':
      return 'smug';
    case 'typing':
      return 'think';
    default:
      return 'happy';
  }
};

interface LimbCoords {
  headY: number;
  headTilt: number;
  bodyLean: number;
  lArm: [number, number, number, number]; // elbow x,y -> hand x,y
  rArm: [number, number, number, number];
  lLeg: [number, number, number, number]; // knee x,y -> foot x,y
  rLeg: [number, number, number, number];
  jumpY: number;
}

const getPoseCoords = (pose: StickmanPose, frame: number, beatAge: number, talking: boolean): LimbCoords => {
  const breathe = Math.sin(frame * 0.14) * 3;
  const talkBob = talking ? Math.sin(frame * 0.75) * 3.5 : 0;
  const fastShake = Math.sin(frame * 1.4) * 5;
  const wave = Math.sin(frame * 0.35) * 14;
  const bounce = Math.abs(Math.sin(frame * 0.28)) * 18;

  switch (pose) {
    case 'shock': {
      const hop = beatAge < 12 ? Math.sin((beatAge / 12) * Math.PI) * -28 : 0;
      return {
        headY: 56 + talkBob,
        headTilt: fastShake * 0.5,
        bodyLean: 0,
        lArm: [52, 95, 62, 58 + fastShake * 0.4],
        rArm: [148, 95, 138, 58 - fastShake * 0.4],
        lLeg: [82, 215, 68, 272],
        rLeg: [118, 215, 132, 272],
        jumpY: hop,
      };
    }
    case 'panic': {
      return {
        headY: 58 + talkBob,
        headTilt: fastShake * 1.2,
        bodyLean: fastShake * 0.4,
        lArm: [46, 86, 36, 42 + wave],
        rArm: [154, 86, 164, 42 - wave],
        lLeg: [78, 218, 62, 272 - Math.abs(wave) * 0.4],
        rLeg: [122, 218, 138, 272 - Math.abs(wave) * 0.4],
        jumpY: -Math.abs(Math.sin(frame * 0.55)) * 12,
      };
    }
    case 'point': {
      return {
        headY: 60 + breathe * 0.6 + talkBob,
        headTilt: -4,
        bodyLean: 5,
        lArm: [68, 146, 56, 186],
        rArm: [144, 118, 184, 86 + Math.sin(frame * 0.3) * 6],
        lLeg: [86, 218, 76, 276],
        rLeg: [116, 218, 130, 276],
        jumpY: 0,
      };
    }
    case 'think': {
      return {
        headY: 62 + breathe * 0.5,
        headTilt: 10,
        bodyLean: -3,
        lArm: [68, 152, 82, 182],
        rArm: [140, 136, 116, 98],
        lLeg: [88, 220, 82, 276],
        rLeg: [114, 220, 122, 276],
        jumpY: 0,
      };
    }
    case 'shrug': {
      return {
        headY: 64 + breathe * 0.5 + talkBob,
        headTilt: Math.sin(frame * 0.2) * 6,
        bodyLean: 0,
        lArm: [56, 144, 34, 116 + breathe],
        rArm: [144, 144, 166, 116 + breathe],
        lLeg: [86, 218, 78, 276],
        rLeg: [114, 218, 122, 276],
        jumpY: 0,
      };
    }
    case 'facepalm': {
      return {
        headY: 66 + breathe * 0.4,
        headTilt: 14 + Math.sin(frame * 0.25) * 4,
        bodyLean: 4,
        lArm: [70, 150, 62, 192],
        rArm: [138, 116, 108, 66],
        lLeg: [88, 220, 82, 276],
        rLeg: [114, 220, 122, 276],
        jumpY: 0,
      };
    }
    case 'typing': {
      const tap = Math.sin(frame * 1.1) * 7;
      return {
        headY: 68 + talkBob * 0.6,
        headTilt: 12,
        bodyLean: 10,
        lArm: [116, 152, 148, 156 + tap],
        rArm: [126, 156, 162, 154 - tap],
        lLeg: [86, 220, 76, 276],
        rLeg: [114, 220, 126, 276],
        jumpY: 0,
      };
    }
    case 'celebrate': {
      return {
        headY: 56 + talkBob,
        headTilt: Math.sin(frame * 0.35) * 8,
        bodyLean: 0,
        lArm: [56, 92, 38, 44 + wave * 0.6],
        rArm: [144, 92, 162, 44 - wave * 0.6],
        lLeg: [82, 215, 68, 270],
        rLeg: [118, 215, 132, 270],
        jumpY: -bounce,
      };
    }
    case 'idle':
    default: {
      return {
        headY: 60 + breathe + talkBob,
        headTilt: Math.sin(frame * 0.12) * 3,
        bodyLean: 0,
        lArm: [68, 148, 56, 190 + breathe],
        rArm: [132, 148, 144, 190 - breathe],
        lLeg: [88, 220, 80, 276],
        rLeg: [112, 220, 120, 276],
        jumpY: 0,
      };
    }
  }
};

const StickmanFigure: React.FC<{
  pose: StickmanPose;
  face?: StickmanFace;
  isHost?: boolean;
  label?: string;
  talking: boolean;
  beatAge: number;
  flipX?: boolean;
  scale?: number;
}> = ({ pose, face, isHost = true, label, talking, beatAge, flipX = false, scale = 1 }) => {
  const frame = useCurrentFrame();
  const th = useTheme();
  const activeFace = face ?? defaultFaceForPose(pose);
  const c = getPoseCoords(pose, frame, beatAge, talking);

  // 经典 8fps 手绘线条微抖动（boiling line）
  const boilStep = Math.floor(frame / 4);
  const boilRot = ((boilStep % 3) - 1) * 0.8;
  const ink = th.text;
  const accent = isHost ? th.accent : th.cyan;
  const mouthOpen = talking ? 4 + Math.abs(Math.sin(frame * 0.9)) * 7 : 0;

  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        transform: `scale(${scale}) translateY(${c.jumpY}px) rotate(${boilRot}deg)`,
      }}
    >
      <svg
        width={210}
        height={295}
        viewBox="0 0 200 290"
        style={{
          overflow: 'visible',
          transform: flipX ? 'scaleX(-1)' : undefined,
        }}
      >
        {/* 地面阴影 */}
        <ellipse cx={100} cy={282} rx={44} ry={8} fill={th.text} opacity={0.14} />

        {/* 身体躯干 */}
        <path
          d={`M ${100 + c.bodyLean * 0.5} ${c.headY + 34} Q ${100 + c.bodyLean} 150 100 198`}
          stroke={ink}
          strokeWidth={8}
          strokeLinecap="round"
          fill="none"
        />

        {/* 主角专属领带/标识，增强 IP 记忆点 */}
        {isHost && (
          <path
            d={`M ${100 + c.bodyLean * 0.5} ${c.headY + 42} L ${93 + c.bodyLean * 0.6} ${c.headY + 70} L ${100 + c.bodyLean * 0.6} ${c.headY + 80} L ${107 + c.bodyLean * 0.6} ${c.headY + 70} Z`}
            fill={accent}
            stroke={ink}
            strokeWidth={3}
            strokeLinejoin="round"
          />
        )}

        {/* 左臂 */}
        <path
          d={`M ${100 + c.bodyLean * 0.5} ${c.headY + 48} Q ${c.lArm[0]} ${c.lArm[1]} ${c.lArm[2]} ${c.lArm[3]}`}
          stroke={ink}
          strokeWidth={7.5}
          strokeLinecap="round"
          fill="none"
        />
        {/* 右臂 */}
        <path
          d={`M ${100 + c.bodyLean * 0.5} ${c.headY + 48} Q ${c.rArm[0]} ${c.rArm[1]} ${c.rArm[2]} ${c.rArm[3]}`}
          stroke={ink}
          strokeWidth={7.5}
          strokeLinecap="round"
          fill="none"
        />

        {/* 左腿 */}
        <path
          d={`M 100 198 Q ${c.lLeg[0]} ${c.lLeg[1]} ${c.lLeg[2]} ${c.lLeg[3]}`}
          stroke={ink}
          strokeWidth={8}
          strokeLinecap="round"
          fill="none"
        />
        {/* 右腿 */}
        <path
          d={`M 100 198 Q ${c.rLeg[0]} ${c.rLeg[1]} ${c.rLeg[2]} ${c.rLeg[3]}`}
          stroke={ink}
          strokeWidth={8}
          strokeLinecap="round"
          fill="none"
        />

        {/* 头部 + 表情 */}
        <g transform={`translate(${100 + c.bodyLean * 0.5}, ${c.headY}) rotate(${c.headTilt})`}>
          <circle cx={0} cy={0} r={34} fill={th.card} stroke={ink} strokeWidth={7.5} />

          {/* 主角专属头带 */}
          {isHost && (
            <path
              d="M -31 -14 Q 0 -22 31 -14"
              stroke={accent}
              strokeWidth={8}
              strokeLinecap="round"
              fill="none"
            />
          )}

          {/* 眼睛 */}
          {activeFace === 'shock' ? (
            <>
              <circle cx={-11} cy={-4} r={6.5} fill={th.bg} stroke={ink} strokeWidth={3} />
              <circle cx={-11} cy={-4} r={2.2} fill={ink} />
              <circle cx={11} cy={-4} r={6.5} fill={th.bg} stroke={ink} strokeWidth={3} />
              <circle cx={11} cy={-4} r={2.2} fill={ink} />
            </>
          ) : activeFace === 'angry' ? (
            <>
              <line x1={-18} y1={-12} x2={-6} y2={-6} stroke={ink} strokeWidth={4} strokeLinecap="round" />
              <line x1={18} y1={-12} x2={6} y2={-6} stroke={ink} strokeWidth={4} strokeLinecap="round" />
              <circle cx={-11} cy={-2} r={3.5} fill={ink} />
              <circle cx={11} cy={-2} r={3.5} fill={ink} />
            </>
          ) : activeFace === 'deadpan' ? (
            <>
              <line x1={-16} y1={-4} x2={-6} y2={-4} stroke={ink} strokeWidth={4} strokeLinecap="round" />
              <line x1={6} y1={-4} x2={16} y2={-4} stroke={ink} strokeWidth={4} strokeLinecap="round" />
            </>
          ) : (
            <>
              <circle cx={-11} cy={-4} r={4} fill={ink} />
              <circle cx={11} cy={-4} r={4} fill={ink} />
              {activeFace === 'think' && (
                <path d="M 5 -13 Q 11 -16 17 -12" stroke={ink} strokeWidth={3} strokeLinecap="round" fill="none" />
              )}
            </>
          )}

          {/* 嘴巴（随语音自动张合） */}
          {activeFace === 'shock' ? (
            <ellipse cx={0} cy={14} rx={7} ry={9 + mouthOpen * 0.4} fill={th.red} stroke={ink} strokeWidth={3} />
          ) : activeFace === 'sweat' ? (
            <path
              d={`M -11 15 Q -5 ${10 - mouthOpen * 0.4} 0 15 Q 5 ${20 + mouthOpen * 0.4} 11 15`}
              stroke={ink}
              strokeWidth={3.5}
              strokeLinecap="round"
              fill="none"
            />
          ) : activeFace === 'deadpan' ? (
            <line x1={-10} y1={14} x2={10} y2={14} stroke={ink} strokeWidth={3.8} strokeLinecap="round" />
          ) : talking ? (
            <ellipse cx={0} cy={13} rx={9} ry={Math.max(4, mouthOpen)} fill={th.red} stroke={ink} strokeWidth={3} />
          ) : (
            <path d="M -11 11 Q 0 21 11 11" stroke={ink} strokeWidth={3.8} strokeLinecap="round" fill="none" />
          )}

          {/* 漫画情绪特效 */}
          {(activeFace === 'sweat' || pose === 'facepalm' || pose === 'panic') && (
            <path
              d="M 27 -20 Q 34 -8 27 -2 Q 20 -8 27 -20 Z"
              fill={th.cyan}
              stroke={ink}
              strokeWidth={2}
            />
          )}
          {pose === 'shock' && (
            <>
              <text x={-48} y={-24} fill={th.red} fontSize={32} fontWeight={900}>
                !
              </text>
              <text x={36} y={-22} fill={th.red} fontSize={36} fontWeight={900}>
                !
              </text>
            </>
          )}
          {pose === 'think' && (
            <text x={34} y={-22} fill={th.accent} fontSize={34} fontWeight={900}>
              ?
            </text>
          )}
          {pose === 'celebrate' && (
            <>
              <text x={-48} y={-26} fill={th.accent} fontSize={28} fontWeight={900}>
                ✦
              </text>
              <text x={36} y={-26} fill={th.accent} fontSize={28} fontWeight={900}>
                ✦
              </text>
            </>
          )}
        </g>
      </svg>

      {label && (
        <div
          style={{
            marginTop: -2,
            padding: '6px 18px',
            borderRadius: 999,
            background: isHost ? th.accent : th.card,
            color: isHost ? th.accentText : th.text,
            border: `3px solid ${th.text}`,
            fontSize: 24,
            fontWeight: 900,
            letterSpacing: 1,
          }}
        >
          {label}
        </div>
      )}
    </div>
  );
};

const PropStage: React.FC<{ beat: StickmanBeat; beatAge: number }> = ({ beat, beatAge }) => {
  const { fps } = useVideoConfig();
  const th = useTheme();
  const prop: StickmanProp = beat.prop ?? 'none';
  if (prop === 'none' && !beat.propTitle && !beat.propText) return null;

  const p = spring({ frame: beatAge, fps, config: { damping: 12, stiffness: 200 } });
  const accent = toneColor(beat.tone ?? 'yellow', th);

  return (
    <div
      style={{
        transform: `scale(${interpolate(p, [0, 1], [0.65, 1])}) rotate(${prop === 'warning' ? -2 : 1.2}deg)`,
        opacity: interpolate(p, [0, 0.3], [0, 1], { extrapolateRight: 'clamp' }),
        width: '100%',
        maxWidth: 880,
        background: prop === 'warning' ? th.cardActive : th.card,
        border: `5px solid ${prop === 'warning' ? th.red : th.text}`,
        borderRadius: 28,
        padding: '26px 32px',
        boxShadow: `10px 10px 0px ${prop === 'warning' ? th.red : th.accent}`,
        display: 'flex',
        alignItems: 'center',
        gap: 24,
      }}
    >
      <div
        style={{
          width: 96,
          height: 96,
          borderRadius: 22,
          background: prop === 'warning' ? th.red : accent,
          color: prop === 'warning' ? '#FFFFFF' : th.accentText,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontSize: 54,
          flexShrink: 0,
          border: `3px solid ${th.text}`,
        }}
      >
        {beat.propEmoji ??
          (prop === 'warning' ? '⚠️' : prop === 'lightbulb' ? '💡' : prop === 'chart' ? '📈' : '📝')}
      </div>
      <div style={{ flex: 1 }}>
        {beat.propTitle && (
          <div
            style={{
              fontFamily: th.serifTitle ? SERIF_FONT : FONT,
              fontSize: 42,
              fontWeight: 900,
              color: prop === 'warning' ? th.red : th.text,
              lineHeight: 1.2,
            }}
          >
            {beat.propTitle}
          </div>
        )}
        {beat.propText && (
          <div
            style={{
              marginTop: 8,
              fontSize: 30,
              fontWeight: 700,
              color: th.pointText,
              lineHeight: 1.35,
            }}
          >
            {beat.propText}
          </div>
        )}
      </div>
    </div>
  );
};

export const StickmanScene: React.FC<{ v: SceneVisual }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { words } = useContext(SceneCtx);
  const th = useTheme();
  const cfg = v.stickman;
  const beats = cfg?.beats ?? [];
  const titleStart = useCue(v.titleAt, 2);

  if (beats.length === 0) return null;

  // 计算每个节拍的触发帧
  const beatStarts = beats.map((b, i) => (i === 0 ? 0 : resolveCue(words, fps, b.at, i * 48)));
  let activeIdx = 0;
  beatStarts.forEach((st, i) => {
    if (frame >= st) activeIdx = i;
  });

  const currentBeat = beats[activeIdx];
  const beatStart = beatStarts[activeIdx];
  const beatAge = Math.max(0, frame - beatStart);

  // 判断当前帧是否正在发声，用于驱动火柴人嘴型与点头节奏
  const nowMs = (frame / fps) * 1000;
  const talking = words.some((w) => nowMs >= w.startMs - 30 && nowMs <= w.endMs + 40);

  const hasGuest = Boolean(cfg?.guestLabel);
  const activeSpeaker = currentBeat.speaker ?? 'host';

  const bubbleSpring = spring({ frame: beatAge, fps, config: { damping: 13, stiffness: 210 } });

  return (
    <div
      style={{
        position: 'absolute',
        top: 230,
        left: 52,
        right: 52,
        height: 990,
        fontFamily: FONT,
        display: 'flex',
        flexDirection: 'column',
      }}
    >
      {/* 顶部标题区 */}
      <div style={{ marginBottom: 22 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16 }}>
          <div>{v.kicker && <Kicker text={v.kicker} start={0} />}</div>
          {cfg?.stageTag && (
            <div
              style={{
                padding: '8px 20px',
                borderRadius: 14,
                border: `3px dashed ${th.text}`,
                color: th.muted,
                fontSize: 24,
                fontWeight: 800,
                whiteSpace: 'nowrap',
                flexShrink: 0,
                transform: 'rotate(2deg)',
              }}
            >
              {cfg.stageTag}
            </div>
          )}
        </div>
        {v.title && (
          <div style={{ marginTop: 18 }}>
            <TitleReveal text={v.title} start={titleStart} size={62} />
          </div>
        )}
      </div>

      {/* 手绘舞台容器 */}
      <div
        style={{
          flex: 1,
          borderRadius: 34,
          border: `5px solid ${th.text}`,
          background: th.card,
          boxShadow: `12px 12px 0px ${th.cardBorder}`,
          padding: '28px 30px 24px',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          alignItems: 'center',
          position: 'relative',
          overflow: 'hidden',
        }}
      >
        {/* 背景手绘格纹线 */}
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundImage: `radial-gradient(${th.line} 2px, transparent 2px)`,
            backgroundSize: '34px 34px',
            pointerEvents: 'none',
          }}
        />

        {/* 上半区：道具板 / 气泡 */}
        <div
          style={{
            width: '100%',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 20,
            zIndex: 2,
          }}
        >
          <PropStage beat={currentBeat} beatAge={beatAge} />

          {currentBeat.bubble && (
            <div
              style={{
                transform: `scale(${interpolate(bubbleSpring, [0, 1], [0.7, 1])})`,
                opacity: interpolate(bubbleSpring, [0, 0.25], [0, 1], { extrapolateRight: 'clamp' }),
                maxWidth: 820,
                background: th.bg,
                color: th.text,
                border: `4px solid ${th.text}`,
                borderRadius: 28,
                padding: '20px 30px',
                fontSize: 38,
                fontWeight: 900,
                lineHeight: 1.35,
                textAlign: 'center',
                position: 'relative',
                boxShadow: `0 10px 24px rgba(0,0,0,0.12)`,
              }}
            >
              {currentBeat.bubble}
              {/* 漫画气泡小三角 */}
              <div
                style={{
                  position: 'absolute',
                  bottom: -16,
                  left: hasGuest ? (activeSpeaker === 'host' ? '28%' : '72%') : '50%',
                  width: 24,
                  height: 24,
                  background: th.bg,
                  borderRight: `4px solid ${th.text}`,
                  borderBottom: `4px solid ${th.text}`,
                  transform: 'translateX(-50%) rotate(45deg)',
                }}
              />
            </div>
          )}
        </div>

        {/* 下半区：火柴人角色表演区 */}
        <div
          style={{
            width: '100%',
            display: 'flex',
            justifyContent: hasGuest ? 'space-around' : 'center',
            alignItems: 'flex-end',
            paddingBottom: 6,
            zIndex: 2,
            position: 'relative',
          }}
        >
          {/* 舞台手绘地平线 */}
          <div
            style={{
              position: 'absolute',
              bottom: 36,
              left: 24,
              right: 24,
              height: 4,
              borderRadius: 4,
              background: th.text,
              opacity: 0.25,
            }}
          />

          <StickmanFigure
            pose={activeSpeaker === 'host' ? currentBeat.pose : 'idle'}
            face={activeSpeaker === 'host' ? currentBeat.face : 'happy'}
            isHost
            label={cfg?.hostLabel ?? '科普君'}
            talking={talking && activeSpeaker === 'host'}
            beatAge={beatAge}
            scale={hasGuest ? 0.98 : 1.15}
          />

          {hasGuest && (
            <StickmanFigure
              pose={activeSpeaker === 'guest' ? currentBeat.pose : (cfg?.guestPose ?? 'idle')}
              face={activeSpeaker === 'guest' ? currentBeat.face : 'think'}
              isHost={false}
              label={cfg?.guestLabel}
              talking={talking && activeSpeaker === 'guest'}
              beatAge={beatAge}
              flipX
              scale={0.96}
            />
          )}
        </div>
      </div>

      {/* 每个节拍切换自动触发轻快音效 */}
      {beatStarts.map((st, idx) => (
        <Sfx
          key={idx}
          kind={beats[idx].pose === 'shock' || beats[idx].prop === 'warning' ? 'hit' : 'pop'}
          at={st}
          volume={0.48}
        />
      ))}

      {v.explain && (
        <Pop start={useCue(v.explain.at, 12)} from="up" style={{ marginTop: 18 }}>
          <div
            style={{
              background: th.cardActive,
              borderLeft: `12px solid ${th.accent}`,
              borderRadius: th.radius,
              padding: '16px 24px',
              color: th.text,
              fontSize: 34,
              fontWeight: 900,
              boxShadow: th.cardShadow,
            }}
          >
            {v.explain.text}
          </div>
        </Pop>
      )}
    </div>
  );
};
