# kepu-video 项目规范（AGENTS.md）

> 面向人类开发者与 AI 协作者的执行手册。任何改动须遵循本文件约定。
> 最后更新：2026-11-19

## 1. 项目定位

抖音硬核科技 / AI 科普短视频**全自动流水线**：输入一个选题，输出 9:16 竖屏成片、封面图与抖音发布文案。

- 账号品牌：**AI风向标**（AI TRENDS）
- 成片规格：1080×1920 / 30fps / H.264 CRF18 / **-16 LUFS**（抖音响度标准）
- 视觉风格：黑底黄字高对比知识区风（近黑 `#0A0A0B` + 柠檬黄 `#FFE600` + 警示红 `#FF3B30`），配色定义见 `src/components/Theme.tsx`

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
| `public/brand/` | 品牌源资源（Logo） | ✅ |
| `public/bgm/` | 5 首 BGM + catalog（固定 seed 确定性生成） | ❌ 可再生成 |
| `public/sfx/` | 转场音效（程序化生成） | ❌ 可再生成 |
| `public/episodes/<slug>/` | 配音 MP3 / VTT / 逐词时间戳 | ❌ 生成物 |
| `out/<slug>/` | 成片 MP4 / 封面 / props / 抖音文案 | ❌ 生成物 |
| `.gitignore` / `requirements.txt` / `AGENTS.md` | 版本控制、依赖、开发规范 | ✅ |

BGM 与 SFX 由脚本自动再生成，无需提交二进制：`python3 scripts/bgm_library.py`、`python3 scripts/audio_synth.py sfx public/sfx`。流水线也内置了缺失时自动构建的回退逻辑。

## 4. 四步工作流

```text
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
npm run pipeline -- render episodes/<slug>/script.json --bgm cyber_drive

# 从主题一键生成分镜并渲染（需设置 GEMINI_API_KEY）
GEMINI_API_KEY="xxx" npm run pipeline -- topic "选题标题" --slug my-episode

# 2 秒极速为已有成片混入 BGM（带人声侧链闪避，不重渲染画面）
npm run pipeline -- swap-bgm out/<slug>/<slug>_final.mp4 tech_pulse --volume 0.24

# 重建 BGM 音乐库
python3 scripts/bgm_library.py
```

## 6. 分镜数据协议（`script.json`）

顶层字段：`slug` / `title`（≤20 字，钩子标题）/ `coverTitle`（封面 2~3 行大字）/ `topic` / `accountName` / `accountTag` / `voice`（默认 `zh-CN-YunxiNeural`）/ `rate`（默认 `+18%`）/ `fps` / `width` / `height` / `bgm` / `bgmVolume` / `scenes[]`。

每个 `scene`：`id`（唯一，建议 `scene-N-type`）/ `type` / `narration`（配音文案）/ `visual{}`。`audioFile` / `durationInFrames` / `startFrame` / `words` 由流水线自动填充，**不要手写**。

### 8 种分镜类型（`SceneType`，定义于 `src/types.ts`）

| `type` | 用途 | 关键 `visual` 字段 |
| :--- | :--- | :--- |
| `hook` | 黄金 3 秒钩子 | `lines[]`, `stat`, `sticker`, `emphasis[]`, `redWords[]` |
| `versus` | 新旧方案 / 双雄对比 | `left{}`, `right{}`, `verdict{}` |
| `flow` | 原理 / 架构流程拆解 | `nodes[]`（依次点亮） |
| `bignumber` | 巨型数字仪表盘 | `number{}`, `caption{}` |
| `bars` | 硬核数据柱状对比 | `bars[]`, `caption{}` |
| `analogy` | 人话翻译 A→B 比喻 | `from{}`, `to{}`, `explain{}` |
| `code` | 极客终端逐行打字机 | `file`, `code[]` |
| `outro` | 总结清单 + 涨粉引导 | `checklist[]`, `question`, `cta` |

### 音画同步：`at` 字段

`visual` 中任何带 `at` 的元素，会在配音**念到该关键词时**才出现。实现链路：Edge-TTS `WordBoundary` → 逐词毫秒时间戳 → `fx.tsx` 的 `useCue()` 归一化关键词匹配到帧号（提前 3 帧）。

- ⚠️ `at` 的字符串必须能在 `narration` 中匹配到（忽略标点/空格/大小写），匹配失败会回退到默认帧，破坏同步感。
- `emphasis[]` / `redWords[]` 用于 Karaoke 字幕高亮，同样需与文案用词一致。

## 7. 新增一期剧集的 SOP

0. 选题来源：优先从 `episodes/IDEAS.md` 选题库挑选（S 级热点尽早排期，C 级常青款填空档），或将新选题追加进选题库。
1. 在 `episodes/<slug>/` 新建 `script.json`，复制 `episodes/deepseek-moe/script.json` 作为结构模板。
2. 规划 6~8 个分镜，总时长控制在 45~65 秒（每镜配音 ≈ 6~10 秒）。
3. 每个分镜选合适 `type`，填写 `narration` 与 `visual`，并为关键元素设置 `at`。
4. 运行 `npm run pipeline -- render episodes/<slug>/script.json`，检查日志里的每镜时长与词数。
5. 用 `npm run studio` 预览，必要时微调 `visual` 或 `rate`，再 `--force-tts` 重渲染。
6. 产物在 `out/<slug>/`，按 `douyin_publish_info.txt` 发布。

## 8. 扩展指南

- **新分镜模板**：在 `src/types.ts` 的 `SceneType` 增加类型与 `SceneVisual` 字段 → 在 `src/components/SceneTemplates.tsx` 的 `SceneRenderer.switch` 增加 case → 复用 `fx.tsx` 的 `Slam/Pop/CountUp/Sticker/Kicker/TitleReveal` 动效原语。
- **新 BGM**：在 `scripts/bgm_library.py` 的 `TRACKS` 增加一首的 spec（seed/bpm/chords/arp 等），重跑 `bgm_library.py`，并在 `types.ts` 的 `bgm` 注释补充曲目名。
- **品牌换色**：统一改 `src/components/Theme.tsx` 的 `C` 常量，禁止在组件内硬编码色值。

## 9. 已知问题与技术债

| # | 问题 | 影响 | 建议 |
| :-- | :--- | :--- | :--- |
| 1 | `remotion.config.ts` 与 `pipeline.py` 硬编码 macOS Chrome 路径 | 跨平台渲染失败 | 改为环境变量或自动探测 |
| 2 | `README.md` 的「8 大模板」命名（`hook_title` 等）与实际 `SceneType`（`hook` 等）不符 | 误导协作方 | 以 `src/types.ts` 为准，择机修正 README |
| 3 | 生成物曾散落在 `out/` 与 `public/`，体积大（成片 30MB） | 仓库膨胀 | 已通过 `.gitignore` 排除，见 §3 |
| 4 | 离线回退依赖 macOS `say -v Tingting` | 非 Mac 环境离线不可用 | 引入跨平台离线 TTS 回退 |

## 10. Git 协作规范

- 提交信息采用 Conventional Commits：`feat:` / `fix:` / `chore:` / `docs:` / `refactor:`。
- 源数据（分镜脚本）与渲染代码分开提交，便于追溯创作变更。
- 提交前确认 `git status` 无生成产物（§3 中标记 ❌ 的路径）混入。
