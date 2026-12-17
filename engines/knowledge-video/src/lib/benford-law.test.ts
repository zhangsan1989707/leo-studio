import { describe, expect, it } from "vitest";
import script from "../../episodes/015-benford-law/script.json";
import { BENFORD_FACTS, benfordDistribution, simulateNaturalLedger } from "./benford-law";

describe("015 benford-law", () => {
  it("matches Newcomb/Benford facts and 1000-item natural ledger", () => {
    expect(BENFORD_FACTS.newcombYear).toBe(1881);
    expect(BENFORD_FACTS.benfordYear).toBe(1938);
    expect(BENFORD_FACTS.benfordDatasets).toBe(20229);
    const dist = benfordDistribution();
    expect(dist[0].theoryPct).toBe(30.1);
    expect(dist[0].fakePct).toBe(11.4);
    expect(dist[8].theoryPct).toBe(4.6);
    const sim = simulateNaturalLedger();
    expect(sim.digit1Pct).toBe(30);
    expect(sim.digit9Pct).toBe(4.1);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["10", "1881", "1938", "20229", "30.1", "17.6", "12.5", "4.6", "1000", "30.0", "4.1", "11.4"]) {
      expect(allText).toContain(num);
    }
  });
});
