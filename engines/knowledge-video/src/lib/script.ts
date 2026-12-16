// script.json 的类型与校验（纯函数，scripts/validate-script.ts 与测试共用）

export type Template = "essay" | "puzzle";

export type Beat = {
  id: string;
  section: string;
  lines: string[];
  emphasis: boolean;
  visual: string;
  en: string;
  data?: Record<string, unknown>;
};

export type Script = {
  id: string;
  template: Template;
  title: string;
  title_options: string[];
  cover_text: { main: string; second: string; highlight: string };
  // 可选：画面风格（见 src/styles，默认 classic）
  style?: string;
  // 可选：本期语速（见 timing.ts 的 Pace）
  pace?: { charsPerSec?: number; padSec?: number; minSec?: number; emphasisSec?: number };
  beats: Beat[];
};

export const MAX_LINE_CHARS = 26;
export const MAX_LINES = 2;

// 去掉「」标记后的可见文字
export const plainText = (s: string) => s.replace(/[「」]/g, "");

// 单行字数：按 Unicode 字符计，不计「」
export const lineLength = (s: string) => [...plainText(s)].length;

// 节奏用字数：所有行拼接，不计空白和「」，标点计入
export const beatCharCount = (lines: string[]) =>
  [...lines.join("").replace(/[\s「」]/g, "")].length;

const isStr = (v: unknown): v is string => typeof v === "string" && v.trim().length > 0;

export const validateScript = (s: unknown, expectedId?: string): string[] => {
  const errors: string[] = [];
  if (typeof s !== "object" || s === null) return ["脚本不是对象"];
  const o = s as Record<string, unknown>;

  for (const k of ["id", "template", "title"]) {
    if (!isStr(o[k])) errors.push(`缺少字段或为空：${k}`);
  }
  if (expectedId && o.id !== expectedId) errors.push(`id「${String(o.id)}」与目录名「${expectedId}」不一致`);
  if (o.template !== "essay" && o.template !== "puzzle") {
    errors.push(`template 必须是 essay 或 puzzle，实际为「${String(o.template)}」`);
  }
  if (!Array.isArray(o.title_options) || !o.title_options.every(isStr)) {
    errors.push("title_options 必须是非空字符串数组");
  }
  const cover = o.cover_text as Record<string, unknown> | undefined;
  if (!cover || typeof cover !== "object") errors.push("缺少字段：cover_text");
  else for (const k of ["main", "second", "highlight"]) if (!isStr(cover[k])) errors.push(`缺少字段：cover_text.${k}`);

  if (!Array.isArray(o.beats) || o.beats.length === 0) {
    errors.push("beats 必须是非空数组");
    return errors;
  }
  const seen = new Set<string>();
  o.beats.forEach((b: Record<string, unknown>, i: number) => {
    const where = `beats[${i}]${isStr(b?.id) ? `(${b.id})` : ""}`;
    if (typeof b !== "object" || b === null) {
      errors.push(`${where} 不是对象`);
      return;
    }
    for (const k of ["id", "section", "visual", "en"]) if (!isStr(b[k])) errors.push(`${where} 缺少字段：${k}`);
    if (typeof b.emphasis !== "boolean") errors.push(`${where} emphasis 必须是布尔值`);
    if (isStr(b.id)) {
      if (seen.has(b.id)) errors.push(`${where} id 重复`);
      seen.add(b.id);
    }
    if (!Array.isArray(b.lines) || b.lines.length === 0 || !b.lines.every(isStr)) {
      errors.push(`${where} lines 必须是非空字符串数组`);
      return;
    }
    if (b.lines.length > MAX_LINES) errors.push(`${where} 有 ${b.lines.length} 行，超过 ${MAX_LINES} 行`);
    (b.lines as string[]).forEach((l, j) => {
      const n = lineLength(l);
      if (n > MAX_LINE_CHARS) errors.push(`${where} 第 ${j + 1} 行 ${n} 字，超过 ${MAX_LINE_CHARS} 字：${l}`);
    });
  });
  return errors;
};
