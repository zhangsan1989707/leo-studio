// 010：凯利公式与遍历性悖论（Kelly Criterion & Ergodicity）纯计算模块
import { mulberry32 } from "./random";

/** 抛硬币局：每次押仓位 f，赢 +50%，输 -40%（均等 50/50 概率） */
export const COIN_GAME = {
  winGain: 0.5, // +50%
  lossDrop: 0.4, // -40%
  pWin: 0.5,
  arithmeticEvPct: 5, // (0.5*0.5 - 0.5*0.4) = +5%
};

/** 满仓（f=1）下 1 轮几何乘数：sqrt(1.5 * 0.6) = sqrt(0.9) ≈ 0.9487 */
export function geoMultiplier(f: number): number {
  return Math.sqrt((1 + f * COIN_GAME.winGain) * (1 - f * COIN_GAME.lossDrop));
}

/** 凯利最优仓位：f* = p/a - q/b (a=lossDrop=0.4, b=winGain=0.5) => 0.5/0.4 - 0.5/0.5 = 0.25 (25%) */
export function kellyOptimalFraction(): number {
  return COIN_GAME.pWin / COIN_GAME.lossDrop - (1 - COIN_GAME.pWin) / COIN_GAME.winGain;
}

/** 模拟 100 轮资金轨迹（满仓 vs 凯利 25% 仓位 vs 1000 平行宇宙算术均值） */
export function simulateKellyTrajectories(rounds = 60, seed = 1956): {
  allInPath: number[];
  kellyPath: number[];
  ensembleMeanPath: number[];
  allInEnd: number;
  kellyEnd: number;
  ensembleEnd: number;
  ruinSharePct: number;
} {
  const rng = mulberry32(seed);
  const fStar = kellyOptimalFraction(); // 0.25
  const allInPath = [100];
  const kellyPath = [100];
  const ensembleMeanPath = [100];

  for (let r = 1; r <= rounds; r++) {
    const win = rng() < 0.5;
    const prevAll = allInPath[r - 1];
    const prevKel = kellyPath[r - 1];
    allInPath.push(Math.round(prevAll * (win ? 1.5 : 0.6) * 100) / 100);
    kellyPath.push(Math.round(prevKel * (win ? 1 + fStar * 0.5 : 1 - fStar * 0.4) * 100) / 100);
    ensembleMeanPath.push(Math.round(100 * Math.pow(1.05, r) * 10) / 10);
  }

  // 统计 500 个独立满仓玩家 60 轮后低于本金 10% 的比例
  let ruined = 0;
  const players = 500;
  for (let p = 0; p < players; p++) {
    const r2 = mulberry32(seed + 1000 + p * 17);
    let w = 100;
    for (let k = 0; k < rounds; k++) {
      w *= r2() < 0.5 ? 1.5 : 0.6;
    }
    if (w < 10) ruined++;
  }

  return {
    allInPath,
    kellyPath,
    ensembleMeanPath,
    allInEnd: allInPath[rounds],
    kellyEnd: kellyPath[rounds],
    ensembleEnd: ensembleMeanPath[rounds],
    ruinSharePct: Math.round((ruined / players) * 100),
  };
}

export const KELLY_FACTS = {
  year: 1956,
  optimalPct: Math.round(kellyOptimalFraction() * 100), // 25%
  fullBetPairProduct: 0.9, // 1.5 * 0.6 = 0.90 (-10% per win+loss pair)
};
