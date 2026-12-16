// 教学样例 000：三门问题。固定种子模拟，比较“坚持”和“换门”的胜局数。
import { mulberry32 } from "./random";

export const GAMES = { n: 1000, seed: 3 } as const;

export type Game = { stayWin: boolean; switchWin: boolean; goatShown: boolean };

// knowing = true：主持人知道车在哪，一定打开羊门（标准版）
// knowing = false：主持人随手打开另一扇门（只统计碰巧开到羊的局）
export const simulate = (knowing = true, n: number = GAMES.n, seed: number = GAMES.seed): Game[] => {
  const r = mulberry32(seed + (knowing ? 0 : 100));
  return Array.from({ length: n }, () => {
    const car = Math.floor(r() * 3);
    const pick = Math.floor(r() * 3);
    const others = [0, 1, 2].filter((d) => d !== pick);
    const candidates = knowing ? others.filter((d) => d !== car) : others;
    const open = candidates[Math.floor(r() * candidates.length)];
    const other = others.find((d) => d !== open)!;
    return { stayWin: pick === car, switchWin: other === car, goatShown: open !== car };
  });
};

// 前 k 局的累计胜局数（随手开门版只统计开到羊的局）
export const tally = (games: Game[], k = games.length) => {
  const g = games.slice(0, k).filter((x) => x.goatShown);
  return { games: g.length, stay: g.filter((x) => x.stayWin).length, swap: g.filter((x) => x.switchWin).length };
};

export const stats = () => {
  const a = tally(simulate(true));
  const b = tally(simulate(false));
  return { stay: a.stay, swap: a.swap, randomGames: b.games, randomStayPct: Math.round((b.stay / b.games) * 100), randomSwapPct: Math.round((b.swap / b.games) * 100) };
};
