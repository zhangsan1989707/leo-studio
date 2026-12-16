// 用法：npm run new-episode -- 013-good-people
// 从 templates/episode/ 生成新一期的全部骨架文件，并在 src/Root.tsx 注册合成。生成后即可 npm run check -- 013。
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import type { Script } from "../src/lib/script";
import { buildTiming } from "../src/lib/timing";
import { ROOT } from "./episodes";

const id = process.argv[2];
if (!id || !/^\d{3}-[a-z0-9-]+$/.test(id)) {
  console.log("用法：npm run new-episode -- <三位编号>-<英文短名>，例如 013-good-people");
  process.exit(1);
}
const num = id.slice(0, 3);
const slug = id.slice(4);
const vars: Record<string, string> = { ID: id, NUM: num, LIB: slug };
const fill = (s: string) => s.replace(/\{\{(\w+)\}\}/g, (_, k) => vars[k] ?? `{{${k}}}`);
const tpl = (name: string) => fill(readFileSync(join(ROOT, "templates", "episode", name), "utf8"));

const put = (rel: string, content: string) => {
  const abs = join(ROOT, rel);
  if (existsSync(abs)) {
    console.log(`跳过（已存在）：${rel}`);
    return;
  }
  mkdirSync(join(abs, ".."), { recursive: true });
  writeFileSync(abs, content);
  console.log(`生成：${rel}`);
};

put(`episodes/${id}/script.json`, tpl("script.json.tpl"));
put(`episodes/${id}/notes.md`, tpl("notes.md.tpl"));
put(`episodes/${id}/image-prompts.md`, tpl("image-prompts.md.tpl"));
put(`src/lib/${slug}.ts`, tpl("lib.ts.tpl"));
put(`src/lib/${slug}.test.ts`, tpl("lib.test.ts.tpl"));
put(`src/episodes/${id}/Ep${num}.tsx`, tpl("Ep.tsx.tpl"));
put(`src/episodes/${id}/common.tsx`, tpl("common.tsx.tpl"));
put(`src/episodes/${id}/Stages.tsx`, tpl("Stages.tsx.tpl"));
put(`src/episodes/${id}/Model.tsx`, tpl("Model.tsx.tpl"));
put(`src/episodes/${id}/Cover.tsx`, tpl("Cover.tsx.tpl"));
mkdirSync(join(ROOT, "public", "assets", `ep${num}`), { recursive: true });

// 先生成一份 timing.json，让骨架能直接在 Studio 里打开
const script = JSON.parse(readFileSync(join(ROOT, "episodes", id, "script.json"), "utf8")) as Script;
writeFileSync(join(ROOT, "episodes", id, "timing.json"), JSON.stringify(buildTiming(script), null, 2) + "\n");

// 注册合成
const rootPath = join(ROOT, "src", "Root.tsx");
let root = readFileSync(rootPath, "utf8");
if (!root.includes(`Ep${num}Cover`)) {
  const imports = `import { Ep${num}, timing as timing${num} } from "./episodes/${id}/Ep${num}";\nimport { Ep${num}Cover } from "./episodes/${id}/Cover";\n`;
  const lastImport = root.lastIndexOf("\nimport ");
  const eol = root.indexOf("\n", lastImport + 1);
  root = root.slice(0, eol + 1) + imports + root.slice(eol + 1);
  const comps =
    `      <Composition id="Ep${num}" component={Ep${num}} durationInFrames={timing${num}.totalFrames} {...video} />\n` +
    `      <Still id="Ep${num}Cover" component={Ep${num}Cover} width={COVER.width} height={COVER.height} />\n` +
    `      <Still id="Ep${num}CoverLandscape" component={Ep${num}Cover} width={COVER.height} height={COVER.width} />\n`;
  const marker = "      {/* @new-episode */}";
  root = root.includes(marker) ? root.replace(marker, comps + marker) : root.replace("    </>\n", comps + "    </>\n");
  writeFileSync(rootPath, root);
  console.log(`已在 src/Root.tsx 注册 Ep${num}、Ep${num}Cover、Ep${num}CoverLandscape`);
}

console.log(`
下一步：
1. 填 episodes/${id}/script.json 里所有【】占位（结构不要动，见 docs/workflow.md）
2. 填 episodes/${id}/image-prompts.md，把提示词交给用户出图
3. 改 src/lib/${slug}.ts 和测试，算出数字再写进脚本
4. 每做完一步运行：npm run check -- ${num}`);
