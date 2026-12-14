# kepu-video 项目规范（AGENTS.md）

> 面向人类开发者与 AI 协作者的执行手册。任何改动须遵循本文件约定。
> 最后更新：2026-12-12

## 1. 项目定位

抖音硬核科技 / AI 科普短视频**全自动流水线**：输入一个选题，输出 9:16 竖屏成片、封面图与抖音发布文案。

- 账号品牌：**AI风向标**（AI TRENDS）
- 成片规格：1080×1920 / 30fps / H.264 CRF18 / **-16 LUFS**（抖音响度标准）
- 视觉风格：内置 5 套主题（`dark_yellow` 黑底黄字 / `apple` 极简白 / `claude` 暖米人文 / `financial` 华尔街黑金 / `terminal` 极客终端绿），配色与语义 token 统一定义于 `src/components/Theme.tsx`

## 1.5 DeepSeek Harness 工作台接入（MCP，2026-12-14 新增）

本仓库已通过 **MCP** 接入 DeepSeek Harness，模型可直接调用 `mcp__kepu__kepu_*` 工具完成选题→校验→诊断→出片，无需人在工作台点按。

- **服务端**：`scripts/mcp_server.py`（stdio JSON-RPC）。**不复制业务逻辑**，直接 `import workbench.services.*` 与 `scripts/core/*`，与 :4180 工作台共用同一真相源；**不要求工作台在运行**。
- **DSH 侧**：bundle 位于 `~/dsh-bundles/kepu-mcp/`（patch + locale + icon + docs/DETAIL.md），以 link 方式装进 `~/.dsh/profiles/desktop`。**刻意放在仓库外**，避免被 `git clean` / `clean_artifacts` 扫掉。
- **本地自测**：`npm run mcp`，或 `echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | npm run mcp --silent`。
- **13 个工具**：`kepu_list_episodes` / `kepu_get_episode` / `kepu_validate` / `kepu_audit` / `kepu_publish_info` / `kepu_dashboard` / `kepu_trends` / `kepu_create_episode` / `kepu_save_script` / `kepu_fetch_broll` / `kepu_render` / `kepu_task_status` / `kepu_list_tasks`。
- **三道硬拦截**（源自 §13 踩坑，不是提示是拒绝）：① `essay`/`partial` 型 script 渲染需显式 `force`；② `commercial` 渲染器只放行 `video/media/collage/outro`；③ `kepu_save_script` 的 `script.slug` 与目录名不一致即拒写。
- **已知限制**：任务表为 MCP 进程内存态，重启后 `kepu_task_status` 查不到历史（日志仍在 `workbench/.run/mcp-tasks/`，渲染子进程不受影响）；抖音发布因 24h 登录态需人工扫码故未暴露；y2d / mp 产线暂未覆盖。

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

## 4. 五步工作流（含商业级动态 B-roll v2 产线）

```text
0️⃣ 热点雷达选题：实时全网热点（优先）→ 国内外热门平台偏好题材 → IDEAS.md / 候选单
① 选题 → script.json（对话内 AI 生成 0 成本；推荐配置 brollQueries[] 1~2 词英文实拍检索词）
② 实拍 B-roll 素材拉取：`pipeline.py broll <slug>` 自动从 Wikimedia Commons 拉取并转码 ≥4 段 1080×1920 30fps 实拍视频至 `public/episodes/<slug>/videos/broll-01..04.mp4`
③ pipeline 合成：Edge-TTS 逐词配音 + 字幕 + FFprobe 帧级对齐 → timeline.json
④ 商业级渲染（`render --commercial` 或 Remotion）：实拍动态背景 4.2s 切镜 + 12 帧弹性入场 + 卡拉OK逐词高亮字幕 + SFX 震动 + 闪白转场
⑤ FFmpeg 母带：侧链闪避 BGM + loudnorm -16 LUFS → 成片 + 封面 + douyin_publish_info.txt
```

## 5. 常用命令

