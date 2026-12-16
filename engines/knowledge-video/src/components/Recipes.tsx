// 场景配方：常见画面的现成组件，参数化后每期直接套用
// - TitleCard   片名卡（底图压暗 + 大字片名 + 外文副标题 + 一句副题）
// - StepList    “那怎么办 1/3、2/3、3/3”清单
// - DotHistogram 光点堆叠直方图：同一批个体在不同“状态”之间移动（例如两次考试的分数）
// - ScatterPlot 散点图 + 参考线
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Photo, useBeatEase } from "./Documentary";
import { useBeatClock } from "./Scene";
import { useTheme } from "../styles";

// —— 片名卡 ——
export const TitleCard: React.FC<{ beat: string; title: string; en: string; sub?: string; bg?: string; dim?: number }> = ({ beat, title, en, sub, bg, dim = 0.72 }) => {
  const { COLORS, FONTS, glow, titleWeight, TitleDecor } = useTheme();
  const { p } = useBeatEase();
  const a = p(beat, 0, 0.35);
  const b = p(beat, 0.25, 0.6);
  const body = (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", flexDirection: "column" }}>
      {TitleDecor ? <AbsoluteFill style={{ opacity: a }}><TitleDecor /></AbsoluteFill> : null}
      <div style={{ fontFamily: FONTS.serifEN, fontWeight: 600, fontSize: 26, letterSpacing: "0.5em", color: COLORS.muted, opacity: a, marginBottom: 18, zIndex: 1 }}>{en}</div>
      <div style={{ zIndex: 1, fontFamily: FONTS.title, fontWeight: titleWeight, fontSize: title.length <= 3 ? 200 : 140, color: COLORS.gold, filter: glow(COLORS.gold, 0.9), letterSpacing: "0.2em", opacity: a, transform: `scale(${1.06 - 0.06 * a})` }}>
        {title}
      </div>
      <div style={{ zIndex: 1, width: 120 * b, height: 1, background: COLORS.gold, margin: "26px 0", opacity: 0.8 }} />
      {sub ? <div style={{ zIndex: 1, fontFamily: FONTS.serifSC, fontWeight: 500, fontSize: 48, color: COLORS.text, opacity: b }}>{sub}</div> : null}
    </AbsoluteFill>
  );
  return bg ? <Photo src={bg} dim={dim}>{body}</Photo> : body;
};

