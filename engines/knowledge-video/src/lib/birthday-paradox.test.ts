import { describe, expect, it } from "vitest";
import script from "../../episodes/005-birthday-paradox/script.json";
import { BIRTHDAY_FACTS, birthdayCurve, birthdayMatchProb, pairCount } from "./birthday-paradox";

describe("birthday-paradox", () => {
  it("computes exact pair counts and collision probabilities for n=23, 50, 70", () => {
    expect(pairCount(23)).toBe(253);
    expect(pairCount(50)).toBe(1225);
    expect(pairCount(70)).toBe(2415);

    expect(birthdayMatchProb(22)).toBeLessThan(0.5);
    expect(birthdayMatchProb(23)).toBeCloseTo(0.5073, 4);
    expect(1 - birthdayMatchProb(23)).toBeCloseTo(0.4927, 4);
    expect(1 - (364 / 365) ** 22).toBeCloseTo(0.0586, 3); // 约 5.9%，直觉常猜不到 10%
    expect(birthdayMatchProb(50)).toBeCloseTo(0.9704, 4);
    expect(birthdayMatchProb(70)).toBeCloseTo(0.9992, 4);

    const full = script.beats.map((b) => b.lines.join("")).join("");
    expect(full).toContain("50.73%");
    expect(full).toContain("253");
  });

  it("matches 2014 World Cup 32 squads of 23 players", () => {
    expect(BIRTHDAY_FACTS.worldCupMatchedTeams).toBe(16);
    const curve = birthdayCurve(70);
    expect(curve[22].n).toBe(23);
    expect(curve[22].probPct).toBeCloseTo(50.73, 2);
  });
});
