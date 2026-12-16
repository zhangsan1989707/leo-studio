// 风格库：classic（默认）+ 六套从高赞横屏知识视频中提炼的风格。只提炼配色、构图与动效特征，不含任何原作素材。
import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { noise1 } from "../lib/random";
import { COLORS as BASE, FONTS as BASE_FONTS } from "../theme";
import { Bokeh, makeGlow, Stars, useSeeded } from "./shared";
import type { Theme } from "./types";

const SUFFIX_TAIL = "画面中不要出现任何文字、数字、字母、标志、旗帜或徽章，人物只出现剪影或背影、不露脸。画面下方四分之一和中央留出较暗、较空的区域，方便后期叠加字幕和图表。16:9 横版。";
const CALLI = '"Ma Shan Zheng", "Noto Serif SC", serif';
const XIAOWEI = '"ZCOOL XiaoWei", "Noto Serif SC", serif';
const CINZEL = '"Cinzel", "Cormorant Garamond", serif';
const SANS = '"Noto Sans SC", sans-serif';

// ───────────── classic：默认（与早期各期一致） ─────────────
export const classic: Theme = {
  id: "classic",
  name: "经典暗房",
  desc: "近黑底色、暖金强调、稀疏星点，最朴素的版本",
  COLORS: { ...BASE },
  FONTS: { ...BASE_FONTS, title: BASE_FONTS.serifSC },
  titleWeight: 900,
  glow: makeGlow(BASE.gold),
  starCount: 110,
  imageSuffix: `风格：暗调电影感纪录片插画，暖金色主光，深褐与墨黑为主色，轻微胶片颗粒和纸张质感，安静、怀旧、克制。${SUFFIX_TAIL}`,
};

// ───────────── noirGold：暗金档案（夜景光网 + 失焦灯光 + 放射光） ─────────────
const NoirBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const { width: W, height: H } = useVideoConfig();
  const hz = H * 0.6;
  const cars = useSeeded(21, 60, (r) => ({ lane: Math.floor(r() * 13) - 6, sp: 0.002 + r() * 0.004, ph: r() }));
  const lanes = Array.from({ length: 13 }, (_, i) => i - 6);
  const proj = (lane: number, t: number): [number, number] => {
    const y = hz + (H * 1.1 - hz) * t * t;
    const x = W / 2 + lane * 46 * (0.15 + t * 6);
    return [x, y];
  };
  return (
    <AbsoluteFill style={{ background: "radial-gradient(ellipse at 50% 35%, #121a2c 0%, #070a12 60%, #030407 100%)" }}>
      <svg width={W} height={H} style={{ position: "absolute", inset: 0, opacity: 0.95 }}>
        {lanes.map((l) => {
          const [x0, y0] = proj(l, 0);
          const [x1, y1] = proj(l, 1);
          return <line key={l} x1={x0} y1={y0} x2={x1} y2={y1} stroke="#e3b866" strokeOpacity={0.22} strokeWidth={1.2} />;
        })}
        {Array.from({ length: 14 }, (_, k) => {
          const t = ((k / 14 + frame * 0.0015) % 1);
          const [xl, y] = proj(-6, t);
          const [xr] = proj(6, t);
          return <line key={`h${k}`} x1={xl} x2={xr} y1={y} y2={y} stroke="#e3b866" strokeOpacity={0.06 + 0.2 * t} />;
        })}
        {cars.map((c, i) => {
          const t = (c.ph + frame * c.sp) % 1;
          const [x, y] = proj(c.lane + 0.5, t);
          return <circle key={i} cx={x} cy={y} r={1 + t * 3} fill={i % 3 ? "#f5d089" : "#ff8a5c"} opacity={0.4 + 0.6 * t} style={{ filter: "drop-shadow(0 0 6px #f5d089)" }} />;
        })}
      </svg>
      <Bokeh colors={["#e3b866", "#c9873e", "#8fb0d9"]} count={14} seed={31} opacity={0.22} />
      <Stars count={70} color="#f3e6c8" seed={41} topOnly={0.55} />
    </AbsoluteFill>
  );
};
const Rays: React.FC<{ color: string }> = ({ color }) => {
  const frame = useCurrentFrame();
  return (
    <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 0.35 }}>
      <g transform={`translate(960 540) rotate(${frame * 0.04})`}>
        {Array.from({ length: 36 }, (_, i) => (
          <polygon key={i} points="0,0 -18,-900 18,-900" fill={color} opacity={i % 2 ? 0.05 : 0.12} transform={`rotate(${i * 10})`} />
        ))}
      </g>
    </svg>
  );
};
export const noirGold: Theme = {
  id: "noir-gold",
  name: "暗金档案",
  desc: "深夜蓝黑底、金色光网与失焦灯光，片名带放射光，适合历史考据与城市、交通类题",
  COLORS: { bg: "#05070c", text: "#f1e8d6", gold: "#e8bf6a", blue: "#86b3e0", red: "#e0573f", muted: "#6a7080" },
  FONTS: { serifSC: BASE_FONTS.serifSC, title: BASE_FONTS.serifSC, serifEN: CINZEL, mono: BASE_FONTS.mono },
  titleWeight: 900,
  glow: makeGlow("#e8bf6a"),
  starCount: 0,
  Backdrop: NoirBackdrop,
  TitleDecor: () => <Rays color="#e8bf6a" />,
  imageSuffix: `风格：深夜蓝黑色调的电影感纪录片插画，金色灯光与远处城市光点，轻微失焦光斑和胶片颗粒，精致、悬疑、考究。${SUFFIX_TAIL}`,
};

