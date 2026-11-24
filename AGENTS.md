# kepu-video 项目规范（AGENTS.md）

> 面向人类开发者与 AI 协作者的执行手册。任何改动须遵循本文件约定。
> 最后更新：2026-11-23

## 1. 项目定位

抖音硬核科技 / AI 科普短视频**全自动流水线**：输入一个选题，输出 9:16 竖屏成片、封面图与抖音发布文案。

- 账号品牌：**AI风向标**（AI TRENDS）
- 成片规格：1080×1920 / 30fps / H.264 CRF18 / **-16 LUFS**（抖音响度标准）
- 视觉风格：内置 5 套主题（`dark_yellow` 黑底黄字 / `apple` 极简白 / `claude` 暖米人文 / `financial` 华尔街黑金 / `terminal` 极客终端绿），配色与语义 token 统一定义于 `src/components/Theme.tsx`

## 2. 技术栈与运行环境

| 层 | 技术 | 版本 / 要求 |
| :--- | :--- | :--- |
| 渲染 | Remotion + React + TypeScript | Remotion 4.x / React 18 / TS 5.6 |
| 运行时 | Node.js | ≥ 20（当前 v22.22.2） |
| 流水线 | Python | ≥ 3.10（当前 3.13.12） |
| Python 依赖 | edge-tts / numpy / scipy / soundfile | 见 `requirements.txt` |
| 系统工具 | ffmpeg / ffprobe | 必须（macOS: `brew install ffmpeg`） |
| 浏览器 | Google Chrome | Remotion 渲染依赖，路径见 §9 |

初始化：

```bash
npm install
python3 -m pip install -r requirements.txt
```

## 3. 目录结构与版本控制边界

**核心原则：`script.json` 是唯一真相源（source of truth）；其余生成物不纳入版本控制。**

| 路径 | 职责 | 纳入 Git |
| :--- | :--- | :---: |
| `src/` | Remotion 渲染源码（组件、模板、动效、类型） | ✅ |
| `scripts/` | Python 流水线（TTS、时间轴、BGM、音效） | ✅ |
| `episodes/<slug>/script.json` | 分镜脚本（人工/AI 创作源数据） | ✅ |
| `episodes/<slug>/timeline.json` | 流水线生成的帧级时间轴 | ❌ 生成物 |
| `episodes/.trends_cache.json` | 热点雷达本地抓取缓存（`pipeline.py scout` 生成） | ❌ 生成物 |
| `.agents/skills/` | 项目专属 Agent 技能（含 `topic-scout` 热点选题规范） | ✅ |
| `public/brand/` | 品牌源资源（Logo） | ✅ |
| `public/bgm/` | 24 首 BGM + catalog（固定 seed 确定性生成，支持按需懒生成） | ❌ 可再生成 |
| `public/sfx/` | 4 个转场/交互音效（`audio_synth.py` 程序化生成） | ❌ 可再生成 |
| `public/episodes/<slug>/` | 配音 MP3 / 逐词时间戳 `.words.json` | ❌ 生成物 |
| `out/<slug>/` | 干声母版 `_dry.mp4` / 成片 `_final.mp4` / 封面 / props / 抖音文案 | ❌ 生成物 |
| `.gitignore` / `requirements.txt` / `AGENTS.md` | 版本控制、依赖、开发规范 | ✅ |

BGM 与 SFX 由脚本自动再生成，无需提交二进制：`python3 scripts/bgm_library.py`、`python3 scripts/audio_synth.py sfx public/sfx`。流水线也内置了缺失时自动构建的回退逻辑。

## 4. 五步工作流

```text
0️⃣ 热点雷达选题：实时全网热点（优先）→ 国内外热门平台偏好题材 → IDEAS.md / 候选单
① 选题 → script.json（对话内 AI 生成 0 成本，或 Gemini API）
② pipeline 合成：Edge-TTS 逐词配音 + 字幕 + FFprobe 帧级对齐 → timeline.json
③ Remotion 渲染：9:16 动效 + 封面 Still（1080×1920 @30fps）
④ FFmpeg 母带：loudnorm -16 LUFS → 成片 + douyin_publish_info.txt
```

## 5. 常用命令

