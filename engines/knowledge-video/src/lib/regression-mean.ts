// 008：均值回归（Regression to the Mean）纯计算模块
import { mulberry32 } from "./random";

export interface FlightPair {
  pilot: number;
  firstScore: number;
  secondScore: number;
  delta: number;
  tag: "praised" | "scolded" | "normal";
}

function randNormal(rng: () => number): number {
  const u1 = Math.max(1e-9, rng());
  const u2 = rng();
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
}

/** 模拟 120 名飞行员两次完全独立降落（无任何表扬/训斥因果作用） */
export function simulateFlights(n = 120, mean = 75, skillSd = 6, noiseSd = 10, seed = 1973): {
  flights: FlightPair[];
  praisedDropAvg: number;
  scoldedGainAvg: number;
  praisedDropRatePct: number;
  scoldedGainRatePct: number;
} {
  const rng = mulberry32(seed);
  const flights: FlightPair[] = [];
  for (let i = 0; i < n; i++) {
    const skill = mean + randNormal(rng) * skillSd;
    const s1 = Math.max(35, Math.min(100, Math.round((skill + randNormal(rng) * noiseSd) * 10) / 10));
    const s2 = Math.max(35, Math.min(100, Math.round((skill + randNormal(rng) * noiseSd) * 10) / 10));
    const tag = s1 >= 88 ? "praised" : s1 <= 62 ? "scolded" : "normal";
    flights.push({ pilot: i + 1, firstScore: s1, secondScore: s2, delta: Math.round((s2 - s1) * 10) / 10, tag });
  }
  const praised = flights.filter((f) => f.tag === "praised");
  const scolded = flights.filter((f) => f.tag === "scolded");
  const praisedDropAvg =
    Math.round((praised.reduce((a, b) => a + b.delta, 0) / Math.max(1, praised.length)) * 10) / 10;
  const scoldedGainAvg =
    Math.round((scolded.reduce((a, b) => a + b.delta, 0) / Math.max(1, scolded.length)) * 10) / 10;
  const praisedDropRatePct = Math.round((praised.filter((f) => f.delta < 0).length / Math.max(1, praised.length)) * 100);
  const scoldedGainRatePct = Math.round((scolded.filter((f) => f.delta > 0).length / Math.max(1, scolded.length)) * 100);
  return { flights, praisedDropAvg, scoldedGainAvg, praisedDropRatePct, scoldedGainRatePct };
}

export const REGRESSION_FACTS = {
  galtonYear: 1886,
  kahnemanYear: 1973,
  nobelYear: 2002,
};
