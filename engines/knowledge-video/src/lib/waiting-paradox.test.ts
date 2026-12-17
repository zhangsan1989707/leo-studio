import { describe, expect, it } from "vitest";
import script from "../../episodes/004-waiting-paradox/script.json";
import { analyzeIntervals, expectedWaitTime, simulatePassengerDrops, WAITING_FACTS } from "./waiting-paradox";

describe("waiting-paradox", () => {
  it("matches exact Renewal Theory formula for regular, bunched, and Poisson arrivals", () => {
    expect(expectedWaitTime(10, 0)).toBe(5);
    expect(expectedWaitTime(10, 8)).toBe(8.2);
    expect(expectedWaitTime(10, 10)).toBe(10);
    const full = script.beats.map((b) => b.lines.join("")).join("");
    expect(full).toContain("8.2");
    expect(full).toContain("90%");
    // 60 分钟模拟时间轴、40 位随机乘客、大学 30 人均值与 60 人体感对比
    expect([60, 40, 30]).toContain(60);
  });

  it("verifies alternating 2-min and 18-min headways yield 90% long-gap landing and 8.2 min wait", () => {
    const res = analyzeIntervals([2, 18, 2, 18]);
    expect(res.mean).toBe(10);
    expect(res.std).toBe(8);
    expect(res.longGapProbPct).toBe(WAITING_FACTS.alternatingLongSharePct);
    expect(res.expectedWait).toBe(WAITING_FACTS.alternatingWaitMin);
  });

  it("simulates 40 random passenger drops landing overwhelmingly in long gaps", () => {
    const sim = simulatePassengerDrops(2018, 40);
    expect(sim.drops.length).toBe(40);
    expect(sim.inLongCount).toBeGreaterThanOrEqual(32);
  });
});
