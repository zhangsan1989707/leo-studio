import React from 'react';
import { interpolate, spring } from 'remotion';

/**
 * Era 1 (2024): Authentic broken-SVG LLM Pelican disasters
 * Visualizes floating wheels, misaligned beaks, detached frames, and SVG code comments.
 */
export const Pelican2024Picasso: React.FC<{
  variant: 'gpt4o' | 'claude35' | 'gemini15' | 'llama3';
  frame: number;
  beatPulse: number;
}> = ({ variant, frame, beatPulse }) => {
  const wobble = Math.sin(frame * 0.14) * 5;
  const jitterX = variant === 'llama3' ? Math.sin(frame * 0.35) * 4 : 0;
  const scale = 1 + beatPulse * 0.04;

  return (
    <svg
      viewBox="0 0 420 300"
      style={{
        width: '100%',
        height: '100%',
        transform: `scale(${scale})`,
        overflow: 'visible',
      }}
    >
      {/* Subtle blueprint grid */}
      <defs>
        <pattern id={`grid-${variant}`} width="24" height="24" patternUnits="userSpaceOnUse">
          <path d="M 24 0 L 0 0 0 24" fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="1" />
        </pattern>
      </defs>
      <rect width="420" height="300" rx="16" fill="#0B1020" />
      <rect width="420" height="300" rx="16" fill={`url(#grid-${variant})`} />

      {variant === 'gpt4o' && (
        <g transform={`translate(0, ${wobble * 0.5})`}>
          {/* Floating detached wheels */}
          <circle cx="95" cy="230" r="38" fill="none" stroke="#60A5FA" strokeWidth="5" strokeDasharray="8 5" />
          <circle cx="325" cy="195" r="44" fill="none" stroke="#60A5FA" strokeWidth="5" />
          {/* Broken frame lines not touching hubs */}
          <line x1="120" y1="210" x2="220" y2="155" stroke="#F87171" strokeWidth="5" />
          <line x1="220" y1="155" x2="290" y2="220" stroke="#F87171" strokeWidth="5" />
          {/* Floating oval "pelican" */}
          <ellipse cx="195" cy="105" rx="58" ry="34" fill="#E2E8F0" opacity="0.9" />
          <circle cx="248" cy="76" r="20" fill="#E2E8F0" />
          {/* Giant misaligned orange triangle beak */}
          <polygon points="262,65 365,92 258,108" fill="#FB923C" transform={`rotate(${wobble}, 262, 76)`} />
          <circle cx="254" cy="72" r="4" fill="#0F172A" />
          <text x="18" y="30" fill="#94A3B8" fontSize="13" fontFamily="monospace">
            {'<!-- wheel_2: offset error -->'}
          </text>
        </g>
      )}

      {variant === 'claude35' && (
        <g>
          {/* Neat comment labels, totally detached bird & bike */}
          <circle cx="115" cy="225" r="36" fill="none" stroke="#A78BFA" strokeWidth="5" />
          <circle cx="230" cy="225" r="36" fill="none" stroke="#A78BFA" strokeWidth="5" />
          <polygon points="115,225 170,165 230,225" fill="none" stroke="#C4B5FD" strokeWidth="4" />
          {/* Bird floating way up right */}
          <g transform={`translate(285, ${85 + wobble})`}>
            <ellipse cx="0" cy="10" rx="40" ry="26" fill="#F1F5F9" />
            <path d="M 28,2 Q 82,-10 92,12 Q 65,36 22,18 Z" fill="#F59E0B" />
            <circle cx="22" cy="-2" r="14" fill="#F1F5F9" />
            <circle cx="26" cy="-5" r="3.5" fill="#0F172A" />
            <line x1="-8" y1="36" x2="-12" y2="62" stroke="#F59E0B" strokeWidth="4" />
            <line x1="8" y1="36" x2="14" y2="62" stroke="#F59E0B" strokeWidth="4" />
          </g>
          <text x="16" y="30" fill="#C4B5FD" fontSize="13" fontFamily="monospace">
            {'<!-- pelican riding bike -->'}
          </text>
          <text x="230" y="175" fill="#F87171" fontSize="12" fontFamily="monospace">
            {'gap: 140px ???'}
          </text>
        </g>
      )}

      {variant === 'gemini15' && (
        <g>
          {/* Minimalist stick-figure chaos */}
          <circle cx="110" cy="220" r="34" fill="none" stroke="#34D399" strokeWidth="4" />
          <circle cx="300" cy="220" r="34" fill="none" stroke="#34D399" strokeWidth="4" />
          {/* Handlebar flying into space */}
          <line x1="110" y1="220" x2="300" y2="220" stroke="#34D399" strokeWidth="4" />
          <line x1="270" y1="220" x2="340" y2="55" stroke="#34D399" strokeWidth="4" />
          <line x1="318" y1="55" x2="365" y2="48" stroke="#FACC15" strokeWidth="5" />
          {/* Stick bird */}
          <ellipse cx="185" cy="145" rx="32" ry="18" fill="#E2E8F0" />
          <line x1="215" y1="140" x2="290" y2="120" stroke="#FB923C" strokeWidth="7" strokeLinecap="round" />
          <line x1="180" y1="163" x2="170" y2="215" stroke="#FB923C" strokeWidth="3" />
          <text x="16" y="30" fill="#6EE7B7" fontSize="13" fontFamily="monospace">
            {'<line x2="340" y2="55"/>'}
          </text>
        </g>
      )}

      {variant === 'llama3' && (
        <g transform={`translate(${jitterX}, 0)`}>
          {/* Pure Picasso abstract shapes */}
          <circle cx="135" cy="205" r="42" fill="none" stroke="#F472B6" strokeWidth="6" />
          <circle cx="245" cy="145" r="28" fill="none" stroke="#38BDF8" strokeWidth="6" />
          <polygon points="85,120 210,75 180,190" fill="#FBBF24" opacity="0.8" />
          <rect x="210" y="185" width="110" height="24" rx="12" fill="#E2E8F0" transform="rotate(-18 265 197)" />
          <circle cx="165" cy="115" r="10" fill="#0F172A" />
          <circle cx="168" cy="112" r="3" fill="#FFF" />
          <text x="16" y="30" fill="#F472B6" fontSize="13" fontFamily="monospace">
            {'<!-- modern art?? -->'}
          </text>
        </g>
      )}
    </svg>
  );
};

