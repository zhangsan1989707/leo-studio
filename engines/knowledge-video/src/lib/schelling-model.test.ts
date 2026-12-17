import { describe, expect, it } from "vitest";
import script from "../../episodes/012-schelling-model/script.json";
import { SCHELLING_FACTS, simulateSchelling } from "./schelling-model";

describe("012 schelling-model", () => {
  it("matches Schelling 1971 threshold and 16x16 segregation jump", () => {
    expect(SCHELLING_FACTS.year).toBe(1971);
    expect(SCHELLING_FACTS.nobelYear).toBe(2005);
    const sim = simulateSchelling();
    expect(sim.thresholdPct).toBe(34);
    expect(sim.initialSamePct).toBe(49);
    expect(sim.finalSamePct).toBe(81);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["1971", "34", "16", "49", "20", "81", "2005"]) {
      expect(allText).toContain(num);
    }
  });
});