```bash
# 浏览器实时预览 / 微调（Remotion Studio）
npm run studio

# 拉取实拍动态 B-roll 素材（默认 4 段 1080x1920 30fps，关键词优先用 1~2 个英文高频词）
npm run pipeline -- broll episodes/<slug>/script.json --queries "heart,cardiac,ECG,hospital" --count 4

# 商业级动态 B-roll 渲染（推荐：4.2s 实拍切镜 + 弹性入场 + 卡拉OK逐词高亮 + SFX 震动 + -16 LUFS）
npm run pipeline -- render episodes/<slug>/script.json --commercial

# 标准 Remotion 渲染成片（0 成本，无需 API Key）
npm run pipeline -- render episodes/<slug>/script.json
npm run pipeline -- render episodes/<slug>/script.json --force-tts   # 强制重配合配音
npm run pipeline -- render episodes/<slug>/script.json --bgm cyber_drive --theme terminal

# 批量增量渲染全部剧集（自动跳过已最新成片；加 --force 强制全量重渲染）
npm run pipeline -- batch-render

# 从主题一键生成分镜并渲染（需设置 GEMINI_API_KEY）
GEMINI_API_KEY="xxx" npm run pipeline -- topic "选题标题" --slug my-episode

# 2 秒极速为已有成片无损替换 BGM（自动复用 *_dry.mp4 干声母版 + 人声侧链闪避，不重渲染画面）
npm run pipeline -- swap-bgm out/<slug>/<slug>_final.mp4 tech_pulse --volume 0.24
npm run pipeline -- swap-bgm out/<slug>/<slug>_final.mp4 douyin:003 --volume 0.20      # 支持 douyin:<编号|safe|high|medium|calm|fav|vocal|关键词>

# 抖音收藏 BGM 曲库重建 BPM 与人声安全索引（public/douyin_bgm/catalog.json & README.md）
/opt/homebrew/bin/python3.13 scripts/douyin_bgm_indexer.py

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

### 16 种分镜类型（`SceneType`，定义于 `src/types.ts`）

| `type` | 用途 | 关键 `visual` 字段 |
| :--- | :--- | :--- |
| `video` | **高留存主力**：全屏/画中画动态视频（官方 Demo MP4 / 实拍素材 / 多图电影运镜 `fallbackImages`） | `video{}`, `newsCard{}` |
| `diagram` | **高质感主力（优先替代火柴人）**：Motion Canvas + Magic UI 流光边框毛玻璃节点 + SVG 能量光流对比（标题与首条链路第 0 帧即入场） | `diagram{ stageTag, lanes[], summary }` |
| `collage` | **高网感杂志拼贴 B-roll**：商业杂志风黄底报纸拼贴 + 胶带剪报 + 荧光笔划重点 + 红色倾斜印章（适合视频号商业/健康/社会实验与抖音新闻实证） | `collage{ masthead, headline, items[], stamp, summary }` |
| `stickman` | 备用卡通小剧场（仅偏轻松/生活科普按需使用，科技/AI 赛道优先用 `diagram`） | `stickman{ beats[] }` |
| `hook` | 黄金 3 秒钩子 | `lines[]`, `stat`, `sticker`, `emphasis[]`, `redWords[]` |
| `versus` | 新旧方案 / 双雄对比 | `left{}`, `right{}`, `verdict{}` |
| `flow` | 原理 / 架构流程拆解 | `nodes[]`（依次点亮） |
| `bignumber` | 巨型数字仪表盘 | `number{}`, `caption{}` |
| `bars` | 硬核数据柱状对比 | `bars[]`, `caption{}` |
| `analogy` | 人话翻译 A→B 比喻 | `from{}`, `to{}`, `explain{}` |
| `code` | Magic UI 流光极客终端逐行打字机（含行号与当前行高亮） | `file`, `code[]` |
| `timeline` | 技术演进 / 事件时间轴 | `events[]`（年份/节点依次弹入） |
| `quote` | 大字金句 / 大佬原话 | `quote{}`, `explain{}` |
| `media` | 截图 / AI 配图展示容器（支持 `spotlight` 局部聚光灯聚焦） | `media{ src, spotlight }`, `explain{}` |
| `riemann` | 数学可视化专属动效 | `riemann{}` |
| `outro` | 极短收尾 + 互动提问（**≤35 字 / 4~6 秒**） | `checklist[]`, `question`, `cta` |

### 音画同步：`at` 字段与中文多音字自动纠音

`visual` 中任何带 `at` 的元素，会在配音**念到该关键词时**才出现。实现链路：Edge-TTS `WordBoundary` → 逐词毫秒时间戳 → `fx.tsx` 的 `useCue()` 归一化关键词匹配到帧号（提前 3 帧）。

- ⚠️ `at` 的字符串必须能在 `narration` 中匹配到（忽略标点/空格/大小写），匹配失败会回退到默认帧，破坏同步感。
- `emphasis[]` / `redWords[]` 用于 Karaoke 字幕高亮，同样需与文案用词一致。
- **中文多音字自动纠音**：`scripts/pipeline.py` 内置 `POLYPHONE_TTS_MAP`（自动处理 `一行→一航`、`命令行→命令航`、`重跑/重来/重试→崇*`、`调教/调参/调优/调完→条*` 等科技/教程高频多音字，并保护 `一行人`、`重装步兵` 等例外），配音走纠音文本、字幕与 `at` 关键词自动无损还原原字；如需单片或单镜补充自定义纠音，可在 `script.json` 顶层或 `scene` 上添加 `ttsOverrides: { "原词": "同音等长词" }`。

## 7. 双平台（抖音 + 微信视频号）破万流创作线与发布规范（所有分支对话必遵）

> 基于 2026-11-28 双平台后台实测深度复盘（抖音 `cli-anything` 单条破 **9,018 播 / 267 藏 / 195 赞 / +19 粉 / 5s完播 49.6% / 2s跳出 28.3%**；视频号《每天喝8杯水》5.56% 转发、《25号宇宙》均播 208s、《半夜失眠》3,155 播 20 推荐）。所有分支对话必须统一遵守以下 8 条铁律：

0. **双平台已验证观众画像（一切选题与口播的锚点）**：
   - **抖音**：**男性 ~98–99%**，**31–40 岁占 50.4%（TGI 172）** + 24–30 岁 23.4% + 41–50 岁 17.3%，**一二线/新一线高消费职场与技术人群占 73%（一线 TGI 233）**。
   - **微信视频号（`AI输出小助手`）**：**男性 86.5%**，**30 岁以上成熟人群占 92.3%**（30–39 岁 42.3% / 40–49 岁 36.5% / 50+ 13.5%，18–24 岁为 0%）。
1. **双平台彻底分轨 + 大众秒懂选题铁律（2026-11-30 后台实测升级）**：
   - **抖音主力（80% 大众秒懂 `ai_tools` + 20% `ai_frontier`）**：死磕 **48~56s「非程序员 1 秒听懂 + 强视觉奇观/省钱结果感」GitHub 新锐开源神器**（对标《接管全软件》9,339 播 / +24 粉、《上帝之眼》2,311 播 / +13 粉 / 0.56% 吸粉率）。**双红线**：① 必须核验为近 1~6 个月内新星，绝不选老项目；② **砍掉纯程序员小众 API/会员池/代码代理工具**（实测 507~637 播、2s 跳出 37%~58%、0 涨粉），**严禁往抖音发 3~5min+ 长片或纯历史/物理冷知识**（实测 0 涨粉）。
   - **微信视频号主力（2026-12-11 数据实测聚焦双赛道，严禁泛化）**：
     - **赛道 A（高转发·长停留）——「日常反直觉生活心理」（90–120 秒）**：对标《超市人工收银台》（均播 **85.32 秒**、分享率 **2.83%**）；从具体日常小事切入，帮观众翻案并赋予正向体面标签，结尾指定精准转发对象（如“转给每次去超市都排人工队的朋友”）。
     - **赛道 B（高完播·强转粉）——「《自然》/顶刊前沿健康与硬核突发」（45–55 秒）**：对标《小行星贝努》（**27.56% 完播 / 1,339 播**）与《一管血查50种癌》（**1.11% 转粉**），统一启用 `channels_news` 6:7 红金突发头条封面。
     - **视频号三项禁令**：① **立刻停更抽象心理学名词课与负能量人际**（《煤气灯》《旁观者》《螃蟹效应》实测完播 4.3%–6.7%、分享全为 0）；② **严禁往视频号发纯程序员极客小工具**；③ **彻底清除跨品类错位导流**（科学/心理视频文案禁止硬挂「更多 AI 工具关注公众号『我用AI做事』」，把结尾 5 秒还给推荐/转发/关注）。
   - **发片时间与频次护栏**：**抖音严格日更 1~2 条**（日更 5 条会摊薄播放且封面点击归零），锁定 **12:30–13:20** 与 **19:00–21:00**（间隔 ≥6–8 小时，爆款起量时晚间顺延让路）；**微信视频号**锁定 **12:00–12:30** 与 **21:00–22:00**（日更 1 条，间隔 ≥9 小时），发完 30 分钟内自点「推荐(👍)」并转 1~2 个活跃群把推荐数先推过 5+。
2. **两档时长与形态分层（绝不混用）**：
   - **主力短爆款（`contentFormat: "short"`）**：死守 **48~56 秒**（口播 265~310 字，单镜严格 45~65 字）、语速 `+21%~+22%`（适用抖音工具与视频号前沿科学突发）。
   - **深度中长片（`contentFormat: "deep"`，仅限视频号日常反直觉生活心理/社会实验或极少数顶流大事件）**：90~180 秒，必须提供完整「视频章节」时间戳。
3. **生死线「2s 跳出 ≤32% / 5s 完播 ≥45%」+ 堵死 `00:14–00:16` 流失低谷（2026-11-30 晚间实测升级）**：
   - **收益/结果/痛点标题 + `#GitHub` 首位标签锁死 + 禁止生成方案 B 标题**：`ai_tools` 赛道标题打收益/结果/痛点，**不放星数**（数字用观众侧的：几步、几句话、多少钱、多久）；星数只作口播 35–45 秒边界段一句背书（翻译成观众语言，如「这么多人用、更新勤」），≥5 万星可在封面角落作小字。**永久锁定 `tags[0] = "GitHub"`**；`douyin_publish_info.txt` **仅输出唯一主标题，严禁生成方案 B 营销后缀标题**。（沿革：2026-12-10 按收藏 Top40 分析修订，旧「X.X万星神器！」标题公式停用，详见 `STYLE_GUIDE.md`「抖音工具类开头标准」节。）
   - **首镜前 8 字严禁英文黑话 + 有官方动态 MP4 必须顶到第 1 镜**：首镜前 8 字严禁出现 Claude / ChatGPT / Kimi / 服务器等英文技术词，直接用痛点拦截 / 结果先行 / 身份＋低门槛三模板之一开场（口播首句不放星数；沿革：2026-12-10 按收藏 Top40 分析修订，旧「刚刚飙破 X 万星」开场公式停用，详见 `STYLE_GUIDE.md`「抖音工具类开头标准」节）；**只要项目有官方实机演示 MP4/GIF，必须直接放在第 1 镜全屏循环开场（`video.src` + `layout: "fullscreen"`）**，绝不把静态截图放第 1 镜而把动态演示藏到第 4 镜。
   - **前 20 秒严禁喊“先点赞收藏/关注我”**：**第 2 镜（`00:09–00:18`）必须直接甩真实官方界面/实证 `media` 图**满足好奇心，把收藏与互动胶囊统一放到 **第 5 镜（00:38–00:46）** 和片尾 `outro`。