```bash
# 浏览器实时预览 / 微调（Remotion Studio）
npm run studio

# 从已有分镜脚本渲染成片（0 成本，无需 API Key）
npm run pipeline -- render episodes/<slug>/script.json
npm run pipeline -- render episodes/<slug>/script.json --force-tts   # 强制重配合配音
npm run pipeline -- render episodes/<slug>/script.json --bgm cyber_drive --theme terminal

# 批量增量渲染全部剧集（自动跳过已最新成片；加 --force 强制全量重渲染）
npm run pipeline -- batch-render

# 从主题一键生成分镜并渲染（需设置 GEMINI_API_KEY）
GEMINI_API_KEY="xxx" npm run pipeline -- topic "选题标题" --slug my-episode

# 2 秒极速为已有成片无损替换 BGM（自动复用 *_dry.mp4 干声母版 + 人声侧链闪避，不重渲染画面）
npm run pipeline -- swap-bgm out/<slug>/<slug>_final.mp4 tech_pulse --volume 0.24

# 热点雷达：抓取全网实时热点 + 国内外平台科普爆款源（结果缓存至 episodes/.trends_cache.json）
npm run pipeline -- scout
npm run pipeline -- scout --track ai --limit 15

# TypeScript 类型检查 / 分镜预检 / 极速重建双平台发布文案 / 全量重建 24 首 BGM 音乐库
npm run typecheck
npm run validate
npm run pipeline -- publish-info episodes/<slug>/script.json
python3 scripts/bgm_library.py
```

## 6. 分镜数据协议（`script.json`）

顶层字段：`slug` / `title`（≤20 字，钩子标题）/ `shortTitle`（**微信视频号必填，严格 6~16 字**）/ `coverTitle`（封面 2~3 行大字）/ `topic` / `tags`（**4~5 个精准中文垂直标签，严禁英文 slug 与跨垂类标签**）/ `pinQuestion`（**高互动置顶首评问题**）/ `contentTrack`（`extreme_science` / `ai_frontier` / `history_deep`）/ `contentFormat`（默认 `short`，深度长片填 `deep`）/ `accountName` / `accountTag` / `voice`（默认 `zh-CN-YunxiNeural`）/ `rate`（默认 `+20%`，短爆款建议 `+20%~+22%`）/ `fps` / `width` / `height` / `bgm` / `bgmVolume` / `scenes[]`。

每个 `scene`：`id`（唯一，建议 `scene-N-type`）/ `type` / `narration`（配音文案）/ `visual{}`。`audioFile` / `durationInFrames` / `startFrame` / `words` 由流水线自动填充，**不要手写**。

### 14 种分镜类型（`SceneType`，定义于 `src/types.ts`）

| `type` | 用途 | 关键 `visual` 字段 |
| :--- | :--- | :--- |
| `video` | **高留存主力**：全屏/画中画动态视频（Veo/Flow 奇观镜头） | `video{}`, `newsCard{}` |
| `stickman` | **高留存主力**：火柴人小剧场（声画同步动作+气泡+道具） | `stickman{ beats[] }` |
| `hook` | 黄金 3 秒钩子 | `lines[]`, `stat`, `sticker`, `emphasis[]`, `redWords[]` |
| `versus` | 新旧方案 / 双雄对比 | `left{}`, `right{}`, `verdict{}` |
| `flow` | 原理 / 架构流程拆解 | `nodes[]`（依次点亮） |
| `bignumber` | 巨型数字仪表盘 | `number{}`, `caption{}` |
| `bars` | 硬核数据柱状对比 | `bars[]`, `caption{}` |
| `analogy` | 人话翻译 A→B 比喻 | `from{}`, `to{}`, `explain{}` |
| `code` | 极客终端逐行打字机 | `file`, `code[]` |
| `timeline` | 技术演进 / 事件时间轴 | `events[]`（年份/节点依次弹入） |
| `quote` | 大字金句 / 大佬原话 | `quote{}`, `explain{}` |
| `media` | 截图 / AI 配图展示容器 | `media{}`, `explain{}` |
| `riemann` | 数学可视化专属动效 | `riemann{}` |
| `outro` | 极短收尾 + 互动提问（**≤35 字 / 4~6 秒**） | `checklist[]`, `question`, `cta` |

### 音画同步：`at` 字段

`visual` 中任何带 `at` 的元素，会在配音**念到该关键词时**才出现。实现链路：Edge-TTS `WordBoundary` → 逐词毫秒时间戳 → `fx.tsx` 的 `useCue()` 归一化关键词匹配到帧号（提前 3 帧）。

