// 固定种子的伪随机数。所有随机效果都必须走这里，保证每次渲染一致。

export const mulberry32 = (seed: number) => {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

// 由字符串得到稳定的种子
export const hashSeed = (s: string) => {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return h >>> 0;
};

// 无状态取值：同一个 (seed, i) 永远得到同一个 [0,1) 数
export const rand01 = (seed: number, i: number) => mulberry32(hashSeed(`${seed}:${i}`))();

// 一维平滑噪声（值噪声 + 余弦插值），用于呼吸抖动和漂浮
export const noise1 = (seed: number, x: number) => {
  const i = Math.floor(x);
  const f = x - i;
  const a = rand01(seed, i);
  const b = rand01(seed, i + 1);
  const u = (1 - Math.cos(f * Math.PI)) / 2;
  return a * (1 - u) + b * u;
};

export const shuffle = <T>(arr: T[], seed: number): T[] => {
  const out = arr.slice();
  const r = mulberry32(seed);
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(r() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
};