4. **强破「0 评论魔咒」+ 利益承诺吸粉引擎**：
   - **双节点视觉互动胶囊（`visual.engagePrompt`）**：**第 5 镜**提前弹出收藏/领地址胶囊（如 `"⭐ 先收藏防走丢 · 评论区打【开源】领地址 👇"`），**片尾 `outro`**再配一次站队胶囊；每期标配 **5–6 处词同步 `sfxCues`**。
   - **严禁「扣 1」指令撞车**：`pinQuestion` 与 `outro.question` 必须拆开指令——**站队选边扣数字（1/2），领 GitHub 项目地址统一让观众打【开源】或软件名**，拉升长评论权重；发布后 1 分钟内发置顶首评 + 5 分钟内补 1 条神评。
   - **利益承诺式片尾 CTA + 5 秒铁律**：`outro` 口播**严格 ≤35 字（4~6 秒）**，CTA 用具体利益承诺（如「关注 AI风向标 · 每天扒 1 个免费开源神器」）；封面图**严禁使用带聊天气泡/输入框的原始截图**以防抖音审核拦截。
5. **高视觉密度 + 0 Google Flow 额度视觉方案（方案 A+B + `diagram`，严禁低幼火柴人堆砌或 Three.js 粗糙 3D）**：
   - **黄金视觉配比（2 `video` + 1~2 真实实证 `media` + 1 `diagram`）**：短爆款推荐节奏为 **`video`（首镜：官方高清多图电影运镜 `fallbackImages` 或实景视频，第 0 帧即出画面）→ `media`（第 2 镜立刻甩真实 GitHub 官方界面 / NASA·新闻实证图，堵死 00:15 流失低谷！）→ `diagram`（第 3 镜用 Motion Canvas 风格毛玻璃 + SVG 能量光流架构对比替代火柴人，标题与第 1 条链路强制第 0 帧入场防黑屏）→ `video`（第 4 镜播官方实景 Demo MP4）→ `code`/`media` → `outro`**。每 8–9 秒切换一种视觉语言，兼顾高级质感、动态完播与权威真实感。
   - **方案 A（真实视频/界面直插，0 Flow 额度，最优先）**：
     - `ai_tools` 赛道优先直接从目标 GitHub 仓库官方 `docs/media/` 等目录拉取（推荐 `git clone --depth 1 --filter=blob:none --sparse`）**官方高清演示视频（`*.mp4`）与暗黑界面原图**，直接接入 `video.src` 与 `media.src`；
     - `extreme_science` / `ai_frontier` 赛道优先使用 **NASA / Wikimedia Commons / Pexels / Pixabay 免版权高清实拍视频与原图**；
     - **严禁**使用模糊图、廉价图库图或带平台水印的图。
   - **方案 B（多图电影运镜兜底，0 Flow 额度）**：`VideoScene.tsx` 已支持 `fallbackImages[]` 多图交叉淡入切换 + `motion: "cinematic"` 云台缓动漂移 + 动态流光呼吸层；即使不消耗 Google Flow 额度，也能在首镜和高潮镜保持电影感动态。
   - **已验证反模式禁令**：
     - **禁止使用 Three.js（`@remotion/three`）程序化几何 3D 场景做开场或主视觉**（实测观感粗糙、与暗黑 UI/实景风格割裂，且拖慢渲染并产生版本告警）；
     - **科技 / AI 赛道尽量不用 `stickman` 火柴人**（画风偏低幼，统一升级为 `diagram` 高级 MG 架构对比）；
     - **任何自定义分镜的首屏主体（标题 + 首条核心元素）必须第 0 帧立刻可见**，禁止等 2–3 秒后的 `at` 关键词才出现导致“字幕出来了画面还黑着”。
   - **商业级动态 B-roll 成片红线（2026-12-12 升级，杜绝「静态图+配音」幻灯片感）**：
     - **每条视频必须配套 ≥4 段真实动态视频素材（B-roll）**：统一通过 `npm run pipeline -- broll <slug> --queries "..." --count 4`（底层 `scripts/core/broll_fetcher.py`，官方 Wikimedia Commons Video API，100% CC 免费商用）拉取并转码为 1080×1920 30fps 存至 `public/episodes/<slug>/videos/broll-01..04.mp4`；检索词**务必使用 1~2 个高频英文短词**（如 `heart`/`ECG`/`coffee`/`microscope`），禁止堆砌 4 词长短语导致 0 命中。
     - **4.2 秒切镜 + 商业级动效包装**：优先通过 `npm run pipeline -- render episodes/<slug>/script.json --commercial`（底层 `scripts/core/commercial_renderer.py`，原生 Pillow + FFmpeg 不依赖 Chromium 沙箱）出片，确保全片每 ~4.2 秒自动切换实拍 B-roll 镜头、首帧 12 帧 ease-out 弹性入场、半透明磨砂卡片、卡拉 OK 逐词变金高亮字幕、词同步 SFX（`whoosh`/`hit`/`pop`/`ding`）与重音微震动、4 帧闪白切镜及 `-16 LUFS` 侧链闪避混音；文字渲染层自动剔除 Emoji 防止出现乱码方块。
   - **抖音收藏 BGM 双平台分轨规范（`public/douyin_bgm/`）**：`script.json` 与 `--bgm` / `swap-bgm` 均支持 `douyin:<编号|safe|high|medium|calm|fav|vocal|关键词>`（自动读取实测 BPM 卡点，原生支持 mp3/m4a）。抖音口播短片优先选用 `douyin:safe` / `douyin:high` / `douyin:medium`（避开强人声，`bgmVolume` 建议 `0.16–0.22`）；视频号发片为规避流行曲版权风险，渲染时加 `--keep-dry` 保留干声母版，再用 `swap-bgm` 2 秒切回 `public/bgm/` 无版权曲库出视频号版。
