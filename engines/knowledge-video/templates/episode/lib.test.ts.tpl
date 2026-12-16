import { describe, expect, it } from "vitest";
import script from "../../episodes/{{ID}}/script.json";
import { simulate, stats } from "./{{LIB}}";

type B = { id: string; lines: string[]; data?: Record<string, number> };
const beat = (id: string) => (script.beats as B[]).find((b) => b.id === id)!;

// 逐项对应 episodes/{{ID}}/notes.md；script.json 里写到的每个数字都要在这里断言一次
describe("{{ID}}", () => {
  it("模拟可复现", () => {
    expect(simulate().s1[0]).toBe(simulate().s1[0]);
  });
  it("第一次与第二次的数字", () => {
    const s = stats();
    expect(s.topFirst).toBeGreaterThan(s.topSecond);
    // 写进脚本后，在这里断言脚本里的数字与计算一致，例如：
    // expect(beat("b18").lines.join("")).toContain(String(s.topFirst));
    void beat;
  });
});
