import { describe, expect, it } from "vitest";
import ep1 from "../../episodes/000-monty-hall/script.json";
import ep2 from "./fixtures/sample-puzzle.json";
import { wrapLine, wrapLines } from "./wrap";

describe("wrapLine", () => {
  it("放得下就不断", () => expect(wrapLine("先在心里猜一个。", 16)).toEqual(["先在心里猜一个。"]));
  it("优先在逗号处断", () => {
    expect(wrapLine("右边：次数随机，可能 2 次，也可能 20 次。", 16)).toEqual(["右边：次数随机，可能 2 次，", "也可能 20 次。"]);
    expect(wrapLine("你记得最清楚的，往往不是他好的时候，", 16)).toEqual(["你记得最清楚的，", "往往不是他好的时候，"]);
  });
  it("没有标点时不拆开“同一天”", () => {
    const out = wrapLine("所以下次遇到同一天生日的人——", 9);
    expect(out.join("")).toBe("所以下次遇到同一天生日的人——");
    expect(out.some((s) => s.endsWith("同一") || s.endsWith("同"))).toBe(false);
  });
  it("断行只换行、不改字", () => {
    for (const s of [ep1, ep2])
      for (const b of s.beats)
        for (const l of b.lines) expect(wrapLine(l, 9).join("").replace(/\s/g, "")).toBe(l.replace(/\s/g, ""));
  });
  it("每段都不超过上限（两字以上的段）", () => {
    for (const s of [ep1, ep2]) for (const seg of wrapLines(s.beats.flatMap((b) => b.lines), 16)) expect([...seg].length).toBeLessThanOrEqual(16);
  });
});
