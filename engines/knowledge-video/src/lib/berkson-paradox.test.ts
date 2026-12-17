import { describe, expect, it } from "vitest";
import script from "../../episodes/006-berkson-paradox/script.json";
import { BERKSON_1946, simulateBerkson } from "./berkson-paradox";

describe("006 berkson-paradox", () => {
  it("matches 1946 hospital facts and simulated collider bias", () => {
    const sim = simulateBerkson();
    expect(BERKSON_1946.year).toBe(1946);
    expect(BERKSON_1946.hospitalDiabeticRate).toBe(4.86);
    expect(BERKSON_1946.hospitalControlRate).toBe(3.28);
    expect(sim.allR).toBe(0.08);
    expect(sim.selectedR).toBe(-0.5);
    expect(sim.selectedCount).toBe(66);
    expect(sim.topBothCount).toBe(10);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["1946", "4.86", "3.28", "200", "100", "0.08", "115", "66", "0.50", "80", "10"]) {
      expect(allText).toContain(num);
    }
  });
});
