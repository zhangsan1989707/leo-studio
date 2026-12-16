# leo-studio 项目深度技术分析文档（Agent 专用）

> **文档定位**：面向外部 AI Agent（架构评审、代码重构、功能扩展、测试补全、自动化运维）的完整项目全景手册。  
> **仓库路径**：`/Users/USER/project/leo-studio`  
> **快照日期**：2026-12-15（基于当前磁盘代码与配置实测整理）  
> **配套权威文档**：日常开发红线见 `AGENTS.md`；内容运营方法论见 `docs/CONTENT_PLAYBOOK.md`；视觉风格注册表见 `STYLE_GUIDE.md`；重构演进状态见 `docs/OPTIMIZATION_PLAN.md`。

---

## 1. 项目定位与业务全景

`leo-studio` 是一套面向单人/小团队的**多平台自媒体全链路自动化生产、发布与增长复盘工作台**。它在一个单体仓库（Monorepo）内同时整合了 **4 条独立内容产线**、**本地全栈创作工作台（`:4180`）**、**4 平台只读数据同步与决策总控台**、**每日 PDCA 增长复盘闭环**以及 **MCP 协议 Agent 接口**。

### 1.1 四大内容产线与目标平台

| 产线 | 目标平台 / 账号 | 产物形态 | 源数据目录 | 当前规模 | 核心规则文档 |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **原创短视频（Remotion / Commercial / Python Engines）** | 抖音（`AI风向标`）、微信视频号 | 9:16 竖屏成片（1080×1920 / 30fps / H.264 CRF18 / -16 LUFS）、多比例封面、双平台发布文案 | `episodes/<slug>/script.json` | 63 个目录（含 y2d） | `docs/CONTENT_PLAYBOOK.md`、`STYLE_GUIDE.md`、`src/types.ts` |
| **海外科普复刻（y2d）** | 抖音 / 视频号 / B 站 | 16:9 海外科普长视频中文配音复刻、高光切片与四尺寸封面打包 | `episodes/<ep>/dub_script.json` | 同上 | `config/y2d/PROJECT_RULES.md` |
| **微信公众号图文（mp）** | 微信公众号（`我用AI做事`） | 微信合规极简 HTML（零 `<ul>/<li>`）、2.35:1 + 1:1 安全区双封面、幂等草稿箱推送、14 天防撞车排期 | `articles/<slug>/article.json` + `article.md` | 27 篇 | `config/mp/PROJECT_RULES.md` |
| **今日头条图文（toutiao）** | 今日头条独立号（`LeoHang`） | 与公众号**物理隔离、非同质化**的独立图文导出包与浏览器草稿自动回填 | `toutiao_articles/<slug>/` | 1 篇（新启） | `config/toutiao/PROJECT_RULES.md` |

### 1.2 核心设计哲学

1. **源数据驱动（Source-of-Truth）**：所有可再生媒体产物（`out/`、`public/episodes/`、`timeline.json`、缓存）均不入 Git；仓库只追踪结构化脚本（`script.json` / `dub_script.json` / `article.md`）、源码、配置与 SOP。
2. **严格只读同步 + 安全发布边界**：跨平台数据拉取仅执行只读接口/会话探测，不自动发布；敏感写操作（抖音发布、公众号正式推送、头条回填）均设有预演（`--dry-run`）或人工确认边界；缺失字段诚实留 `null`，绝不编造。
3. **跨平台物理隔离**：头条号 `toutiao_articles/` 与公众号 `articles/` 完全独立存储与路由，防止账号同质化判定与串台；视频成片支持 `hideBrandLogo` / `minimalChannelsMode` 防止抖音/视频号水印串台。
4. **数据驱动 PDCA 闭环**：每日自动拉取多平台快照 → 计算中位数基线与漏斗卡点 → 生成单变量优化实验并写入 `config/evolution_log.md` → 次日验收固化或回滚。

---

## 2. 系统分层架构

