# 项目规范

> `AGENTS.md` 与本文件内容相同（给 Codex 等工具用）。改了一个就同步另一个。

## 项目定位

- 横屏知识短视频，暗调纪录片风格，用 Remotion 制作。
- 选题公式：**一个硬核概念 × 一个观众自己的处境**。选题库见 `docs/topic-pool.md`。
- 标题必须是在问观众的问题（“为什么你……”“你……吗？”）。
- **做新的一期，先读 `docs/workflow.md`（标准流程）和 `docs/structure-guide.md`（爆款结构）。** 参考实现：教学样例 000《三扇门，你会换吗？》（`episodes/000-monty-hall/`、`src/episodes/000-monty-hall/`），全部代码画面，不用任何图片。

## 画面风格

- 七套可选风格（`classic`、`noir-gold`、`moonlit`、`atlas`、`amber`、`spotlight`、`lineart`），在 script.json 写 `"style": "<id>"` 切换，说明见 `docs/styles.md`。
- 组件里一律用 `useTheme()` 取配色和字体（`const { COLORS, FONTS, glow } = useTheme()`），**不要直接 import `src/theme` 的 COLORS**，否则换风格时颜色不会跟着变。
- 出图时，提示词后面接所选风格的 `imageSuffix`（见 `docs/styles.md`）。

## 形式（已固化中文配音 + 帧级音效 + 默认 BGM 三轨标准）

- **必须含中文配音 + 帧级物理音效（Foley）+ 默认背景音乐《和乐府 - 千年之后》**，严禁交付无配音或无 BGM 的成片。
- **默认中文配音**：由 `scripts/build_sfx.py` 自动调用 Edge-TTS（默认 `zh-CN-YunxiNeural`，语速 `+10%`，内置多音字纠偏与防截断智能语速对齐，本地缓存于 `public/voice/<期>/`），人声校准至 `-15.5 dBFS`；单期可在 `script.json` 设置 `"voice"` / `"rate"` 或传 `--voice` / `--rate` 覆写。
- **默认背景音乐**：固定使用 `public/bgm/和乐府 - 千年之后.mp3`（320kbps），无缝 3s 等功率循环、片头 0.35s 淡入 + 片尾 2.8s 淡出，以 `-22.0 dBFS` 铺底并在人声发声时自动平滑侧链闪避约 `-6.5 dB`（同时 SFX 退让 `-4.5 dB`）；仅在显式指定 `--bgm <路径>` / `--no-bgm` 时覆写。
- **严禁交付静音或少轨成片**：必须通过 `npm run render -- <期>` 一键完成渲染 + 中文配音/帧级音效/默认 BGM 三轨混音封装（`scripts/build_sfx.py`）+ `ffprobe` 双流校验（`video` + `audio`）+ 双平台发布物料包生成（`scripts/build-publish-pack.ts`）。每个分集目录 `out/<期>/` 仅保留唯一一个最终成片 MP4（`<期>.mp4`）。

## 画面规格

- **1920×1080 横屏，30fps**（`src/theme/index.ts` 的 `VIDEO`）。
- 封面两张：**3:4（1080×1440）** 合成名 `Ep<编号>Cover`，**4:3** 合成名 `Ep<编号>CoverLandscape`。
- 底图由出图模型生成（可选），放在 `public/assets/ep<编号>/`。每套风格自带会动的代码背景，不出图也能做完一期。**出图模型不画任何文字**；论文标题、书名、数字都由代码排版。
- 片尾频道名来自 `src/theme/index.ts` 的 `CHANNEL_NAME`。

## 准确性规则（最高优先级）

- 画面上的每一个数字都必须由 `src/lib` 的函数算出，或在 notes.md 写明来源；**不得手写近似值**。
- `src/lib` 的函数要有单元测试（vitest，`npm test`），覆盖 notes.md 里的每一个数值，并断言 script.json 里的数字与计算一致。
- 模拟数据在画面上必须标“模拟”或“示意模拟”（`Tag` 组件）；示意曲线标“示意”。
- 事实先用网页搜索核实，写进 notes.md；查不实的说法不用，或改成更保守的说法。
- 发现 script.json 里的事实或数字与 notes.md 不一致：停下来汇报，不要自行修改。

## 节奏规则

时长由 `scripts/build-timing.ts` 计算，写入 `episodes/<期>/timing.json`。**动画关键帧一律从 timing.json 读取，不得手写秒数**（beat 内部的动画按 beat 时长的比例安排）。

