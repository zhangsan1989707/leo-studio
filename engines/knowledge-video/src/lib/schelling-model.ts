// 012：谢林隔离模型（Schelling's Segregation Model, 1971）纯计算模块
import { mulberry32 } from "./random";

export type Cell = 0 | 1 | 2; // 0=空位, 1=红方, 2=蓝方

export interface SchellingSnapshot {
  step: number;
  grid: Cell[];
  sameNeighborPct: number;
  unhappyCount: number;
}

function sameRatio(grid: Cell[], size: number, idx: number): number {
  const c = grid[idx];
  if (c === 0) return 1;
  const r = Math.floor(idx / size);
  const col = idx % size;
  let same = 0;
  let total = 0;
  for (let dr = -1; dr <= 1; dr++) {
    for (let dc = -1; dc <= 1; dc++) {
      if (dr === 0 && dc === 0) continue;
      const nr = r + dr;
      const nc = col + dc;
      if (nr >= 0 && nr < size && nc >= 0 && nc < size) {
        const v = grid[nr * size + nc];
        if (v !== 0) {
          total++;
          if (v === c) same++;
        }
      }
    }
  }
  return total === 0 ? 1 : same / total;
}

function measureGrid(grid: Cell[], size: number, threshold: number) {
  let sumRatio = 0;
  let agents = 0;
  let unhappy = 0;
  for (let i = 0; i < grid.length; i++) {
    if (grid[i] === 0) continue;
    agents++;
    const sr = sameRatio(grid, size, i);
    sumRatio += sr;
    if (sr < threshold) unhappy++;
  }
  return {
    sameNeighborPct: Math.round((sumRatio / Math.max(1, agents)) * 100),
    unhappyCount: unhappy,
  };
}

/** 运行 16×16 谢林隔离模拟（阈值 33.3% = 只需 1/3 同类邻居） */
export function simulateSchelling(size = 16, threshold = 0.34, maxSteps = 20, seed = 1971): {
  size: number;
  thresholdPct: number;
  snapshots: SchellingSnapshot[];
  initialSamePct: number;
  finalSamePct: number;
} {
  const rng = mulberry32(seed);
  const total = size * size;
  const grid: Cell[] = new Array<Cell>(total).fill(0);
  // 42% 红, 42% 蓝, 16% 空位
  const nEach = Math.floor(total * 0.42);
  const bag: Cell[] = [
    ...new Array<Cell>(nEach).fill(1),
    ...new Array<Cell>(nEach).fill(2),
    ...new Array<Cell>(total - nEach * 2).fill(0),
  ];
  for (let i = bag.length - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [bag[i], bag[j]] = [bag[j], bag[i]];
  }
  for (let i = 0; i < total; i++) grid[i] = bag[i];

  const snapshots: SchellingSnapshot[] = [];
  const m0 = measureGrid(grid, size, threshold);
  snapshots.push({ step: 0, grid: [...grid], ...m0 });

  for (let step = 1; step <= maxSteps; step++) {
    const unhappyIdxs: number[] = [];
    const empties: number[] = [];
    for (let i = 0; i < total; i++) {
      if (grid[i] === 0) empties.push(i);
      else if (sameRatio(grid, size, i) < threshold) unhappyIdxs.push(i);
    }
    if (unhappyIdxs.length === 0) {
      snapshots.push({ step, grid: [...grid], ...measureGrid(grid, size, threshold) });
      continue;
    }
    for (let i = unhappyIdxs.length - 1; i > 0; i--) {
      const j = Math.floor(rng() * (i + 1));
      [unhappyIdxs[i], unhappyIdxs[j]] = [unhappyIdxs[j], unhappyIdxs[i]];
    }
    for (const idx of unhappyIdxs) {
      if (empties.length === 0) break;
      const pick = Math.floor(rng() * empties.length);
      const target = empties[pick];
      grid[target] = grid[idx];
      grid[idx] = 0;
      empties[pick] = idx;
    }
    snapshots.push({ step, grid: [...grid], ...measureGrid(grid, size, threshold) });
  }

  return {
    size,
    thresholdPct: Math.round(threshold * 100),
    snapshots,
    initialSamePct: snapshots[0].sameNeighborPct,
    finalSamePct: snapshots[snapshots.length - 1].sameNeighborPct,
  };
}

export const SCHELLING_FACTS = {
  year: 1971,
  nobelYear: 2005,
};
