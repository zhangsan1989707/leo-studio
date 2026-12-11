import React, { useId } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { DramaBeat, DramaStageConfig, SceneVisual } from '../types';
import { FONT, MONO, SERIF_FONT } from './Theme';

const SPRING_CFG = { damping: 16, stiffness: 120, mass: 0.9 };

const highlightText = (text: string, target: string | undefined, color = '#FF3B30') => {
  if (!target) return text;
  const idx = text.indexOf(target);
  if (idx < 0) return text;
  return (
    <>
      {text.slice(0, idx)}
      <span
        style={{
          color,
          fontWeight: 900,
          display: 'inline-block',
          fontSize: '1.08em',
          textShadow: `0 0 28px ${color}88`,
          margin: '0 3px',
        }}
      >
        {target}
      </span>
      {text.slice(idx + target.length)}
    </>
  );
};

/* ---------------- Articulated Silhouette Figures (stage 900x840) ---------------- */

const PersonSilhouette: React.FC<{
  x: number;
  y: number;
  fill: string;
  scale?: number;
  hunched?: boolean;
  cane?: boolean;
  doctorCross?: boolean;
  heartAura?: boolean;
  holdingKey?: boolean;
  label?: string;
  opacity?: number;
  uid: string;
}> = ({
  x,
  y,
  fill,
  scale = 1,
  hunched = false,
  cane = false,
  doctorCross = false,
  heartAura = false,
  holdingKey = false,
  label,
  opacity = 1,
  uid,
}) => {
  return (
    <g transform={`translate(${x}, ${y}) scale(${scale})`} opacity={opacity}>
      {/* Ground shadow */}
      <ellipse cx="0" cy="68" rx="34" ry="8" fill="rgba(0,0,0,0.65)" />

      {/* Heart aura for lover */}
      {heartAura && (
        <g transform="translate(0, -124)">
          <circle cx="0" cy="0" r="32" fill="rgba(255,59,48,0.18)" />
          <path
            d="M 0 12 C -14 2, -22 -10, -13 -18 C -7 -23, 0 -17, 0 -11 C 0 -17, 7 -23, 13 -18 C 22 -10, 14 2, 0 12 Z"
            fill="#FF3B30"
            opacity="0.9"
            filter={`url(#${uid}-glow)`}
          />
        </g>
      )}

      {/* Body */}
      <g transform={hunched ? 'rotate(10 0 20)' : undefined}>
        <circle cx="0" cy="-64" r="18" fill={fill} />
        <path
          d="M -20 -38 C -20 -46, 20 -46, 20 -38 L 24 16 L 12 16 L 10 66 L -10 66 L -12 16 L -24 16 Z"
          fill={fill}
        />
        {doctorCross && (
          <g transform="translate(0, -14)">
            <rect x="-4" y="-12" width="8" height="24" rx="2" fill="#FF3B30" filter={`url(#${uid}-glow)`} />
            <rect x="-12" y="-4" width="24" height="8" rx="2" fill="#FF3B30" filter={`url(#${uid}-glow)`} />
          </g>
        )}
      </g>

      {/* Walking cane for elder */}
      {cane && (
        <path
          d="M 22 -8 L 32 -8 Q 36 -8 36 -2 L 36 66"
          fill="none"
          stroke="#CBD5E1"
          strokeWidth="4.5"
          strokeLinecap="round"
        />
      )}

      {/* Glowing crimson car key */}
      {holdingKey && (
        <g transform="translate(-34, -10)" filter={`url(#${uid}-glow)`}>
          <circle cx="0" cy="0" r="10" fill="none" stroke="#FF3B30" strokeWidth="3.5" />
          <circle cx="0" cy="0" r="4" fill="#FFFFFF" />
          <line x1="-10" y1="0" x2="-30" y2="0" stroke="#FF3B30" strokeWidth="4" strokeLinecap="round" />
          <line x1="-22" y1="0" x2="-22" y2="7" stroke="#FF3B30" strokeWidth="3.5" strokeLinecap="round" />
          <line x1="-28" y1="0" x2="-28" y2="5" stroke="#FF3B30" strokeWidth="3.5" strokeLinecap="round" />
        </g>
      )}

      {/* Clean label badge */}
      {label && (
        <g transform="translate(0, 108)">
          <rect
            x="-68"
            y="-18"
            width="136"
            height="34"
            rx="17"
            fill="rgba(12,12,18,0.88)"
            stroke="rgba(255,255,255,0.2)"
            strokeWidth="1.2"
          />
          <text
            x="0"
            y="6"
            textAnchor="middle"
            fill="#F5F5F7"
            fontSize="19"
            fontWeight="700"
            fontFamily={FONT}
          >
            {label}
          </text>
        </g>
      )}
    </g>
  );
};