// ───────────── moonlit：月夜红线（靛蓝夜空 + 圆月 + 银河 + 远山） ─────────────
const MoonBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const { width: W, height: H } = useVideoConfig();
  const shoot = (frame % 240) / 40;
  return (
    <AbsoluteFill style={{ background: "linear-gradient(180deg, #23205a 0%, #141238 55%, #0a0920 100%)" }}>
      <div style={{ position: "absolute", left: -200, top: 120, width: W + 400, height: 260, transform: "rotate(-14deg)", background: "radial-gradient(ellipse at center, rgba(180,170,255,0.18), rgba(0,0,0,0) 70%)", filter: "blur(20px)" }} />
      <Stars count={220} color="#e9e6ff" accent="#ffd9a8" seed={51} topOnly={0.8} />
      <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
        <defs>
          <radialGradient id="moonG"><stop offset="0" stopColor="#fffbe8" /><stop offset="0.7" stopColor="#f6eccb" /><stop offset="1" stopColor="#e9dcae" /></radialGradient>
          <radialGradient id="moonHalo"><stop offset="0" stopColor="#fff6d6" stopOpacity="0.45" /><stop offset="1" stopColor="#fff6d6" stopOpacity="0" /></radialGradient>
        </defs>
        <circle cx={W * 0.8} cy={H * 0.2} r={260} fill="url(#moonHalo)" opacity={0.8 + 0.1 * Math.sin(frame / 50)} />
        <circle cx={W * 0.8} cy={H * 0.2} r={78} fill="url(#moonG)" />
        <circle cx={W * 0.8 - 22} cy={H * 0.2 - 14} r={12} fill="#e2d4a6" opacity={0.6} />
        <circle cx={W * 0.8 + 18} cy={H * 0.2 + 20} r={8} fill="#e2d4a6" opacity={0.5} />
        {shoot < 1 ? <line x1={W * 0.15 + shoot * 300} y1={H * 0.12 + shoot * 120} x2={W * 0.15 + shoot * 300 - 120} y2={H * 0.12 + shoot * 120 - 48} stroke="#ffffff" strokeOpacity={0.7 * (1 - shoot)} strokeWidth={2} /> : null}
        <path d={`M0 ${H * 0.86} Q ${W * 0.2} ${H * 0.74} ${W * 0.38} ${H * 0.84} T ${W * 0.75} ${H * 0.8} T ${W} ${H * 0.83} V ${H} H 0 Z`} fill="#17153a" />
        <path d={`M0 ${H * 0.92} Q ${W * 0.3} ${H * 0.85} ${W * 0.55} ${H * 0.93} T ${W} ${H * 0.9} V ${H} H 0 Z`} fill="#0e0c26" />
      </svg>
    </AbsoluteFill>
  );
};
const Seal: React.FC = () => (
  <>
    <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
      <path d="M 300 700 C 600 560, 800 820, 1000 690 S 1450 600, 1650 720" fill="none" stroke="#e0504f" strokeWidth={3} strokeOpacity={0.75} style={{ filter: "drop-shadow(0 0 8px #e0504f)" }} />
    </svg>
    <div style={{ position: "absolute", left: 1330, top: 330, width: 74, height: 74, border: "4px solid #d8433f", color: "#d8433f", fontFamily: CALLI, fontSize: 30, lineHeight: "33px", textAlign: "center", padding: 2, transform: "rotate(-6deg)", opacity: 0.85 }}>知识<br />大赏</div>
  </>
);
export const moonlit: Theme = {
  id: "moonlit",
  name: "月夜红线",
  desc: "靛蓝夜空、圆月银河与远山，书法体片名和红线，适合情感、关系、人生选择类题",
  COLORS: { bg: "#0b0a22", text: "#f3efff", gold: "#ffd27a", blue: "#9fb4ff", red: "#ef5a5a", muted: "#8580b8" },
  FONTS: { serifSC: BASE_FONTS.serifSC, title: CALLI, serifEN: CINZEL, mono: BASE_FONTS.mono },
  titleWeight: 400,
  glow: makeGlow("#ffd27a"),
  starCount: 0,
  Backdrop: MoonBackdrop,
  TitleDecor: Seal,
  imageSuffix: `风格：靛蓝色月夜的唯美插画，一轮明亮的圆月，星空与远山剪影，柔和的月光与少量暖色灯火，梦幻、温柔、东方意境。${SUFFIX_TAIL}`,
};

