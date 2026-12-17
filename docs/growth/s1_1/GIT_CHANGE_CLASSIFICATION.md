# S1.1 Git 工作区变更分类与拆分提交建议（`GIT_CHANGE_CLASSIFICATION.md`）

审查时间：2026-12-17（严格只读核查，未执行 `git add` / `commit` / `stash` / `checkout` / `reset` / `clean` / `tag`）
当前分支：`feat/merge-docu-workbench` | 当前 HEAD：`99c540a` | `main`：`ed1969f`（`v1.1`）

## 1. 已修改的受跟踪文件分类（14 个）

| # | 文件路径 | 修改内容摘要 | 所属业务模块 | 有效业务改动 | 用户内容资产 | 临时文件 | 推荐处理方式 | 建议纳入基线提交 |
|---|---|---|---|---|---|---|---|---|
| 1 | `engines/knowledge-video/scripts/check-episode.ts` | `+34/-0`：新增第 9 项固定叠层（`<Stamp>` / `<Tag>`）防重叠静态 QA 校验 | 知识视频引擎 | 是 | 否 | 否 | 归入「提交组 1：知识视频引擎固化」 | **是** |
| 2 | `engines/knowledge-video/src/components/Documentary.tsx` | `+11/-4`：`Stamp` 组件新增可选 `opacity` 参数支持平滑退场，防止同场景双年份戳重叠 | 知识视频引擎 | 是 | 否 | 否 | 归入「提交组 1：知识视频引擎固化」 | **是** |
| 3 | `engines/knowledge-video/src/episodes/002-braess-paradox/Stages.tsx` | `+8/-4`：Ep002 `BraessHistory` 场景改用 `opacity={1 - hidePaper}` 互斥卸载旧 `<Stamp>` | 知识视频内容 | 是 | 是 | 否 | 归入「提交组 1：知识视频引擎固化」 | **是** |
| 4 | `engines/knowledge-video/src/episodes/005-birthday-paradox/Stages.tsx` | `+8/-4`：Ep005 `WorldCupProof` 场景改用互斥卸载 `<Stamp>` 修复叠层 | 知识视频内容 | 是 | 是 | 否 | 归入「提交组 1：知识视频引擎固化」 | **是** |
| 5 | `engines/knowledge-video/AGENTS.md` | `+8/-7`：固化帧级物理音效 + 默认 BGM《和乐府 - 千年之后》渲染与 `ffprobe` 双流验收标准 | 知识视频文档 | 是 | 否 | 否 | 归入「提交组 1：知识视频引擎固化」 | **是** |
| 6 | `engines/knowledge-video/CLAUDE.md` | `+8/-7`：同步上述帧级音效 + 默认 BGM 交付规范 | 知识视频文档 | 是 | 否 | 否 | 归入「提交组 1：知识视频引擎固化」 | **是** |
| 7 | `engines/knowledge-video/docs/workflow.md` | `+6/-6`：更新第 9 步渲染混音流程与防叠层自查说明 | 知识视频文档 | 是 | 否 | 否 | 归入「提交组 1：知识视频引擎固化」 | **是** |
| 8 | `scripts/mp/pipeline.py` | `+42/-13`：`validate_article()` 固化 2026-12-17 公众号 30 天实测字数校验（1800–2600 字甜蜜区，>2800 告警） | 公众号生产线 | 是 | 否 | 否 | 归入「提交组 2：公众号/头条与看板规则更新」 | **是**（注：S1.4 将统一收口至 `policy.py`） |
| 9 | `workbench/services/dashboard/brief.py` | `+98/-95`：更新 `_build_platform_insights` 与 `_build_daily_publishing_brief` 公众号早间精品单更与 30 天实测口径 | 工作台看板 | 是 | 否 | 否 | 归入「提交组 2：公众号/头条与看板规则更新」 | **是**（注：阶段 2 将由动态调度器替代） |
| 10 | `config/mp/PROJECT_RULES.md` | `+31/-16`：更新公众号 30 天实测内容定位与递进危机体标题规则 | 公众号规则文档 | 是 | 否 | 否 | 归入「提交组 2：公众号/头条与看板规则更新」 | **是** |
| 11 | `config/toutiao/PROJECT_RULES.md` | `+3/-0`：补充头条号热点四法轻重双轨打法 | 头条规则文档 | 是 | 否 | 否 | 归入「提交组 2：公众号/头条与看板规则更新」 | **是** |
| 12 | `config/evolution_log.md` | `+18/-2`：记录 2026-12-17 第 2 次复盘结论 | 运营复盘日志 | 是 | 否 | 否 | 归入「提交组 2：公众号/头条与看板规则更新」 | **是** |
| 13 | `episodes/workspace_meta.json` | `+24/-0`：新增 `ai-learning-trap-wharton-harvard` 已发布文章元数据 | 作品元数据 | 是 | 是 | 否 | 归入「提交组 3：新增用户内容资产」 | **是** |
| 14 | `inbox/handoff.md` | `+188/-50`：更新给 Antigravity 的视频号 001–005 定时发布执行单 | 跨代理交接单 | 否（过程指令） | 否 | **是**（工作流交接文件） | 独立保留或单独提交，不与业务代码混提 | **否**（待确认是否留存或单提） |