const BusStopAndCar: React.FC<{
  frame: number;
  carOffsetX?: number;
  headlightStrength?: number;
  uid: string;
}> = ({ frame, carOffsetX = 0, headlightStrength = 1, uid }) => {
  const beamFlicker = 0.92 + Math.sin(frame / 7) * 0.08;
  return (
    <g>
      {/* Horizon & wet snow road */}
      <line x1="20" y1="672" x2="880" y2="672" stroke="rgba(255,255,255,0.14)" strokeWidth="2" />
      <rect x="20" y="672" width="860" height="140" fill="rgba(255,255,255,0.015)" />

      {/* Bus Stop Sign on Left */}
      <g transform="translate(88, 672)">
        <rect x="-4" y="-330" width="8" height="330" fill="#27272E" stroke="rgba(255,255,255,0.2)" strokeWidth="1" />
        <rect
          x="-36"
          y="-340"
          width="72"
          height="92"
          rx="10"
          fill="#14141A"
          stroke="rgba(255,255,255,0.48)"
          strokeWidth="2.5"
        />
        <text
          x="0"
          y="-286"
          textAnchor="middle"
          fill="#FFFFFF"
          fontSize="24"
          fontWeight="900"
          fontFamily={FONT}
        >
          车站
        </text>
        <line x1="-22" y1="-266" x2="22" y2="-266" stroke="#FF3B30" strokeWidth="3" strokeLinecap="round" />
      </g>

      {/* Sleek Dark Silhouette Car on Right */}
      <g transform={`translate(${740 + carOffsetX}, 648)`}>
        {/* Warm headlights shining left */}
        <polygon
          points="-108,-26 -390,-102 -390,46 -108,-6"
          fill={`url(#${uid}-headlight)`}
          opacity={0.78 * headlightStrength * beamFlicker}
        />
        {/* Car body silhouette */}
        <path
          d="M -112 4 L -102 -26 L -54 -34 L -18 -64 L 68 -64 L 106 -28 L 122 -22 L 124 8 L -112 8 Z"
          fill="#111218"
          stroke="rgba(255,255,255,0.28)"
          strokeWidth="2.2"
        />
        {/* Windows */}
        <path
          d="M -46 -32 L -14 -56 L 62 -56 L 94 -30 Z"
          fill="rgba(255,255,255,0.08)"
        />
        {/* Glowing headlight & taillight */}
        <ellipse cx="-106" cy="-16" rx="8" ry="5" fill="#FDE68A" filter={`url(#${uid}-glow)`} />
        <rect x="114" y="-16" width="8" height="10" rx="2" fill="#FF3B30" filter={`url(#${uid}-glow)`} />
        {/* Wheels */}
        <circle cx="-64" cy="12" r="22" fill="#08090C" stroke="rgba(255,255,255,0.35)" strokeWidth="4" />
        <circle cx="-64" cy="12" r="7" fill="rgba(255,255,255,0.22)" />
        <circle cx="72" cy="12" r="22" fill="#08090C" stroke="rgba(255,255,255,0.35)" strokeWidth="4" />
        <circle cx="72" cy="12" r="7" fill="rgba(255,255,255,0.22)" />
      </g>
    </g>
  );
};