// ───────────── atlas：舆图线框（三维线框地形 + 经纬刻度） ─────────────
const AtlasBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const { width: W, height: H } = useVideoConfig();
  const cols = 46;
  const rows = 22;
  const z0 = 1.2;
  const scroll = frame * 0.01;
  const pt = (i: number, j: number): [number, number] => {
    const x = (i / (cols - 1) - 0.5) * 9;
    const z = z0 + (j / (rows - 1)) * 8;
    const hgt = 0.55 * Math.sin(x * 0.9 + (z + scroll) * 0.7) + 0.35 * Math.sin(x * 2.1 - (z + scroll) * 1.3) + 0.25 * noise1(3, x * 0.8 + (z + scroll));
    const sx = W / 2 + (x / z) * 900;
    const sy = H * 0.42 + ((1.6 - hgt) / z) * 420;
    return [sx, sy];
  };
  const lines: string[] = [];
  for (let j = 0; j < rows; j++) lines.push(Array.from({ length: cols }, (_, i) => pt(i, j).map((v) => v.toFixed(1)).join(",")).join(" "));
  const vlines: string[] = [];
  for (let i = 0; i < cols; i += 2) vlines.push(Array.from({ length: rows }, (_, j) => pt(i, j).map((v) => v.toFixed(1)).join(",")).join(" "));
  return (
    <AbsoluteFill style={{ background: "radial-gradient(ellipse at 50% 70%, #2a1c10 0%, #140d07 55%, #080503 100%)" }}>
      <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
        {lines.map((p, j) => <polyline key={j} points={p} fill="none" stroke="#d8a75e" strokeOpacity={0.14 + 0.4 * (1 - j / rows)} strokeWidth={1.1} />)}
        {vlines.map((p, i) => <polyline key={`v${i}`} points={p} fill="none" stroke="#d8a75e" strokeOpacity={0.14} strokeWidth={1} />)}
        {(() => {
          const route = Array.from({ length: 30 }, (_, k) => pt(4 + k, 6 + Math.round(5 * Math.sin(k / 4))));
          const n = Math.max(2, Math.floor(((frame % 300) / 300) * route.length * 1.4));
          const shown = route.slice(0, Math.min(route.length, n));
          return (
            <g>
              <polyline points={shown.map((q) => q.join(",")).join(" ")} fill="none" stroke="#ffd27a" strokeWidth={3} style={{ filter: "drop-shadow(0 0 8px #ffb347)" }} />
              {route.filter((_, k) => k % 6 === 0).map((q, k) => <circle key={k} cx={q[0]} cy={q[1]} r={5} fill={k % 2 ? "#5fb3b0" : "#d0553c"} style={{ filter: "drop-shadow(0 0 6px #d0553c)" }} />)}
            </g>
          );
        })()}
        {[0.12, 0.3, 0.5, 0.7, 0.88].map((t, k) => (
          <text key={k} x={W * t} y={36} fill="#a88452" fillOpacity={0.45} fontFamily={BASE_FONTS.mono} fontSize={16} textAnchor="middle">{`${40 + k * 20}°E`}</text>
        ))}
        {[0.25, 0.45, 0.65].map((t, k) => (
          <text key={`n${k}`} x={20} y={H * t} fill="#a88452" fillOpacity={0.45} fontFamily={BASE_FONTS.mono} fontSize={16}>{`${50 - k * 10}°N`}</text>
        ))}
      </svg>
      <Bokeh colors={["#e8b86a"]} count={8} seed={61} opacity={0.12} />
    </AbsoluteFill>
  );
};
const Frame: React.FC = () => (
  <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
    <rect x={560} y={300} width={800} height={420} fill="none" stroke="#d8a75e" strokeOpacity={0.5} />
    <rect x={572} y={312} width={776} height={396} fill="none" stroke="#d8a75e" strokeOpacity={0.25} />
    {[[560, 300], [1360, 300], [560, 720], [1360, 720]].map(([x, y], i) => (
      <circle key={i} cx={x} cy={y} r={6} fill="#c4452f" />
    ))}
    <g transform="translate(1290 370)" opacity={0.6}>
      <circle r={34} fill="none" stroke="#d8a75e" />
      <polygon points="0,-40 6,0 0,40 -6,0" fill="#d8a75e" />
      <polygon points="-40,0 0,6 40,0 0,-6" fill="#d8a75e" opacity={0.6} />
    </g>
  </svg>
);
export const atlas: Theme = {
  id: "atlas",
  name: "舆图线框",
  desc: "深褐羊皮色调、缓缓起伏的三维线框地形与经纬刻度，适合历史、地理、路线、文明类题",
  COLORS: { bg: "#0c0805", text: "#f2e3c6", gold: "#e3b25f", blue: "#5fb3b0", red: "#d0553c", muted: "#8a7457" },
  FONTS: { serifSC: BASE_FONTS.serifSC, title: XIAOWEI, serifEN: CINZEL, mono: BASE_FONTS.mono },
  titleWeight: 400,
  glow: makeGlow("#e3b25f"),
  starCount: 0,
  Backdrop: AtlasBackdrop,
  TitleDecor: Frame,
  imageSuffix: `风格：深褐与羊皮纸色调的考古纪录片插画，古旧地图质感，金色线条与少量朱红、青绿点缀，厚重、辽阔、史诗感。${SUFFIX_TAIL}`,
};

