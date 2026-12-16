import { describe, expect, it } from "vitest";
import ep1 from "../../episodes/000-monty-hall/script.json";
import ep2 from "./fixtures/sample-puzzle.json";
import type { Script } from "./script";
import { beatDurationSec, beatRange, buildTiming, inTemplateRange, isCountdownBeat } from "./timing";

describe("beatDurationSec", () => {
  it("下限 2.2 秒", () => expect(beatDurationSec("essay", ["短"], false)).toBe(2.2));
  it("字数 ÷ 4 + 0.8", () => expect(beatDurationSec("essay", ["一".repeat(20)], false)).toBeCloseTo(5.8));
  it("emphasis 加 1.2 秒（含下限情形）", () => {
    expect(beatDurationSec("essay", ["短"], true)).toBeCloseTo(3.4);
    expect(beatDurationSec("essay", ["一".repeat(20)], true)).toBeCloseTo(7.0);
  });
  it("谜题型倒计时数字固定 1 秒", () => {
    expect(isCountdownBeat("puzzle", ["3"])).toBe(true);
    expect(beatDurationSec("puzzle", ["3"], false)).toBe(1);
    expect(isCountdownBeat("essay", ["3"])).toBe(false);
    expect(isCountdownBeat("puzzle", ["50.7%"])).toBe(false);
  });
});

describe("buildTiming", () => {
  const t2 = buildTiming(ep2 as Script);
  const t1 = buildTiming(ep1 as Script);
  it("帧连续无缝", () => {
    for (const t of [t1, t2]) {
      expect(t.beats[0].startFrame).toBe(0);
      for (let i = 1; i < t.beats.length; i++) expect(t.beats[i].startFrame).toBe(t.beats[i - 1].endFrame);
      expect(t.totalFrames).toBe(t.beats.at(-1)!.endFrame);
      expect(Math.abs(t.totalFrames - t.totalSec * 30)).toBeLessThanOrEqual(1);
    }
  });
  it("两期都在模板时长范围内", () => {
    expect(inTemplateRange(t1)).toBe(true);
    expect(inTemplateRange(t2)).toBe(true);
  });
  it("002 的 3、2、1 各 30 帧", () => {
    for (const id of ["b03", "b04", "b05"]) expect(t2.beats.find((b) => b.id === id)!.durationInFrames).toBe(30);
  });
  it("交叉淡化 0.4 秒 = 12 帧", () => expect(t2.crossfadeFrames).toBe(12));
  it("beatRange", () => {
    const r = beatRange(t2, "b03", "b05");
    expect(r.duration).toBe(90);
  });
});