// —— 清单：head 为标题 beat，items 为逐条出现的 beat；每条文字取脚本原文，按“：”拆成关键词和说明 ——
export const StepList: React.FC<{ head: string; items: string[] }> = ({ head, items }) => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const { beatScript } = useBeatClock();
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 300, top: 190, fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 56, color: COLORS.text, opacity: p(head, 0, 0.3) }}>
        {beatScript(head).lines.join("")}
      </div>
      {items.map((id, i) => {
        const o = p(id, 0, 0.3);
        const text = beatScript(id).lines.join("");
        const [k, ...rest] = text.split("：");
        return (
          <div key={id} style={{ position: "absolute", left: 300, top: 340 + i * 150, opacity: o, transform: `translateX(${(1 - o) * -30}px)`, display: "flex", alignItems: "baseline", gap: 30 }}>
            <span style={{ fontFamily: FONTS.mono, fontSize: 30, color: COLORS.muted, width: 70 }}>{`${i + 1}/${items.length}`}</span>
            <span style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 52, color: COLORS.gold }}>{k}</span>
            {rest.length ? <span style={{ fontFamily: FONTS.serifSC, fontWeight: 500, fontSize: 48, color: COLORS.text }}>{rest.join("：")}</span> : null}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

// —— 光点堆叠直方图 ——
type Pt = [number, number];
export type HistMove = { beat: string; to: string; a?: number; b?: number };
export type HistGroup = { ids: number[]; color: string; from: string; until?: string };
type HistProps = {
  // 每个“状态”下每个个体的数值，例如 { s1: [...], s2: [...] }，所有数组等长
  states: Record<string, number[]>;
  start: string; // 初始状态
  moves: HistMove[]; // 按顺序执行的状态切换
  groups?: HistGroup[]; // 高亮分组（金色、蓝色等），从 from beat 开始，到 until beat 结束
  min: number;
  max: number;
  ticks: number[];
  unit?: string;
  binWidth?: number;
  x0?: number;
  x1?: number;
  base?: number;
};

const arrange = (vals: number[], min: number, max: number, bw: number, sx: (v: number) => number, base: number): Pt[] => {
  const bins = new Map<number, number[]>();
  vals.forEach((v, id) => {
    const b = Math.floor((Math.max(min, Math.min(max - 1e-6, v)) - min) / bw);
    if (!bins.has(b)) bins.set(b, []);
    bins.get(b)!.push(id);
  });
  const out: Pt[] = new Array(vals.length);
  const colW = (sx(min + bw) - sx(min)) / 2;
  for (const [b, ids] of bins) {
    ids.sort((i, j) => vals[i] - vals[j] || i - j);
    ids.forEach((id, k) => {
      out[id] = [sx(min + b * bw) + colW * ((k % 2) + 0.5), base - Math.floor(k / 2) * 9];
    });
  }
  return out;
};

export const DotHistogram: React.FC<HistProps> = ({ states, start, moves, groups = [], min, max, ticks, unit = "", binWidth = 1, x0 = 240, x1 = 1680, base = 740 }) => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const sx = (v: number) => x0 + ((v - min) / (max - min)) * (x1 - x0);
  const layouts = useMemo(() => {
    const o: Record<string, Pt[]> = {};
    for (const [k, v] of Object.entries(states)) o[k] = arrange(v, min, max, binWidth, sx, base);
    return o;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [states, min, max, binWidth, x0, x1, base]);
  const n = states[start].length;
  const t = moves.map((m) => p(m.beat, m.a ?? 0.1, m.b ?? 0.8));
  const colorOf = (id: number) => {
    let c: string | null = null;
    for (const g of groups) {
      const on = p(g.from, 0, 0.3) > 0.5 && (!g.until || p(g.until, 0, 0.3) < 0.5);
      if (on && g.ids.includes(id)) c = g.color;
    }
    return c;
  };
  return (
    <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
      <line x1={x0} x2={x1} y1={base + 10} y2={base + 10} stroke={COLORS.muted} strokeWidth={1.5} />
      {ticks.map((v) => (
        <text key={v} x={sx(v)} y={base + 50} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={24} textAnchor="middle">{v}</text>
      ))}
      {unit ? <text x={x1 + 20} y={base + 50} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={24}>{unit}</text> : null}
      {Array.from({ length: n }, (_, id) => {
        let pt = layouts[start][id];
        moves.forEach((m, k) => {
          const q = layouts[m.to][id];
          pt = [pt[0] + (q[0] - pt[0]) * t[k], pt[1] + (q[1] - pt[1]) * t[k]];
        });
        const c = colorOf(id);
        return <circle key={id} cx={pt[0]} cy={pt[1]} r={3.5} fill={c ?? COLORS.text} opacity={c ? 1 : 0.55} />;
      })}
    </svg>
  );
};

// —— 散点图 + 参考线 ——
export type ScatterLine = { slope: number; intercept: number; color: string; label: string; dashed?: boolean };
export const ScatterPlot: React.FC<{
  points: [number, number][];
  xRange: [number, number];
  yRange: [number, number];
  xTicks: number[];
  yTicks: number[];
  xLabel: string;
  yLabel: string;
  revealBeat: string; // 点逐个出现
  lines?: ScatterLine[];
  linesBeat?: string; // 参考线出现
  jitter?: number; // 数据取整时轻微错开（单位同数据）
}> = ({ points, xRange, yRange, xTicks, yTicks, xLabel, yLabel, revealBeat, lines = [], linesBeat, jitter = 0 }) => {
  const { COLORS, FONTS } = useTheme();
  const { p, lin } = useBeatEase();
  const [X0, X1, Y0, Y1] = [420, 1500, 820, 170];
  const gx = (v: number) => X0 + ((v - xRange[0]) / (xRange[1] - xRange[0])) * (X1 - X0);
  const gy = (v: number) => Y0 - ((v - yRange[0]) / (yRange[1] - yRange[0])) * (Y0 - Y1);
  const pts = useMemo(() => {
    let s = 7;
    const r = () => ((s = (s * 16807) % 2147483647) / 2147483647);
    return points.map(([x, y], i) => ({ x: x + (r() - 0.5) * jitter, y: y + (r() - 0.5) * jitter, d: r(), i }));
  }, [points, jitter]);
  const show = lin(revealBeat, 0.05, 0.85);
  const lo = linesBeat ? p(linesBeat, 0.05, 0.55) : 0;
  return (
    <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
      <line x1={X0} x2={X1} y1={Y0} y2={Y0} stroke={COLORS.muted} />
      <line x1={X0} x2={X0} y1={Y0} y2={Y1} stroke={COLORS.muted} />
      {xTicks.map((v) => <text key={`x${v}`} x={gx(v)} y={Y0 + 36} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="middle">{v}</text>)}
      {yTicks.map((v) => <text key={`y${v}`} x={X0 - 16} y={gy(v) + 8} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="end">{v}</text>)}
      <text x={(X0 + X1) / 2} y={Y0 + 74} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={24} textAnchor="middle">{xLabel}</text>
      <text x={X0 - 70} y={Y1 - 24} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={24}>{yLabel}</text>
      {pts.map((q) => (q.d < show ? <circle key={q.i} cx={gx(q.x)} cy={gy(q.y)} r={4} fill={COLORS.text} opacity={0.5} /> : null))}
      <g opacity={lo}>
        {lines.map((l) => {
          const y = (x: number) => l.intercept + l.slope * x;
          return (
            <g key={l.label}>
              <line x1={gx(xRange[0])} y1={gy(y(xRange[0]))} x2={gx(xRange[1])} y2={gy(y(xRange[1]))} stroke={l.color} strokeWidth={l.dashed ? 3 : 4} strokeDasharray={l.dashed ? "10 10" : undefined} />
              <text x={gx(xRange[1]) + 12} y={gy(y(xRange[1])) + 8} fill={l.color} fontFamily={FONTS.serifSC} fontSize={26}>{l.label}</text>
            </g>
          );
        })}
      </g>
    </svg>
  );
};
