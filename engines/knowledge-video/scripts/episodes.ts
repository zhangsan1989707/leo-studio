import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, resolve } from "node:path";

export const ROOT = resolve(import.meta.dirname, "..");
export const EPISODES_DIR = join(ROOT, "episodes");

// 参数为空则返回全部期
export const resolveEpisodes = (args: string[]) => {
  const all = readdirSync(EPISODES_DIR, { withFileTypes: true })
    .filter((d) => d.isDirectory() && existsSync(join(EPISODES_DIR, d.name, "script.json")))
    .map((d) => d.name)
    .sort();
  if (args.length === 0) return all;
  return args.map((a) => {
    const hit = all.find((e) => e === a || e.startsWith(`${a}-`) || e.startsWith(a));
    if (!hit) throw new Error(`找不到期：${a}（现有：${all.join("、")}）`);
    return hit;
  });
};

export const readScript = (ep: string): unknown =>
  JSON.parse(readFileSync(join(EPISODES_DIR, ep, "script.json"), "utf8"));