- 每个 beat 时长 = max(minSec, 字数 ÷ charsPerSec + padSec)；`emphasis` 为 true 的 beat 再加 emphasisSec。
  - 每期 script.json 都写 `"pace": { "charsPerSec": 6.5, "padSec": 0.6, "minSec": 1.8, "emphasisSec": 0.9 }`（约每 2–3 秒一句）。
  - “字数”= 该 beat 所有 lines 拼接后的字符数，不计空白和「」标记，标点计入。
- beat 之间 0.4 秒交叉淡化，不留黑场；背景层全程常驻。
- 第 0 帧就要有内容（背景加第一句字幕已可见），不放 logo 和片头。
- 画面推近：每 10 秒 3%，每个画面层最多累计 6%。

## 禁止事项

- 不得交付无配音、无音轨或漏混默认 BGM（《和乐府 - 千年之后》）的成片（除非显式指定 `--no-voice` / `--no-bgm`）。
- 不得在同一 `<Scene>` 内无条件叠放多个固定位组件（如 `<Stamp>`、`<Tag>`）：同一场景切换年份或标签时，必须先将旧组件淡出卸载（`opacity` 归零后卸载）再挂载新组件，或拆成两个不重叠的 `<Scene>`；由 `npm run check` 强制拦截。
- 不得使用有版权的图片和字体。字体只用 npm 安装的 @fontsource（Noto Serif SC、Noto Sans SC、Cormorant Garamond、JetBrains Mono，均为 OFL）。
- 不得让出图模型生成带文字、真人面孔、商标的图。
- 不得手改 `timing.json`（用 `npm run timing -- <期>` 重新生成）。
- 不得照搬其他创作者的文案、画面和素材。

## 常用命令

```
npm run dev                         # Remotion Studio 预览
npm test                            # 单元测试
npm run new-episode -- 013-my-topic # 生成新一期骨架并注册合成
npm run validate -- 013             # 校验脚本
npm run timing -- 013               # 生成 timing.json
npm run check -- 013                # 质检（每一步之后都跑）
npm run review -- 013               # 每个 beat 截一帧，拼成总览图
npm run styles                      # 生成全部风格的样张（out/styles/）
npm run render -- 013               # 固化一键交付：质检 → 双封面 → 渲染 → 中文配音+帧级音效+默认BGM《和乐府 - 千年之后》三轨混音封装(ffprobe双流校验) → 双平台物料包
npm run sfx -- 013                  # 单独重混音轨（默认含中文配音 zh-CN-YunxiNeural + 《和乐府 - 千年之后》，支持 --voice/--rate/--bgm）
npm run publish-pack -- 013         # 单独生成抖音 + 微信视频号发布物料包（标题/简介/章节/标签/封面/首评）
```

## 目录速查

```
episodes/<编号>-<短名>/   script.json（唯一内容来源）、notes.md、timing.json（自动生成）、image-prompts.md
src/Root.tsx              注册所有合成（new-episode 会自动注册）
src/lib/                  纯计算，不依赖 React，全部有测试
src/theme/                默认颜色、字体加载、画幅、频道名
src/styles/               风格包：themes.tsx（七套风格）、useTheme / ThemeProvider
src/components/           通用组件；Documentary.tsx：Photo、Stamp、Tag、DataReadout、PaperDoc、Chalk、useBeatEase；Recipes.tsx：TitleCard、StepList、DotHistogram、ScatterPlot
src/episodes/<期>/        每期画面
templates/episode/        新一期模板
public/assets/ep<编号>/   该期底图
scripts/                  validate-script、build-timing、new-episode、check-episode、review-stills
docs/                     workflow（流程）、structure-guide（结构）、styles（风格包）、image-prompts（出图）、topic-pool（选题）、publish-checklist、风格样张/
```

## 工作方式（强模型版）

- Claude Code 里可以直接用项目技能 `/make-episode`。
- 只在两处停下来等用户：① 选题和分镜确认，② 用户出图。其余步骤一路做完，每隔几步用一句话汇报进度。
- 模板（`npm run new-episode`）是起点，不是限制：结构、场景、组件都可以按题目重新设计，但必须守住准确性规则、节奏规则和 `npm run check` 全部通过。
- 每次改完画面都跑 `npm run review`，亲眼看总览图再交付。
