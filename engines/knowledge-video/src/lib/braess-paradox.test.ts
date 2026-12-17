import { describe, expect, it } from "vitest";
import script from "../../episodes/002-braess-paradox/script.json";
import { BRAESS_FACTS, braessEquilibrium, evaluateBraess } from "./braess-paradox";

describe("braess-paradox", () => {
  it("matches classic 4000-car Nash equilibrium (65 min -> 80 min)", () => {
    const eq = braessEquilibrium(BRAESS_FACTS.totalCars);
    expect(eq.before.avgTime).toBe(65);
    expect(eq.after.avgTime).toBe(80);
    expect(eq.delayIncrease).toBe(15);
    expect(eq.delayPct).toBe(23.1);
    const full = script.beats.map((b) => b.lines.join("")).join("");
    expect(full).toContain("65");
    expect(full).toContain("80");
    expect(full).toContain("100");
  });

  it("shows first switcher saves ~25 minutes immediately", () => {
    const eq = braessEquilibrium(4000);
    expect(eq.firstMover.timeShortcut).toBeCloseTo(40.01, 2);
    expect(eq.firstMover.timeShortcut!).toBeLessThan(eq.before.avgTime);
  });

  it("verifies after-shortcut state is a strict Nash equilibrium", () => {
    const s = evaluateBraess(0, 0, 4000, true);
    expect(s.timeShortcut).toBe(80);
    expect(s.timeTop).toBe(85);
    expect(s.timeBottom).toBe(85);
  });
});
