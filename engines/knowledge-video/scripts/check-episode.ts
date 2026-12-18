// 用法：npm run check -- <期>
// 质检：脚本结构、占位符、标题、节奏、数字是否有测试、图片是否到齐、合成是否注册。任何一项 ✗ 都不应渲染发布。
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { validateScript, type Script } from "../src/lib/script";
import { buildTiming } from "../src/lib/timing";
import { EPISODES_DIR, resolveEpisodes, ROOT } from "./episodes";

const ep = resolveEpisodes([process.argv[2] ?? ""].filter(Boolean))[0];
if (!ep || !process.argv[2]) {
  console.log("用法：npm run check -- <期>");
  process.exit(1);
}
const num = ep.slice(0, 3);
const read = (p: string) => (existsSync(p) ? readFileSync(p, "utf8") : "");
const results: { ok: boolean; msg: string; hint?: string }[] = [];
const check = (ok: boolean, msg: string, hint?: string) => results.push({ ok, msg, hint });

const scriptRaw = JSON.parse(read(join(EPISODES_DIR, ep, "script.json")) || "{}");
const script = scriptRaw as Script;
const notes = read(join(EPISODES_DIR, ep, "notes.md"));
const srcDir = join(ROOT, "src", "episodes", ep);
const srcFiles = existsSync(srcDir) ? readdirSync(srcDir).filter((f) => f.endsWith(".tsx")) : [];
const src = srcFiles.map((f) => read(join(srcDir, f))).join("\n");

// 1. 脚本基础校验
const errs = validateScript(scriptRaw, ep);
check(errs.length === 0, "script.json 通过基础校验", errs.slice(0, 3).join("；"));

