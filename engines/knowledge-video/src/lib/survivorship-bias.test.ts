import { describe, expect, it } from "vitest";
import script from "../../episodes/003-survivorship-bias/script.json";
import { simulateBomberSorties, WALD_FACTS } from "./survivorship-bias";

describe("survivorship-bias", () => {
  it("contains exact 1943 Wald table densities", () => {
    expect(WALD_FACTS.engineHolesPerSqFt).toBe(1.11);
    expect(WALD_FACTS.fuelHolesPerSqFt).toBe(1.55);
    expect(WALD_FACTS.fuselageHolesPerSqFt).toBe(1.73);
    expect(WALD_FACTS.restHolesPerSqFt).toBe(1.80);
    const full = script.beats.map((b) => b.lines.join("")).join("");
    expect(full).toContain("1.11");
    expect(full).toContain("1.73");
    expect(full).toContain("99");
  });

  it("shows survivors have very few engine hits while lost planes have mostly engine hits", () => {
    const sim = simulateBomberSorties(1943, 200);
    expect(sim.totalSorties).toBe(200);
    expect(sim.survivedSorties + sim.lostSorties).toBe(200);
    expect(sim.survivorEngineShare).toBeLessThan(10);
    expect(sim.lostEngineShare).toBeGreaterThan(60);
  });
});
