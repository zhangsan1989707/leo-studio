# 历史数据分析污染风险评估与重算清单（`ANALYTICS_VALIDITY_REVIEW.md`）

评估时间：2026-12-17（只读代码与产出核查，未修改任何原始分析文件）

## 1. 污染源定位（代码证据）

污染根源位于 `scripts/daily_growth_audit.py` 的本地资产索引与匹配逻辑：

1. **漏扫归档目录**：
   - `_index_local_episodes()`（L109–158）仅遍历 `EPISODES_DIR.iterdir()` 顶层 57 个目录，漏扫 `episodes/_archived/` 中 109 个已归档脚本。
   - `_index_local_articles()`（L161–208）仅遍历 `ARTICLES_DIR.iterdir()` 顶层 28 个目录，漏扫 `articles/_legacy/**/*.md` 中 122 篇历史文章。
2. **4-gram 宽松模糊误匹配**：
   - `_match_local()`（L211–231）在标题不含精确子串时，回退为 **4-gram 重叠数 ≥ 2 即判匹配成功**。
   - 实测导致高频通用词（如「万星神器」）在抖音端将 4 条完全不同的热门视频错配至 `browser-use-ai-web` 和 `immich-home-cloud`（占原 19 条匹配样本的 **21.1%**），视频号端亦出现同类误配（例如《6.1万星神器！让AI直接接管电脑所有软件》被错配至 `browser-use-ai-web`）。

## 2. 依赖错误匹配逻辑的历史分析与下游消费方

| 分析产出 / 下游位置 | 调用函数证据 | 受污染程度 | 说明 |
|---|---|---|---|
| `out/analytics/daily_diagnosis.json` → `scorerCalibration.douyin` | `_evaluate_scorer_calibration()`（L583–597） | **高（已污染）** | 报告 `spearmanRho = 0.4823`（`n=19`, `status="effective"`）；因 4/19 配对为错误脚本（含 9,928 播爆款错配），该相关性结论**不可信**，必须标记为 `invalidated`。 |
| `out/analytics/daily_diagnosis.json` → `scorerCalibration.wechat_channels` | `_evaluate_scorer_calibration()`（L583–597） | **高（已污染 + 样本不全）** | 报告 `spearmanRho = -0.1817`（`n=14`）；同时受漏扫 `_archived/`（失联 18 条）与 4-gram 误配双重影响，必须标记为 `invalidated`。 |
| `out/analytics/daily_diagnosis.json` → `platforms.{douyin,wechat_channels,wechat_mp}.recentItems` | `_diagnose_douyin`（L318）、`_diagnose_channels`（L414）、`_diagnose_mp`（L486） | **中（部分字段污染）** | 每条记录附带的 `localSlug`、`localTheme`、`shot1HasVideo`、`coverTemplate`、`track` 字段均来自 `_match_local()`，存在错绑风险。 |
| `out/analytics/daily_diagnosis.json` → `experiments` | `_evaluate_experiments()`（L600–661） | **高（口径缺陷）** | 虽未调用 `_match_local()`，但完全依赖发布后标题关键词子串反推分组，且 3 组实验当前全为 `treatmentCount=1, controlCount=0`（`insufficient_sample`），不可用于决策。 |
| `workbench/services/dashboard/__init__.py` & `DataDashboard.tsx`（Growth Intelligence 面板） | 读取 `daily_diagnosis.json`（L142）并在前端直接展示 `抖 0.4823 / 视 -0.1817` | **中（展示误导）** | 前端当前把受污染的 Spearman $\rho$ 直接呈现为标定进度，需在 S1.3/S1.4 重算前标注「待重新标定」。 |
| `out/analytics/daily_diagnosis.md` | `_render_markdown()`（L664–724） | **中** | 第 3 节直接引用上述被污染的 `viral_scorer` 预测标定结果。 |

### 未受 `_match_local()` 污染的纯线上聚合项（仍受平台字段缺失与口径限制）
- `northStar14d`、`rolling28d`、各平台 `window14d`/`window28d` 的纯播放/阅读中位数与爆款率仅依赖线上快照，未调用 `_match_local()`；但需注意：
  - 仅覆盖 5 天快照窗口，不构成长期稳健基线；
  - 视频号 12-17 作品数从 60 降为 52（`unresolved_snapshot_diff`）；
  - 抖音账号粉丝数 `178` 混用了粉丝指数。

## 3. 必须标记 `invalidated` 并在 S1.3 后重新计算的指标清单

| 优先级 | 指标 / 分析项 | 当前状态处理建议 | 重算前提（S1.3 / S1.4） |
|---|---|---|---|
| **P0** | 抖音 / 视频号 `viral_scorer` 发前评分与发后表现 Spearman $\rho$ | **立即标记 `invalidated`**，严禁进入赛道评分、权重解冻或发布决策 | S1.3 完成全目录保守精确映射（`match_status != 'unknown'`）并剔除全部 4-gram 误配后重算 |
| **P0** | 基于 `localTheme` / `shot1HasVideo` / `coverTemplate` / `track` 的特征归因结论 | **立即标记 `needs_recalculation`** | 仅对 `content_publications.content_id IS NOT NULL` 的已确认样本聚合 |
| **P0** | 周批次实验结论（`EXP-W1-DY-ALT` / `EXP-W1-WX-WHY` / `EXP-W1-MP-AM`） | 保持 `insufficient_sample`，禁止基于标题猜分组下结论 | 阶段 2 切换至 `experiment_assignments` 生产期绑定与 `pub_id` 样本单位 |
| **P1** | 抖音、视频号、公众号、头条 5 维历史基线（`platform_baselines`） | 仅作临时参考，标注「5 天快照冷启动、非稳健基线」 | S1.3 迁移入 `data/growth.sqlite3` 并持续积累 14–30 天多窗口快照后按 5 维精确计算 |
| **P1** | 抖音账号真实粉丝与净增粉趋势 | 拆分 `total_followers` 与 `fan_index_value` 前禁止自动计算净增粉 | S1.3 迁移时按字段分列，历史 157 vs 178 显式隔离 |

## 4. 严格隔离原则（生效至 S1.3 验收完成）

1. 本次不修改原始 `out/analytics/daily_diagnosis.json` 与 `daily_diagnosis.md`，保留历史现场用于 S1.3 重算前后对比。
2. 在 S1.3 保守映射与 S1.4 重算完成之前，**任何旧的 Spearman $\rho$、4-gram 归因结果与关键词猜分组实验数据，严禁输入赛道评分、权重调整或动态发布决策**。
3. 无法精确确认本地资产的线上作品，在 S1.3 中必须保持 `content_id = NULL` 与 `match_status = 'unknown'`，绝不为了抬高匹配率引入模糊猜测。
