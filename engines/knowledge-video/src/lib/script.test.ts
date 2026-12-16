import { describe, expect, it } from "vitest";
import ep1 from "../../episodes/000-monty-hall/script.json";
import ep2 from "./fixtures/sample-puzzle.json";
import { beatCharCount, lineLength, validateScript } from "./script";

const base = () => ({
  id: "x",
  template: "puzzle",
  title: "t？",
  title_options: ["t？"],
  cover_text: { main: "a", second: "b", highlight: "a" },
  beats: [{ id: "b01", section: "s", lines: ["一句话"], emphasis: false, visual: "v", en: "E" }],
});

describe("validateScript", () => {
  it("两期预置脚本都通过", () => {
    expect(validateScript(ep1, "000-monty-hall")).toEqual([]);
    expect(validateScript(ep2, "002-birthday")).toEqual([]);
  });
  it("合法最小脚本通过", () => expect(validateScript(base())).toEqual([]));
  it("template 非法", () => {
    expect(validateScript({ ...base(), template: "vlog" }).join()).toMatch(/template/);
  });
  it("缺字段", () => {
    const s = base() as Record<string, unknown>;
    delete s.cover_text;
    expect(validateScript(s).join()).toMatch(/cover_text/);
  });
  it("超过 26 字", () => {
    const s = base();
    s.beats[0].lines = ["一".repeat(27)];
    expect(validateScript(s).join()).toMatch(/27 字/);
  });
  it("「」不计入字数，26 字正好通过", () => {
    const s = base();
    s.beats[0].lines = ["「" + "一".repeat(26) + "」"];
    expect(validateScript(s)).toEqual([]);
  });
  it("超过两行", () => {
    const s = base();
    s.beats[0].lines = ["a", "b", "c"];
    expect(validateScript(s).join()).toMatch(/3 行/);
  });
  it("id 与目录不一致", () => expect(validateScript(base(), "y").join()).toMatch(/不一致/));
});

describe("字数", () => {
  it("lineLength 按字符计", () => expect(lineLength("50.7%")).toBe(5));
  it("beatCharCount 不计空白，计标点", () => expect(beatCharCount(["你好，", "世 界"])).toBe(5));
});