// ───────────── amber：琥珀流光（流动的液态金 + 上升气泡） ─────────────
const AmberBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const { width: W, height: H } = useVideoConfig();
  const bubbles = useSeeded(71, 34, (r) => ({ x: r() * W, r: 6 + r() * 26, sp: 0.6 + r() * 1.4, ph: r() * H, wob: r() * 6 }));
  return (
    <AbsoluteFill style={{ background: "radial-gradient(ellipse at 30% 20%, #3a1e05 0%, #160a02 50%, #050200 100%)" }}>
      <svg width={W} height={H} style={{ position: "absolute", inset: 0, opacity: 0.38, mixBlendMode: "screen" }}>
        <filter id="liquid">
          <feTurbulence type="fractalNoise" baseFrequency="0.0035 0.006" numOctaves="3" seed={Math.floor(frame / 3) % 100} />
          <feColorMatrix values="0 0 0 0 0.95  0 0 0 0 0.55  0 0 0 0 0.12  0 0 0 1.6 -0.75" />
        </filter>
        <rect width="100%" height="100%" filter="url(#liquid)" transform={`translate(${Math.sin(frame / 90) * 30} ${frame * -0.3 % 60})`} />
      </svg>
      <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
        {bubbles.map((b, i) => {
          const y = H + 40 - ((b.ph + frame * b.sp) % (H + 80));
          return <circle key={i} cx={b.x + Math.sin(frame / 20 + i) * b.wob} cy={y} r={b.r} fill="none" stroke="#ffcf7a" strokeOpacity={0.35} strokeWidth={1.5} />;
        })}
      </svg>
      <Bokeh colors={["#ffb347", "#ff8c32", "#fff0c8"]} count={18} seed={73} opacity={0.25} />
    </AbsoluteFill>
  );
};
const Sparkle: React.FC = () => {
  const frame = useCurrentFrame();
  const pts = useSeeded(77, 60, (r) => ({ a: r() * Math.PI * 2, d: 260 + r() * 140, s: 1 + r() * 2.5, ph: r() * 6 }));
  return (
    <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
      {pts.map((p, i) => (
        <circle key={i} cx={960 + Math.cos(p.a + frame * 0.004) * p.d * 1.6} cy={500 + Math.sin(p.a + frame * 0.004) * p.d * 0.45} r={p.s} fill="#fff1c9" opacity={0.3 + 0.7 * Math.abs(Math.sin(frame / 15 + p.ph))} />
      ))}
    </svg>
  );
};
export const amber: Theme = {
  id: "amber",
  name: "琥珀流光",
  desc: "黑底上流动的液态琥珀、上升气泡与暖色光斑，适合生命、化学、饮食、文明起源类题",
  COLORS: { bg: "#060300", text: "#fff3dc", gold: "#ffb547", blue: "#7fd0d6", red: "#ff6a3d", muted: "#8f6f48" },
  FONTS: { serifSC: BASE_FONTS.serifSC, title: XIAOWEI, serifEN: BASE_FONTS.serifEN, mono: BASE_FONTS.mono },
  titleWeight: 400,
  glow: makeGlow("#ffb547"),
  starCount: 0,
  Backdrop: AmberBackdrop,
  TitleDecor: Sparkle,
  imageSuffix: `风格：黑色背景上的琥珀色微距摄影质感插画，液体流光、气泡与暖金色辉光，浓郁、温暖、迷人。${SUFFIX_TAIL}`,
};

