// 003：《为什么二战战机，要给没弹孔的地方加装甲？》（幸存者偏差）核心数学模型与历史数据
import { mulberry32 } from "./random";

export const WALD_FACTS = {
  year: 1943,
  author: "Abraham Wald",
  org: "Columbia University SRG",
  engineHolesPerSqFt: 1.11,
  fuelHolesPerSqFt: 1.55,
  fuselageHolesPerSqFt: 1.73,
  restHolesPerSqFt: 1.80,
} as const;

export interface HitPoint {
  x: number;
  y: number;
  zone: "engine" | "wing" | "fuselage";
  survived: boolean;
}

export interface BomberSimResult {
  totalSorties: number;
  survivedSorties: number;
  lostSorties: number;
  hits: HitPoint[];
  /** 返航机中引擎中弹占比 */
  survivorEngineShare: number;
  /** 坠毁机中引擎中弹占比 */
  lostEngineShare: number;
}

/**
 * 确定性 200 架次轰炸机中弹模拟：
 * 炮火均匀打在机翼、机身、引擎三个区域，
 * 但击中引擎致死率 88%，击中机翼/机身致死率仅 12%。
 */
export function simulateBomberSorties(seed = 1943, totalSorties = 200): BomberSimResult {
  const rng = mulberry32(seed);
  const hits: HitPoint[] = [];
  let survivedSorties = 0;
  let lostSorties = 0;
  let survEng = 0;
  let lostEng = 0;

  // 飞机简图中心 (960, 445)
  for (let i = 0; i < totalSorties; i++) {
    const r = rng();
    let zone: "engine" | "wing" | "fuselage";
    let x = 960;
    let y = 445;

    if (r < 0.28) {
      zone = "engine";
      // 左右双发引擎舱位置
      const side = rng() < 0.5 ? -1 : 1;
      x = 960 + side * (125 + (rng() - 0.5) * 44);
      y = 395 + (rng() - 0.5) * 58;
    } else if (r < 0.66) {
      zone = "wing";
      const side = rng() < 0.5 ? -1 : 1;
      x = 960 + side * (165 + rng() * 195);
      y = 408 + (rng() - 0.5) * 56;
    } else {
      zone = "fuselage";
      x = 960 + (rng() - 0.5) * 44;
      y = 265 + rng() * 355;
    }

    const fatalProb = zone === "engine" ? 0.88 : 0.12;
    const survived = rng() >= fatalProb;
    if (survived) {
      survivedSorties++;
      if (zone === "engine") survEng++;
    } else {
      lostSorties++;
      if (zone === "engine") lostEng++;
    }
    hits.push({ x, y, zone, survived });
  }

  return {
    totalSorties,
    survivedSorties,
    lostSorties,
    hits,
    survivorEngineShare: Math.round((survEng / Math.max(1, survivedSorties)) * 1000) / 10,
    lostEngineShare: Math.round((lostEng / Math.max(1, lostSorties)) * 1000) / 10,
  };
}
