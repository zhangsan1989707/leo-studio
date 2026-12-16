// {{ID}}：纯计算。画面上的每个数字都从这里来，并由 {{LIB}}.test.ts 覆盖。
// 默认实现是“结果 = 稳定因素 + 随机因素，连测两次”的模型，按本期内容改写。
import { mulberry32 } from "./random";

export const gaussian = (seed: number) => {
  const r = mulberry32(seed);
  return () => Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(2 * Math.PI * r());
};
export const mean = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
export const round1 = (x: number) => Math.round(x * 10) / 10;

export const MODEL = { n: 1000, base: 70, baseSd: 8, noiseSd: 7, seed: 1, pick: 50 } as const;

export const simulate = (m = MODEL) => {
  const g = gaussian(m.seed);
  const stable = Array.from({ length: m.n }, () => m.base + m.baseSd * g());
  const s1 = stable.map((s) => s + m.noiseSd * g());
  const s2 = stable.map((s) => s + m.noiseSd * g());
  return { stable, s1, s2 };
};

const topIds = (xs: number[], n: number) => xs.map((v, i) => [v, i] as const).sort((a, b) => b[0] - a[0] || a[1] - b[1]).slice(0, n).map((x) => x[1]);

export const stats = () => {
  const { s1, s2 } = simulate();
  const top = topIds(s1, MODEL.pick);
  return {
    top,
    topFirst: round1(mean(top.map((i) => s1[i]))),
    topSecond: round1(mean(top.map((i) => s2[i]))),
  };
};
