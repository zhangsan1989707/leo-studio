// 用法：npx tsx scripts/build-timing.ts [期 ...]
// 按节奏规则生成 episodes/<期>/timing.json，打印每个 beat 的时长和总时长。
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { validateScript, type Script } from "../src/lib/script";
import { buildTiming, inTemplateRange, TEMPLATE_RANGE_SEC } from "../src/lib/timing";
import { EPISODES_DIR, readScript, resolveEpisodes } from "./episodes";

const fmt = (sec: number) => `${Math.floor(sec / 60)}:${(sec % 60).toFixed(2).padStart(5, "0")}`;

let failed = false;
for (const ep of resolveEpisodes(process.argv.slice(2))) {
  const raw = readScript(ep);
  const errors = validateScript(raw, ep);
  if (errors.length) {
    failed = true;
    console.log(`✗ ${ep}：脚本校验未通过，先运行 validate-script`);
    continue;
  }
  const timing = buildTiming(raw as Script);
  writeFileSync(join(EPISODES_DIR, ep, "timing.json"), JSON.stringify(timing, null, 2) + "\n");

  console.log(`\n${ep}（${timing.template}）`);
  console.log("beat  字数  强调  时长(s)  起点      帧数");
  for (const b of timing.beats) {
    console.log(
      `${b.id.padEnd(5)} ${String(b.chars).padStart(4)}  ${b.countdown ? "倒计" : b.emphasis ? " ✓  " : "    "}  ${b.durationSec
        .toFixed(2)
        .padStart(6)}  ${fmt(b.startSec)}  ${String(b.durationInFrames).padStart(4)}`,
    );
  }
  const [lo, hi] = TEMPLATE_RANGE_SEC[timing.template];
  const ok = inTemplateRange(timing);
  if (!ok) failed = true;
  console.log(
    `总时长 ${timing.totalSec.toFixed(2)} 秒（${fmt(timing.totalSec)}），${timing.totalFrames} 帧；模板范围 ${lo}–${hi} 秒：${ok ? "✓ 在范围内" : "✗ 超出范围"}`,
  );
}
process.exit(failed ? 1 : 0);