```mermaid
flowchart TB
    subgraph L1["Layer 1 · 源数据与规则配置"]
        E["episodes/&lt;slug&gt;/script.json | dub_script.json"]
        A["articles/&lt;slug&gt;/article.json + article.md"]
        T["toutiao_articles/&lt;slug&gt;/"]
        C["config/ (mp, toutiao, y2d, winning_weights.json, evolution_log.md)"]
        D["docs/ (17 篇 SOP/爆款拆解/复盘文档)"]
    end

    subgraph L2["Layer 2 · 媒体生产与自动化管线"]
        P["scripts/pipeline.py + scripts/core/*<br/>(TTS/BeatSync/Validator/ViralScorer/B-roll/Commercial)"]
        R["src/ (Remotion 4.x + React 18 + TS 5.6)<br/>22 类 SceneType · 6 套 ThemeId"]
        ENG["scripts/engines/* (5 套 Python 专项视频引擎)"]
        COV["scripts/cover/* (S01-S20 多比例封面引擎)"]
        MP["scripts/mp/* (HTML/封面/微信草稿箱 API)"]
        TT["scripts/toutiao/* (独立导出/草稿回填)"]
        Y2D["scripts/y2d/* (Whisper/配音/本土化打包)"]
    end

    subgraph L3["Layer 3 · 本地创作工作台 (:4180)"]
        BE["workbench/server.py (aiohttp 异步服务)<br/>7 组 REST 路由 + SSE /api/stream + HTTP Range 媒体流"]
        SVC["workbench/services/*<br/>(episodes, articles, dashboard/, tasks, scoring, references, douyin_cli)"]
        FE["workbench/web/ (React 18 + TS + esbuild 懒加载 SPA)<br/>18 个视图组件 · 日/夜双主题 · 任务抽屉"]
    end

    subgraph L4["Layer 4 · 四平台数据总控与增长闭环"]
        SYNC["scripts/browser_dashboard_sync.py<br/>(抖音 / 视频号 / 公众号 / 头条号 只读抓取)"]
        REG["out/analytics/dashboard_registry.json<br/>+ workbench/services/dashboard/ (store/sync/brief)"]
        AUDIT["scripts/daily_growth_audit.py<br/>(每日 05:00 BJT PDCA 复盘)"]
    end

    subgraph L5["Layer 5 · 外部 Agent 协作与接入"]
        MCP["scripts/mcp_server.py (stdio JSON-RPC · 13 工具)"]
        SKILLS[".agents/skills/ (topic-scout, remotion-best-practices)"]
        HANDOFF["inbox/handoff.md (Gemini ↔ Antigravity GUI/浏览器交接单)"]
    end

    L1 --> L2
    L2 --> BE
    BE <--> SVC
    BE <--> FE
    SYNC --> REG
    REG --> SVC
    REG --> AUDIT
    AUDIT --> C
    MCP --> SVC
    MCP --> P
```

---

## 3. 仓库目录与模块全览

### 3.1 顶层目录与 Git 边界

