# vibe-motion (auto-motion) 对照试验流程笔记

- 试验对象：《千兆WiFi陷阱》（`gigabit-wifi-trap`）
- 对比基线：`out/gigabit-wifi-trap/gigabit-wifi-trap_final.mp4`（Remotion 流水线成片，1080×1920，30fps，46.20s，28.46 MB）
- 试验分支：`trial/vibe-motion-wifi`（基于 `exp/viral-v2` 切出）
- 试验目录：`trials/vibe-motion-wifi/`
- 外部工具目录：`~/project/auto-motion`（clone 自 `https://github.com/vibe-motion/auto-motion`）

## 一、auto-motion 标准工作流梳理

1. **调度层（Codex + `PROMPT.md`）**：
   - 读取根目录 `transcription.srt`，按语义将字幕拆分为连续、完整覆盖总时长的镜头（毫秒精度小数秒）。
   - 为每个镜头创建独立目录 `scenes/scene-001`、`scenes/scene-002` 等，从 `exampleFolder` 复制 `.claude/skills/`（含 HyperFrames 技能集）和 `run-claude-ai.sh` 模板，并填入 `SCENE_ID`、`SCENE_DURATION_SECONDS`、`SCENE_TEXT`、`OUTPUT_FILE`、`FULL_TRANSCRIPT_PATH`。
   - 顺序（非并行）执行每个镜头的 `run-claude-ai.sh`。
2. **执行层（Claude Code + `run-claude-ai.sh`）**：
   - 通过 `claude -p --dangerously-skip-permissions --output-format stream-json` 非交互调用 Claude Code。
   - 要求模型按 `[[USER_MESSAGE]]` 固定阶段格式汇报，日志落盘至 `claude-<scene>.stream.jsonl`、`stderr.log`、`user.log`。
3. **动画与渲染层（HyperFrames）**：
   - 基于 HTML + CSS + SVG + GSAP 编写单镜头动画工程（`index.html`），声明 `data-composition-id`、`data-width`、`data-height`、`data-duration`、`class="clip"` 与 `window.__timelines["<id>"]`（暂停态可随机 seek 的确定性 GSAP 时间轴）。
   - 调用 `npx hyperframes lint / validate / inspect / snapshot / render` 通过本地 Headless Chromium 逐帧渲染为 30fps 静音 MP4。
   - 注：auto-motion 默认分辨率为 3:4（1080×1440），本次试验按任务书要求改为 9:16 竖屏（1080×1920）。
4. **拼接与交付层（FFmpeg）**：
   - 将各镜头静音 MP4 规范化后按顺序拼接为 `final.mp4`。
   - 本次试验在拼接后混入复用的原片旁白音轨（4 段 `scene-*.mp3` 按 SRT 时间轴精确对齐拼接，总长 46.028s），最终输出至 `out/gigabit-wifi-trap/gigabit-wifi-trap_vibemotion.mp4`。

## 二、环境检查与生成路径判定

- **Node.js**：`v23.11.0`（满足 ≥22 要求）
- **FFmpeg / FFprobe**：`7.1.1`（已安装）
- **jq**：`/usr/bin/jq`（已安装）
- **Codex CLI**：未安装（`codex not found`）
- **Claude Code CLI**：`/opt/homebrew/bin/claude`（`2.1.319`），`claude auth status` 显示 `loggedIn: true`，但执行非交互测试 `claude -p "Reply with just the word OK" --max-turns 1` 报错：
  ```
  [claude-code:unrecognized_model] {"model":"workbuddy-ai/hy4free[1m]","query_source":"sdk"}
  API Error: 400 WorkBuddy AI: model [hy4free] service info not found (HTTP 400, 11102)
  ```
- **生成路径决策（遵循任务书第 4 条红线）**：
  - 不绕过登录/认证，不购买付费服务。
  - 由 **Antigravity Agent 直接扮演 auto-motion 生成器角色**，严格遵循 `auto-motion/PROMPT.md` 与 `exampleFolder/.claude/skills/hyperframes*` 规范，在 `trials/vibe-motion-wifi/scenes/scene-001` ~ `scene-004` 中构建 4 个 1080×1920 30fps 的 HyperFrames HTML/GSAP/SVG 动画工程，使用本地 `npx hyperframes` 执行校验与渲染，最后用 FFmpeg 拼接并合成原片配音。

## 三、资产复用清单

