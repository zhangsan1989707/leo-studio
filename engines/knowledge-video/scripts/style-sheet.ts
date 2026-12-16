// 用法：npm run styles
// 把每套风格的样张截 5 帧（片名、字幕、模型、金句、结尾），输出到 out/styles/<风格>-N.png，并拼成 out/styles/<风格>.jpg
import { execFileSync } from "node:child_process";
import { mkdirSync } from "node:fs";
import { join } from "node:path";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderStill, selectComposition } from "@remotion/renderer";
import { galleryFrames, GALLERY_STYLES } from "../src/episodes/style-gallery/script";
import { ROOT } from "./episodes";

const PICKS: [string, number][] = [["b01", 0.85], ["b02", 0.85], ["b04", 0.9], ["b05", 0.7], ["b09", 0.9]];

const main = async () => {
  const only = process.argv[2];
  const out = join(ROOT, "out", "styles");
  mkdirSync(out, { recursive: true });
  console.log("打包中……");
  const serveUrl = await bundle({ entryPoint: join(ROOT, "src", "index.ts") });
  const browser = await openBrowser("chrome");
  for (const s of GALLERY_STYLES.filter((x) => !only || x === only)) {
    const t = galleryFrames(s);
    const composition = await selectComposition({ serveUrl, id: `Style-${s}`, puppeteerInstance: browser, timeoutInMilliseconds: 120000 });
    for (const [k, [id, f]] of PICKS.entries()) {
      const b = t.beats.find((x) => x.id === id)!;
      await renderStill({ serveUrl, composition, frame: b.startFrame + Math.floor(b.durationInFrames * f), output: join(out, `${s}-${k + 1}.png`), puppeteerInstance: browser, timeoutInMilliseconds: 120000 });
    }
    execFileSync("ffmpeg", ["-v", "error", "-y", "-i", join(out, `${s}-%d.png`), "-frames:v", "1", "-vf", "scale=640:-1,tile=5x1:padding=4", join(out, `${s}.jpg`)]);
    console.log(`✓ ${s}`);
  }
  await browser.close({ silent: true });
};

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