| 路径 | 职责 | 纳入 Git | 备注 |
| :--- | :--- | :---: | :--- |
| `src/` | Remotion 4.x 视频渲染源码与 22 种分镜模板 | ✅ | 入口 `src/index.ts` → `src/Root.tsx` → `src/KepuVideo.tsx` |
| `scripts/` | 全产线 Python/Node CLI、核心库、专项引擎、MCP、同步器 | ✅ | `scripts/archive/` 存放已归档一次性脚本 |
| `workbench/` | `:4180` 本地全栈工作台（不含 `dist/` 与 `.run/`） | ✅ | `workbench/start.mjs` 负责 esbuild 前端构建与服务启动 |
| `episodes/` | 原创短视频与 y2d 剧集源数据（仅追踪 JSON 等轻源数据） | ✅ | 严禁入库 `.mp4`/`.m4a`/`timeline.json`/`_frame_cache/` |
| `articles/` | 微信公众号图文源数据与图片素材（不含 `.mp4`） | ✅ | 每篇含 `article.json`、`article.md`、`assets/` |
| `toutiao_articles/` | 独立头条号图文源数据 | ✅ | 与 `articles/` 物理隔离 |
| `config/` | 各产线规则、增长权重与进化账本（不含 `.env` 与 cookie） | ✅ | 凭据文件被 `.gitignore` 强制排除 |
| `docs/` | 17 篇 SOP、爆款拆解报告、库存排期与优化计划 | ✅ | `docs/archive/` 存历史归档 |
| `.agents/skills/` | 项目内置 Agent 技能（`topic-scout`、`remotion-best-practices`） | ✅ | 供外部 Agent 按需加载 |
| `inbox/` | 跨 Agent 执行交接单（如 `inbox/handoff.md`） | 局部 | 用于 Gemini 与 Antigravity 协同 |
| `schema/` | 数据 Schema 定义 | ✅ | 结构校验参考 |
| `out/` | 所有渲染成片、封面、发布文案、导出 HTML、分析快照 | ❌ | 含 `out/已发布/`、`out/归档/`、`out/analytics/` |
| `public/` | 静态资源（仅 `public/brand/` 入库；音视频/BGM/SFX 不入库） | 局部 | 缺失 BGM/SFX 可由脚本自动重建 |
| `workbench/dist/`, `workbench/.run/`, `.cache/` | 前端构建产物、PID/日志、MCP 任务日志、临时缓存 | ❌ | 可随时重建 |

### 3.2 核心子模块清单

#### A. Remotion 渲染层（`src/`）
- `src/types.ts`（20 KB）：**分镜数据协议 v2 唯一真相源**，定义 22 种 `SceneType`、6 套 `ThemeId`、`EpisodeScript`、`SceneItem`、`SceneVisual`、`VibeMotionConfig`、`BeatGridMeta`、`SfxCue`、`FactCheckItem`。
- `src/KepuVideo.tsx`（36 KB）：主合成编排器，负责场景时序调度、节拍呼吸、背景漂移、Vibe Motion 物理动效、转场与全局品牌/安全区控制。
- `src/components/`（20 个文件）：
  - 通用基础：`Theme.tsx`（6 套主题色值唯一真相源）、`Backdrop.tsx`、`Captions.tsx`（逐词 Karaoke 与胶囊字幕）、`Transitions.tsx`、`Sfx.tsx`、`fx.tsx`、`gsapMotion.tsx`、`vibeMotion.tsx`、`LottieBadge.tsx`、`legacyAdapter.ts`。
  - 专项场景模板：`SceneTemplates.tsx`（核心通用模板路由）、`VideoScene.tsx`、`CollageScene.tsx`、`DiagramScene.tsx`、`ShowcaseCardScene.tsx`、`BeforeAfterScene.tsx`、`PsychScene.tsx`、`CurveScene.tsx`、`HexMapScene.tsx`、`DramaStageScene.tsx`。

#### B. 核心管线与自动化脚本（`scripts/`）
- `scripts/pipeline.py`（24 KB）：原创短视频主入口 CLI（`scout` / `broll` / `render` / `batch-render` / `swap-bgm` / `publish-info` / `validate` / `topic`）。
- `scripts/core/`（12 个模块）：
  - `tts.py`（37 KB）：Edge-TTS 合成 + `WordBoundary` 逐词时间戳 + `POLYPHONE_TTS_MAP` 多音字纠音与字幕还原 + macOS `say` 离线兜底。
  - `validator.py`（39 KB）：分镜静态预检（主题枚举、slug 一致性、`at` 关键词匹配、字数/时长红线、防撞车）。
  - `beat_sync.py`（38 KB）：音频节拍检测与分镜切换帧对齐（`BeatGridMeta`）。
  - `commercial_renderer.py`（36 KB）：商业级动态 B-roll 快速渲染器（**仅支持 `video`/`media`/`collage`/`outro` 4 类分镜**）。
  - `viral_scorer.py`（34 KB）：爆款潜力评分模型。
  - `character_3d.py`（32 KB）& `cinema3d_lib.py`（17 KB）：3D SDF 角色与电影级 3D 渲染库。
  - `templates.py`（26 KB）、`publish_info.py`（15 KB）、`douyin_bgm.py`（13 KB）、`broll_fetcher.py`（12 KB）、`assets.py`（6 KB）。
