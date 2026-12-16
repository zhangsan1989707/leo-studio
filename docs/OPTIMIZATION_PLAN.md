# leo-studio 项目系统化优化计划（2026-12-15）

> 目标：在不影响现有 4 条生产产线（Remotion/Commercial、y2d、mp、toutiao）与工作台运行的前提下，分 4 个阶段完成仓库瘦身、依赖规范、目录整洁、大文件模块化拆解与自动化回归测试补强。

## Phase 1 · 零风险卫生清理与依赖对齐（已完成）

- [x] **1.1 Git 二进制污染止血**：`.gitignore` 补充 `public/bgm/*.mp4`、`docs/**/cover-audit-*.png`、`episodes/**/*.mp4`、`episodes/**/*.m4a`、`episodes/**/_frame_cache/`、`*.bak_*`，用 `git rm --cached` 将误追踪的大 MP4 / 帧缓存移出 Git 索引（保留本地文件）
- [x] **1.2 Python 依赖补全**：更新 `requirements.txt`（补齐 `Pillow`、`aiohttp`、`requests`、`beautifulsoup4` 等核心运行库），新增 `requirements-optional.txt`（收拢 `playwright`、`openai-whisper`、`faster-whisper`、`moviepy`、`google-genai`、`python-docx`）
- [x] **1.3 移除死依赖与修正权限**：移除 `package.json` 中零引用的 `"three"`；将 `scripts/mcp_server.py` 权限统一为 `644`
- [x] **1.4 一次性文档与实验脚本归档**：将 `docs/` 下 2026-12-12 过程日志、封面审计拼图与已闭环 `code-review.md` 归档至 `docs/archive/`；将 `scripts/` 下 6 个零引用一次性脚本归档至 `scripts/archive/`
- [x] **1.5 冒烟回归验证**：通过 `npm run typecheck` 与 `workbench/test_smoke.py`（7/7）

## Phase 2 · 渲染库归位、磁盘瘦身与 Git 分批提交（已完成）

- [x] **2.1 共享渲染库迁出 `episodes/`**：已将 5 个共享渲染引擎迁入 `scripts/engines/`（`atlas_vertical.py`、`cinematic_essay.py`、`cinematic_essay_v3.py`、`geo_poetry.py`、`visual_essay.py`），并在 `episodes/_*_lib.py` 保留全符号透明兼容垫片
- [x] **2.2 磁盘清理与冷归档盘点**：已执行 `clean_artifacts.py --apply` 清理 `out/已发布/` 下 23 个冗余 `input_props.json`；盘点磁盘大头为 `out/归档/`（1.9 GB）、`out/已发布/`（984 MB）与 `public/复刻视频下载/`（1.4 GB），后续可按需使用 `--archive-cold` 外置归档
- [x] **2.3 清理未提交脏工作区**：已按 `chore:` / `refactor:` / `content:` 分批完成基线提交

## Phase 3 · 核心“上帝文件（God Files）”模块化拆解（后端主力已完成）

- [x] **3.1 拆分 `workbench/services/dashboard.py`（3,320 行）**：已拆分为 `workbench/services/dashboard/` 包（`store.py` / `sync.py` / `brief.py` / `__init__.py`），对外导出 100% 向后兼容
- [x] **3.2 拆分 `scripts/mp/pipeline.py`（2,005 行）**：已拆分为 `common.py`、`cover_builder.py`、`html_builder.py`、`wechat_api.py` 与轻量入口 `pipeline.py`
- [ ] **3.3 后续可选 · 拆分 `scripts/cover/style_engine.py`（1,112 行）与工作台千行 React 组件**（`DataDashboard.tsx` / `EpisodeStudio.tsx` / `ArticleStudio.tsx` / `ReferenceStudio.tsx` — 建议在下次实际改对应 UI/封面功能时顺手拆解，避免无业务诉求的纯 UI 重排）

## Phase 4 · 自动化测试与基础设施收敛（核心已完成）

- [x] **4.1 新增核心管线回归测试套件（`npm run test:suite`）**：`scripts/test_pipeline_suite.py` 覆盖 `validator.py`（6 套主题、outro 字数、扣 1 撞车）、抖音 `#标签 ` 末尾空格、`scripts/engines/*` 垫片、`mp` 模块化管线与零 `<ul>/<li>` HTML、`mcp_server.py` JSON-RPC 与主题同步、`workbench/services/dashboard` 包与 `python_env`
- [x] **4.2 统一工作台 Python 解释器配置**：新增 `workbench/services/python_env.py`（唯一真相源 `PYTHON_BIN`），收敛 `routes/common.py`、`services/douyin_cli.py`、`services/wechat_mp.py` 三处重复定义；在 `AGENTS.md` 标明 `kepu` 历史兼容前缀说明
- [ ] **4.3 后续可选 · MCP 跨产线扩展**：按需在 `scripts/mcp_server.py` 开放 `mp`（schedule/check/build）与 `toutiao` 工具
