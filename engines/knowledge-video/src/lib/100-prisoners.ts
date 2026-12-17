// 007：100 囚徒问题（100 Prisoners Problem）纯计算模块
import { mulberry32 } from "./random";

/** 精确理论成功概率：1 - (H_n - H_{n/2}) */
export function exactLoopWinProb(n = 100): number {
  const half = Math.floor(n / 2);
  let fail = 0;
  for (let k = half + 1; k <= n; k++) {
    fail += 1 / k;
  }
  return 1 - fail;
}

/** 盲抽全员生还概率 (1/2)^n */
export function randomWinProb(n = 100): number {
  return Math.pow(0.5, n);
}

/** 生成一组 1..n 的随机抽屉置换并拆解成所有置换环 */
export function buildBoxes(n = 100, seed = 2003): {
  boxes: number[]; // boxes[i] = 抽屉 i+1 里的纸条编号 (1..n)
  cycles: number[][];
  maxCycleLen: number;
  allSurvive: boolean;
} {
  const rng = mulberry32(seed);
  const boxes = Array.from({ length: n }, (_, i) => i + 1);
  for (let i = n - 1; i > 0; i--) {
    const j = Math.floor(rng() * (i + 1));
    [boxes[i], boxes[j]] = [boxes[j], boxes[i]];
  }
  const visited = new Array<boolean>(n).fill(false);
  const cycles: number[][] = [];
  for (let i = 0; i < n; i++) {
    if (visited[i]) continue;
    const cyc: number[] = [];
    let cur = i;
    while (!visited[cur]) {
      visited[cur] = true;
      cyc.push(cur + 1);
      cur = boxes[cur] - 1;
    }
    cycles.push(cyc);
  }
  cycles.sort((a, b) => b.length - a.length);
  const maxCycleLen = cycles[0]?.length ?? 0;
  return { boxes, cycles, maxCycleLen, allSurvive: maxCycleLen <= n / 2 };
}

/** 蒙特卡洛验证闭环策略胜率 */
export function simulatePrisoners(trials = 2000, n = 100, seed = 2026): {
  trials: number;
  loopWins: number;
  loopRatePct: number;
} {
  let wins = 0;
  for (let t = 0; t < trials; t++) {
    if (buildBoxes(n, seed + t * 31).allSurvive) wins++;
  }
  return {
    trials,
    loopWins: wins,
    loopRatePct: Math.round((wins / trials) * 10000) / 100,
  };
}

export const PRISONER_CONSTS = {
  year: 2003,
  n: 100,
  opens: 50,
  exactPct: Math.round(exactLoopWinProb(100) * 10000) / 100, // 31.18%
  asymptoticPct: Math.round((1 - Math.LN2) * 10000) / 100, // 30.69%
  swapBoxesToGuarantee: 2,
};