- `scripts/engines/`（5 套 Python 专项视频引擎，已在 Phase 2 从 `episodes/` 迁出并保留 `episodes/_*_lib.py` 兼容垫片）：
  - `cinematic_essay.py` / `cinematic_essay_v3.py`（暗夜暖金·纯中文视觉散文）
  - `geo_poetry.py`（星轨几何诗）
  - `atlas_vertical.py`（科学图谱竖屏）
  - `visual_essay.py`（视觉散文）
- `scripts/cover/`：20 款多风格封面引擎（`S01`–`S20`），核心为 `style_engine.py`（56 KB）与 `cover_gen.py`（18 KB），规范见 `scripts/cover/COVER_SPEC.md`。
- `scripts/mp/`（Phase 3 模块化拆解完成）：`common.py`、`cover_builder.py`、`html_builder.py`、`wechat_api.py`、`pipeline.py`。
- `scripts/toutiao/`：`export.py`（22 KB，独立导出与打包）、`fill_draft.py`（14 KB，浏览器草稿回填，含 `PUBLISH_URL` 常量）。
- `scripts/y2d/`：15 个模块，覆盖 `import_youtube.py`、`extract_audio.py`、`transcribe_whisper.py`、`tts_voicestudio.py`、`dub_full_video.py`、`localize_video.py`、`clip_highlight.py`、`douyin_compliance.py`、`build_douyin_package.py`、`build_bilibili_covers.py`、`package_full_zh.py`、`pipeline.py`。
- 其他重要顶层脚本：
  - `scripts/browser_dashboard_sync.py`（43 KB）：4 平台浏览器会话只读抓取器（内置 Node/Playwright 脚本桥接）。
  - `scripts/trend_scout.py`（41 KB）& `scripts/aihot_client.py`（24 KB）：多源热点雷达与观点提取。
  - `scripts/bgm_library.py`（48 KB）、`scripts/audio_synth.py`（13 KB）、`scripts/douyin_bgm_indexer.py`（13 KB）：程序化 BGM/SFX 合成与抖音热歌 BPM 索引。
  - `scripts/daily_growth_audit.py`（27 KB）：每日增长自动复盘与实验生成。
  - `scripts/visual_qc.py`（25 KB）：成片抽帧拼接与视觉质检（支持 `--blind-review`）。
  - `scripts/mcp_server.py`（35 KB）：DeepSeek Harness stdio MCP 服务端。
  - `scripts/douyin_analytics.py`、`scripts/douyin_cli_publish.py`、`scripts/douyin_qr_login.py`、`scripts/analyze_reference.py`、`scripts/clean_artifacts.py`、`scripts/test_pipeline_suite.py`。

---

## 4. 本地创作工作台（Workbench `:4180`）详解

### 4.1 后端架构（`workbench/`）

- **运行方式**：`aiohttp` 异步 HTTP 服务，入口 `workbench/server.py`，默认绑定 `http://127.0.0.1:4180`（支持 `WORKBENCH_HOST` / `WORKBENCH_PORT` 覆盖；启动脚本 `scripts/workbench.sh`、`scripts/restart_workbench.sh` 与 macOS 双击入口 `重启工作台.command`）。
- **基础设施能力**：
  - `gzip_middleware` 响应压缩；`client_max_size = 320 MB` 支持大视频上传。
  - 零拷贝 `aiohttp.web.FileResponse` 原生 HTTP Range 媒体流（`/media/bgm/`、`/media/public/`、`/media/articles/`、`/media/out-articles/`、`/media/toutiao/`、`/media/out-toutiao/`、`/media/references/`、`/media/out/{slug}/`）。
  - **SSE 实时事件流**（`/api/stream` + `services/events.py`）：向前端推送任务日志、进度、数据看板更新事件。
  - **后台异步任务引擎**（`services/tasks.py`）：统一托管渲染、封面、换 BGM、批量渲染、Remotion Studio、y2d 切片等长耗时子进程，支持实时取消与清理。
  - **内置定时循环**：`on_startup` 启动抖音定时发布调度循环（`services/douyin_scheduler.py`）与每日自动同步循环（`start_dashboard_auto_sync_loop`，默认 `DASHBOARD_AUTO_SYNC_HOUR=9`）。
  - **Python 解释器唯一真相源**：`workbench/services/python_env.py` 导出 `PYTHON_BIN`（锁定 `/opt/homebrew/bin/python3.13`）。