- **全片 ≥75% 视觉覆盖率**：所有非 `video` / `media` / `diagram` / `stickman` 的结构化分镜**必须优先配置 `visual.bgImage`**（引擎在 `SceneView` 全局自动渲染动态推镜氛围底图 + 遮罩）。
6. **双平台差异化高对比封面铁律（2026-12-14 升级：20 款多风格随机引擎）**：
   - **全局多风格防撞款 SOP**：严禁所有新片反复套用同一套暗黑黄字模板。统一通过 `scripts/cover/cover_gen.py`（底层 `scripts/cover/style_engine.py`，内置 **20 款全网热门版型 `S01`–`S20`**，100% 免费商用字体 + 自动字号适配防裁切）生成封面，配置 `"template": "auto"` + `"genre"`（`ai_tool` / `science` / `math_geo` / `psych` / `emotion` / `news` / `bio` / `vs` / `list`），自动从该题材风格池中随机抽取并避开最近 4 期已用样式，加 `--all-ratios` 一键输出 `3:4`、`6:7` 与 `4:3` 分享卡（详见 `scripts/cover/COVER_SPEC.md`）。
   - **抖音工具类（`3:4` 1080×1440）**：`coverTitle` 严格 2 行、每行 4~7 字、封面主标题不放星数（≥5 万星只可在指标卡片/角落背书），优先在 `ai_tool` 池（`S06` Bento白卡 / `S02` 奶油手账 / `S08` 酸性荧光 / `S15` 极客终端 / `S12` 苹果备忘录）中随机轮换。
   - **微信视频号 · 实时新闻/突发快讯类（`6:7` 1080×1260）**：强制使用真实新闻主体人物网络现场图（面部无遮挡），在 `news` 池（`S03` 突发红黑 / `S09` 复古头版 / `S14` 红黄大字人像，或传统 `channels_news`）中选用，严禁复用抖音工具类封面。
