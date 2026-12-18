# 知识短视频工作流（Remotion + AI）

用 AI 编程助手加 [Remotion](https://www.remotion.dev/)，做纪录片质感的横屏知识短视频：中文配音（默认 Edge-TTS `zh-CN-YunxiNeural`）+ 帧级拟音 + 默认 BGM《和乐府 - 千年之后》，配字幕与代码动画画面，一期 2–3 分钟。
画面全部可以由代码生成（七套可选风格，自带会动的背景），也可以再配出图模型画的氛围底图。所有数字都由代码算出，并有单元测试。

**第一次使用，请先读《用前必看.pdf》。**

## 三分钟上手

```bash
npm install
npm run dev                 # 打开 Remotion Studio：Ep000 是教学样例，Style-<风格> 是七套风格的样张
npm test                    # 单元测试应全部通过
npx remotion render Style-moonlit out/moonlit.mp4 --muted   # 渲染一条 20 秒的风格样张试试
```

## 做新的一期

```bash
npm run new-episode -- 013-my-topic    # 生成整套骨架
npm run check -- 013                   # 质检（每做完一步都跑一次）
npm run review -- 013                  # 每个 beat 截一帧，拼成总览图自查
npm run render -- 013                  # 一键渲染 + 中文配音/帧级音效/默认BGM《和乐府 - 千年之后》混音 + 双封面 + 双平台发布物料包
```

完整步骤见 `docs/workflow.md`。项目规则见 `CLAUDE.md`（`AGENTS.md` 内容相同，给 Codex 等工具用）。

## 目录

```
episodes/<期>/          script.json（唯一内容来源）、notes.md（事实核对）、timing.json（自动生成）、image-prompts.md
src/lib/                纯计算与测试（画面上的数字都从这里来）
src/styles/             风格包（七套风格，见 docs/styles.md）
src/components/         通用组件：Documentary.tsx（照片底图、年份戳、文献纸页……）、Recipes.tsx（片名卡、清单、光点直方图、散点图）
src/episodes/<期>/      每期画面
templates/episode/      新一期的模板（new-episode 使用）
public/assets/ep<编号>/ 该期的出图
docs/                   流程、结构、出图、选题、检查清单
```

## 需要自己替换的

- `src/theme/index.ts` 里的 `CHANNEL_NAME`（片尾显示的频道名）
- 想换画面风格：在 script.json 里写 `"style": "<风格 id>"`，七套风格见 `docs/styles.md` 和 `docs/风格样张/`
