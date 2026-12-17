// 011：帕隆多悖论（Parrondo's Paradox）纯计算模块
// 经典双输硬币游戏：Game A (p=0.495) 必输，Game B (mod 3 时 p=0.095，否则 p=0.745) 必输，交替玩反赢！
import { mulberry32 } from "./random";

export const PARRONDO_PARAMS = {
  year: 1996,
  eps: 0.005,
  pA: 0.495,
  pB1: 0.095, // capital % 3 === 0
  pB2: 0.745, // capital % 3 !== 0
  modM: 3,
};

export function simulateParrondo(steps = 120, trials = 400, seed = 1996): {
  curveA: number[];
  curveB: number[];
  curveAB: number[];
  endA: number;
  endB: number;
  endAB: number;
} {
  const { pA, pB1, pB2, modM } = PARRONDO_PARAMS;
  const sumA = new Array<number>(steps + 1).fill(0);
  const sumB = new Array<number>(steps + 1).fill(0);
  const sumAB = new Array<number>(steps + 1).fill(0);

  for (let tr = 0; tr < trials; tr++) {
    const rA = mulberry32(seed + tr * 13);
    const rB = mulberry32(seed + 10000 + tr * 17);
    const rAB = mulberry32(seed + 20000 + tr * 19);
    let cA = 0;
    let cB = 0;
    let cAB = 0;
    for (let s = 1; s <= steps; s++) {
      cA += rA() < pA ? 1 : -1;
      const pbOnly = ((cB % modM) + modM) % modM === 0 ? pB1 : pB2;
      cB += rB() < pbOnly ? 1 : -1;
      // 随机 50/50 交替玩 A 和 B
      if (rAB() < 0.5) {
        cAB += rAB() < pA ? 1 : -1;
      } else {
        const pbMix = ((cAB % modM) + modM) % modM === 0 ? pB1 : pB2;
        cAB += rAB() < pbMix ? 1 : -1;
      }
      sumA[s] += cA;
      sumB[s] += cB;
      sumAB[s] += cAB;
    }
  }

  const curveA = sumA.map((v) => Math.round((v / trials) * 100) / 100);
  const curveB = sumB.map((v) => Math.round((v / trials) * 100) / 100);
  const curveAB = sumAB.map((v) => Math.round((v / trials) * 100) / 100);

  return {
    curveA,
    curveB,
    curveAB,
    endA: curveA[steps],
    endB: curveB[steps],
    endAB: curveAB[steps],
  };
}
