# Leo Studio 2.0 阶段 4（Stage 4）受控写操作与每日闭环交付报告

- **分支**：`feat/growth-s4-closed-loop`（基于阶段 3 提交 `6cf26cc`）
- **验证日期**：`2026-12-17`
- **隔离边界**：所有写操作均经 `GrowthDB.write_tx()` 事务保护与严格参数校验，不可变 `decision_input_snapshots` 受 SQLite 触发器保护绝对不可篡改；未修改任何既有渲染、封面、音频、公众号/头条生产、自动发布或系统 crontab 配置。

---

## 一、交付清单

| 模块文件 | 核心职责 |
| :--- | :--- |
| `workbench/services/growth/services/closed_loop.py` | 6 项受控闭环操作：`sync_and_refresh_growth_state`、`run_daily_decisions_all_platforms`（按 `(decision_date, platform)` 幂等防重）、`update_decision_status`（人工签核）、`promote_signal_action`（市场信号晋升为内容机会）、`update_opportunity_status`、`create_controlled_experiment`（强制 `min_sample_per_arm >= 3` 且平台严格隔离） |
| `workbench/routes/growth.py` | 在原有 7 个只读 GET 路由基础上新增 6 个受控 POST/PUT 路由，并触发 `growth.updated` SSE 事件 |
| `workbench/web/src/components/GrowthOSView.tsx` & `api.ts` | 前端看板升级为受控闭环操作台：顶栏新增「🔄 同步快照与基线」「⚡ 生成今日决策」；决策表支持人工「批准 / 驳回 / 标记已执行」；市场信号支持一键「晋升为机会」与机会池审批；实验页支持「+ 新建受控实验」 |
| `scripts/growth_daily_tick.py` | 独立无侵入每日闭环 CLI（支持 `--date`、`--decisions`、`--backup`、`--backup-id`），可手动执行或按需接入日常定时任务 |
| `workbench/services/growth/tests/test_s4_closed_loop.py` | 阶段 4 闭环单元测试（覆盖信号晋升后决策从 `hold_zero` 自动切换为 `publish`、人工签核不破坏不可变快照哈希、重复生成幂等、实验样本门控校验与全部 POST/PUT 路由） |

---

## 二、新增受控写操作 API 清单（6 个 POST/PUT 端点）

1. `POST /api/growth/actions/sync` — 幂等同步快照、刷新 5 维基线并扫描最新 `public/x-scan/*.md`
2. `POST /api/growth/actions/generate-decisions` — 为指定/全部四平台幂等生成当日动态发布决策并固化 5 份不可变快照
3. `PUT /api/growth/decisions/{decision_id}/status` — 人工签核决策状态（`proposed` / `approved` / `rejected` / `executed`）
4. `POST /api/growth/opportunities/promote` — 将市场信号晋升至 `user_needs` 与 `content_opportunities`
5. `PUT /api/growth/opportunities/{opportunity_id}/status` — 审批/驳回候选机会
6. `POST /api/growth/experiments` — 创建平台严格隔离的受控内容实验

---

## 三、全量构建、测试、实库闭环与备份演练

1. **前端构建与 TypeScript 类型检查**：
   - `npm run workbench:build`：`app.js 158.7KB`、`styles.css 53.3KB`、`22` 个懒加载 chunk。
   - `npx tsc -p workbench/tsconfig.json --noEmit`：零错误通过。
2. **全量单元测试**：
   - `Ran 33 tests in 1.573s — OK`（Stage 1 25 项 + Stage 2 4 项 + Stage 3 2 项 + Stage 4 2 项全部通过，零告警）。
3. **既有 Workbench 自动化冒烟测试（`workbench/test_smoke.py`）**：
   - `All 7 workbench smoke checks PASSED`（总路由数 `164`）。
4. **独立每日闭环 CLI 实库幂等实测**（`scripts/growth_daily_tick.py --date 2026-12-17 --decisions`）：
   - 历史快照：`snapshots_inserted=0, snapshots_skipped=725`（100% 幂等）
   - 5 维基线：`buckets_computed=59`（含 `49` 个冷启动桶）
   - 市场信号：`total_count=32, inserted_count=0, skipped_duplicate=32, failed_count=0`（100% 幂等）
   - 四平台决策：`generated_count=0, skipped_existing_count=4`（100% 幂等）
5. **阶段 4 在线备份与隔离恢复演练**：
   - 备份目录：`data/backups/post_s4_closed_loop/`（大小 `2,252,800` bytes，SHA-256 `8b900f046cc3399036dc90b5d949fbdd0cdfbc4f3d2331bc92f33f1111c1a805`）
   - 隔离恢复演练：`PRAGMA integrity_check = ok`、`foreign_key_errors = 0`、`table_count_match = True`。
