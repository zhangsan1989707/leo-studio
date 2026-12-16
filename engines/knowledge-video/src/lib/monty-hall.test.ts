import { describe, expect, it } from "vitest";
import script from "../../episodes/000-monty-hall/script.json";
import { simulate, stats, tally } from "./monty-hall";

type B = { id: string; lines: string[] };
const text = (id: string) => (script.beats as B[]).find((b) => b.id === id)!.lines.join("");

// 逐项对应 episodes/000-monty-hall/notes.md
describe("三门问题模拟", () => {
  const s = stats();
  it("可复现", () => {
    expect(simulate()[0]).toEqual(simulate()[0]);
  });
  it("标准版 1000 局：坚持 345、换门 655，合计 1000", () => {
    expect(s.stay).toBe(345);
    expect(s.swap).toBe(655);
    expect(s.stay + s.swap).toBe(1000);
    expect(text("b20")).toContain("345 局");
    expect(text("b21")).toContain("655 局");
  });
  it("接近 1/3 与 2/3", () => {
    expect(Math.abs(s.swap / 1000 - 2 / 3)).toBeLessThan(0.02);
    expect(text("b22")).toContain("1/3");
    expect(text("b22")).toContain("2/3");
  });
  it("随手开门：开到羊的 654 局里，坚持 48%、换门 52%，各一半左右", () => {
    expect(s.randomGames).toBe(654);
    expect(s.randomStayPct).toBe(48);
    expect(s.randomSwapPct).toBe(52);
    expect(text("b27")).toContain("各赢一半左右");
  });
  it("累计计数单调", () => {
    const g = simulate();
    expect(tally(g, 500).swap).toBeLessThanOrEqual(tally(g, 1000).swap);
  });
  it("年份与文中一致", () => {
    expect(text("b05")).toContain("1990");
    expect(text("b30")).toContain("1975");
    expect(text("b33")).toContain("1991");
  });
});
