// 009：辛普森悖论（Simpson's Paradox）纯计算模块
// 真实临床数据：Charig et al. (1986) BMJ & Julious & Mullee (1994) 肾结石手术数据

export interface GroupStat {
  label: string;
  aSuccess: number;
  aTotal: number;
  bSuccess: number;
  bTotal: number;
}

export const KIDNEY_GROUPS: GroupStat[] = [
  { label: "小结石 (<2cm)", aSuccess: 81, aTotal: 87, bSuccess: 234, bTotal: 270 },
  { label: "大结石 (≥2cm)", aSuccess: 192, aTotal: 263, bSuccess: 55, bTotal: 80 },
];

export function pct(ok: number, total: number): number {
  return Math.round((ok / total) * 1000) / 10;
}

export function computeKidneyParadox() {
  const small = KIDNEY_GROUPS[0];
  const large = KIDNEY_GROUPS[1];
  const aAllOk = small.aSuccess + large.aSuccess; // 273
  const aAllN = small.aTotal + large.aTotal; // 350
  const bAllOk = small.bSuccess + large.bSuccess; // 289
  const bAllN = small.bTotal + large.bTotal; // 350

  return {
    smallA: pct(small.aSuccess, small.aTotal), // 93.1%
    smallB: pct(small.bSuccess, small.bTotal), // 86.7%
    largeA: pct(large.aSuccess, large.aTotal), // 73.0%
    largeB: pct(large.bSuccess, large.bTotal), // 68.8%
    allA: pct(aAllOk, aAllN), // 78.0%
    allB: pct(bAllOk, bAllN), // 82.6%
    aAllOk,
    aAllN,
    bAllOk,
    bAllN,
    aLargeSharePct: Math.round((large.aTotal / aAllN) * 100), // 75%
    bLargeSharePct: Math.round((large.bTotal / bAllN) * 100), // 23%
  };
}

export const SIMPSON_FACTS = {
  simpsonYear: 1951,
  berkeleyYear: 1973,
  charigYear: 1986,
};
