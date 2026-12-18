// 用法：npm run render -- <期> [--voice <音色>] [--rate <语速>] [--no-voice] [--no-bgm] [--bgm <路径>]
// 固化全自动生产流水线：质检 -> 渲染双封面 -> 渲染画面 -> 合成中文配音 + 帧级物理音效 + 默认 BGM（和乐府 - 千年之后）并封装(ffprobe强校验) -> 生成抖音/视频号发布物料包
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { resolveEpisodes, ROOT } from "./episodes";

const rawArgs = process.argv.slice(2);
const sfxExtraArgs: string[] = [];
const positional: string[] = [];
for (let i = 0; i < rawArgs.length; i++) {
  const a = rawArgs[i];
  if (a === "--no-bgm" || a === "--no-voice") {
    sfxExtraArgs.push(a);
  } else if ((a === "--bgm" || a === "--voice" || a === "--rate") && rawArgs[i + 1]) {
    sfxExtraArgs.push(a, rawArgs[i + 1]);
    i++;
  } else {
    positional.push(a);
  }
}

const ep = resolveEpisodes(positional.slice(0, 1))[0];
if (!ep || !positional[0]) {
  console.log("用法：npm run render -- <期> [--voice <音色>] [--rate <语速>] [--no-voice] [--no-bgm | --bgm <路径>]");
  process.exit(1);
}

const num = ep.slice(0, 3);
const outDir = join(ROOT, "out", ep);
mkdirSync(outDir, { recursive: true });

const env: NodeJS.ProcessEnv = {
  ...process.env,
  PATH: `/opt/homebrew/bin:/usr/local/bin:${process.env.PATH ?? ""}`,
};

const browserArgs: string[] = [];
if (existsSync("/tmp/chrome-single.sh")) {
  env.REMOTION_BROWSER_EXECUTABLE = "/tmp/chrome-single.sh";
  browserArgs.push("--browser-executable=/tmp/chrome-single.sh", "--concurrency=1");
}

const run = (cmd: string, args: string[]) => {
  console.log(`\n▶ ${cmd} ${args.join(" ")}`);
  execFileSync(cmd, args, { cwd: ROOT, env, stdio: "inherit" });
};

// 1. 强质检门禁
run("npm", ["run", "check", "--", ep]);

// 2. 渲染双封面（3:4 竖版 + 4:3 横版）
run("npx", ["remotion", "still", `Ep${num}Cover`, join(outDir, "cover.png"), ...browserArgs, "--log=error"]);
run("npx", ["remotion", "still", `Ep${num}CoverLandscape`, join(outDir, "cover-landscape.png"), ...browserArgs, "--log=error"]);

// 3. 渲染视频画面中间文件
run("npx", [
  "remotion",
  "render",
  `Ep${num}`,
  join(outDir, `${ep}_raw.mp4`),
  "--muted",
  "--image-format=jpeg",
  "--jpeg-quality=92",
  ...browserArgs,
  "--log=error",
]);

// 4. 强制合成并封装中文配音 + 帧级物理音效 + 默认背景音乐《和乐府 - 千年之后》（自动清理 _raw.mp4 并执行 ffprobe 双流校验）
const pythonBin = existsSync("/opt/homebrew/bin/python3.13") ? "/opt/homebrew/bin/python3.13" : "python3";
run(pythonBin, [join(ROOT, "scripts", "build_sfx.py"), ...sfxExtraArgs, ep]);

// 5. 自动生成抖音 + 微信视频号发布物料包
run("npm", ["run", "publish-pack", "--", ep]);

console.log(`\n✅ ${ep} 全流程交付完成：out/${ep}/${ep}.mp4（含中文配音 + 帧级音效 + 默认BGM《和乐府 - 千年之后》）+ 双封面 + 抖音/视频号发布物料包`);