7. **双平台差异化发布、搜索流量与冷启动破冰红线**：
   - **必填字段**：`shortTitle`（视频号 6~16 字）、`tags`（4~5 个精准中文标签）、`pinQuestion`（二选一/扣 1 首评）。
   - **唯一主标题与视频章节吃搜索流量**：抖音仅生成并直接使用具体痛点+场景关键词的**唯一主标题**（彻底取消方案 B 雷同模板后缀），并**务必填写抖音「视频章节」**（后台实测 `安装与注意事项` 占章节点击 55.6%）。
   - **严禁标签污染**：禁止英文 slug、禁止非 AI 科普混入 `#AI`/`#人工智能`、禁止在正文/话题打 `#作品由ai生成` `#ai生成视频`（仅在平台「自主声明」勾选）。
   - **双平台破零动作**：发布后 1 分钟内发置顶首评 + 5 分钟内补 1 条神评；微信视频号（当前朋友♡池仅占 0.42%）第一时间**自点「推荐(👍)」并转发 1~2 个活跃群/朋友圈**，主动撬动“朋友在看”二阶流量。

## 8. 新增一期剧集的 SOP

0. **选题雷达（两级优先策略，所有选题请求必遵）**：
   - **第一优先级 · 互联网实时热点（48h–7 天内）**：每次用户要求选题时，必须先联网搜索并/或运行 `npm run pipeline -- scout`，优先挖掘科技/AI/科学突发新闻与国内全网热搜（微博/百度/知乎/抖音热点、Hacker News、Nature/Science、ArXiv、主流 AI 厂商发布）中具备科普转化价值的 S 级题材。
   - **第二优先级 · 国内外热门平台高偏好题材**：再结合抖音科普热榜、微信视频号/搜一搜高转发社交货币、B站/知乎高赞问题，以及 YouTube（Veritasium/Kurzgesagt/Vsauce/Two Minute Papers/Fireship 等）与 Reddit（`r/science`/`r/todayilearned`/`r/explainlikeimfive`/`r/LocalLLaMA`）的爆款题材做补位与本土化迁移（详见 `.agents/skills/topic-scout/SKILL.md`）。
   - 已有备选池位于 `episodes/IDEAS.md`，选题时需先与 `episodes/` 现有剧集及 `IDEAS.md` 自动去重，确认后入库或直接立项。
