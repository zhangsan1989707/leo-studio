// 002：《为什么多修一条路，反而更堵车？》（布雷斯悖论）核心数学模型与历史事实
export const BRAESS_FACTS = {
  paperYear: 1968,
  author: "Dietrich Braess",
  journal: "Unternehmensforschung",
  totalCars: 4000,
  fixedRoadMin: 45,
  beforeSplitCars: 2000,
  beforeTimeMin: 65, // 2000/100 + 45 = 65
  firstSwitcherMin: 40, // 2000/100 + 0 + 2000/100 = 40
  afterTimeMin: 80, // 4000/100 + 0 + 4000/100 = 80
  extraDelayMin: 15,
  nycYear: 1990,
  seoulYear: 2003,
  seoulDailyCars: 168000,
} as const;

export interface BraessState {
  totalCars: number;
  shortcutOpen: boolean;
  /** 走上路 S->A->E 的车流 */
  topCars: number;
  /** 走下路 S->B->E 的车流 */
  bottomCars: number;
  /** 走捷径 S->A->B->E 的车流 */
  shortcutCars: number;
  /** 每条路当前耗时（分钟） */
  timeTop: number;
  timeBottom: number;
  timeShortcut: number | null;
  /** 系统平均通勤耗时 */
  avgTime: number;
}

/**
 * 经典 4 节点布雷斯路网：
 * S -> A 耗时 = flow(S->A) / 100
 * A -> E 耗时 = 45 分钟（宽阔高速）
 * S -> B 耗时 = 45 分钟（宽阔高速）
 * B -> E 耗时 = flow(B->E) / 100
 * 可选捷径 A -> B 耗时 = 0 分钟（单向瞬移高架）
 */
export function evaluateBraess(
  topCars: number,
  bottomCars: number,
  shortcutCars: number,
  shortcutOpen: boolean
): BraessState {
  const totalCars = topCars + bottomCars + shortcutCars;
  const flowSA = topCars + shortcutCars;
  const flowBE = bottomCars + shortcutCars;
  const tSA = flowSA / 100;
  const tBE = flowBE / 100;
  const timeTop = tSA + 45;
  const timeBottom = 45 + tBE;
  const timeShortcut = shortcutOpen ? tSA + tBE : null;
  const totalTime =
    topCars * timeTop +
    bottomCars * timeBottom +
    (shortcutOpen ? shortcutCars * (timeShortcut ?? 0) : 0);
  return {
    totalCars,
    shortcutOpen,
    topCars,
    bottomCars,
    shortcutCars,
    timeTop,
    timeBottom,
    timeShortcut,
    avgTime: totalCars > 0 ? totalTime / totalCars : 0,
  };
}

/** 求解 4000 辆车在无捷径 vs 有捷径下的纳什均衡 */
export function braessEquilibrium(totalCars = 4000) {
  const before = evaluateBraess(totalCars / 2, totalCars / 2, 0, false);
  const firstMover = evaluateBraess(totalCars / 2 - 1, totalCars / 2, 1, true);
  const after = evaluateBraess(0, 0, totalCars, true);
  return {
    before,
    firstMover,
    after,
    delayIncrease: after.avgTime - before.avgTime,
    delayPct: Math.round(((after.avgTime - before.avgTime) / before.avgTime) * 1000) / 10,
  };
}
