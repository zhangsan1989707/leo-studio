import { describe, expect, it } from "vitest";
import script from "../../episodes/008-regression-mean/script.json";
import { REGRESSION_FACTS, simulateFlights } from "./regression-mean";

describe("008 regression-mean", () => {
  it("matches Galton/Kahneman facts and simulated regression", () => {
    expect(REGRESSION_FACTS.galtonYear).toBe(1886);
    expect(REGRESSION_FACTS.kahnemanYear).toBe(1973);
    expect(REGRESSION_FACTS.nobelYear).toBe(2002);
    const sim = simulateFlights();
    expect(sim.praisedDropAvg).toBe(-14);
    expect(sim.scoldedGainAvg).toBe(14.1);
    expect(sim.praisedDropRatePct).toBe(92);
    expect(sim.scoldedGainRatePct).toBe(86);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["1973", "120", "75", "88", "62", "92", "14", "86", "14.1", "1886", "2002"]) {
      expect(allText).toContain(num);
    }
  });
});