// ───────────── spotlight：剧场聚光（吊灯光锥 + 浮尘 + 冷暖对比） ─────────────
const SpotBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const { width: W, height: H } = useVideoConfig();
  const dust = useSeeded(81, 70, (r) => ({ x: (r() - 0.5), y: r(), s: 0.6 + r() * 1.8, sp: 0.0006 + r() * 0.0012, ph: r() * 10 }));
  const cx = W / 2;
  const flick = 0.92 + 0.08 * noise1(9, frame * 0.08);
  return (
    <AbsoluteFill style={{ background: "linear-gradient(180deg, #161c28 0%, #0c1018 70%, #070a10 100%)" }}>
      <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
        <defs>
          <linearGradient id="cone" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#ffd796" stopOpacity={0.42 * flick} /><stop offset="1" stopColor="#ffd796" stopOpacity="0" /></linearGradient>
          <radialGradient id="pool"><stop offset="0" stopColor="#ffcf86" stopOpacity={0.35 * flick} /><stop offset="1" stopColor="#ffcf86" stopOpacity="0" /></radialGradient>
        </defs>
        {/* 两侧窗户与城市灯光 */}
        {[120, 1560].map((x0, k) => (
          <g key={k} opacity={0.5}>
            <rect x={x0} y={170} width={240} height={420} fill="#0f1726" stroke="#26324a" strokeWidth={6} />
            <line x1={x0 + 120} x2={x0 + 120} y1={170} y2={590} stroke="#26324a" strokeWidth={5} />
            {Array.from({ length: 24 }, (_, i) => <rect key={i} x={x0 + 12 + (i % 6) * 38} y={420 + Math.floor(i / 6) * 38} width={8} height={10} fill="#f2c46d" opacity={(i * 37) % 5 === 0 ? 0.9 : 0.15} />)}
          </g>
        ))}
        <line x1={cx} x2={cx} y1={0} y2={110} stroke="#3a4560" strokeWidth={3} />
        <path d={`M ${cx - 70} 150 Q ${cx} 80 ${cx + 70} 150 Z`} fill="#2a3245" />
        <polygon points={`${cx - 60},150 ${cx + 60},150 ${cx + 560},${H} ${cx - 560},${H}`} fill="url(#cone)" />
        <ellipse cx={cx} cy={H * 0.86} rx={520} ry={90} fill="url(#pool)" />
        <circle cx={cx} cy={152} r={10} fill="#fff1cf" style={{ filter: "drop-shadow(0 0 18px #ffd796)" }} />
        {dust.map((d, i) => {
          const t = (d.y + frame * d.sp) % 1;
          const y = 160 + t * (H - 160);
          const x = cx + d.x * (120 + t * 1000) + Math.sin(frame / 50 + d.ph) * 6;
          return <circle key={i} cx={x} cy={y} r={d.s} fill="#ffe7b8" opacity={0.5 * (1 - t) + 0.1} />;
        })}
      </svg>
    </AbsoluteFill>
  );
};
export const spotlight: Theme = {
  id: "spotlight",
  name: "剧场聚光",
  desc: "冷蓝灰房间、头顶吊灯的暖色光锥与浮尘，适合心理、哲学、孤独与自我类题",
  COLORS: { bg: "#0a0e16", text: "#eef1f6", gold: "#ffcf86", blue: "#7aa2d6", red: "#e46a5a", muted: "#6f7a90" },
  FONTS: { serifSC: BASE_FONTS.serifSC, title: BASE_FONTS.serifSC, serifEN: CINZEL, mono: BASE_FONTS.mono },
  titleWeight: 900,
  glow: makeGlow("#ffcf86"),
  starCount: 0,
  Backdrop: SpotBackdrop,
  imageSuffix: `风格：冷蓝灰色调的电影感室内插画，头顶一盏吊灯投下温暖的光锥，空气中有浮尘，强烈的冷暖对比与舞台感，孤独、安静、深沉。${SUFFIX_TAIL}`,
};

