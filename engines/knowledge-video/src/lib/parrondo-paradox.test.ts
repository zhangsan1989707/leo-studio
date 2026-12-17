import { describe, expect, it } from "vitest";
import script from "../../episodes/011-parrondo-paradox/script.json";
import { PARRONDO_PARAMS, simulateParrondo } from "./parrondo-paradox";

describe("011 parrondo-paradox", () => {
  it("matches Parrondo 1996 parameters and 400-trial simulation", () => {
    expect(PARRONDO_PARAMS.year).toBe(1996);
    const sim = simulateParrondo();
    expect(sim.endA).toBe(-1.2);
    expect(sim.endB).toBe(-1.29);
    expect(sim.endAB).toBe(0.62);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["1996", "49.5", "9.5", "74.5", "400", "120", "1.20", "1.29", "0.62"]) {
      expect(allText).toContain(num);
    }
  });
});