1. 在 `episodes/<slug>/` 新建 `script.json`（短爆款推荐参考 `episodes/space-without-suit/script.json`），同时填入 `brollQueries`（4~6 个 1~2 词英文高频检索词）。
2. 按 §7 规划分镜（短爆款 5~6 镜 / 48~60s，片尾 ≤35 字），填全 `shortTitle` / `tags` / `pinQuestion` / `contentTrack`。
3. 运行 `npm run validate` 确认零错误且无节奏/标签污染告警。
4. 运行 `npm run pipeline -- broll episodes/<slug>/script.json --count 4` 拉取 4 段 1080×1920 实拍 B-roll 动态视频（如需自定义关键词可加 `--queries "kw1,kw2,..."`）。
5. 运行 `npm run pipeline -- render episodes/<slug>/script.json --commercial`（或标准 Remotion 模式去掉 `--commercial`），检查每镜时长、总时长并抽帧核验画面/字幕无遮挡、无 Emoji 方块。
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

## 12. 海外科普中文复刻管线（y2d，原 youtube2douyin）

本仓库已融合原 `youtube2douyin` 16:9 海外科普长视频整片中文复刻与多平台打包管线，与 Remotion 原创线共用 `episodes/`、`out/` 与 `workbench/` 创作工作台：

- **代码与配置**：`scripts/y2d/`（主入口 `scripts/y2d/pipeline.py`）、`config/y2d/`（`settings.json`、`compliance_rules.json`，`cookies.txt` 严禁入库）、`public/y2d/`（字体与角色素材）、`.cache/y2d/`（`downloads/` 与 `input_audio/`，不进 Git）。
- **剧集标识**：`episodes/<ep>/dub_script.json`（与 Remotion 的 `script.json` 按文件名自动区分）。
- **常用命令**：
  - 合规红线质检：`python3 scripts/y2d/pipeline.py check --script episodes/<ep>/dub_script.json`
  - 一键全流程（质检 → VoiceStudio 配音 → 1080p 合成 → 四尺寸封面与文案）：`python3 scripts/y2d/pipeline.py run --script episodes/<ep>/dub_script.json --clean-temp`
  - 仅重出四尺寸封面或发布文案：`python3 scripts/y2d/pipeline.py package --script episodes/<ep>/dub_script.json --covers-only`
