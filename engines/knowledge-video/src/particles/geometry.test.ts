import { describe, expect, it } from "vitest";
import { breathe, cloud, fitShape, gather, matchPoints, morph, sampleMask, scatter, totalCost } from "./geometry";

// 64×32 的掩膜：左半边一个实心方块
const makeMask = () => {
  const w = 64;
  const h = 32;
  const m = new Uint8Array(w * h);
  for (let y = 4; y < 28; y++) for (let x = 4; x < 28; x++) m[y * w + x] = 1;
  return { m, w, h };
};

describe("sampleMask", () => {
  it("恰好 n 个点，且都在形状内", () => {
    const { m, w, h } = makeMask();
    const s = sampleMask(m, w, h, 300, 1);
    expect(s.pts.length).toBe(300);
    for (const p of s.pts) {
      expect(Math.abs(p.x)).toBeLessThanOrEqual(0.5 + 1e-9);
      expect(Math.abs(p.y)).toBeLessThanOrEqual(0.5 + 1e-9);
    }
    expect(s.w).toBeCloseTo(1);
    expect(s.h).toBeCloseTo(1);
  });
  it("固定种子结果一致", () => {
    const { m, w, h } = makeMask();
    expect(sampleMask(m, w, h, 100, 5).pts).toEqual(sampleMask(m, w, h, 100, 5).pts);
  });
  it("空掩膜报错", () => expect(() => sampleMask(new Uint8Array(4), 2, 2, 10, 1)).toThrow());
  it("fitShape 放到指定框内", () => {
    const { m, w, h } = makeMask();
    const pts = fitShape(sampleMask(m, w, h, 100, 1), 500, 300, 200);
    for (const p of pts) {
      expect(p.x).toBeGreaterThanOrEqual(400 - 1e-6);
      expect(p.x).toBeLessThanOrEqual(600 + 1e-6);
    }
  });
});

describe("matchPoints", () => {
  const a = cloud(800, 0, 0, 300, 300, 1);
  const b = cloud(800, 0, 0, 300, 300, 2);
  const m = matchPoints(a, b, 3);
  it("结果是 B 的一个排列", () => {
    const key = (p: { x: number; y: number }) => `${p.x},${p.y}`;
    expect(m.map(key).sort()).toEqual(b.map(key).sort());
  });
  it("总移动距离远小于随机配对", () => {
    expect(totalCost(a, m)).toBeLessThan(totalCost(a, b) * 0.2);
  });
  it("点数不一致时报错", () => expect(() => matchPoints(a, b.slice(1))).toThrow());
});

describe("运动", () => {
  const a = cloud(50, 0, 0, 100, 100, 1);
  const b = cloud(50, 500, 500, 100, 100, 2);
  it("morph 端点", () => {
    expect(morph(a, b, 0)).toEqual(a);
    expect(morph(a, b, 1)).toEqual(b);
  });
  it("morph 中途在两者之间", () => {
    const mid = morph(a, b, 0.5);
    const cx = mid.reduce((s, p) => s + p.x, 0) / mid.length;
    expect(cx).toBeGreaterThan(50);
    expect(cx).toBeLessThan(500);
  });
  it("scatter / gather", () => {
    expect(scatter(a, 0)).toEqual(a);
    expect(gather(a, 1)).toEqual(a);
    expect(totalCost(a, scatter(a, 1))).toBeGreaterThan(0);
  });
  it("breathe 振幅有界且确定", () => {
    const s = breathe(a, 37, 2);
    s.forEach((p, i) => {
      expect(Math.abs(p.x - a[i].x)).toBeLessThanOrEqual(2);
      expect(Math.abs(p.y - a[i].y)).toBeLessThanOrEqual(2);
    });
    expect(breathe(a, 37, 2)).toEqual(s);
  });
});

describe("galaxy / ring", async () => {
  const { galaxy, ring } = await import("./geometry");
  it("galaxy 点数正确、在半径内、固定种子可复现", () => {
    const g = galaxy(1000, 100, 100, 200, 3);
    expect(g).toHaveLength(1000);
    for (const p of g) expect(Math.hypot(p.x - 100, (p.y - 100) / 0.55)).toBeLessThanOrEqual(200 + 1e-6);
    expect(galaxy(1000, 100, 100, 200, 3)).toEqual(g);
  });
  it("ring 落在椭圆上", () => {
    for (const p of ring(64, 0, 0, 50, 30)) expect((p.x / 50) ** 2 + (p.y / 30) ** 2).toBeCloseTo(1, 6);
  });
});
