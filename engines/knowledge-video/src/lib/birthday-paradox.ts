// 005：《为什么 23 个人里，就有一半概率同月同日生？》（生日悖论）核心数学模型
export const BIRTHDAY_FACTS = {
  vonMisesYear: 1939,
  worldCupYear: 2014,
  worldCupTeams: 32,
  worldCupSquadSize: 23,
  worldCupMatchedTeams: 16,
  daysInYear: 365,
} as const;

/** 计算 n 个人中两两配对的总对数 C(n, 2) = n*(n-1)/2 */
export function pairCount(n: number): number {
  return (n * (n - 1)) / 2;
}

/** 精确计算 n 个人中至少有两人同月同日生的概率（365 天均匀分布） */
export function birthdayMatchProb(n: number, days = 365): number {
  if (n <= 1) return 0;
  if (n > days) return 1;
  let noMatch = 1;
  for (let i = 0; i < n; i++) {
    noMatch *= (days - i) / days;
  }
  return 1 - noMatch;
}

/** 生成 1..maxN 的概率曲线采样点 */
export function birthdayCurve(maxN = 70) {
  return Array.from({ length: maxN }, (_, i) => {
    const n = i + 1;
    return {
      n,
      pairs: pairCount(n),
      probPct: Math.round(birthdayMatchProb(n) * 10000) / 100,
    };
  });
}