### 4.2 后端 REST API 清单（7 个路由模块）

| 路由模块 | 路径前缀 / 核心端点 | 职责 |
| :--- | :--- | :--- |
| `routes/tasks_events.py` | `GET /api/bootstrap`, `GET /api/overview`, `GET /api/stream`, `GET/POST /api/tasks/*` (`render`, `cover`, `swap-bgm`, `batch-render`, `studio`, `y2d-clip`), `GET/POST /api/trends*`, `GET/POST /api/events/*` | 全局初始化、SSE 推送、异步任务管理、热点雷达与观点中心 |
| `routes/dashboard.py` | `GET /api/dashboard`, `POST /api/dashboard/sync`, `POST /api/dashboard/ingest`, `GET/POST/DELETE /api/dashboard/platforms*`, `GET /api/dashboard/snapshots`, `PUT /api/dashboard/items/{platform_id}/{item_id}`, `POST /api/dashboard/recommendations/dismiss` | 4 平台（+可扩展自定义平台）今日总控台、一键同步、手动录入、快照与推荐调度 |
| `routes/episodes.py` | `GET/POST /api/episodes*`, `PUT /script`, `PUT /meta`, `POST /validate`, `/auto-optimize`, `/upload`, `/publish`, `/unpublish`, `/archive`, `/publish-info`, `/open-folder`, `/fetch-github-assets`, `/clean-temp`, `/derive-article`, `POST /api/y2d/import`, `POST /api/ideas`, `POST /api/metrics/batch`, `POST /api/workspace/organize` | 短视频剧集全生命周期管理、脚本编辑、一题多吃衍生图文、归档与目录整理 |
| `routes/articles.py` | `GET/POST/PUT /api/articles*`, `/meta`, `/validate`, `/upload`, `/build`, `/cover`, `/push`, `/toutiao*`, `/open-folder`, `/derive-episode` | 公众号图文编辑、合规质检、封面/HTML 构建、草稿箱推送、归档/恢复、反向衍生视频 |
| `routes/toutiao.py` | `GET/POST/PUT /api/toutiao*`, `/browser-status`, `/meta`, `/export`, `/upload`, `/open-folder`, `/fill-draft` | 独立头条号图文管理、素材上传、导出与浏览器草稿回填 |
| `routes/douyin.py` | `GET/POST /api/douyin/auth/*` (`status`, `qr`, `login-begin`, `login-complete`, `logout`), `POST /api/episodes/{slug}/douyin-cover`, `/douyin-publish`, `GET/POST /api/douyin/schedules*` | `douyin-open-cli` 扫码授权、封面上传、直接发布与定时发布调度 |
| `routes/references.py` | `GET/POST/DELETE /api/references*` (`download`, `upload`, `analyze`, `breakdown`, `open-folder`), `GET/PUT/POST /api/references/cookie/*`, `/wx/*` | 抖音/视频号爆款视频下载、Cookie/微信扫码状态管理、AI 拆解与结构化拉片 |

### 4.3 前端架构（`workbench/web/`）

