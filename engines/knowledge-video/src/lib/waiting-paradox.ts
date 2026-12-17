// 004：《为什么你等公交，总是刚走一辆？》（检查悖论 / 等车悖论）核心数学模型
import { mulberry32 } from "./random";

export const WAITING_FACTS = {
  fellerYear: 1966,
  fellerAuthor: "William Feller",
  vanderplasYear: 2018,
  scheduledMeanMin: 10,
  regularWaitMin: 5.0,
  alternatingShortMin: 2,
  alternatingLongMin: 18,
  alternatingLongSharePct: 90,
  alternatingWaitMin: 8.2,
  poissonWaitMin: 10.0,
} as const;

/** 更新过程检查悖论精确公式：E[W] = μ/2 + σ² / (2μ) */
export function expectedWaitTime(meanHeadway: number, stdHeadway: number): number {
  return meanHeadway / 2 + (stdHeadway * stdHeadway) / (2 * meanHeadway);
}

/** 计算一组发车间隔下，随机到达乘客落入每个间隔的概率与期望等待时间 */
export function analyzeIntervals(gaps: number[]) {
  const sum = gaps.reduce((a, b) => a + b, 0);
  const mean = sum / gaps.length;
  const variance = gaps.reduce((acc, g) => acc + (g - mean) ** 2, 0) / gaps.length;
  const std = Math.sqrt(variance);
  const wait = expectedWaitTime(mean, std);
  const longGap = Math.max(...gaps);
  const longTotal = gaps.filter((g) => g === longGap).reduce((a, b) => a + b, 0);
  return {
    mean,
    variance,
    std,
    expectedWait: Math.round(wait * 100) / 100,
    longGapProbPct: Math.round((longTotal / sum) * 1000) / 10,
  };
}

/** 确定性 40 位随机乘客落点模拟（在交替 2 分钟 / 18 分钟的时间轴上） */
export function simulatePassengerDrops(seed = 2018, count = 40) {
  const rng = mulberry32(seed);
  // 3 个完整周期：[2, 18, 2, 18, 2, 18] 总计 60 分钟
  const gaps = [2, 18, 2, 18, 2, 18];
  const boundaries = [0];
  for (const g of gaps) boundaries.push(boundaries[boundaries.length - 1] + g);

  const drops: { t: number; inLong: boolean; wait: number }[] = [];
  for (let i = 0; i < count; i++) {
    const t = rng() * 60;
    let idx = 0;
    while (idx < gaps.length - 1 && t >= boundaries[idx + 1]) idx++;
    const wait = boundaries[idx + 1] - t;
    drops.push({ t, inLong: gaps[idx] === 18, wait });
  }
  const inLongCount = drops.filter((d) => d.inLong).length;
  const avgWait = drops.reduce((a, d) => a + d.wait, 0) / drops.length;
  return { gaps, boundaries, drops, inLongCount, avgWait: Math.round(avgWait * 10) / 10 };
}