// ───────────── lineart：白线极简（纯黑 + 地平线 + 同心圆 + 浮点） ─────────────
const LineBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const { width: W, height: H } = useVideoConfig();
  const pts = useSeeded(91, 90, (r) => ({ x: r() * W, y: r() * H * 0.72, s: 0.6 + r() * 1.4, vx: (r() - 0.5) * 0.2, ph: r() * 10 }));
  const hz = H * 0.72;
  return (
    <AbsoluteFill style={{ background: "#000000" }}>
      <svg width={W} height={H} style={{ position: "absolute", inset: 0 }}>
        {[180, 300, 420, 540].map((r, i) => (
          <circle key={r} cx={W / 2} cy={hz} r={r + Math.sin(frame / 60 + i) * 4} fill="none" stroke="#ffffff" strokeOpacity={0.05 + i * 0.01} strokeDasharray="2 10" />
        ))}
        <line x1={0} x2={W} y1={hz} y2={hz} stroke="#ffffff" strokeOpacity={0.55} strokeWidth={1.2} />
        <path d={`M0 ${hz} L ${W * 0.12} ${hz - 90} L ${W * 0.2} ${hz - 40} L ${W * 0.3} ${hz - 150} L ${W * 0.42} ${hz - 60} L ${W * 0.5} ${hz - 20} M ${W * 0.62} ${hz} L ${W * 0.72} ${hz - 110} L ${W * 0.8} ${hz - 50} L ${W * 0.9} ${hz - 130} L ${W} ${hz - 40}`} fill="none" stroke="#ffffff" strokeOpacity={0.28} strokeWidth={1} strokeDasharray={4000} strokeDashoffset={4000 * Math.max(0, 1 - frame / 120)} />
        <circle cx={W * 0.5} cy={hz} r={70} fill="none" stroke="#f2c46d" strokeOpacity={0.5} strokeWidth={1.2} />
        <g transform={`rotate(${frame * 0.15} ${W / 2} ${hz})`}><circle cx={W / 2 + 300} cy={hz} r={3} fill="#ffffff" opacity={0.7} /></g>
        {Array.from({ length: 60 }, (_, i) => (
          <circle key={`g${i}`} cx={(i / 60) * W + ((frame * 0.4) % (W / 60))} cy={hz + 14 + (i % 3) * 6} r={1} fill="#ffffff" opacity={0.25} />
        ))}
        {pts.map((p, i) => (
          <circle key={i} cx={(((p.x + p.vx * frame) % W) + W) % W} cy={p.y} r={p.s} fill="#ffffff" opacity={0.25 + 0.35 * Math.abs(Math.sin(frame / 40 + p.ph))} />
        ))}
      </svg>
    </AbsoluteFill>
  );
};
const ThinRing: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
      <circle cx={960} cy={500} r={250} fill="none" stroke="#ffffff" strokeOpacity={0.5} strokeWidth={1.2} strokeDasharray={1571} strokeDashoffset={1571 * (1 - Math.min(1, frame / 60))} />
    </svg>
  );
};
export const lineart: Theme = {
  id: "lineart",
  name: "白线极简",
  desc: "纯黑底、白色细线与浮点，克制留白，高潮处才用一点金色，适合哲学、思想实验、存在类题",
  COLORS: { bg: "#000000", text: "#f4f4f4", gold: "#f2c46d", blue: "#9ab8d8", red: "#e05a4a", muted: "#7a7a7a" },
  FONTS: { serifSC: SANS, title: BASE_FONTS.serifSC, serifEN: CINZEL, mono: BASE_FONTS.mono },
  titleWeight: 700,
  glow: makeGlow("#f2c46d"),
  starCount: 0,
  Backdrop: LineBackdrop,
  TitleDecor: ThinRing,
  imageSuffix: `风格：纯黑背景上的白色细线手绘插画，极简线稿，大量留白，只有一处微弱的暖金色光，安静、哲思、克制。${SUFFIX_TAIL}`,
};

export const STYLES: Record<string, Theme> = { classic, "noir-gold": noirGold, moonlit, atlas, amber, spotlight, lineart };
