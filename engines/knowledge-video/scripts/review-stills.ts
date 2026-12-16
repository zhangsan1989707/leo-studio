// 用法：npm run review -- <期> [合成 ID]
// 每个 beat 在 85% 处截一帧到 out/<期>/review/，再拼成总览图 out/<期>/review-sheet-N.jpg（每张 12 帧）。
// 只打包一次、复用同一个浏览器，比逐个 `remotion still` 快得多。
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderStill, selectComposition } from "@remotion/renderer";
import type { Timing } from "../src/lib/timing";
import { EPISODES_DIR, resolveEpisodes, ROOT } from "./episodes";

const [epArg, compArg] = process.argv.slice(2);
if (!epArg) {
  console.log("用法：npm run review -- <期> [合成 ID]");
  process.exit(1);
}
const ep = resolveEpisodes([epArg])[0];
const num = ep.split("-")[0];
const compId = compArg ?? `Ep${num}`;
const timing = JSON.parse(readFileSync(join(EPISODES_DIR, ep, "timing.json"), "utf8")) as Timing;

const outDir = join(ROOT, "out", ep, "review");
rmSync(outDir, { recursive: true, force: true });
mkdirSync(outDir, { recursive: true });

const main = async () => {
  console.log(`打包中……`);
  const serveUrl = await bundle({ entryPoint: join(ROOT, "src", "index.ts") });
  const browser = await openBrowser("chrome", {
    browserExecutable: process.env.REMOTION_BROWSER_EXECUTABLE || undefined,
  });
  const composition = await selectComposition({ serveUrl, id: compId, puppeteerInstance: browser, timeoutInMilliseconds: 120000 });

  const files: string[] = [];
  for (const [i, b] of timing.beats.entries()) {
    const frame = b.startFrame + Math.floor(b.durationInFrames * 0.85);
    const file = join(outDir, `${String(i + 1).padStart(3, "0")}.png`);
    await renderStill({ serveUrl, composition, frame, output: file, puppeteerInstance: browser, timeoutInMilliseconds: 120000 });
    files.push(file);
    process.stdout.write(`\r${b.id}  ${i + 1}/${timing.beats.length}`);
  }
  await browser.close({ silent: true });
  console.log("");

  // 每 12 帧拼一张 3×4 总览图（ffmpeg tile）
  const per = 12;
  for (let s = 0; s * per < files.length; s++) {
    const sheet = join(ROOT, "out", ep, `review-sheet-${s + 1}.jpg`);
    execFileSync("ffmpeg", [
      "-v", "error", "-y", "-start_number", String(s * per + 1), "-i", join(outDir, "%03d.png"),
      "-frames:v", "1", "-vf", `scale=640:-1,tile=3x4:padding=4`, sheet,
    ]);
    const first = timing.beats[s * per].id;
    const last = timing.beats[Math.min(files.length, (s + 1) * per) - 1].id;
    console.log(`总览图：out/${ep}/review-sheet-${s + 1}.jpg（${first}–${last}）`);
  }
};

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