- ⚠️ `at` 的字符串必须能在 `narration` 中匹配到（忽略标点/空格/大小写），匹配失败会回退到默认帧，破坏同步感。
- `emphasis[]` / `redWords[]` 用于 Karaoke 字幕高亮，同样需与文案用词一致。

## 7. 双平台（抖音 + 微信视频号）爆款创作与发布规范（所有分支对话必遵）

> 基于 2026-11 双平台实测数据沉淀，确保所有分支对话产出的剧集都对齐同一套高完播、高互动标准：

1. **两档时长与形态分层（绝不混用）**：
   - **主力短爆款（`contentFormat: "short"`，占比 70%+）**：死守 **48~60 秒**（口播 270~340 字）、语速 `+20%~+22%`，优先采用 **`video + stickman` 混合视觉**（实测微信完播率 26%~42%、抖音 5s 完播率 45%~52%，是 80s+ 纯文字动效的 3~4 倍）。
   - **深度热点/历史中视频（`contentFormat: "deep"`，占比 ≤30%）**：90~180 秒，仅用于强新闻热点或大历史叙事，必须提供完整「视频章节」时间戳以吃搜索与视频号长停留流量。
2. **黄金前 15 秒强钩子 + 首镜 ≤55 字**：默认信息流观众未看过封面，前 15 字直接甩出反常识结论/极端后果，第 0 帧立刻出视觉高潮（优先 `video` 动态实景 + 强对比大字）；前 10~15 秒的标题排版必须形成**强字号与色彩分级**（白底半透明胶囊铺垫 → 108px 金黄发光主钩子 → 红底白字悬念冲击条），一眼锁住观众好奇心，将抖音 2s 跳出率压到 30% 以下。
3. **高视觉密度 + Google Flow 视频融合（严禁中后段大面积留白）**：
   - **Google Flow (Veo) 必配**：每期历史/奇观科普至少规划 **2 段 9:16 Google Flow 动态视频片段**（首镜强钩子 + 中后段高潮转折），并同步输出 `episodes/<slug>/FLOW_PROMPTS.md`；每段 `video` 分镜必须配高清 9:16 `fallbackImage` 兜底。若自动化浏览器在 Google Flow 触发风控拦截，**立即暂停渲染并先给出 2 段提示词等用户手动生成下载，待素材到位后再一次性渲染终版成片**（不浪费时间先渲无视频降级版）。
   - **全片 ≥75% 视觉覆盖率**：严禁中后段连续出现纯文字/纯卡片留白页！所有非 `video` / `media` / `stickman` 的结构化分镜（如 `timeline`、`versus`、`quote`、`flow`、`bignumber`、`bars`）**必须优先配置 `visual.bgImage`**（引擎在 `SceneView` 全局自动渲染动态推镜氛围底图 + 主题自适应遮罩），确保从头到尾每一镜都有紧贴内容的史实画面留住观众。
4. **片尾 5 秒铁律（完播率核心杠杆）**：`outro` 分镜口播**严格 ≤35 字（4~6 秒）**！禁止 12~18 秒的冗长复读总结（观众听到“总结”即划走，直接杀死抖音完播率）；用一句强二选一反问或“转给朋友测测”收尾。
5. **极简高对比标题党封面铁律（所有分支必遵）**：
   - `coverTitle` **严格 2 行、每行 4~7 字、两行总计 ≤12 字**，必须采用强悬念/反常识/震惊体标题党写法（如 `["不穿宇航服", "15秒就晕死！"]`、`["挖到12262米", "突然焊死井口！"]`），禁止长句子堆砌。
   - 视觉强制采用**高对比暗底/暗角实景底 + 第 1 行纯白 `#FFFFFF` + 第 2 行暴烈明黄 `#FFE600` + 粗黑描边 + 极短红底白字爆点角标**，彻底取消底部冗长 `topic` 胶囊，确保主页网格和小图信息流一眼炸屏。