- 字幕：`out/gigabit-wifi-trap/gigabit-wifi-trap.srt`（已归档复制至 `trials/vibe-motion-wifi/gigabit-wifi-trap.srt`）
- 配音：`public/episodes/gigabit-wifi-trap/scene-1-video-hook.mp3`（10.848s）、`scene-2-collage-two-fixes.mp3`（16.560s）、`scene-3-diagram-bottleneck.mp3`（11.424s）、`scene-4-outro.mp3`（6.456s），使用 FFmpeg `adelay + amix + apad` 按 SRT 时间点（0.000s / 11.028s / 27.808s / 39.452s）精确对齐拼接为 `trials/vibe-motion-wifi/narration.mp3`（46.056s）。
- 原工程参数：`out/gigabit-wifi-trap/input_props.json`（核对逐词时间戳、关键数字与术语）。
- 图片素材：`public/episodes/gigabit-wifi-trap/images/`（`router_1.jpg` / `router_2.jpg` / `gateway_3.jpg`）。

## 四、阶段时间日志与报错记录

| 阶段 | 开始时间 | 结束时间 | 状态 | 备注 / 报错 |
| :--- | :--- | :--- | :--- | :--- |
| 1. 建分支与检查现有资产 | 2026-12-06 21:14:17 | 2026-12-06 21:14:40 | 完成 | 切出 `trial/vibe-motion-wifi`，建好 `trials/vibe-motion-wifi/` |
| 2. 克隆 auto-motion 与通读规范 | 2026-12-06 21:14:31 | 2026-12-06 21:16:35 | 完成 | 仓库含演示素材，clone 耗时 1m38s；测得 `claude -p` 报 HTTP 400 (`workbuddy-ai/hy4free` 不可用) |
| 3. 配音拼接与 HyperFrames 环境验证 | 2026-12-06 21:15:10 | 2026-12-06 21:18:02 | 完成 | `narration.mp3`（46.056s）已按 SRT 对齐合成；`npx hyperframes doctor` 通过（v0.10.15，Chrome + FFmpeg 7.1.1 + Apple M5） |
| 4. 编写 4 镜头 1080×1920 HyperFrames 动画工程 | 2026-12-06 21:18:10 | 2026-12-06 21:24:05 | 完成 | 编写 `scene-001` ~ `scene-004` HTML/SVG/GSAP 工程（内置本地 `gsap.min.js`）；经 `hyperframes lint` + `validate` 排查并修复 3 项问题（系统字体声明、frame-0 初始隐藏态改用 `gsap.set`、轨道 `id` 与对比度），4 镜头全部达到 `errorCount: 0` |
| 5. HyperFrames 渲染与 FFmpeg 拼接混音 | 2026-12-06 21:24:15 | 2026-12-06 21:31:23 | 完成 | 首次渲染卡在下载内置 `chrome-headless-shell`（约 500 KiB/s）；清理锁文件并设置 `PUPPETEER_EXECUTABLE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"` 复用本机 Chrome 后，4 镜头高画质（1080×1920 @30fps，4 workers）+ 拼接 + `-16 LUFS` 配音混音仅耗时 53 秒 |
| 6. 抽帧视觉质检与二次精修重渲染 | 2026-12-06 21:31:25 | 2026-12-06 21:33:15 | 完成 | 抽取 8 张关键帧检查，发现 3 处轻微排版遮挡/单字折行（镜头 1 标题折行、镜头 2/3 字幕单字折行、镜头 3 价格标签轻压文字）；修正后重渲染镜头 1~3 并重新合成（耗时 33 秒），复检 3 帧全部通过 |

## 五、最终产物与基线对比

- **试验成片路径**：`out/gigabit-wifi-trap/gigabit-wifi-trap_vibemotion.mp4`
- **规格与体积**：1080×1920，30fps，H.264 High + AAC 48kHz 192kbps（`-16 LUFS`），时长 **46.10s**，文件大小 **6.0 MB**（6,284 KiB，较 Remotion 基线 28.46 MB 体积更小，因纯矢量/MG 画面压缩率高）。
- **总耗时**：`2026-12-06 21:14:17` 至 `2026-12-06 21:33:15`，共计约 **19 分钟**（其中 `auto-motion` 克隆耗时 1m38s，`chrome-headless-shell` 下载卡顿排查耗时约 6 分钟；实际 4 镜头高画质渲染与合成仅 53 秒，二次精修重渲染仅 33 秒）。
- **卡点汇总**：
  1. Codex CLI 未安装，且本机 Claude Code 配置的模型端点 `workbuddy-ai/hy4free` 返回 HTTP 400 不可用，按任务书第 4 条红线由 Antigravity Agent 直接替代生成器角色完成 HyperFrames 工程编写与渲染。
  2. `hyperframes render` 默认尝试联网下载约 90MB 的 `chrome-headless-shell` 且中途被中断后残留 `.chrome.install.lock`；清理锁文件并通过 `PUPPETEER_EXECUTABLE_PATH` 指定本机 Chrome 后即高速渲染成功。
  3. HyperFrames `lint` 对未声明 `@font-face` 的字体名（如 `PingFang SC`）及时间轴内 `tl.set(..., 0)` 初始隐藏状态会报错/告警，改用 `system-ui, sans-serif` + 外部 `gsap.set(...)` 后全部通过零报错检查。