const BlizzardSnow: React.FC<{ frame: number; intensity?: number }> = ({ frame, intensity = 1 }) => {
  const streaks = new Array(28).fill(0).map((_, i) => {
    const xBase = (i * 97) % 920;
    const yBase = (i * 131) % 860;
    const speed = 7 + (i % 5) * 2.4;
    const x = ((xBase - frame * speed * 0.75) % 920 + 920) % 920;
    const y = ((yBase + frame * speed) % 860 + 860) % 860;
    const len = 14 + (i % 4) * 7;
    return { x, y, len, op: (0.14 + (i % 3) * 0.1) * intensity };
  });

  return (
    <g>
      {streaks.map((s, idx) => (
        <line
          key={idx}
          x1={s.x}
          y1={s.y}
          x2={s.x - s.len * 0.65}
          y2={s.y + s.len}
          stroke="#FFFFFF"
          strokeWidth={idx % 3 === 0 ? 2 : 1.2}
          strokeLinecap="round"
          opacity={s.op}
        />
      ))}
    </g>
  );
};

/* ---------------- Main DramaStageScene Component ---------------- */

export const DramaStageScene: React.FC<{ v: SceneVisual; duration: number }> = ({ v }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isLandscape = width > height;
  const rawUid = useId();
  const uid = rawUid.replace(/:/g, '');

  const d: DramaStageConfig | undefined = v.dramastage;
  if (!d || !d.beats || d.beats.length === 0) return null;

  const tSec = frame / fps;
  let activeIdx = 0;
  for (let i = 0; i < d.beats.length; i++) {
    if (tSec >= d.beats[i].startSec) activeIdx = i;
  }
  const beat: DramaBeat = d.beats[activeIdx];
  const beatStartFrame = Math.round(beat.startSec * fps);
  const bf = Math.max(0, frame - beatStartFrame);
  const beatSec = bf / fps;
  const beatDurSec = Math.max(0.5, beat.endSec - beat.startSec);

  const beatSpring = spring({
    frame: bf,
    fps,
    config: SPRING_CFG,
  });

  // Dramatic 8-frame white flash burst on flash_mindset (or truel_verdict if desired)
  const flashOp =
    beat.visualState === 'flash_mindset' && bf < 8
      ? interpolate(bf, [0, 8], [0.95, 0], { extrapolateRight: 'clamp' })
      : 0;

  // Atmospheric background dust / snow motes
  const bgParticles = new Array(24).fill(0).map((_, i) => {
    const px = ((i * 173 + frame * (0.4 + (i % 4) * 0.15)) % width + width) % width;
    const py = ((i * 229 + frame * (0.6 + (i % 3) * 0.25)) % height + height) % height;
    const r = 1.4 + (i % 3) * 0.8;
    const isRed = i % 7 === 0;
    return { px, py, r, color: isRed ? 'rgba(255,59,48,0.55)' : 'rgba(255,255,255,0.35)' };
  });

  const renderStageContent = () => {
    const st = beat.visualState;

    /* ---- STORY 1: BLIZZARD MINDSET ---- */
    if (st === 'snow_arrive') {
      const carShift = interpolate(beatSpring, [0, 1], [160, 0]);
      return (
        <g>
          <BlizzardSnow frame={frame} intensity={1.1} />
          <BusStopAndCar frame={frame} carOffsetX={carShift} uid={uid} />
          <PersonSilhouette
            x={575 + carShift * 0.4}
            y={595}
            fill="#FF3B30"
            holdingKey
            opacity={0.7 + beatSpring * 0.3}
            uid={uid}
          />
        </g>
      );
    }

    if (st === 'elder_appear') {
      return (
        <g>
          <BlizzardSnow frame={frame} intensity={1} />
          <BusStopAndCar frame={frame} uid={uid} />
          <PersonSilhouette
            x={205}
            y={602}
            fill="#F5F5F7"
            hunched
            cane
            label="病危的老人"
            opacity={beatSpring}
            uid={uid}
          />
          <PersonSilhouette x={575} y={595} fill="#FF3B30" holdingKey uid={uid} />
        </g>
      );
    }

    if (st === 'doctor_appear') {
      return (
        <g>
          <BlizzardSnow frame={frame} intensity={1} />
          <BusStopAndCar frame={frame} uid={uid} />
          <PersonSilhouette x={205} y={602} fill="#F5F5F7" hunched cane label="病危的老人" uid={uid} />
          <PersonSilhouette
            x={325}
            y={595}
            fill="#F5F5F7"
            doctorCross
            label="救命的医生"
            opacity={beatSpring}
            uid={uid}
          />
          <PersonSilhouette x={575} y={595} fill="#FF3B30" holdingKey uid={uid} />
        </g>
      );
    }

    if (st === 'lover_appear') {
      return (
        <g>
          <BlizzardSnow frame={frame} intensity={1} />
          <BusStopAndCar frame={frame} uid={uid} />
          <PersonSilhouette x={205} y={602} fill="#F5F5F7" hunched cane label="病危的老人" uid={uid} />
          <PersonSilhouette x={325} y={595} fill="#F5F5F7" doctorCross label="救命的医生" uid={uid} />
          <PersonSilhouette
            x={445}
            y={595}
            fill="#F5F5F7"
            heartAura
            label="梦寐以求的恋人"
            opacity={beatSpring}
            uid={uid}
          />
          <PersonSilhouette x={575} y={595} fill="#FF3B30" holdingKey uid={uid} />
        </g>
      );
    }

    if (st === 'dilemma_choice') {
      const pulse = 0.55 + Math.sin(frame / 6) * 0.35;
      const targets = [205, 325, 445];
      return (
        <g>
          <BlizzardSnow frame={frame} intensity={0.95} />
          <BusStopAndCar frame={frame} uid={uid} />
          <PersonSilhouette x={205} y={602} fill="#F5F5F7" hunched cane label="病危的老人" uid={uid} />
          <PersonSilhouette x={325} y={595} fill="#F5F5F7" doctorCross label="救命的医生" uid={uid} />
          <PersonSilhouette x={445} y={595} fill="#F5F5F7" heartAura label="梦寐以求的恋人" uid={uid} />
          <PersonSilhouette x={575} y={595} fill="#FF3B30" holdingKey uid={uid} />

          {/* Radiating crimson choice lines from key to all 3 people */}
          {targets.map((tx, idx) => (
            <g key={idx}>
              <line
                x1="540"
                y1="585"
                x2={tx}
                y2="565"
                stroke="#FF3B30"
                strokeWidth="3"
                strokeDasharray="8 6"
                opacity={pulse * beatSpring}
                filter={`url(#${uid}-glow)`}
              />
              <circle cx={tx} cy="565" r="7" fill="#FF3B30" opacity={pulse} filter={`url(#${uid}-glow)`} />
            </g>
          ))}

          {/* Floating dramatic question */}
          <g transform={`translate(450, 260) scale(${0.86 + beatSpring * 0.14})`} opacity={beatSpring}>
            <rect
              x="-210"
              y="-48"
              width="420"
              height="92"
              rx="46"
              fill="rgba(22,10,12,0.88)"
              stroke="#FF3B30"
              strokeWidth="2.5"
              filter={`url(#${uid}-glow)`}
            />
            <text
              x="0"
              y="14"
              textAnchor="middle"
              fill="#FFFFFF"
              fontSize="44"
              fontWeight="900"
              fontFamily={SERIF_FONT}
            >
              如果是你，选谁？
            </text>
          </g>
        </g>
      );
    }

    if (st === 'flash_mindset') {
      const titlePop = spring({ frame: Math.max(0, bf - 2), fps, config: SPRING_CFG });
      const threads = [
        'M 80 140 Q 450 380 820 220',
        'M 60 320 Q 460 440 840 310',
        'M 100 540 Q 450 400 810 560',
        'M 120 680 Q 450 450 790 660',
        'M 220 90 Q 430 430 680 740',
        'M 680 90 Q 460 430 220 740',
      ];
      return (
        <g>
          {/* Trapped figure behind crimson binding threads */}
          <g opacity={0.45}>
            <PersonSilhouette x={450} y={470} fill="#27272E" scale={1.7} uid={uid} />
          </g>
          {threads.map((dPath, idx) => (
            <path
              key={idx}
              d={dPath}
              fill="none"
              stroke="#FF3B30"
              strokeWidth={idx % 2 === 0 ? 3 : 1.8}
              opacity={0.45 + Math.sin(frame / 10 + idx) * 0.15}
              filter={`url(#${uid}-glow)`}
            />
          ))}

          {/* Giant Glowing Crimson Title */}
          <g transform={`translate(450, 405) scale(${0.88 + titlePop * 0.12})`} opacity={titlePop}>
            <text
              x="0"
              y="-8"
              textAnchor="middle"
              fill="#FF3B30"
              fontSize="128"
              fontWeight="900"
              fontFamily={SERIF_FONT}
              letterSpacing="12"
              filter={`url(#${uid}-glow)`}
            >
              {beat.bigTitle ?? '思维定势'}
            </text>
            <text
              x="0"
              y="62"
              textAnchor="middle"
              fill="rgba(255,255,255,0.68)"
              fontSize="30"
              fontWeight="700"
              fontFamily={MONO}
              letterSpacing="14"
            >
              {beat.bigEn ?? 'MINDSET'}
            </text>
          </g>
        </g>
      );
    }

    if (st === 'cut_assumption') {
      const snipSec = Math.min(2.0, beatDurSec * 0.40);
      const isSnipped = beatSec >= snipSec;
      const tAfter = Math.max(0, beatSec - snipSec);

      // Scissors sweep across (450, 215) right at snipSec
      const scissProg = interpolate(beatSec, [0.35, snipSec, snipSec + 0.55], [0, 0.5, 1], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });
      const scissX = interpolate(scissProg, [0, 1], [190, 680]);
      const scissY = interpolate(scissProg, [0, 0.5, 1], [235, 215, 195]);
      const bladeAngle = isSnipped
        ? interpolate(tAfter, [0, 0.18], [4, 24], { extrapolateRight: 'clamp' })
        : interpolate(beatSec, [0.35, snipSec], [28, 3], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

      // Falling tag card settles tilted on stage floor instead of vanishing to black
      const cardDx = isSnipped ? Math.min(95, 58 * tAfter) : 0;
      const cardDy = isSnipped ? Math.min(275, 0.5 * 620 * tAfter * tAfter) : 0;
      const cardRot = isSnipped ? Math.min(26, -5 + 32 * tAfter) : -5 + Math.sin(frame / 12) * 2;
      const cardOp = isSnipped ? interpolate(tAfter, [0.6, 1.8], [1, 0.46], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) : 1;
      const unlockReveal = isSnipped ? interpolate(tAfter, [0.35, 0.9], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }) : 0;

      const labelText = beat.assumptionText ?? '必须我开车';
      const cardW = Math.max(300, Array.from(labelText).length * 46 + 96);

      return (
        <g>
          {/* Anchor pin at top */}
          <circle cx="450" cy="64" r="7" fill="#FFFFFF" />

          {/* Center unlock glow blooming after assumption is cut */}
          {unlockReveal > 0.01 && (
            <g opacity={unlockReveal} transform={`translate(450, 360) scale(${0.88 + unlockReveal * 0.12})`}>
              <circle cx="0" cy="0" r="118" fill="rgba(255,59,48,0.14)" stroke="rgba(255,59,48,0.45)" strokeWidth="2.5" />
              <text x="0" y="-12" textAnchor="middle" fill="#FFFFFF" fontSize="42" fontWeight="900" fontFamily={SERIF_FONT} filter={`url(#${uid}-glow)`}>
                把钥匙交出去
              </text>
              <text x="0" y="34" textAnchor="middle" fill="#FF3B30" fontSize="24" fontWeight="700" fontFamily={MONO} letterSpacing="4">
                BREAK THE ASSUMPTION
              </text>
            </g>
          )}

          {/* Upper taut/recoiled red thread */}
          <line
            x1="450"
            y1="64"
            x2="450"
            y2={isSnipped ? Math.max(110, 215 - tAfter * 140) : 215}
            stroke="#FF3B30"
            strokeWidth="4"
            filter={`url(#${uid}-glow)`}
          />
          {!isSnipped && (
            <line
              x1="450"
              y1="215"
              x2="450"
              y2="340"
              stroke="#FF3B30"
              strokeWidth="4"
              filter={`url(#${uid}-glow)`}
            />
          )}

          {/* Hanging / Tumbling Tag Card */}
          <g
            transform={`translate(${450 + cardDx}, ${398 + cardDy}) rotate(${cardRot})`}
            opacity={cardOp}
          >
            {isSnipped && (
              <line x1="0" y1="-58" x2="0" y2="-135" stroke="#FF3B30" strokeWidth="3.5" />
            )}
            <rect
              x={-cardW / 2}
              y="-62"
              width={cardW}
              height="124"
              rx="18"
              fill="#F8FAFC"
              stroke="#FF3B30"
              strokeWidth="4.5"
              filter={`url(#${uid}-glow)`}
            />
            <circle cx="0" cy="-42" r="7" fill="#050507" stroke="#FF3B30" strokeWidth="2.5" />
            <text
              x="0"
              y="18"
              textAnchor="middle"
              fill="#111827"
              fontSize="48"
              fontWeight="900"
              fontFamily={SERIF_FONT}
            >
              {labelText}
            </text>
          </g>

          {/* Snip spark burst */}
          {isSnipped && tAfter < 0.35 && (
            <g transform="translate(450, 215)" opacity={1 - tAfter / 0.35}>
              <circle cx="0" cy="0" r={10 + tAfter * 95} fill="none" stroke="#FFFFFF" strokeWidth="3" />
              <circle cx="0" cy="0" r="8" fill="#FFFFFF" filter={`url(#${uid}-glow)`} />
            </g>
          )}

          {/* Crisp White SVG Scissors sweeping across */}
          {scissProg > 0 && scissProg < 1 && (
            <g transform={`translate(${scissX}, ${scissY})`}>
              {/* Upper blade */}
              <g transform={`rotate(${-bladeAngle})`}>
                <path d="M -16 0 L 42 -6 L 46 0 L -12 6 Z" fill="#FFFFFF" filter={`url(#${uid}-glow)`} />
                <circle cx="-28" cy="-14" r="12" fill="none" stroke="#FFFFFF" strokeWidth="4.5" />
              </g>
              {/* Lower blade */}
              <g transform={`rotate(${bladeAngle})`}>
                <path d="M -16 0 L 42 6 L 46 0 L -12 -6 Z" fill="#E5E7EB" />
                <circle cx="-28" cy="14" r="12" fill="none" stroke="#E5E7EB" strokeWidth="4.5" />
              </g>
              <circle cx="0" cy="0" r="4" fill="#FF3B30" />
            </g>
          )}
        </g>
      );
    }

    if (st === 'resolution_keys') {
      const moveP = spring({ frame: bf, fps, config: { damping: 18, stiffness: 75, mass: 1.1 } });
      const keyX = interpolate(moveP, [0, 0.45], [520, 480], { extrapolateRight: 'clamp' });
      const keyOp = moveP < 0.45 ? 1 : 0;
      const rideShift = interpolate(moveP, [0.35, 1], [0, 175], {
        extrapolateLeft: 'clamp',
        extrapolateRight: 'clamp',
      });

      return (
        <g>
          <BlizzardSnow frame={frame} intensity={0.6} />
          <BusStopAndCar frame={frame} headlightStrength={1.15} uid={uid} />

          {/* Doctor leading elder to the car */}
          <PersonSilhouette
            x={210 + rideShift}
            y={602}
            fill="#F5F5F7"
            hunched
            cane
            label="平安送医"
            uid={uid}
          />
          <PersonSilhouette
            x={320 + rideShift}
            y={595}
            fill="#F5F5F7"
            doctorCross
            holdingKey={moveP >= 0.45}
            uid={uid}
          />

          {/* Key transfer highlight */}
          {keyOp > 0 && (
            <circle cx={keyX} cy="585" r="10" fill="#FF3B30" filter={`url(#${uid}-glow)`} />
          )}

          {/* Protagonist & Lover standing together at bus stop under warm crimson heart spotlight */}
          <g>
            <ellipse cx="220" cy="665" rx="95" ry="22" fill="rgba(255,59,48,0.18)" />
            <PersonSilhouette x={190} y={595} fill="#FF3B30" uid={uid} />
            <PersonSilhouette x={252} y={595} fill="#F5F5F7" heartAura uid={uid} />
            <line x1="205" y1="600" x2="238" y2="600" stroke="#FF3B30" strokeWidth="6" strokeLinecap="round" />
          </g>
        </g>
      );
    }

    if (st === 'closing_quote') {
      const fade = 0.72 + Math.sin(frame / 28) * 0.12;
      return (
        <g>
          <ellipse cx="450" cy="565" rx="220" ry="42" fill="rgba(255,59,48,0.18)" opacity={fade} />
          <PersonSilhouette x={395} y={450} fill="#FF3B30" scale={1.45} opacity={0.92} uid={uid} />
          <PersonSilhouette x={505} y={450} fill="#E5E7EB" scale={1.45} heartAura opacity={0.92} uid={uid} />
        </g>
      );
    }

    /* ---- STORY 2: TABLE TRUEL (枪手博弈) ---- */
    if (st === 'table_dominant') {
      return (
        <g>
          {/* Dark spotlight poker/duel table */}
          <ellipse
            cx="450"
            cy="560"
            rx="320"
            ry="88"
            fill="#111218"
            stroke="rgba(255,255,255,0.2)"
            strokeWidth="2.5"
          />
          <PersonSilhouette x={230} y={470} fill="#FF3B30" scale={1.15} label="甲 · 90%" uid={uid} />
          <PersonSilhouette x={670} y={470} fill="#F5F5F7" scale={0.95} label="乙 · 60%" uid={uid} />
          <line
            x1="275"
            y1="440"
            x2="635"
            y2="440"
            stroke="#FF3B30"
            strokeWidth="3.5"
            strokeDasharray="10 6"
            filter={`url(#${uid}-glow)`}
          />
          <circle cx="635" cy="440" r="14" fill="none" stroke="#FF3B30" strokeWidth="2.5" />
        </g>
      );
    }

    if (st === 'table_retreat') {
      const stepBack = beatSpring * 45;
      return (
        <g>
          <ellipse
            cx="450"
            cy="560"
            rx="320"
            ry="88"
            fill="#111218"
            stroke="rgba(255,255,255,0.18)"
            strokeWidth="2"
          />
          <PersonSilhouette x={210} y={450} fill="#FF3B30" label="甲 · 90%" uid={uid} />
          <PersonSilhouette x={690} y={450} fill="#E5E7EB" label="乙 · 60%" uid={uid} />
          <PersonSilhouette
            x={450}
            y={605 + stepBack}
            fill="#34D399"
            scale={0.95}
            label="丙 · 朝天开枪"
            uid={uid}
          />
          {/* 甲 & 乙 mutual lock */}
          <line x1="250" y1="420" x2="650" y2="420" stroke="#FF3B30" strokeWidth="3" strokeDasharray="8 6" />
          {/* 丙 fires harmlessly upward */}
          <line
            x1="450"
            y1={530 + stepBack}
            x2="450"
            y2="240"
            stroke="#34D399"
            strokeWidth="2.5"
            strokeDasharray="6 6"
            opacity="0.85"
          />
        </g>
      );
    }

    if (st === 'truel_triangle') {
      return (
        <g>
          {/* Triangle geometry */}
          <polygon
            points="450,210 200,590 700,590"
            fill="rgba(255,59,48,0.06)"
            stroke="rgba(255,255,255,0.28)"
            strokeWidth="2"
          />
          <line
            x1="200"
            y1="590"
            x2="700"
            y2="590"
            stroke="#FF3B30"
            strokeWidth="4"
            filter={`url(#${uid}-glow)`}
          />
          <PersonSilhouette x={450} y={180} fill="#34D399" label="丙 · 30%" uid={uid} />
          <PersonSilhouette x={200} y={560} fill="#FF3B30" label="甲 · 90%" uid={uid} />
          <PersonSilhouette x={700} y={560} fill="#F5F5F7" label="乙 · 60%" uid={uid} />
        </g>
      );
    }

    if (st === 'truel_verdict') {
      return (
        <g>
          <PersonSilhouette x={450} y={480} fill="#34D399" scale={1.35} label="最终胜出 · 最弱者" uid={uid} />
          <text
            x="450"
            y="245"
            textAnchor="middle"
            fill="#FF3B30"
            fontSize="112"
            fontWeight="900"
            fontFamily={SERIF_FONT}
            letterSpacing="10"
            filter={`url(#${uid}-glow)`}
          >
            {beat.bigTitle ?? '枪手博弈'}
          </text>
          <text
            x="450"
            y="305"
            textAnchor="middle"
            fill="rgba(255,255,255,0.65)"
            fontSize="28"
            fontWeight="700"
            fontFamily={MONO}
            letterSpacing="12"
          >
            {beat.bigEn ?? 'TRUEL'}
          </text>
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
      {/* Overhead Volumetric Crimson Spotlight Cone */}
      <div
        style={{
          position: 'absolute',
          top: -height * 0.1,
          left: '50%',
          width: width * 1.15,
          height: height * 0.85,
          transform: `translateX(calc(-50% + ${Math.sin(frame / 65) * 16}px))`,
          background:
            'radial-gradient(ellipse 52% 68% at 50% 10%, rgba(220,38,38,0.22) 0%, rgba(220,38,38,0.06) 44%, rgba(5,5,7,0) 78%)',
        }}
      />

      {/* Drifting atmospheric snow/dust particles */}
      {bgParticles.map((p, i) => (
        <div
          key={i}
          style={{
            position: 'absolute',
            left: p.px,
            top: p.py,
            width: p.r * 2,
            height: p.r * 2,
            borderRadius: '50%',
            backgroundColor: p.color,
          }}
        />
      ))}

      {/* Top Narrative Zone (y=200..470 in portrait) */}
      <div
        style={{
          position: 'absolute',
          top: isLandscape ? 54 : 200,
          left: isLandscape ? 96 : 64,
          right: isLandscape ? 96 : 64,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          textAlign: 'center',
          opacity: 0.2 + beatSpring * 0.8,
          transform: `translateY(${(1 - beatSpring) * 16}px)`,
        }}
      >
        <div
          style={{
            fontFamily: SERIF_FONT,
            fontSize: isLandscape ? 48 : 60,
            fontWeight: 900,
            lineHeight: 1.28,
            color: '#FFFFFF',
            maxWidth: isLandscape ? 1260 : 950,
            textShadow: '0 8px 28px rgba(0,0,0,0.9)',
          }}
        >
          {highlightText(beat.topText, beat.highlight, '#FF3B30')}
        </div>
        {beat.subText && (
          <div
            style={{
              marginTop: 18,
              fontFamily: FONT,
              fontSize: isLandscape ? 28 : 34,
              fontWeight: 600,
              lineHeight: 1.4,
              color: '#9CA3AF',
              maxWidth: isLandscape ? 1100 : 880,
            }}
          >
            {beat.subText}
          </div>
        )}
      </div>

      {/* Full Central Theatrical Stage (y=520..1460 in portrait) */}
      <div
        style={{
          position: 'absolute',
          top: isLandscape ? 225 : 520,
          left: '50%',
          width: isLandscape ? 980 : 1000,
          height: isLandscape ? 780 : 940,
          transform: 'translateX(-50%)',
        }}
      >
        <svg viewBox="0 0 900 840" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
          <defs>
            <linearGradient id={`${uid}-headlight`} x1="1" y1="0.5" x2="0" y2="0.5">
              <stop offset="0%" stopColor="#FDE68A" stopOpacity="0.42" />
              <stop offset="55%" stopColor="#FEF3C7" stopOpacity="0.12" />
              <stop offset="100%" stopColor="#050507" stopOpacity="0" />
            </linearGradient>
            <filter id={`${uid}-glow`} x="-40%" y="-40%" width="180%" height="180%">
              <feGaussianBlur stdDeviation="6" result="b" />
              <feMerge>
                <feMergeNode in="b" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {renderStageContent()}
        </svg>
      </div>

      {/* Dramatic 8-frame White Flash Burst */}
      {flashOp > 0 && (
        <div
          style={{
            position: 'absolute',
            inset: 0,
            backgroundColor: '#FFFFFF',
            opacity: flashOp,
            pointerEvents: 'none',
          }}
        />
      )}
    </div>
  );
};
