import { describe, expect, it } from "vitest";
import script from "../../episodes/013-secretary-problem/script.json";
import { computeSecretaryCurve, exactSecretaryWinProb, SECRETARY_FACTS } from "./secretary-problem";

describe("013 secretary-problem", () => {
  it("matches Gardner 1960 and exact 37% optimal stopping curve", () => {
    expect(SECRETARY_FACTS.gardnerYear).toBe(1960);
    const c = computeSecretaryCurve(100);
    expect(c.bestR).toBe(37);
    expect(c.bestProbPct).toBe(37.1);
    expect(c.asymptoticPct).toBe(36.79);
    expect(Math.round(exactSecretaryWinProb(100, 10) * 100)).toBe(23);
    expect(Math.round(exactSecretaryWinProb(100, 80) * 100)).toBe(18);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["37", "1960", "100", "10", "23", "80", "18", "37.1", "36.79", "25", "11", "12"]) {
      expect(allText).toContain(num);
    }
  });
});
