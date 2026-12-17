import { describe, expect, it } from "vitest";
import script from "../../episodes/010-kelly-criterion/script.json";
import { KELLY_FACTS, simulateKellyTrajectories } from "./kelly-criterion";

describe("010 kelly-criterion", () => {
  it("matches Kelly 1956 optimal sizing and 60-round simulation", () => {
    expect(KELLY_FACTS.year).toBe(1956);
    expect(KELLY_FACTS.optimalPct).toBe(25);
    expect(KELLY_FACTS.fullBetPairProduct).toBe(0.9);
    const sim = simulateKellyTrajectories();
    expect(sim.allInEnd).toBe(1.71);
    expect(sim.kellyEnd).toBe(116.15);
    expect(sim.ensembleEnd).toBe(1867.9);
    expect(sim.ruinSharePct).toBe(56);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["50", "40", "100", "150", "0.6", "90", "0.90", "10", "60", "1867.9", "1.71", "500", "56", "1956", "25", "116.15"]) {
      expect(allText).toContain(num);
    }
  });
});