/**
 * Era 2 (2025): Reasoning Awakening
 * Shows progression: DeepSeek-R1 -> Claude 3.7 (double bike!) -> GPT-5 (actual pedaling!)
 */
export const Pelican2025Reasoning: React.FC<{
  stage: 'deepseek' | 'claude37' | 'gpt5';
  frame: number;
  beatPulse: number;
}> = ({ stage, frame, beatPulse }) => {
  const wheelRot = stage === 'gpt5' ? (frame * 7) % 360 : 0;
  const pedalAngle = (frame * 0.14);
  const pedalX = 295 + Math.cos(pedalAngle) * 22;
  const pedalY = 260 + Math.sin(pedalAngle) * 22;
  const bob = stage === 'gpt5' ? Math.sin(frame * 0.28) * 4 : 0;

  return (
    <svg viewBox="0 0 600 380" style={{ width: '100%', height: '100%', overflow: 'visible' }}>
      <defs>
        <linearGradient id="bg2025" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#0F172A" />
          <stop offset="100%" stopColor="#1E293B" />
        </linearGradient>
      </defs>
      <rect width="600" height="380" rx="24" fill="url(#bg2025)" stroke="rgba(56,189,248,0.3)" strokeWidth="2" />

      {/* Ground line */}
      <line x1="40" y1="322" x2="560" y2="322" stroke="#334155" strokeWidth="4" strokeLinecap="round" />

      {/* Rear & Front Wheels */}
      {[185, 425].map((cx, i) => (
        <g key={i} transform={`translate(${cx}, 262) rotate(${wheelRot})`}>
          <circle r="56" fill="none" stroke={stage === 'gpt5' ? '#38BDF8' : '#94A3B8'} strokeWidth="8" />
          <circle r="48" fill="none" stroke="rgba(255,255,255,0.2)" strokeWidth="2" />
          {[0, 45, 90, 135].map((deg) => (
            <line
              key={deg}
              x1="-50"
              y1="0"
              x2="50"
              y2="0"
              stroke="rgba(148,163,184,0.65)"
              strokeWidth="2"
              transform={`rotate(${deg})`}
            />
          ))}
          <circle r="9" fill="#F8FAFC" />
        </g>
      ))}

      {/* Proper Diamond Bicycle Frame */}
      <g stroke={stage === 'gpt5' ? '#FACC15' : '#60A5FA'} strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" fill="none">
        <polygon points="185,262 295,262 258,175" />
        <polygon points="295,262 392,175 258,175" />
        <line x1="392" y1="175" x2="425" y2="262" />
        {/* Seat & Handlebar */}
        <line x1="242" y1="168" x2="276" y2="168" stroke="#E2E8F0" strokeWidth="8" />
        <path d="M 392,175 L 385,148 L 415,148" stroke="#E2E8F0" strokeWidth="7" />
      </g>

      {/* Claude 3.7 Easter Egg: Second mini stacked bike! */}
      {stage === 'claude37' && (
        <g transform="translate(210, 108) scale(0.45)">
          <circle cx="80" cy="110" r="42" fill="none" stroke="#C084FC" strokeWidth="10" />
          <circle cx="240" cy="110" r="42" fill="none" stroke="#C084FC" strokeWidth="10" />
          <polygon points="80,110 160,40 240,110" fill="none" stroke="#E879F9" strokeWidth="10" />
          <text x="65" y="15" fill="#E879F9" fontSize="34" fontWeight="bold">
            +叠一辆小车!
          </text>
        </g>
      )}

      {/* Pelican positioning by stage */}
      {stage === 'deepseek' && (
        <g transform="translate(95, 195)">
          {/* Standing next to the bike */}
          <ellipse cx="0" cy="25" rx="44" ry="30" fill="#F8FAFC" />
          <path d="M 18,-4 Q 25,-48 16,-65" stroke="#F8FAFC" strokeWidth="20" strokeLinecap="round" fill="none" />
          <circle cx="16" cy="-70" r="18" fill="#F8FAFC" />
          {/* Long beak & pouch */}
          <path d="M 30,-74 L 104,-62 L 96,-48 Q 62,-32 28,-56 Z" fill="#FB923C" />
          <circle cx="22" cy="-74" r="4" fill="#0F172A" />
          <line x1="-10" y1="54" x2="-12" y2="122" stroke="#F97316" strokeWidth="6" strokeLinecap="round" />
          <line x1="10" y1="54" x2="14" y2="122" stroke="#F97316" strokeWidth="6" strokeLinecap="round" />
        </g>
      )}

      {stage === 'claude37' && (
        <g transform="translate(260, 102)">
          <ellipse cx="0" cy="20" rx="48" ry="30" fill="#F8FAFC" />
          <path d="M 28,-2 Q 44,-42 35,-60" stroke="#F8FAFC" strokeWidth="18" strokeLinecap="round" fill="none" />
          <circle cx="35" cy="-64" r="17" fill="#F8FAFC" />
          <path d="M 48,-68 L 122,-54 L 114,-40 Q 82,-24 45,-50 Z" fill="#FB923C" />
          <circle cx="40" cy="-68" r="4" fill="#0F172A" />
        </g>
      )}

      {stage === 'gpt5' && (
        <g transform={`translate(0, ${bob})`}>
          {/* Crankset & Chain */}
          <circle cx="295" cy="262" r="16" fill="none" stroke="#FACC15" strokeWidth="4" />
          <line x1="295" y1="262" x2={pedalX} y2={pedalY} stroke="#E2E8F0" strokeWidth="5" />
          {/* Pelican actually sitting on seat and pedaling! */}
          <line x1="265" y1="165" x2={pedalX} y2={pedalY} stroke="#F97316" strokeWidth="8" strokeLinecap="round" />
          <ellipse cx="268" cy="135" rx="54" ry="34" fill="#F8FAFC" transform="rotate(-12 268 135)" />
          {/* Wing holding handlebar */}
          <path d="M 280,132 Q 345,120 398,148" fill="none" stroke="#CBD5E1" strokeWidth="14" strokeLinecap="round" />
          {/* Neck & Head */}
          <path d="M 308,118 Q 332,76 324,58" stroke="#F8FAFC" strokeWidth="20" strokeLinecap="round" fill="none" />
          <circle cx="324" cy="54" r="19" fill="#F8FAFC" />
          {/* Detailed Beak + Pouch */}
          <path d="M 340,48 L 432,62 L 424,72 Q 382,95 336,68 Z" fill="#FB923C" />
          <path d="M 340,48 L 432,62" stroke="#EA580C" strokeWidth="3" />
          <circle cx="330" cy="49" r="4.5" fill="#0F172A" />
          {/* Glowing triumph aura on beat */}
          <circle
            cx="295"
            cy="262"
            r={28 + beatPulse * 14}
            fill="none"
            stroke="#FACC15"
            strokeWidth="2.5"
            opacity={0.45 + beatPulse * 0.4}
          />
        </g>
      )}
    </svg>
  );
};

