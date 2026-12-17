# Git 最终逐文件核验与提交分组方案（`GIT_FINAL_COMMIT_PLAN.md`）

生成时间：2026-12-17（覆盖全部 22 项工作区变更，无一遗漏；当前未执行任何 Git 写操作或 `.gitignore` 修改）

## 1. 全部 22 项逐项核验总表（14 已修改 + 8 未跟踪）

| # | 文件路径 | Git 状态 | 文件用途 | diff / 内容摘要 | 生产逻辑变更 | 用户创作内容 | 建议归属分组 | 排除提交 | 排除后的归档/保留方式 | 风险等级 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `engines/knowledge-video/scripts/check-episode.ts` | `M` | 知识视频 QA 校验脚本 | `+34/-0`：新增固定叠层（Stamp/Tag）防重叠静态检查 | 是 | 否 | **提交组 1** | 否 | — | 低 |
| 2 | `engines/knowledge-video/src/components/Documentary.tsx` | `M` | 知识视频通用组件 | `+11/-4`：`Stamp` 支持 `opacity` 参数实现平滑淡出卸载 | 是 | 否 | **提交组 1** | 否 | — | 低 |
| 3 | `engines/knowledge-video/src/episodes/002-braess-paradox/Stages.tsx` | `M` | Ep002 分镜场景代码 | `+8/-4`：修复 `BraessHistory` 双 `Stamp` 叠层 | 否 | 是 | **提交组 1** | 否 | — | 低 |
| 4 | `engines/knowledge-video/src/episodes/005-birthday-paradox/Stages.tsx` | `M` | Ep005 分镜场景代码 | `+8/-4`：修复 `WorldCupProof` 双 `Stamp` 叠层 | 否 | 是 | **提交组 1** | 否 | — | 低 |
| 5 | `engines/knowledge-video/AGENTS.md` | `M` | 引擎代理规范文档 | `+8/-7`：固化帧级音效 + 默认 BGM 混音与 `ffprobe` 校验标准 | 否 | 否 | **提交组 1** | 否 | — | 低 |
| 6 | `engines/knowledge-video/CLAUDE.md` | `M` | 引擎规范文档 | `+8/-7`：同步上述帧级音效 + 默认 BGM 标准 | 否 | 否 | **提交组 1** | 否 | — | 低 |
| 7 | `engines/knowledge-video/docs/workflow.md` | `M` | 引擎 SOP 文档 | `+6/-6`：更新第 9 步混音封装与防叠层自查说明 | 否 | 否 | **提交组 1** | 否 | — | 低 |
| 8 | `config/mp/PROJECT_RULES.md` | `M` | 公众号运营规则文档 | `+31/-16`：更新 2026-12-17 30 天实测定位、字数与标题公式 | 否 | 否 | **提交组 2A** | 否 | — | 低 |
| 9 | `config/toutiao/PROJECT_RULES.md` | `M` | 头条号运营规则文档 | `+3/-0`：新增热点四法轻重双轨打法 | 否 | 否 | **提交组 2A** | 否 | — | 低 |
| 10 | `config/evolution_log.md` | `M` | 项目运营复盘日志 | `+18/-2`：记录 2026-12-17 第 2 次复盘结论 | 否 | 否 | **提交组 2A** | 否 | — | 低 |
| 11 | `scripts/mp/pipeline.py` | `M` | 公众号图文构建与校验脚本 | `+42/-13`：`validate_article()` 新增 1800–2600 字甜蜜区与 >2800 告警 | **是** | 否 | **提交组 2B** | 否 | — | **中**（S1.4 需与 `policy.py` 对齐） |
| 12 | `workbench/services/dashboard/brief.py` | `M` | 工作台看板与排班建议 | `+98/-95`：更新公众号早间单更洞察与 30 天实测口径 | **是** | 否 | **提交组 2B** | 否 | — | **中**（阶段 2 由动态调度器替代） |
| 13 | `episodes/workspace_meta.json` | `M` | 作品全局元数据 | `+24/-0`：新增 `ai-learning-trap-wharton-harvard` 已发布文章记录 | 否 | 是 | **提交组 3** | 否 | — | 低 |
| 14 | `toutiao_articles/ai-learning-trap-wharton-harvard/` | `??` | 头条成品文章目录（7 文件，0 临时文件） | `article.json`、`article.md`、`sources.md`、4 张成品封面/配图（约 938 KB） | 否 | **是** | **提交组 3** | 否 | — | 低 |
| 15 | `public/x-scan/2026-12-17.md` | `??` | 每日 X 情报扫描归档 | 34,447 B，2026-12-17 只读扫描报告 | 否 | **是** | **提交组 3** | 否 | — | 低 |
| 16 | `public/episodes/freefall-skydive-alt/` | `??` | 剧集素材目录（18 文件：4 源图未忽略 + 14 `.mp3`/`.words.json`/`.mp4` 已被 `.gitignore` 忽略） | 4 张必要源图（`freefall-01..03.jpg` + `hero-macbook.jpg`，共 2.55 MB），其余 14 个可再生音频/B-roll 已自动忽略 | 否 | **是** | **提交组 3（仅 4 张未忽略源图）** | 否（14 个缓存自动忽略） | 若负责人不希望 2.2 MB 大图入库，则排除并保留在本地+外部备份 | **中**（含 2.21 MB `hero-macbook.jpg`） |
| 17 | `inbox/handoff.md` | `M` | 跨代理（Antigravity）执行交接单 | `+188/-50`：视频号 001–005 定时发布浏览器操作指令 | 否 | 否 | **排除（或单设提交组 4）** | **建议单设提交组 4** | 因属已跟踪文件，若完全排除会令工作区保留 `M` 脏状态；建议单独提交 `chore(inbox): update handoff` 或由负责人决定是否保留工作区修改 | 低 |
| 18 | `inbox/如何用AI来10倍速学会任何技能.md` | `??` | 选题参考原文 | 13,691 B Markdown 参考文章 | 否 | 是（参考素材） | **排除业务提交** | **是** | 保留在本地 `inbox/` 且已完整写入外部备份；待负责人审批后可移出仓库或归档至 Obsidian | 低 |
| 19 | `inbox/快速让公众号10万+的4个技巧.md` | `??` | 运营参考原文 | 6,383 B Markdown 参考文章 | 否 | 是（参考素材） | **排除业务提交** | **是** | 保留在本地 `inbox/` 且已完整写入外部备份；待负责人审批后可移出仓库或归档至 Obsidian | 低 |
| 20 | `inbox/x_post.txt` | `??` | 临时粘贴缓存 | 49 B 不完整 JSON 片段 | 否 | 否 | **排除业务提交** | **是** | 临时文件，已写入外部备份；**不得自动删除**，待负责人确认后移出或忽略 | 低 |
| 21 | `inbox/x_waterkk0720.txt` | `??` | 空临时文件 | 0 B 空文件 | 否 | 否 | **排除业务提交** | **是** | 临时空文件，已写入外部备份；**不得自动删除**，待负责人确认后移出或忽略 | 低 |
| 22 | `scripts/cover/.recent_styles.json` | `??` | 封面防重复引擎运行时状态 | 104 B JSON（记录近期使用风格 `S09_newspaper`） | 否 | 否 | **排除业务提交** | **是** | 运行时状态文件，保留在本地并已写入外部备份；**建议在 S1.2 审批 `.gitignore` 变更时加入忽略列表**（本次未改 `.gitignore`） | 低 |