- **构建方式**：`workbench/start.mjs` 调用 esbuild 打包 React 18 + TypeScript 至 `workbench/dist/`，启用代码分割（route-level `React.lazy` + `Suspense`），支持 `--build-only` 单独构建。
- **主导航结构（`workbench/web/src/App.tsx`）**：
  - **总控**：`DataDashboard.tsx`（今日总控台：四平台切换、今日已发、下一步发什么决策卡片、作品表、散点图与趋势图表 `DashboardCharts.tsx`、手动录入弹窗 `DashboardIngestModal.tsx`）
  - **01 · 选题发现**：`EventHub.tsx`（热点与观点）、`IdeasPool.tsx`（灵感评分库）、`ReferenceStudio.tsx`（爆款拆解）
  - **02 · 制作与分发**：`OverviewBoard.tsx`（抖音队列 / 视频号队列 / 已发布归档）、`EpisodeStudio.tsx`（单集脚本/时间轴/预览/发布/复盘工作室）、`ArticlesBoard.tsx` + `ArticleStudio.tsx`（公众号图文看板与工作室，含归档/恢复）、`ToutiaoStudio.tsx`（独立头条号工作室）
  - **03 · 资产与复盘**：`BgmLibrary.tsx`（音频素材库与一键换 BGM）、`AnalyticsView.tsx`（跨平台数据复盘）
  - **全局控件**：`CreateContentModal.tsx`（新建视频/文章弹窗）、`TaskDrawer.tsx`（底部异步任务实时日志抽屉）、日/夜双主题切换。

---

## 5. 四平台数据总控台与同步机制

### 5.1 后端包结构（`workbench/services/dashboard/`）

- `store.py`（17 KB）：定义 4 个内置平台（`douyin`、`wechat_channels`、`wechat_mp`、`toutiao`）与自定义扩展平台注册表、快照持久化（`out/analytics/dashboard_registry.json`）。
- `sync.py`（69 KB）：协调 `scripts/browser_dashboard_sync.py` 的 4 平台同步、统一作品条目归并（`_collect_unified_items`）、`auth_required` 容错与本地源目录兜底。
  - **关键隔离逻辑**：头条号实况流中由文章自动派生的微头条（`weitoutiao` / `isGeneratedFromArticle`）会被显式标记 `[微头条]` 且**禁止**匹配认领本地 `toutiao_articles/` 长文 slug（`tt_{slug}`），防止覆盖长文数据。
- `brief.py`（75 KB）：计算「今天发了什么」进度汇总、「下一步发什么」多平台排期推荐排序（综合排期、成片/排版就绪度、新鲜度、爆款权重与历史类目效率）、以及平台洞察简报。

### 5.2 浏览器只读同步（`scripts/browser_dashboard_sync.py`）

- 支持 4 平台：`douyin`、`wechat_channels`、`wechat_mp`、`toutiao`（CLI 默认四平台，可配 `--platforms` 与 `--tt-pages`）。
- **头条号（`syncToutiao(page)`）实现细节**：
  - 严格只读，通过 `_resolve_toutiao_origin()` 动态读取 `scripts/toutiao/fill_draft.py` 中的 `PUBLISH_URL` 获取域名。
  - 调用 4 个创作者后台只读端点：账号认证信息 `/user/profile/auth/info/v2/`、首页概览 `/mp/fe_api/home/merge_v2?app_id=1231`、收益汇总 `/pgc/mp/income/income_statement_abstract`、作品分页列表 `/api/feed/mp_provider/v1/`（从 `performance.getEntriesByType("resource")` 动态提取 `visited_uid`）。
  - 实时计算真实点击率 `coverCtr = readCount / showCount * 100`；接口未返回的单篇收益、RPM、涨粉、分享字段保持 `null`。

### 5.3 每日增长优化闭环（PDCA）

- `scripts/daily_growth_audit.py` 每天北京时间 `05:00` 读取最新快照，计算各平台 7 日滚动中位播放/阅读与漏斗指标（抖音 2s 跳出 / 5s 完播 / 总完播；视频号转发率 / 收藏率；公众号阅读 / 分享率）。
- 每平台每天只钉死 **1 个最大卡点**，生成 **1 条单变量实验**写入 `config/evolution_log.md`，次日验收后将胜出参数回写进 `config/winning_weights.json` 与对应规则文档。

---

## 6. 外部 Agent 集成与多 Agent 协作模式

