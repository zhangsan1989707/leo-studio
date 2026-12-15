# leo-studio 项目系统化优化计划（2026-12-15）

> 目标：在不影响现有 4 条生产产线（Remotion/Commercial、y2d、mp、toutiao）与工作台运行的前提下，分 4 个阶段完成仓库瘦身、依赖规范、目录整洁、大文件模块化拆解与自动化回归测试补强。

## Phase 1 · 零风险卫生清理与依赖对齐（立即可做）

- [x] **1.1 Git 二进制污染止血**：`.gitignore` 补充 `public/bgm/*.mp4` 与 `docs/**/cover-audit-*.png`，用 `git rm --cached` 将误追踪的 13 个 `public/bgm/*.mp4`（>100 MB）移出 Git 索引（保留本地文件）
- [x] **1.2 Python 依赖补全**：更新 `requirements.txt`（补齐 `Pillow`、`aiohttp`、`requests`、`beautifulsoup4` 等核心运行库），新增 `requirements-optional.txt`（收拢 `playwright`、`openai-whisper`、`faster-whisper`、`moviepy`、`google-genai`、`python-docx`）
- [x] **1.3 移除死依赖与修正权限**：移除 `package.json` 中零引用的 `"three"`；将 `scripts/mcp_server.py` 权限统一为 `644`
- [x] **1.4 一次性文档与实验脚本归档**：将 `docs/` 下 2026-12-12 过程日志、封面审计拼图与已闭环 `code-review.md` 归档至 `docs/archive/`；将 `scripts/` 下零引用的一次性日期/Demo 脚本归档至 `scripts/archive/`
- [x] **1.5 冒烟回归验证**：通过 `npm run typecheck` 与 `workbench/test_smoke.py`（7/7）

## Phase 2 · 渲染库归位、磁盘瘦身与 Git 分批提交

- [x] **2.1 共享渲染库迁出 `episodes/`**：已将 5 个共享渲染引擎迁入 `scripts/engines/`（`atlas_vertical.py`、`cinematic_essay.py`、`cinematic_essay_v3.py`、`geo_poetry.py`、`visual_essay.py`），并在 `episodes/_*_lib.py` 保留全符号透明兼容垫片，全量导入校验通过
- [x] **2.2 磁盘清理与冷归档盘点**：已执行 `clean_artifacts.py --apply` 清理 `out/已发布/` 下 23 个冗余 `input_props.json`；盘点磁盘大头为 `out/归档/`（1.9 GB）、`out/已发布/`（984 MB）与 `public/复刻视频下载/`（1.4 GB），后续可按需使用 `--archive-cold` 外置归档
- [ ] **2.3 清理未提交脏工作区**：按 `docs:` / `chore:` / `feat:` / `content:` 分批梳理并提交当前未提交改动（待确认后执行提交）

## Phase 3 · 核心“上帝文件（God Files）”模块化拆解

- [ ] **3.1 拆分 `workbench/services/dashboard.py`（3,320 行）**：拆为 `workbench/services/dashboard/` 包（`douyin.py`、`channels.py`、`wechat_mp.py`、`aggregator.py`、`__init__.py` 保持原有导出签名不变）
- [ ] **3.2 拆分 `scripts/mp/pipeline.py`（2,005 行）**：拆为 `html_builder.py`、`cover_builder.py`、`wechat_api.py`、`schedule_checker.py` + 轻量 CLI 入口 `pipeline.py`
- [ ] **3.3 拆分 `scripts/cover/style_engine.py`（1,112 行）与 `cover_gen.py`**：收敛重复的裁切/描边阴影/路径解析 helper，将 20 款风格按题材分组拆分
- [ ] **3.4 拆分工作台超大前端组件**：拆分 `DataDashboard.tsx`（1,530 行）、`EpisodeStudio.tsx`（1,124 行）、`ArticleStudio.tsx`（1,097 行）、`ReferenceStudio.tsx`（1,007 行）为容器组件 + 独立子面板，并验证 `npm run workbench:build`

## Phase 4 · 自动化测试补强与 MCP 产线扩展

- [ ] **4.1 补齐核心管线单元测试（`pytest` / `unittest`）**：覆盖 `scripts/core/validator.py`（6 套主题、22 类分镜、标签末尾空格、outro 字数）、`scripts/mp/`（单日防撞车与 HTML 构建）、`scripts/toutiao/`、`scripts/cover/` 及 `scripts/mcp_server.py`（三道硬拦截）
- [ ] **4.2 统一工作台内部基础设施**：收敛 3 处重复的 Python 解释器配置、统一路由异常处理中间件、为 `AGENTS.md` / `README.md` 标明 `kepu` 历史兼容前缀说明
- [ ] **4.3 MCP 跨产线扩展（按需）**：在 `scripts/mcp_server.py` 逐步开放 `mp`（schedule/check/build）与 `toutiao` 只读/校验工具
