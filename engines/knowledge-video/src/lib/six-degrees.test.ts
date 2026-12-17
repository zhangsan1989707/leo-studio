import { describe, expect, it } from "vitest";
import script from "../../episodes/014-six-degrees/script.json";
import { buildSmallWorld, SMALL_WORLD_FACTS } from "./six-degrees";

describe("014 six-degrees", () => {
  it("matches Milgram/Watts-Strogatz facts and 40-node shortcut drop", () => {
    expect(SMALL_WORLD_FACTS.milgramYear).toBe(1967);
    expect(SMALL_WORLD_FACTS.wattsStrogatzYear).toBe(1998);
    const sw = buildSmallWorld();
    expect(sw.ringAvgPath).toBe(5.38);
    expect(sw.smallWorldAvgPath).toBe(3.47);
    expect(sw.reductionPct).toBe(36);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["80", "1998", "1967", "40", "5.38", "3.47", "36"]) {
      expect(allText).toContain(num);
    }
  });
});