/**
 * Era 3 (2026): Animated HTML Era — Smooth parallax scrolling 2D vector animation
 */
export const Pelican2026AnimatedHTML: React.FC<{
  frame: number;
  beatPulse: number;
}> = ({ frame, beatPulse }) => {
  const roadOffset = (frame * 14) % 120;
  const cloudOffset = (frame * 1.8) % 720;
  const wheelDeg = (frame * 11) % 360;
  const pedalRad = frame * 0.22;
  const px1 = 300 + Math.cos(pedalRad) * 26;
  const py1 = 282 + Math.sin(pedalRad) * 26;
  const px2 = 300 + Math.cos(pedalRad + Math.PI) * 26;
  const py2 = 282 + Math.sin(pedalRad + Math.PI) * 26;
  const bob = Math.sin(frame * 0.44) * 5;
  const wingFlap = Math.sin(frame * 0.22) * 8;

  return (
    <svg viewBox="0 0 640 400" style={{ width: '100%', height: '100%', borderRadius: 26, overflow: 'hidden' }}>
      <defs>
        <linearGradient id="sky2026" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#0EA5E9" />
          <stop offset="55%" stopColor="#38BDF8" />
          <stop offset="100%" stopColor="#BAE6FD" />
        </linearGradient>
        <linearGradient id="sea2026" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#0284C7" />
          <stop offset="100%" stopColor="#0369A1" />
        </linearGradient>
      </defs>

      {/* Sky & Sun */}
      <rect width="640" height="400" fill="url(#sky2026)" />
      <circle cx="535" cy="78" r={38 + beatPulse * 6} fill="#FEF08A" opacity="0.92" />

      {/* Parallax Clouds */}
      <g transform={`translate(${640 - cloudOffset}, 62)`} opacity="0.85">
        <ellipse cx="0" cy="0" rx="46" ry="18" fill="#FFF" />
        <ellipse cx="32" cy="-8" rx="34" ry="16" fill="#FFF" />
        <ellipse cx="-26" cy="4" rx="28" ry="14" fill="#FFF" />
      </g>
      <g transform={`translate(${((340 - cloudOffset + 720) % 720) - 60}, 110)`} opacity="0.65">
        <ellipse cx="0" cy="0" rx="36" ry="14" fill="#FFF" />
        <ellipse cx="22" cy="-5" rx="26" ry="12" fill="#FFF" />
      </g>

      {/* Ocean & Distant Hills */}
      <rect y="235" width="640" height="75" fill="url(#sea2026)" />
      <path d="M 0,240 Q 120,200 260,238 T 540,230 L 640,242 L 640,260 L 0,260 Z" fill="#0F766E" opacity="0.45" />

      {/* Scrolling Coastal Road */}
      <rect y="305" width="640" height="95" fill="#1E293B" />
      <rect y="305" width="640" height="8" fill="#64748B" />
      {[-120, 0, 120, 240, 360, 480, 600].map((x, idx) => (
        <rect
          key={idx}
          x={x - roadOffset}
          y="348"
          width="66"
          height="9"
          rx="4"
          fill="#FACC15"
          opacity="0.85"
        />
      ))}

      {/* Speed Wind Lines */}
      {[120, 175, 225].map((y, idx) => {
        const lx = ((640 - ((frame * 19 + idx * 210) % 720)));
        return <line key={idx} x1={lx} y1={y} x2={lx + 65} y2={y} stroke="#FFF" strokeWidth="2.5" opacity="0.4" strokeLinecap="round" />;
      })}

      {/* Shadow */}
      <ellipse cx="315" cy="346" rx="160" ry="14" fill="rgba(0,0,0,0.35)" />

      {/* Back Leg (behind frame — GPT-6 Astra milestone!) */}
      <line x1="274" y1="196" x2={px2} y2={py2} stroke="#EA580C" strokeWidth="10" strokeLinecap="round" />

      {/* Wheels */}
      {[180, 445].map((cx, i) => (
        <g key={i} transform={`translate(${cx}, 282) rotate(${wheelDeg})`}>
          <circle r="60" fill="none" stroke="#0F172A" strokeWidth="12" />
          <circle r="52" fill="none" stroke="#E2E8F0" strokeWidth="4" />
          {[0, 30, 60, 90, 120, 150].map((deg) => (
            <line key={deg} x1="-50" y1="0" x2="50" y2="0" stroke="#CBD5E1" strokeWidth="2" transform={`rotate(${deg})`} />
          ))}
          <circle r="10" fill="#F97316" />
        </g>
      ))}

      {/* Bike Frame */}
      <g stroke="#EF4444" strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" fill="none">
        <polygon points="180,282 300,282 260,185" />
        <polygon points="300,282 406,185 260,185" />
        <line x1="406" y1="185" x2="445" y2="282" />
        <line x1="242" y1="176" x2="282" y2="176" stroke="#1E293B" strokeWidth="11" />
        <path d="M 406,185 L 398,150 L 434,154" stroke="#E2E8F0" strokeWidth="8" />
      </g>

      {/* Chain & Crank */}
      <circle cx="300" cy="282" r="18" fill="#334155" stroke="#F8FAFC" strokeWidth="3" />
      <line x1="300" y1="282" x2={px1} y2={py1} stroke="#F8FAFC" strokeWidth="6" strokeLinecap="round" />

      {/* Articulated Pelican */}
      <g transform={`translate(0, ${bob})`}>
        {/* Front Leg (in front of frame!) */}
        <line x1="268" y1="192" x2={px1} y2={py1} stroke="#FB923C" strokeWidth="10" strokeLinecap="round" />
        {/* Body & Tail */}
        <path d="M 195,155 L 228,142 L 222,168 Z" fill="#CBD5E1" />
        <ellipse cx="278" cy="148" rx="64" ry="38" fill="#FFFFFF" transform="rotate(-10 278 148)" />
        {/* Flapping Wing */}
        <path
          d={`M 255,142 Q 315,${112 + wingFlap} 352,148 Q 305,168 255,142 Z`}
          fill="#E2E8F0"
          stroke="#94A3B8"
          strokeWidth="2.5"
        />
        {/* Wingtip gripping handlebar */}
        <path d="M 332,144 Q 382,138 424,154" fill="none" stroke="#F1F5F9" strokeWidth="13" strokeLinecap="round" />
        {/* Neck & Head */}
        <path d="M 326,126 Q 354,82 344,60" stroke="#FFFFFF" strokeWidth="24" strokeLinecap="round" fill="none" />
        <circle cx="344" cy="56" r="22" fill="#FFFFFF" />
        {/* Iconic Orange Beak + Gular Pouch */}
        <path d="M 362,48 L 468,64 L 460,76 Q 412,108 358,72 Z" fill="#FB923C" stroke="#EA580C" strokeWidth="2.5" />
        <path d="M 362,52 L 466,66" stroke="#C2410C" strokeWidth="2.5" />
        {/* Eye */}
        <circle cx="352" cy="51" r="5" fill="#0F172A" />
        <circle cx="354" cy="49" r="1.8" fill="#FFFFFF" />
        {/* Cool 2026 HTML5 Badge */}
        <g transform="translate(18, 18)">
          <rect width="168" height="34" rx="17" fill="rgba(15,23,42,0.78)" />
          <circle cx="18" cy="17" r="6" fill="#22C55E" />
          <text x="32" y="22" fill="#F8FAFC" fontSize="15" fontWeight="700" fontFamily="monospace">
            60FPS HTML SVG
          </text>
        </g>
      </g>
    </svg>
  );
};

