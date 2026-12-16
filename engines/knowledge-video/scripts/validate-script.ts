// 用法：npx tsx scripts/validate-script.ts [期 ...]
// 检查字段齐全、单行不超过 26 个字、每个 beat 不超过两行、template 为 essay 或 puzzle。
import { validateScript } from "../src/lib/script";
import { readScript, resolveEpisodes } from "./episodes";

let failed = false;
for (const ep of resolveEpisodes(process.argv.slice(2))) {
  let errors: string[];
  try {
    errors = validateScript(readScript(ep), ep);
  } catch (e) {
    errors = [`无法读取 script.json：${(e as Error).message}`];
  }
  if (errors.length === 0) {
    console.log(`✓ ${ep}`);
  } else {
    failed = true;
    console.log(`✗ ${ep}`);
    for (const e of errors) console.log(`    ${e}`);
  }
}
process.exit(failed ? 1 : 0);