6. **双平台差异化与发布红线**：
   - **必填字段**：`shortTitle`（视频号 6~16 字）、`tags`（4~5 个精准中文标签）、`pinQuestion`（发布后 1 分钟内发置顶首评）。
   - **严禁标签污染**：禁止英文 slug（如 `#spacewithoutsuit`）、禁止非 AI 科普混入 `#AI`/`#人工智能`、禁止在正文/话题打 `#作品由ai生成` `#ai生成视频`（实测 2s 跳出率 >60%；如需声明请仅在平台「自主声明」勾选）。
   - **禁止空标题/错字**：复制 `out/<slug>/douyin_publish_info.txt` 前务必按顶部「发布前 5 秒自检」核对。
   - **微信视频号加权动作**：在选题和文案中主动设计**可亲自验证/可考朋友的社交货币**，引导转发聊天与朋友圈。

## 8. 新增一期剧集的 SOP

0. **选题雷达（两级优先策略，所有选题请求必遵）**：
   - **第一优先级 · 互联网实时热点（48h–7 天内）**：每次用户要求选题时，必须先联网搜索并/或运行 `npm run pipeline -- scout`，优先挖掘科技/AI/科学突发新闻与国内全网热搜（微博/百度/知乎/抖音热点、Hacker News、Nature/Science、ArXiv、主流 AI 厂商发布）中具备科普转化价值的 S 级题材。
   - **第二优先级 · 国内外热门平台高偏好题材**：再结合抖音科普热榜、微信视频号/搜一搜高转发社交货币、B站/知乎高赞问题，以及 YouTube（Veritasium/Kurzgesagt/Vsauce/Two Minute Papers/Fireship 等）与 Reddit（`r/science`/`r/todayilearned`/`r/explainlikeimfive`/`r/LocalLLaMA`）的爆款题材做补位与本土化迁移（详见 `.agents/skills/topic-scout/SKILL.md`）。
   - 已有备选池位于 `episodes/IDEAS.md`，选题时需先与 `episodes/` 现有剧集及 `IDEAS.md` 自动去重，确认后入库或直接立项。
1. 在 `episodes/<slug>/` 新建 `script.json`（短爆款推荐参考 `episodes/space-without-suit/script.json`）。
2. 按 §7 规划分镜（短爆款 5~6 镜 / 48~60s，片尾 ≤35 字），填全 `shortTitle` / `tags` / `pinQuestion` / `contentTrack`。
3. 运行 `npm run validate` 确认零错误且无节奏/标签污染告警。
4. 运行 `npm run pipeline -- render episodes/<slug>/script.json`，检查日志里的每镜时长与总时长。
5. 用 `npm run studio` 预览，必要时微调 `visual` 或 `rate`，再 `--force-tts` 重渲染。
6. 产物在 `out/<slug>/`，按 `douyin_publish_info.txt` 分别发布至抖音与微信视频号，并立即发布置顶首评。

## 9. 扩展指南

- **新分镜模板**：在 `src/types.ts` 的 `SceneType` 增加类型与 `SceneVisual` 字段 → 在 `src/components/SceneTemplates.tsx` 的 `SceneRenderer.switch` 增加 case → 复用 `fx.tsx` 的 `Slam/Pop/CountUp/Sticker/Kicker/TitleReveal` 动效原语。
- **新 BGM**：在 `scripts/bgm_library.py` 的 `TRACKS` 增加一首的 spec（seed/bpm/chords/arp 等），重跑 `bgm_library.py`，并在 `types.ts` 的 `bgm` 注释补充曲目名。
- **品牌换色 / 新主题**：统一改 `src/components/Theme.tsx` 的 `THEMES` 定义（含 `ThemeTokens` 语义色值），禁止在组件内硬编码色值。

## 10. 已知问题与技术债

| # | 问题 | 影响 | 建议 |
| :-- | :--- | :--- | :--- |
| 1 | 离线回退依赖 macOS `say -v Tingting` | 非 Mac 环境离线不可用 | 引入跨平台离线 TTS 回退（如 Piper / `pyttsx3`） |
| 2 | 生成物曾散落在 `out/` 与 `public/`，体积大（成片 30MB） | 仓库膨胀 | 已通过 `.gitignore` 排除，见 §3 |

## 11. Git 协作规范

- 提交信息采用 Conventional Commits：`feat:` / `fix:` / `chore:` / `docs:` / `refactor:`。
- 源数据（分镜脚本）与渲染代码分开提交，便于追溯创作变更。
- 提交前确认 `git status` 无生成产物（§3 中标记 ❌ 的路径）混入。