## 2. 最终提交分组与拟定提交说明

核对 diff 后，建议将原「提交组 2」拆细为 **2A（纯规则文档）** 与 **2B（Python 业务代码）**，确保代码逻辑与规则文档可独立审查和回滚：

1. **提交组 1 — 知识视频引擎固化（7 文件，同一逻辑变更确认）**
   - 文件：`engines/knowledge-video/{scripts/check-episode.ts,src/components/Documentary.tsx,src/episodes/002-braess-paradox/Stages.tsx,src/episodes/005-birthday-paradox/Stages.tsx,AGENTS.md,CLAUDE.md,docs/workflow.md}`
   - 拟定提交说明：`feat(knowledge-video): solidify default BGM mix and anti-overlap Stamp QA`
2. **提交组 2A — 运营规则与复盘日志更新（3 文件，纯文档）**
   - 文件：`config/mp/PROJECT_RULES.md`、`config/toutiao/PROJECT_RULES.md`、`config/evolution_log.md`
   - 拟定提交说明：`docs(rules): record 2026-12-17 mp/toutiao operational rules and evolution log`
3. **提交组 2B — 公众号校验与看板简报代码更新（2 文件，生产逻辑变更）**
   - 文件：`scripts/mp/pipeline.py`、`workbench/services/dashboard/brief.py`
   - 拟定提交说明：`chore(mp,dashboard): align article word-count check and brief with 2026-12-17 review`
4. **提交组 3 — 新增用户内容资产（4 项：3 确定 + 1 源图确认项）**
   - 文件：`episodes/workspace_meta.json`、`toutiao_articles/ai-learning-trap-wharton-harvard/`（全部 7 成品文件）、`public/x-scan/2026-12-17.md`、以及（经确认后）`public/episodes/freefall-skydive-alt/images/`（仅 4 张未忽略源图）
   - 拟定提交说明：`content: add 2026-12-17 toutiao article, workspace metadata, x-scan, and episode images`
5. **可选提交组 4 — 交接单与 S1.1 审计报告**
   - `inbox/handoff.md`（若希望工作区受跟踪文件 100% 干净，建议单提 `chore(inbox): update antigravity handoff sheet`）
   - `docs/growth/s1_1/*.md`（建议单提 `docs(growth): add S1.1 audit and git baseline verification reports`）

## 3. 排除项处理与「工作区干净」边界说明

- `inbox/x_post.txt`、`inbox/x_waterkk0720.txt`、`inbox/如何用AI来10倍速学会任何技能.md`、`inbox/快速让公众号10万+的4个技巧.md`、`scripts/cover/.recent_styles.json` 这 5 项均排除在业务提交之外且已完整备份至 `/tmp/leo-studio-backups/pre-growth-v2.1_20261217_144004`。
- 因严格禁止删除文件或私自修改 `.gitignore`，在执行提交组 1–3 后，这 5 项在 `git status` 中仍会显示为 `??` 未跟踪文件。**在打 Tag 前需由负责人指示处理方式**：① 批准在独立 commit 中更新 `.gitignore`（将 `scripts/cover/.recent_styles.json` 加入忽略）；② 将 4 个 `inbox/` 临时/参考文件由负责人移至仓库外归档，从而实现切出 `feat/growth-s1-2-db` 时工作区 100% 干净。