- **详细规范**：见 `config/y2d/PROJECT_RULES.md`。

## 13. 实战踩坑复盘与防呆红线（2026-12 新增）

以下为 2026-12 批量生产、工作台接入与重制返工中沉淀的 8 条硬性防呆规则，后续创作与改代码必须遵守：

1. **人物 / 金句剧集严禁「张冠李戴」兜底图**：
   - 踩坑：制作《乔布斯8句大实话》等人物类剧集时，误用其他人物的本地图片（如黄仁勋）做占位兜底，导致成片人物与文案完全不符。
   - 规范：人物传记 / 名人金句类剧集**必须使用该人物本人的多张高清真实照片**（如 Wikimedia Commons），严禁用他人照片占位；人像容器统一设置 `objectPosition: 'center 20%'` 防止切头顶/额头；所有素材入库前统一 `sips -Z 1280` 压至 `≤1280px`（若遇 WebP 伪装 `.jpg` 导致 `sips` 报 Error 13，改用 Pillow `convert('RGB')` 统一转真 JPEG）。
2. **`collage` 手机端字号与卡片密度红线**：
   - 踩坑：1080×1920 竖屏单镜塞 3 张金句卡片且字号仅 `34px`，在手机端折合 ~12px，观众根本看不清。
   - 规范：`src/components/CollageScene.tsx` 已升级为 2 卡大字排版（2 卡主文 `50px` 加粗 / 3 卡 `42px`，标签 `28px`，数字 `52px`，底栏总结 `38px`，缩略图 `280×236`）。金句 / 清单类剧集统一采用 **每镜 2 卡**（如 8 句话拆 4 镜），严禁单镜硬塞 3~4 句长文。
3. **抖音 `#标签 ` 末尾空格强制保留**：
   - 踩坑：`" ".join(f"#{t}" for t in tags)` 搭配 `.strip()` 会裁掉最后一个标签后的空格，导致抖音发布页 / CLI 无法触发最后一个话题标签。
   - 规范：所有 `#标签`（含最后一个）后面**必须保留一个半角空格**（`"".join(f"#{t} " for t in tags)` 且禁止对标签串做 `.strip()`）。已在 `scripts/pipeline.py`、`scripts/douyin_cli_publish.py`（`ensure_hashtag_spaces`）、`workbench/server.py` 与 `DouyinCliPublishPanel.tsx` 统一固化。
4. **macOS Python 解释器漂移（`No module named 'edge_tts'`）**：
   - 踩坑：新开终端默认 `python3` 与安装了 `edge_tts` 的 Homebrew Python 不一致，导致 `npm run pipeline` 批量渲染全线报错。
   - 规范：`package.json` 的 `pipeline` / `validate` 已锁定 `/opt/homebrew/bin/python3.13`；后续新增 npm 脚本或本地定时任务也须显式调用该解释器路径。
5. **`validate --strict` 契约与流水线 API 易错点**：
   - `theme` 仅接受 5 个内置枚举（`dark_yellow` / `apple` / `claude` / `financial` / `terminal`），不可自造主题名。
   - `coverTitle` 前 2 行总计 `≤12` 字（每行 `≤7` 字）；`shortTitle` 严格 `6~16` 字且禁逗号、感叹号等禁用符号；`outro` 口播控制在 `25~40` 字（4~6 秒）。
   - Python 调用 `pipeline.write_douyin_publish_info(ep_data, ep_out_dir)` 时，`ep_out_dir` 必须传 `pathlib.Path` 对象（传 `str` 会触发 `TypeError`）。
