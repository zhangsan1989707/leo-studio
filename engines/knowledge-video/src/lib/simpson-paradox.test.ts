import { describe, expect, it } from "vitest";
import script from "../../episodes/009-simpson-paradox/script.json";
import { computeKidneyParadox, SIMPSON_FACTS } from "./simpson-paradox";

describe("009 simpson-paradox", () => {
  it("matches Charig 1986 clinical data and paradox reversal", () => {
    const k = computeKidneyParadox();
    expect(SIMPSON_FACTS.simpsonYear).toBe(1951);
    expect(SIMPSON_FACTS.berkeleyYear).toBe(1973);
    expect(SIMPSON_FACTS.charigYear).toBe(1986);
    expect(k.smallA).toBe(93.1);
    expect(k.smallB).toBe(86.7);
    expect(k.largeA).toBe(73);
    expect(k.largeB).toBe(68.8);
    expect(k.allA).toBe(78);
    expect(k.allB).toBe(82.6);
    expect(k.aLargeSharePct).toBe(75);
    expect(k.bLargeSharePct).toBe(23);
    const allText = script.beats.flatMap((b) => b.lines).join(" ");
    for (const num of ["78", "82.6", "1986", "350", "273", "289", "93.1", "86.7", "73.0", "68.8", "75", "23", "1951", "1973"]) {
      expect(allText).toContain(num);
    }
  });
});
