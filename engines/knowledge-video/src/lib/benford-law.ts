// 015：本福特定律（Benford's Law）纯计算模块
import { mulberry32 } from "./random";

/** 理论本福特首位数字概率 P(d) = log10(1 + 1/d) */
export function benfordProb(d: number): number {
  return Math.log10(1 + 1 / d);
}

export function benfordDistribution(): { digit: number; theoryPct: number; fakePct: number }[] {
  // 人工编造的“自以为随机”首位分布（偏向中间数字 4-7，1 开头严重偏低）
  const fake = [11.4, 12.1, 13.8, 14.6, 13.2, 11.9, 10.2, 7.6, 5.2];
  return Array.from({ length: 9 }, (_, i) => {
    const d = i + 1;
    return {
      digit: d,
      theoryPct: Math.round(benfordProb(d) * 1000) / 10,
      fakePct: fake[i],
    };
  });
}

/** 模拟 1000 个跨量级增长账目（如复利/指数增长）的首位数字分布，验证自动贴合本福特 */
export function simulateNaturalLedger(count = 1000, seed = 1938): {
  countsPct: number[];
  digit1Pct: number;
  digit9Pct: number;
} {
  const rng = mulberry32(seed);
  const counts = new Array<number>(9).fill(0);
  for (let i = 0; i < count; i++) {
    // 对数均匀分布 10^[1, 5] 模拟跨量级真实财务/自然数据
    const val = Math.pow(10, 1 + rng() * 4);
    const first = Number(String(Math.floor(val))[0]);
    if (first >= 1 && first <= 9) counts[first - 1]++;
  }
  const countsPct = counts.map((c) => Math.round((c / count) * 1000) / 10);
  return { countsPct, digit1Pct: countsPct[0], digit9Pct: countsPct[8] };
}

export const BENFORD_FACTS = {
  newcombYear: 1881,
  benfordYear: 1938,
  benfordDatasets: 20229,
  digit1TheoryPct: 30.1,
  digit9TheoryPct: 4.6,
};
