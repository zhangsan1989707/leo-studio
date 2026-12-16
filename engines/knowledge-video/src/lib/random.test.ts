import { describe, expect, it } from "vitest";
import { mulberry32, noise1, rand01, shuffle } from "./random";

describe("random", () => {
  it("同种子同序列", () => {
    const a = mulberry32(42);
    const b = mulberry32(42);
    for (let i = 0; i < 10; i++) expect(a()).toBe(b());
  });
  it("rand01 稳定且在 [0,1)", () => {
    expect(rand01(1, 5)).toBe(rand01(1, 5));
    for (let i = 0; i < 100; i++) {
      const v = rand01(7, i);
      expect(v).toBeGreaterThanOrEqual(0);
      expect(v).toBeLessThan(1);
    }
  });
  it("noise1 连续", () => expect(Math.abs(noise1(3, 1.5) - noise1(3, 1.5001))).toBeLessThan(0.01));
  it("shuffle 是排列", () => expect(shuffle([1, 2, 3, 4, 5], 9).sort()).toEqual([1, 2, 3, 4, 5]));
});