## 2. 未跟踪文件与目录分类（8 项，不含本次新增审计报告 `docs/growth/s1_1/`）

| # | 文件/目录路径 | 内容摘要 | 所属业务模块 | 有效业务改动 | 用户内容资产 | 临时文件 | 推荐处理方式 | 建议纳入基线提交 |
|---|---|---|---|---|---|---|---|---|
| 1 | `toutiao_articles/ai-learning-trap-wharton-harvard/` | 7 文件（`article.json`、`article.md`、`cover.jpg`、`cover-bg.jpg`、2 张配图、`sources.md`） | 头条号内容 | 否 | **是** | 否 | 与 `episodes/workspace_meta.json` 一并纳入「提交组 3」 | **是** |
| 2 | `public/episodes/freefall-skydive-alt/` | 18 文件（含 `broll-01..04.mp4`、`freefall-01..03.jpg`、`hero-macbook.jpg` 等大体积视频/图片素材） | 视频素材库 | 否 | **是**（媒体素材） | 否（注意 `.gitignore` 已忽略 `public/episodes/**/*.mp4`，仅图片会被跟踪） | 核对哪些图片需入库，避免大体积媒体误入 Git | **待确认**（仅非忽略图片或移出仓库） |
| 3 | `public/x-scan/2026-12-17.md` | 34,447 字节，2026-12-17 X 平台只读扫描报告 | 选题情报 | 否 | **是**（每日情报归档） | 否 | 归入「提交组 3：新增用户内容资产」 | **是** |
| 4 | `inbox/如何用AI来10倍速学会任何技能.md` | 13,691 字节，外部文章/选题参考原文 | 选题收件箱 | 否 | **是**（参考草稿） | 否 | 保留在本地 `inbox/` 或移至 Obsidian，不强制进代码基线 | **否**（建议留存本地） |
| 5 | `inbox/快速让公众号10万+的4个技巧.md` | 6,383 字节，公众号运营技巧参考原文 | 选题收件箱 | 否 | **是**（参考草稿） | 否 | 保留在本地 `inbox/`，不强制进代码基线 | **否**（建议留存本地） |
| 6 | `inbox/x_post.txt` | 49 字节，不完整 JSON 片段（`{"article": ""...}`） | 临时粘贴缓存 | 否 | 否 | **是** | 审阅后可移出或加入 `.gitignore`，不入库 | **否** |
| 7 | `inbox/x_waterkk0720.txt` | 0 字节空文件 | 临时空文件 | 否 | 否 | **是** | 不入库（确认无用后由负责人自行清理） | **否** |
| 8 | `scripts/cover/.recent_styles.json` | 104 字节，封面随机防重复引擎运行时状态（`["S09_newspaper", ...]`） | 封面引擎状态 | 否 | 否 | **是**（运行时状态） | 不入库；后续建议加入 `.gitignore` | **否** |

## 3. 建议拆分提交顺序（待负责人逐项审批后执行）

1. **前置独立备份**：先将当前整个工作区修改与未跟踪文件打包备份至外部安全目录（不修改原仓库）。
2. **提交组 1（知识视频引擎固化）**：`engines/knowledge-video/` 下全部 7 个已修改文件 → `feat(knowledge-video): solidify default BGM mix and anti-overlap Stamp QA`。
3. **提交组 2（2026-12-17 复盘与公众号/看板规则更新）**：`scripts/mp/pipeline.py`、`workbench/services/dashboard/brief.py`、`config/mp/PROJECT_RULES.md`、`config/toutiao/PROJECT_RULES.md`、`config/evolution_log.md` → `chore(rules,brief): sync 2026-12-17 mp/toutiao rules and dashboard brief`。
4. **提交组 3（新增内容资产与元数据）**：`episodes/workspace_meta.json`、`toutiao_articles/ai-learning-trap-wharton-harvard/`、`public/x-scan/2026-12-17.md`（以及经您确认的 `public/episodes/freefall-skydive-alt/` 非忽略图片）→ `content: add 2026-12-17 toutiao article, metadata, and x-scan`。
5. **审计报告提交（可选）**：`docs/growth/s1_1/*.md` → `docs(growth): add S1.1 read-only audit reports`。
6. **打基线 Tag 并切出 S1.2 分支**：确认受跟踪区无遗留业务改动后，创建 `baseline-pre-growth-v2.1` tag，并切出 `feat/growth-s1-2-db`。