6. **Remotion 并发稳定性与 `douyin-open-cli` 生产红线**：
   - Remotion 渲染已统一使用 `--concurrency=3 --timeout=120000`（配合 `≤1280px` 图片）避免并发内存抖动与超时。
   - `douyin-open-cli`（v1.0.8，本机路径 `~/.local/bin/douyin-open-cli`）已接入 `scripts/douyin_cli_publish.py` 与工作台：仅支持**个人号**且扫码授权每 **24 小时**过期（无法无人值守跨周定时发，需每日复授）；自定义封面必须先 `video upload-image --file <path> --yes` 拿到 `image_id` 再传给 `video publish` 的 `custom_cover_image_url`（不可直接传本地路径或普通 URL）；写操作须预览确认后再加 `--yes`，遇到超时或 `WRITE_OUTCOME_UNKNOWN` 严禁自动盲目重试。
7. **突发新闻 B-roll 严禁盲用 Wikimedia 泛搜视频 + 渲染前逐段抽帧验片（2026-12-12 新增）**：
   - 踩坑：重制 `huang-third-hearing-1dollar` 时，Wikimedia Commons 通用关键词检索命中了 FBI 悬赏录像、Linux 黑屏终端（`tty1` 后半段纯黑）、无关路人口播与显微镜英文片头，导致成片出现黑屏和严重跑题画面；同时 `--commercial` 渲染器仅支持 `video` / `media` / `collage` / `outro` 四类分镜（`bignumber` / `timeline` 会渲染为空白卡片），且首镜/片尾标题过长易出现标点孤字换行。
   - 规范：① 突发新闻 / 人物事件类剧集**优先用本事件真实新闻现场图与相关地标图**，经 FFmpeg `zoompan` 生成 4 段差异化运镜（缓推 / 缓拉 / 左移 / 右移）的 1080×1920 30fps 动态 `broll-01..04.mp4`，避免泛关键词拉取失控素材；② 凡调用 `broll_fetcher.py` 拉取外部视频，**渲染前必须对每段 `broll-*.mp4` 抽检前/中/后 3 帧**，确认零黑屏、零无关人物/英文片头/录屏后再入片；③ 走 `render --commercial` 时分镜类型限定为 `video` / `media` / `collage` / `outro`，成片后抽检 6 镜拼图核验无孤字换行与遮挡。
8. **重制已归档剧集必须同步覆盖 `out/已发布/` 与旧版封面文件（2026-12-12 新增）**：
   - 踩坑：`cover_gen.py` 将新版 `channels_news` 封面写入 `out/<slug>/cover.png`，但已归档目录 `out/已发布/<slug>-已发布/` 仍留存旧版 Remotion 默认封面 `*_cover.jpeg` 及旧成片，导致打开归档目录时仍看到旧封面。
   - 规范：对已移入 `out/已发布/` 的剧集重制封面或成片时，必须同步覆盖 `out/<slug>/` 与 `out/已发布/<slug>-已发布/` 两处的 `*_final.mp4`、`cover.png`、同名兼容版 `*_cover.jpeg`、`qc_contact_sheet.jpg` 及 `douyin_publish_info.txt`（并将文案内的封面引用更新为 `cover.png`）。

## 14. 公众号图文与贴图管线（mp，与视频产线并轨）

本仓库已将微信公众号图文与贴图全流程合并为主仓平等产线（与 `remotion`、`y2d` 三足鼎立），共用 `EventHub` 事件发现台、`public/shared/` 共享素材层、`episodes/workspace_meta.json` 状态库与 `workbench/` 创作工作台：

- **源码与配置**：`articles/<slug>/article.json` + `article.md` + `sources.md` + `assets/`（纳入 Git）；`config/mp/PROJECT_RULES.md`（权威规则）、`config/mp/.env`（微信凭证，严禁入库）；`out/articles/<slug>/`（构建产物 HTML、2.35:1 与 1:1 封面预览，不进 Git）。
- **常用命令**：
  - 近 14 天排期与「一天只发一篇」防撞车看板：`npm run mp -- schedule`（加 `--check-wechat` 实时核对微信草稿箱）
  - 红线质检（含北京日历单日防撞车 + 推送记录核验）：`npm run mp -- check <slug>` 或 `npm run mp -- check --all`
  - 3 秒合成 2.35:1 + 1:1 安全区双封面：`npm run mp -- cover <slug>`
  - 构建现代极简风微信合规 HTML：`npm run mp -- build <slug>`
  - 幂等推送微信公众号草稿箱（内置单日限发安检与定时发表强提醒）：`npm run mp -- push <slug>`（预演加 `--dry-run`）
  - 一题多吃双向派生：`npm run mp -- derive --from-episode <ep_slug>` / `npm run mp -- derive --from-article <art_slug>`
- **详细规范**：见 `config/mp/PROJECT_RULES.md`。