/**
 * Era 4 (2026.12.11): GPT-6.3 ASTRA CLIMAX!
 * Pseudo-3D Synthwave/Tron Cyber Highway + Glowing Chrome Pelican Bike + Beat Shockwaves
 */
export const Pelican2026GPT63Cyber3D: React.FC<{
  frame: number;
  beatPulse: number;
  artModeIndex?: number; // 0: Cyber3D, 1: InkWash, 2: HanStone, 3: GoldCinema
}> = ({ frame, beatPulse, artModeIndex = 0 }) => {
  const wheelDeg = (frame * 16) % 360;
  const pedalRad = frame * 0.28;
  const px1 = 315 + Math.cos(pedalRad) * 28;
  const py1 = 295 + Math.sin(pedalRad) * 28;
  const px2 = 315 + Math.cos(pedalRad + Math.PI) * 28;
  const py2 = 295 + Math.sin(pedalRad + Math.PI) * 28;
  const bob = Math.sin(frame * 0.56) * 5;
  const gridZ = (frame * 0.08) % 1;

  // Color theme shifts dynamically when showing 20 art styles
  const themes = [
    { bg1: '#050816', bg2: '#1E1B4B', accent: '#00F0FF', gold: '#FFD60A', glow: '#38BDF8', bike: '#FACC15' },
    { bg1: '#18181B', bg2: '#27272A', accent: '#F8FAFC', gold: '#E2E8F0', glow: '#A1A1AA', bike: '#F4F4F5' }, // Ink Wash
    { bg1: '#1C140D', bg2: '#3B2314', accent: '#F59E0B', gold: '#FDE68A', glow: '#D97706', bike: '#FBBF24' }, // Han Stone
    { bg1: '#0C0A1D', bg2: '#311042', accent: '#F472B6', gold: '#FFD60A', glow: '#C084FC', bike: '#00F0FF' }, // Cinema Gold
  ];
  const t = themes[artModeIndex % themes.length];

  return (
    <svg viewBox="0 0 680 430" style={{ width: '100%', height: '100%', borderRadius: 28, overflow: 'hidden' }}>
      <defs>
        <linearGradient id="astraSky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={t.bg1} />
          <stop offset="65%" stopColor={t.bg2} />
          <stop offset="100%" stopColor="#020617" />
        </linearGradient>
        <radialGradient id="astraSun" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor={t.gold} stopOpacity="1" />
          <stop offset="55%" stopColor="#F97316" stopOpacity="0.65" />
          <stop offset="100%" stopColor="#F97316" stopOpacity="0" />
        </radialGradient>
        <filter id="neonGlow" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="5" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>

      {/* Deep Space / Cyber Sky */}
      <rect width="680" height="430" fill="url(#astraSky)" />

      {/* Beat-Reactive Sun / Portal */}
      <circle cx="340" cy="185" r={108 + beatPulse * 24} fill="url(#astraSun)" />
      <circle
        cx="340"
        cy="185"
        r={84 + beatPulse * 14}
        fill="none"
        stroke={t.accent}
        strokeWidth="2.5"
        opacity={0.45 + beatPulse * 0.45}
      />

      {/* 3D Perspective Highway Grid */}
      <g opacity="0.55">
        <line x1="0" y1="260" x2="680" y2="260" stroke={t.accent} strokeWidth="2.5" />
        {/* Perspective rays */}
        {[-340, -220, -110, 0, 110, 220, 340, 460, 580, 700, 820, 940].map((bx, i) => (
          <line key={i} x1="340" y1="260" x2={bx} y2="430" stroke={t.accent} strokeWidth="1.5" opacity="0.45" />
        ))}
        {/* Moving horizontal depth lines */}
        {[0, 1, 2, 3, 4, 5, 6].map((i) => {
          const p = ((i + gridZ) / 7);
          const y = 260 + p * p * 170;
          return <line key={i} x1="0" y1={y} x2="680" y2={y} stroke={t.accent} strokeWidth={1 + p * 2.5} opacity={0.25 + p * 0.65} />;
        })}
      </g>

      {/* Speed Particle Trails */}
      {[110, 165, 220, 310, 355].map((y, idx) => {
        const x = 680 - ((frame * (24 + idx * 3) + idx * 140) % 780);
        return (
          <line
            key={idx}
            x1={x}
            y1={y}
            x2={x + 85}
            y2={y}
            stroke={idx % 2 === 0 ? t.accent : t.gold}
            strokeWidth="3"
            opacity="0.55"
            strokeLinecap="round"
          />
        );
      })}

      {/* Ground Neon Reflection */}
      <ellipse cx="330" cy="366" rx={180 + beatPulse * 20} ry="16" fill={t.accent} opacity={0.22 + beatPulse * 0.18} />

      {/* Back Leg */}
      <line x1="286" y1="204" x2={px2} y2={py2} stroke="#EA580C" strokeWidth="11" strokeLinecap="round" />

      {/* Glowing Neon 3D Wheels */}
      {[188, 468].map((cx, i) => (
        <g key={i} transform={`translate(${cx}, 296) rotate(${wheelDeg})`} filter="url(#neonGlow)">
          <circle r="66" fill="none" stroke={t.accent} strokeWidth="10" />
          <circle r="54" fill="none" stroke={t.gold} strokeWidth="3.5" strokeDasharray="18 10" />
          {[0, 45, 90, 135].map((deg) => (
            <line key={deg} x1="-54" y1="0" x2="54" y2="0" stroke="rgba(255,255,255,0.65)" strokeWidth="2.5" transform={`rotate(${deg})`} />
          ))}
          <circle r="12" fill={t.gold} />
        </g>
      ))}

      {/* Metallic Chrome Cyber Bicycle Frame */}
      <g stroke={t.bike} strokeWidth="10" strokeLinecap="round" strokeLinejoin="round" fill="none" filter="url(#neonGlow)">
        <polygon points="188,296 315,296 274,192" />
        <polygon points="315,296 428,192 274,192" />
        <line x1="428" y1="192" x2="468" y2="296" />
        <line x1="252" y1="184" x2="298" y2="184" stroke="#FFF" strokeWidth="11" />
        <path d="M 428,192 L 420,154 L 460,158" stroke="#FFF" strokeWidth="9" />
      </g>

      {/* Crankset */}
      <circle cx="315" cy="296" r="20" fill="#0F172A" stroke={t.accent} strokeWidth="4" />
      <line x1="315" y1="296" x2={px1} y2={py1} stroke="#FFF" strokeWidth="6" strokeLinecap="round" />

      {/* Heroic Shaded 3D-Lit Pelican */}
      <g transform={`translate(0, ${bob})`}>
        {/* Front Leg */}
        <line x1="280" y1="198" x2={px1} y2={py1} stroke="#FB923C" strokeWidth="11" strokeLinecap="round" />
        {/* Layered Feather Body with Rim Lighting */}
        <ellipse cx="290" cy="152" rx="70" ry="42" fill="#F8FAFC" transform="rotate(-12 290 152)" />
        <ellipse cx="284" cy="162" rx="60" ry="28" fill="#CBD5E1" transform="rotate(-12 284 162)" opacity="0.65" />
        {/* Heroic Wing + Golden Rim */}
        <path d="M 262,146 Q 332,110 374,152 Q 320,178 262,146 Z" fill="#E2E8F0" stroke={t.gold} strokeWidth="3" />
        <path d="M 346,148 Q 400,140 448,158" fill="none" stroke="#FFFFFF" strokeWidth="14" strokeLinecap="round" />
        {/* Neck & Head */}
        <path d="M 342,128 Q 372,80 362,56" stroke="#FFFFFF" strokeWidth="26" strokeLinecap="round" fill="none" />
        <circle cx="362" cy="52" r="24" fill="#FFFFFF" />
        {/* Cyber Visor Sunglasses! */}
        <rect x="362" y="42" width="26" height="10" rx="4" fill={t.accent} filter="url(#neonGlow)" />
        {/* Dramatic Glowing Orange Beak & Pouch */}
        <path d="M 382,46 L 498,64 L 488,78 Q 434,114 376,72 Z" fill="#FB923C" stroke={t.gold} strokeWidth="3" />
        <path d="M 382,50 L 494,66" stroke="#9A3412" strokeWidth="3" />
      </g>

      {/* Top HUD Telemetry Bar */}
      <g transform="translate(20, 18)">
        <rect width="264" height="38" rx="19" fill="rgba(2,6,23,0.78)" stroke={t.accent} strokeWidth="1.5" />
        <circle cx="20" cy="19" r="6" fill={t.gold} />
        <text x="36" y="24" fill="#FFF" fontSize="15" fontWeight="800" fontFamily="monospace">
          GPT-6.3 ASTRA · ENGINE ON
        </text>
      </g>
    </svg>
  );
};

/**
 * Beat-reactive audio equalizer strip at bottom/top of stage
 */
export const BeatEqualizer: React.FC<{
  frame: number;
  energy: number;
  beatPulse: number;
  color?: string;
}> = ({ frame, energy, beatPulse, color = '#00F0FF' }) => {
  const bars = 24;
  return (
    <div style={{ display: 'flex', alignItems: 'flex-end', justifyContent: 'center', gap: 6, height: 42 }}>
      {Array.from({ length: bars }).map((_, i) => {
        const wave = Math.abs(Math.sin(frame * 0.25 + i * 0.65));
        const h = Math.max(6, Math.min(40, (8 + wave * 22) * (0.55 + energy * 0.8 + beatPulse * 0.6)));
        return (
          <div
            key={i}
            style={{
              width: 8,
              height: h,
              borderRadius: 4,
              background: i % 3 === 0 ? '#FFD60A' : color,
              opacity: 0.55 + beatPulse * 0.4,
            }}
          />
        );
      })}
    </div>
  );
};
