// 006：伯克森悖论 / 碰撞偏差（Berkson's Paradox）纯计算模块
import { mulberry32 } from "./random";

export interface PersonPoint {
  id: number;
  looks: number; // 0-100
  kindness: number; // 0-100
  selected: boolean; // looks + kindness >= threshold
}

export function pearsonR(xs: number[], ys: number[]): number {
  const n = xs.length;
  if (n < 2) return 0;
  const mx = xs.reduce((a, b) => a + b, 0) / n;
  const my = ys.reduce((a, b) => a + b, 0) / n;
  let num = 0;
  let dx = 0;
  let dy = 0;
  for (let i = 0; i < n; i++) {
    const a = xs[i] - mx;
    const b = ys[i] - my;
    num += a * b;
    dx += a * a;
    dy += b * b;
  }
  return dx > 0 && dy > 0 ? num / Math.sqrt(dx * dy) : 0;
}

export function simulateBerkson(n = 200, threshold = 115, seed = 1946): {
  points: PersonPoint[];
  allR: number;
  selectedR: number;
  selectedCount: number;
  topBothCount: number;
} {
  const rng = mulberry32(seed);
  const points: PersonPoint[] = [];
  for (let i = 0; i < n; i++) {
    const looks = Math.round(rng() * 1000) / 10;
    const kindness = Math.round(rng() * 1000) / 10;
    points.push({ id: i, looks, kindness, selected: looks + kindness >= threshold });
  }
  const allR = pearsonR(
    points.map((p) => p.looks),
    points.map((p) => p.kindness)
  );
  const sel = points.filter((p) => p.selected);
  const selectedR = pearsonR(
    sel.map((p) => p.looks),
    sel.map((p) => p.kindness)
  );
  const topBothCount = points.filter((p) => p.looks >= 80 && p.kindness >= 80).length;
  return {
    points,
    allR: Math.round(allR * 100) / 100,
    selectedR: Math.round(selectedR * 100) / 100,
    selectedCount: sel.length,
    topBothCount,
  };
}

// 1946 伯克森医院胆囊炎与糖尿病经典四格表（Biometrics Bulletin 1946）
export const BERKSON_1946 = {
  year: 1946,
  hospitalDiabeticRate: 4.86, // %
  hospitalControlRate: 3.28, // %
  generalPopulationDiff: 0, // %
};
