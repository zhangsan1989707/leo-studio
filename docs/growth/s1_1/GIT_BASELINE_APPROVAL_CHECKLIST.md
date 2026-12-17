# Git 基线创建前审批检查清单（`GIT_BASELINE_APPROVAL_CHECKLIST.md`）

生成时间：2026-12-17（当前状态：**等待负责人逐项审批，尚未执行任何 Git 写操作**）

## 1. 基线保护前 10 项硬性检查清单

| 序号 | 检查项 | 当前状态 | 核验依据 / 待人工确认点 |
|---|---|---|---|
| 1 | 工作区备份完整 | **已就绪** | 全部 14 个已修改文件 + 8 个未跟踪项（递归共 45 个文件，9,047,850 B）已备份至仓库外 `/tmp/leo-studio-backups/pre-growth-v2.1_20261217_144004` |
| 2 | 所有文件哈希校验通过 | **已就绪** | 45 / 45 文件大小与 SHA-256 逐项比对全部一致（`mismatches = 0`），见 `GIT_WORKSPACE_BACKUP_REPORT.md` |
| 3 | 22 项文件全部有明确处理结论 | **已就绪** | 14 已修改 + 8 未跟踪共 22 项已 100% 分类并明确去向，无未分类文件，见 `GIT_FINAL_COMMIT_PLAN.md` |
| 4 | 每个提交组的文件清单固定 | **待审批** | 已拟定提交组 1（7 文件）、2A（3 文件）、2B（2 文件）、3（3 项 + 4 张源图待确认）、可选组 4（`handoff.md` 与 `docs/growth/s1_1/`） |
| 5 | 每个提交组的提交说明已拟定 | **已就绪** | 每组均已给出语义化 commit message，见 `GIT_FINAL_COMMIT_PLAN.md` 第 2 节 |
| 6 | 无误删、覆盖或丢失风险 | **已就绪** | 全程零删除、零覆盖；源仓库与备份仓库物理隔离 |
| 7 | Tag 名称确认 | **已确认** | `baseline-pre-growth-v2.1` |
| 8 | 分支名称确认 | **已确认** | `feat/growth-s1-2-db` |
| 9 | Tag 应指向最终基线提交 | **待执行** | 须在全部批准提交组完成后，对最终 HEAD commit 创建 annotated tag 并执行 `git rev-parse baseline-pre-growth-v2.1` 校验 |
| 10 | 创建分支后工作区应保持干净 | **待确认排除项处置** | 5 个排除未跟踪文件（4 个 `inbox/*` + `scripts/cover/.recent_styles.json`）与 `inbox/handoff.md` 需负责人明确处置方式（移出归档 / 批准更新 `.gitignore` / 单独提交），以确保切分支后 `git status` 完全干净 |

## 2. 批准后的分步执行与逐次校验流程（暂未执行）

待负责人审批通过后，严格按以下顺序逐步执行，每完成一组提交立即核查 `git show --stat` 与 `git status -sb`：

1. 执行 **提交组 1**（知识视频引擎 7 文件）→ 校验 commit diff 与状态。
2. 执行 **提交组 2A**（规则与复盘文档 3 文件）→ 校验 commit diff 与状态。
3. 执行 **提交组 2B**（`pipeline.py` 与 `brief.py` 2 文件）→ 校验 commit diff 与状态。
4. 执行 **提交组 3**（用户内容资产）→ 校验 commit diff 与状态。
5. 按负责人批示处理 **提交组 4**（`inbox/handoff.md`、`docs/growth/s1_1/`）及 5 个排除项（如批准将 `.recent_styles.json` 加入 `.gitignore`）。
6. 核验 `git status -sb` 确认工作区干净 → 创建基线 tag `baseline-pre-growth-v2.1` → 校验 tag 指向最终基线 commit。
7. 从该基线切出独立开发分支 `feat/growth-s1-2-db` → 停止并汇报，等待 S1.2 建库启动指令。
