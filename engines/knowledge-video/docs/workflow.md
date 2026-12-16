# 做一期的标准流程

按这份流程，任何新对话（Claude Code、Codex 或其他工具）都能做出同样水平的视频。
动手前先读三份文档：本文件、`docs/structure-guide.md`（爆款结构）、`CLAUDE.md`（硬性规则）。
参考实现：教学样例 000（`episodes/000-monty-hall/`、`src/episodes/000-monty-hall/`），全部代码画面。画面风格见 `docs/styles.md`。

只做**横屏 1920×1080**，不做竖屏版。

---

## 第 1 步：选题（需要用户确认）

从 `docs/topic-pool.md` 里选，或者新提。每个候选按四项打分，**四项都强才做**：

| 项 | 问自己 |
|---|---|
| 钩子 | 观众是不是正处在这个处境里？（考试、社交、工作、感情、身体） |
| 故事线 | 有没有真实的年份、人物、论文或事件，能串成一段历程？ |
| 能模拟 | 有没有一个模型能用代码真跑出来，并且贯穿全片？ |
| 反转 | 是不是“你以为 A，其实 B”，而且能叠两到三层？ |

只讲知识、和观众没关系的题不做：画面再好，数据也起不来。

## 第 2 步：分镜（需要用户确认）

按 `docs/structure-guide.md` 的标准结构写一张分镜表，列出秒数、内容和画面来源（GPT 底图还是代码）。三种骨架任选其一：

- **A 历史接力**：问题 → 片名 → 按年份逐站推进（每站一个人、一份文献、一个演示）→ 回到今天的你
- **B 反常现象加模型**（教学样例 000 用的就是这种）：日常场景 → 真实事件 → 模型逐步演示 → 多层反转 → “那怎么办 1/3、2/3、3/3” → 回到开头
- **C 隐喻加重新解读**：三个日常画面 → 能数出来的机制 → 套到身体 → 套到感情 → 重新解读概念 → 今晚的小行动

分镜必须包含：
- 0–8 秒有反常识的断言，或者“你以为……其实”
- 片名卡在 8–14 秒出现，包括中文片名、外文副标题、一句副题
- 一个悬念，30–90 秒后才解开
- 两到三层反转（常用“更反直觉的是”引出）
- 一个贯穿全片的模型，画面上有实时变化的读数
- 每个历史节点都有年份戳和文献实物（论文标题、书名、原文引语）
- 结尾回到开头的画面，用一句开脱或反转收尾，最后列出文献

## 第 3 步：出图清单（交给用户用 GPT 出图）

先运行 `npm run new-episode -- <编号>-<短名>` 生成整套骨架（含 `episodes/<期>/image-prompts.md` 模板和 `public/assets/ep<编号>/` 目录），再按 `docs/image-prompts.md` 填写提示词。
一期通常需要：
- 4–6 张场景底图（16:9）
- 1 张空白旧纸（用来排文献标题）
- 封面底图：3:4 和 4:3 各一张
- 必要时加几个透明底道具

**文字一律不让 GPT 画**：论文标题、书名、数字都由代码排版。
然后**等用户把图放进目录**。图到了以后先拼成一张总览检查：风格是否统一，构图有没有给字幕和图表留出空间。

## 第 4 步：核实事实

在等图的同时就可以做。用网页搜索逐条核实分镜里的事实，包括人物、年份、原话、实验细节和数字。
- 找得到原始数据就用原始数据（放进 `episodes/<期>/` 的 json 文件，由 `src/lib` 读取）
- 模拟数据必须在画面上标“模拟”或“示意模拟”
- 查不实的说法不用，或者改成更保守的说法（例如只写“上世纪六十年代”，不写具体年份）

全部写进 `episodes/<期>/notes.md`，格式参考教学样例 000：一张事实表，加一段“注意”。

## 第 5 步：计算模块和测试

在 `src/lib/<名字>.ts` 写纯计算函数：模拟要用固定种子（`mulberry32`），统计量要写成函数。
再在 `src/lib/<名字>.test.ts` 写测试，覆盖 notes.md 里的每一个数字，并断言 script.json 里写的数字与计算结果一致。`npm test` 必须全部通过。

**先算出数字，再把数字写进脚本。**

## 第 6 步：script.json

- 写 45–55 个 beat，每个 beat 1–2 行，每行不超过 26 字
- 加上 `"pace": { "charsPerSec": 6.5, "padSec": 0.6, "minSec": 1.8, "emphasisSec": 0.9 }`
- `emphasis` 只用在金句和关键数字上，大约 8–10 个
- 运行 `npm run validate -- <期>` 和 `npm run timing -- <期>`，目标时长 2 分 10 秒到 2 分 40 秒

## 第 7 步：画面

在 `src/episodes/<期>/` 下实现，文件划分参考教学样例 000（`src/episodes/000-monty-hall/`）：
- `common.tsx`：本期图片目录，以及通用组件的包装
- `<模型>.tsx`：贯穿全片的模拟
- `Stages.tsx`：照片场景、片名卡、文献、清单、结尾
- `Ep<编号>.tsx`：用 `Scene` 按 beat 编排，`BeatTrack` 负责字幕（默认 `y: 880`，放在底部）
- `Cover.tsx`：GPT 底图加代码排版的标题

通用组件在 `src/components/Documentary.tsx` 和 `src/components/Recipes.tsx`（TitleCard、StepList、DotHistogram、ScatterPlot）：
- `Photo`：底图，底部自动压暗
- `Stamp`：左上角年份戳
- `Tag`：右上角“模拟”标签
- `DataReadout`：读数
- `PaperDoc`：旧纸文献
- `Chalk`：粉笔字
- `useBeatEase`：按 beat 比例取进度

在 `src/Root.tsx` 注册 `Ep<编号>`、`Ep<编号>Cover`、`Ep<编号>CoverLandscape`。

## 第 8 步：自查

```
npm run check -- <期>     # 先质检，全部 ✓
npm run review -- <期>    # 再截帧自查
```

每个 beat 截一帧，拼成 `out/<期>/review-sheet-*.jpg`。逐张看，检查这几项：
- 文字有没有重叠、出界，有没有压到字幕
- 读数和标注是否挤在一起
- 金句卡有没有挡住正在演示的图表（挡住了就把那个 beat 改成 `mode: "subtitle"`）
- 模型的每一步变化是不是看得出来
- 有没有标“模拟”或“示意模拟”

改完再跑一次，直到没有问题。

## 第 9 步：渲染

```
npx remotion render Ep<编号> out/<期>/<期>.mp4 --muted
npx remotion still Ep<编号>Cover out/<期>/cover.png
npx remotion still Ep<编号>CoverLandscape out/<期>/cover-landscape.png
ffprobe -v error -show_entries stream=codec_type:format=duration out/<期>/<期>.mp4
```

确认只有一条 video 流（没有音轨），时长与 timing.json 一致。然后对照 `docs/publish-checklist.md` 检查，最后提交 git。

## 第 10 步：发布后

48 小时后把数据记到你自己的表格里，重点看完播率和观众在第几秒划走，用来调整下一期。