### 6.1 DeepSeek Harness MCP 服务端（`scripts/mcp_server.py`）

- 协议：stdio JSON-RPC，直接导入 `workbench.services.*` 与 `scripts/core/*`，**不依赖 `:4180` 工作台进程运行**。
- 外部 Bundle 位置：`~/dsh-bundles/kepu-mcp/`（放在仓库外防止被 `git clean` / `clean:artifacts` 误删），link 安装至 `~/.dsh/profiles/desktop`。
- **已暴露 13 个工具**：
  - 只读查询：`kepu_list_episodes`、`kepu_get_episode`、`kepu_validate`、`kepu_audit`、`kepu_publish_info`、`kepu_dashboard`、`kepu_trends`、`kepu_task_status`、`kepu_list_tasks`
  - 写入与执行：`kepu_create_episode`、`kepu_save_script`、`kepu_fetch_broll`、`kepu_render`
- **历史兼容约定**：`KepuVideo`、`kepu-bridge`、`mcp__kepu__*` 保留旧前缀兼容外部 DSH 配置，切勿随意重命名。

### 6.2 Gemini ↔ Antigravity 分工协作协议

- **Desktop Gemini（主力）**：负责策划、代码编写/重构、报错诊断、本地脚本验证与非 GUI 自动化。
- **Antigravity（仅限桌面 GUI / 浏览器操作）**：当需要操作登录态浏览器抓取接口或执行 GUI 点击时，由 Gemini 生成标准只读/受控执行单写入 `inbox/handoff.md`，交由 Antigravity 极省额度落地并回写脱敏 JSON 结果（如 `out/analytics/toutiao_probe.json`）。

---

## 7. 运行环境、常用命令与验证体系

### 7.1 环境要求

- **操作系统**：macOS（当前强依赖 Homebrew Python 3.13、`sips` 与 `say` 离线回退）
- **Node.js**：`≥ 20`（Remotion `4.0.544`、React `18.3.1`、TypeScript `5.6.3`、GSAP `3.15.1`、Lottie `5.13.0`）
- **Python**：强制锁定 **`/opt/homebrew/bin/python3.13`**（核心依赖见 `requirements.txt`：`edge-tts`, `numpy`, `scipy`, `soundfile`, `Pillow`, `aiohttp`, `requests`, `beautifulsoup4`；可选重依赖见 `requirements-optional.txt`：`playwright`, `openai-whisper`, `faster-whisper`, `moviepy`, `google-genai`, `python-docx`）
- **系统二进制**：`ffmpeg`、`ffprobe`、Google Chrome、`~/.local/bin/douyin-open-cli`（个人号 24h 扫码授权）

### 7.2 核心验证与运维命令

```bash
# 类型检查与分镜全量预检
npm run typecheck
npm run validate

# 核心管线回归测试套件 + 工作台后端冒烟测试
npm run test:suite
npm run workbench:test

# 前端构建与工作台启停（注意：改动 Python 后端后必须重启 :4180 进程）
npm run workbench:build
npm run workbench:start | workbench:restart | workbench:status | workbench:stop
bash scripts/restart_workbench.sh --force --open   # 或双击根目录 重启工作台.command

# 产线代表命令
npm run pipeline -- render episodes/<slug>/script.json [--commercial]
npm run mp -- schedule / check <slug> / cover <slug> / build <slug> / push <slug> --dry-run
npm run toutiao:export -- ... && npm run toutiao:fill -- ...
npm run dashboard:sync
npm run clean:artifacts
```

---

## 8. 改代码与扩展的硬红线（Agent 必读）