// 2. 占位符
const ph = /【|\[ENGLISH|\[频道名\]|\[你的频道名\]/;
const phBeats = (script.beats ?? []).filter((b) => ph.test([...b.lines, b.en].join(""))).map((b) => b.id);
check(phBeats.length === 0 && !ph.test(script.title ?? "") && !ph.test(JSON.stringify(script.cover_text ?? {})), "script.json 没有未填的占位", phBeats.length ? `仍有占位：${phBeats.join("、")}` : "检查 title / cover_text");
check(!/【/.test(notes), "notes.md 没有未填的占位");
check(!/【/.test(src), "画面代码没有未填的占位", "搜索 src/episodes/" + ep + " 里的【】");

// 3. 标题
const title = script.title ?? "";
check(/[？?]$/.test(title) && /你|为什么|吗|怎么|会不会/.test(title), "标题是在问观众（问句，以问号结尾）", `当前：${title}`);

// 4. 节奏
check(!!script.pace, "script.json 设置了 pace", '加上 "pace": { "charsPerSec": 6.5, "padSec": 0.6, "minSec": 1.8, "emphasisSec": 0.9 }');
const n = script.beats?.length ?? 0;
check(n >= 38 && n <= 60, `beat 数量 38–60（当前 ${n}）`);
const emph = (script.beats ?? []).filter((b) => b.emphasis).length;
check(emph >= 6 && emph <= 12, `emphasis 6–12 个（当前 ${emph}）`, "金句和关键数字才用 emphasis");
if (errs.length === 0) {
  const t = buildTiming(script);
  check(t.totalSec >= 120 && t.totalSec <= 170, `总时长 120–170 秒（当前 ${t.totalSec.toFixed(1)} 秒）`, "太长就删 beat 或缩短句子，太短就补一层反转");
  const onDisk = read(join(EPISODES_DIR, ep, "timing.json"));
  check(onDisk.trim() === JSON.stringify(t, null, 2), "timing.json 是最新的", `运行 npm run timing -- ${ep}`);
}
const longLines = (script.beats ?? []).flatMap((b) => b.lines).filter((l) => [...l.replace(/[\s「」]/g, "")].length > 24);
check(longLines.length === 0, "每行字幕不超过 24 字（手机上好读）", longLines.slice(0, 2).join(" / "));

// 5. 数字都有测试或来源
const testFile = readdirSync(join(ROOT, "src", "lib"))
  .filter((f) => f.endsWith(".test.ts"))
  .map((f) => read(join(ROOT, "src", "lib", f)))
  .find((s) => s.includes(`episodes/${ep}/script.json`));
check(!!testFile, "src/lib 里有引用本期 script.json 的测试文件");
const nums = [...new Set((script.beats ?? []).flatMap((b) => b.lines.join("").match(/\d+(\.\d+)?/g) ?? []))].filter((x) => x.length > 1 || x.includes("."));
const missing = nums.filter((x) => !(testFile ?? "").includes(x) && !notes.includes(x));
check(missing.length === 0, "脚本里每个数字都出现在测试或 notes.md 里", `没有出处的数字：${missing.join("、")}`);

// 6. 模拟要标注
const libUsesRandom = readdirSync(join(ROOT, "src", "lib")).some((f) => f.endsWith(".ts") && !f.endsWith(".test.ts") && read(join(ROOT, "src", "lib", f)).includes("mulberry32") && (testFile ?? "").includes(f.replace(".ts", "")));
if (libUsesRandom) check(/模拟/.test(src), "用到随机模拟的画面标了“模拟”", "加 <Tag text=\"模拟\" />");

// 7. 图片到齐
const imgDir = join(ROOT, "public", "assets", `ep${num}`);
const refs = [...new Set([...src.matchAll(/["'`]([\w-]+\.(?:png|jpg|jpeg|webp))["'`]/g)].map((m) => m[1]))];
const covers = ["cover-bg-3x4.png", "cover-bg-4x3.png"];
// 封面用底图时（代码里出现 cover-bg）才要求两张封面图
const wanted = [...new Set([...refs, ...(src.includes("cover-bg") ? covers : [])])];
const lack = wanted.filter((f) => !existsSync(join(imgDir, f)));
check(lack.length === 0, `图片都在 public/assets/ep${num}/（共 ${wanted.length} 张）`, `缺：${lack.join("、")}`);

// 8. 合成注册
const root = read(join(ROOT, "src", "Root.tsx"));
check([`id="Ep${num}"`, `id="Ep${num}Cover"`, `id="Ep${num}CoverLandscape"`].every((s) => root.includes(s)), `Root.tsx 注册了 Ep${num} 与两张封面`);

// 9. 固定叠层防重叠校验（Scene 时间区间不重叠 + 同组件多个 Stamp/Tag 必须显式互斥卸载）
const epMainFile = srcFiles.find((f) => /^Ep\d+\.tsx$/.test(f));
if (epMainFile) {
  const epSrc = read(join(srcDir, epMainFile));
  const sceneMatches = [...epSrc.matchAll(/<Scene\s+from="b(\d+)"(?:\s+to="b(\d+)")?/g)];
  const ranges = sceneMatches.map((m) => [Number(m[1]), m[2] ? Number(m[2]) : Number(m[1])] as [number, number]);
  const sceneOverlaps: string[] = [];
  for (let i = 0; i < ranges.length; i++) {
    for (let j = i + 1; j < ranges.length; j++) {
      if (Math.max(ranges[i][0], ranges[j][0]) <= Math.min(ranges[i][1], ranges[j][1])) {
        sceneOverlaps.push(`b${String(ranges[i][0]).padStart(2, "0")}-b${String(ranges[i][1]).padStart(2, "0")} 与 b${String(ranges[j][0]).padStart(2, "0")}-b${String(ranges[j][1]).padStart(2, "0")}`);
      }
    }
  }
  check(sceneOverlaps.length === 0, "各 <Scene> 时间范围无重叠", sceneOverlaps.join("；"));
}

const overlapIssues: string[] = [];
for (const file of srcFiles) {
  const txt = read(join(srcDir, file));
  const chunks = txt.split(/(?=export const )/);
  for (const ch of chunks) {
    const compName = ch.match(/^export const (\w+)/)?.[1] ?? file;
    const stampLines = ch.split(/\r?\n/).filter((l) => l.includes("<Stamp"));
    if (stampLines.length > 1) {
      const unguarded = stampLines.filter((l) => !l.includes("opacity="));
      if (unguarded.length > 0) {
        overlapIssues.push(`${file}::${compName} 有 ${stampLines.length} 个 <Stamp>，必须全部传 opacity 且互斥卸载，否则左上角年份戳重叠`);
      }
    }
  }
}
check(overlapIssues.length === 0, "同场景固定叠层（Stamp）无重叠风险", overlapIssues.join("；"));

// 10. 强制配音 + 默认 BGM《和乐府 - 千年之后》就绪门禁
const defaultBgmPath = join(ROOT, "public", "bgm", "和乐府 - 千年之后.mp3");
check(existsSync(defaultBgmPath), "默认背景音乐就绪（public/bgm/和乐府 - 千年之后.mp3）", "请确认 public/bgm/和乐府 - 千年之后.mp3 存在");
const isDisabled = (v: unknown) => v === false || v === "off" || v === "none" || v === "false";
check(!isDisabled((scriptRaw as Record<string, unknown>).voice), "未禁用中文配音（本类视频必须含配音）", "请移除 script.json 中禁用 voice 的配置");
check(!isDisabled((scriptRaw as Record<string, unknown>).bgm), "未禁用默认 BGM（本类视频默认使用《和乐府 - 千年之后》）", "请移除 script.json 中禁用 bgm 的配置");

// 输出
let bad = 0;
console.log(`\n质检 ${ep}\n`);
for (const r of results) {
  if (!r.ok) bad++;
  console.log(`${r.ok ? "✓" : "✗"} ${r.msg}${!r.ok && r.hint ? `\n    → ${r.hint}` : ""}`);
}
console.log(bad ? `\n${bad} 项未通过。修好后再渲染。` : "\n全部通过。下一步：npm run review -- " + ep);
process.exit(bad ? 1 : 0);
