// 013：秘书问题 / 37% 最优停止法则（Secretary Problem）纯计算模块
import { mulberry32 } from "./random";

/** 给定总数 n 与跳过前 r 个，选中全场第 1 名的精确数学概率 */
export function exactSecretaryWinProb(n: number, r: number): number {
  if (r <= 0) return 1 / n;
  if (r >= n) return 0;
  let sum = 0;
  for (let k = r + 1; k <= n; k++) {
    sum += 1 / (k - 1);
  }
  return (r / n) * sum;
}

/** 生成 0..n-1 的全部跳过阈值曲线与最优解 */
export function computeSecretaryCurve(n = 100): {
  curve: { r: number; probPct: number }[];
  bestR: number;
  bestProbPct: number;
  asymptoticPct: number;
} {
  const curve: { r: number; probPct: number }[] = [];
  let bestR = 0;
  let bestProb = 0;
  for (let r = 0; r < n; r++) {
    const p = exactSecretaryWinProb(n, r);
    if (p > bestProb) {
      bestProb = p;
      bestR = r;
    }
    curve.push({ r, probPct: Math.round(p * 10000) / 100 });
  }
  return {
    curve,
    bestR, // 37
    bestProbPct: Math.round(bestProb * 10000) / 100, // 37.10%
    asymptoticPct: Math.round((1 / Math.E) * 10000) / 100, // 36.79%
  };
}

/** 生成一组 24 位候选人可视化演示（跳过前 9 个 ≈ 37%） */
export function sampleCandidateRun(count = 24, seed = 1960): {
  scores: number[];
  skipCount: number;
  benchmark: number;
  pickedIndex: number;
  bestIndex: number;
} {
  const rng = mulberry32(seed);
  const scores = Array.from({ length: count }, () => Math.round((35 + rng() * 63) * 10) / 10);
  // 保证最佳候选人出现在后 63% 区域，清晰演示命中瞬间
  scores[16] = 98.4;
  const skipCount = Math.round(count / Math.E); // 9
  const benchmark = Math.max(...scores.slice(0, skipCount));
  let pickedIndex = count - 1;
  for (let i = skipCount; i < count; i++) {
    if (scores[i] > benchmark) {
      pickedIndex = i;
      break;
    }
  }
  const bestIndex = scores.indexOf(Math.max(...scores));
  return { scores, skipCount, benchmark, pickedIndex, bestIndex };
}

export const SECRETARY_FACTS = {
  gardnerYear: 1960,
  n: 100,
  bestSkip: 37,
  eLimitPct: 36.8,
};