1. **Python 解释器锁定**：所有新脚本、npm script、cron 任务必须显式使用 `/opt/homebrew/bin/python3.13`（或引入 `workbench.services.python_env.PYTHON_BIN`），禁止用系统默认 `python3`。
2. **后端无热重载**：修改 `workbench/` 或被其导入的 `scripts/` 模块后，必须重启 `:4180` 进程（`scripts/restart_workbench.sh --force`），否则线上仍运行旧内存代码；修改前端需重新 `npm run workbench:build` 并强刷浏览器。
3. **6 套主题枚举四处同步**：`ThemeId` 仅限 `dark_yellow` / `apple` / `claude` / `financial` / `terminal` / `dark_psych`，修改时必须同步 `src/types.ts`、`src/components/Theme.tsx`、`scripts/core/validator.py`、`scripts/mcp_server.py`。
4. **双渲染器硬边界**：`render --commercial` 仅允许 `video` / `media` / `collage` / `outro` 四类分镜，其余 18 类分镜必须走标准 Remotion 渲染；`essay`/`partial` 脚本渲染需显式 `force`。
5. **类型与接口陷阱**：
   - `pipeline.write_douyin_publish_info(ep_data, ep_out_dir)` 的 `ep_out_dir` 必须传 `pathlib.Path`（传 `str` 会报 `TypeError`）。
   - `script.slug` 必须与所在目录名完全一致；`audioFile`/`durationInFrames`/`startFrame`/`words` 由管线生成，禁止手写。
6. **抖音话题空格红线**：`"".join(f"#{t} " for t in tags)` 末尾**必须保留半角空格**（严禁 `.strip()`），否则抖音末位话题无法触发。
7. **归档双写红线**：重制已归档至 `out/已发布/<slug>-已发布/` 的剧集时，必须同步覆盖 `out/<slug>/` 与归档目录两处全部成片、封面与文案产物。
8. **视觉安全红线**：人物/金句剧集严禁用他人照片占位；人像容器统一 `objectPosition: 'center 20%'`；`collage` 每镜严格 2 卡；使用 `broll_fetcher.py` 后必须抽检前/中/后 3 帧防黑屏跑题；Remotion 渲染统一 `--concurrency=3 --timeout=120000`。

---

## 9. 已知技术债与推荐给分析 Agent 的切入方向

若你是负责**架构评审、代码质量审计或下一阶段演进规划**的 Agent，以下是当前最具价值的分析切入点：

1. **残留“大文件（God Files）”拆解优先级**：
   - 后端：`workbench/services/dashboard/brief.py`（75 KB）、`workbench/services/dashboard/sync.py`（69 KB）、`scripts/cover/style_engine.py`（56 KB）、`workbench/services/episodes.py`（44 KB）。
   - 前端：`DataDashboard.tsx`（76 KB）、`ArticleStudio.tsx`（49 KB）、`EpisodeStudio.tsx`（46 KB）、`ReferenceStudio.tsx`（43 KB）、`EventHub.tsx`（38 KB）。
2. **历史备份文件清理**：仓库中仍残留 `workbench/services/dashboard.py.bak-20261213-account`（97 KB）与 `workbench/web/src/components/DataDashboard.tsx.bak-20261213-account`（60 KB），确认无回滚需求后可安全清理。
3. **MCP 能力边界补齐**：`scripts/mcp_server.py` 目前仅覆盖原创短视频与总控查询，尚未暴露 `mp`（schedule/check/build）、`toutiao` 与 `y2d` 工具；且任务表为内存态，重启后历史状态丢失（日志落盘于 `workbench/.run/mcp-tasks/`）。
4. **跨平台数据抓取脆弱性与指标补全**：`browser_dashboard_sync.py` 依赖浏览器登录态 Cookie 与平台前端私有 API，缺少统一的 Schema 漂移告警与自动降级测试；头条号目前尚未找到单篇收益/RPM/涨粉的稳定只读接口。
5. **跨操作系统可移植性**：离线 TTS 兜底依赖 macOS `say -v Tingting`，图片缩放依赖 `sips`，解释器路径硬编码 `/opt/homebrew/bin/python3.13`，若未来迁移至 Linux/容器环境需抽象适配层。
6. **测试覆盖度扩展**：当前已有 `scripts/test_pipeline_suite.py` 与 `workbench/test_smoke.py`，但前端 React 组件、SSE 事件流、多平台浏览器同步解析逻辑（Mock 响应单测）以及 `toutiao` 端到端流程尚缺少自动化单测。
