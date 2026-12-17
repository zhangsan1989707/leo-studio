import { describe, expect, it } from "vitest";
import script from "../../episodes/007-100-prisoners/script.json";
import { PRISONER_CONSTS, simulatePrisoners } from "./100-prisoners";

describe("007 100-prisoners", () => {
  it("matches exact harmonic probability and 1000-trial simulation", () => {
    expect(PRISONER_CONSTS.year).toBe(2003);
    expect(PRISONER_CONSTS.exactPct).toBe(31.18);
    expect(PRISONER_CONSTS.asymptoticPct).toBe(30.69);
    const sim = simulatePrisoners(1000);
    expect(sim.loopWins).toBe(329);
    expect(sim.loopRatePct).toBe(32.9);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["100", "50", "31.18", "2003", "30", "1000", "329", "32.9", "30.69"]) {
      expect(allText).toContain(num);
    }
  });
});
