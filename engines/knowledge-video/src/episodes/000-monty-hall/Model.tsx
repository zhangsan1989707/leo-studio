// 000：1000 局的计数柱。标准版（主持人知道）与随手开门版。
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { GAMES, simulate, stats, tally } from "../../lib/monty-hall";
import { useTheme } from "../../styles";
import { Doors } from "./Doors";

const BASE = 760;
const MAXH = 520;

const Bar: React.FC<{ x: number; value: number; total: number; color: string; label: string; pct?: string; opacity: number }> = ({ x, value, total, color, label, pct, opacity }) => {
  const { COLORS, FONTS, glow } = useTheme();
  const h = (value / total) * MAXH;
  return (
    <div style={{ position: "absolute", left: x - 110, top: 0, width: 220, height: 1080, opacity }}>
      <div style={{ position: "absolute", bottom: 1080 - BASE, width: 220, height: h, background: `linear-gradient(180deg, ${color}, ${color}33)`, borderRadius: "6px 6px 0 0", boxShadow: `0 0 40px ${color}55` }} />
      <div style={{ position: "absolute", top: BASE - h - 96, width: 220, textAlign: "center", fontFamily: FONTS.mono, fontSize: 64, color, filter: glow(color, 0.5) }}>{pct ?? Math.round(value)}</div>
      <div style={{ position: "absolute", top: BASE + 20, width: 220, textAlign: "center", fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 40, color: COLORS.text }}>{label}</div>
    </div>
  );
};

export const ModelStage: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, lin } = useBeatEase();
  const games = useMemo(() => simulate(true), []);
  const S = stats();
  // b19–b21：1000 局逐步打完
  const k = Math.round(GAMES.n * lin("b19", 0, 0.9));
  const t = tally(games, Math.max(k, 0));
  const played = Math.max(k, 0);
  const random = p("b26", 0.1, 0.6);
  const stay = played ? t.stay + (S.randomStayPct * 10 - t.stay) * random : 0;
  const swap = played ? t.swap + (S.randomSwapPct * 10 - t.swap) * random : 0;
  const ref = p("b22", 0, 0.4) * (1 - random);
  const showBars = p("b17", 0, 0.3);
  return (
    <AbsoluteFill>
      {/* b14–b16：先用三扇门演示一局的规则，b17 起换成计数柱 */}
      <Doors
        y={300}
        opacity={p("b14", 0, 0.3) * (1 - p("b17", 0, 0.3))}
        doors={[{ glow: p("b15", 0.1, 0.4), label: p("b15", 0.1, 0.4) > 0.5 ? "你选的" : undefined }, {}, { open: p("b16", 0.2, 0.6), reveal: "goat" }]}
      />
      <Tag text={random > 0.5 ? `模拟 · 随手开门，开到羊的 ${S.randomGames} 局` : `模拟 · ${GAMES.n} 局`} opacity={p("b14", 0, 0.3)} />
      <div style={{ position: "absolute", left: 140, top: 150, opacity: p("b14", 0, 0.3) * (1 - random) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted, letterSpacing: "0.1em" }}>已经玩了</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 68, color: COLORS.text }}>{played} <span style={{ fontSize: 30, color: COLORS.muted }}>/ {GAMES.n} 局</span></div>
      </div>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <line x1={560} x2={1360} y1={BASE} y2={BASE} stroke={COLORS.muted} strokeWidth={2} opacity={showBars} />
        {[1 / 3, 2 / 3].map((f, i) => (
          <g key={i} opacity={ref}>
            <line x1={560} x2={1360} y1={BASE - f * MAXH} y2={BASE - f * MAXH} stroke={COLORS.gold} strokeDasharray="8 10" strokeOpacity={0.6} />
            <text x={1380} y={BASE - f * MAXH + 10} fill={COLORS.gold} fontFamily={FONTS.mono} fontSize={30}>{i ? "2/3" : "1/3"}</text>
          </g>
        ))}
        <g opacity={random}>
          <line x1={560} x2={1360} y1={BASE - 0.5 * MAXH} y2={BASE - 0.5 * MAXH} stroke={COLORS.blue} strokeDasharray="8 10" strokeOpacity={0.7} />
          <text x={1380} y={BASE - 0.5 * MAXH + 10} fill={COLORS.blue} fontFamily={FONTS.mono} fontSize={30}>1/2</text>
        </g>
      </svg>
      <Bar x={760} value={stay} total={GAMES.n} color={COLORS.blue} label="不换" pct={random > 0.5 ? `${S.randomStayPct}%` : undefined} opacity={showBars} />
      <Bar x={1160} value={swap} total={GAMES.n} color={COLORS.gold} label="换" pct={random > 0.5 ? `${S.randomSwapPct}%` : undefined} opacity={p("b18", 0, 0.3)} />
    </AbsoluteFill>
  );
};
