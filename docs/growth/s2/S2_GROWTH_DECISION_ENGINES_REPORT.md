# Leo Studio 2.0 阶段 2（Stage 2）增长决策引擎交付与验证报告

- **分支**：`feat/growth-s2-engines`（基于 S1.4 基线提交 `9bd7ff2`）
- **验证日期**：`2026-12-17`
- **运行环境**：Python `3.13.18`（100% 标准库，零新增第三方依赖）、SQLite `3.53.1`（WAL 模式）
- **生产链路影响**：**零侵入**（未修改任何渲染、封面、音频、公众号/头条生产或自动发布脚本，未改动 `winning_weights.json` 与 `format_lock.json`）

---

## 一、交付清单（四大核心引擎 + 测试）

| 模块文件 | 核心职责 | 关键工程保障 |
| :--- | :--- | :--- |
| `workbench/services/growth/services/market_signal_service.py` | 轻量市场信号采集、质量门控、去重与机会晋升 | 支持解析本地 `public/x-scan/*.md` 与通用信号列表；基于规范化标题/URL 计算 SHA-256 `dedup_hash` 实现 100% 幂等；内置 `quality_score` 门控拦截低质噪声；提供 `promote_signals_to_opportunity` 将高价值信号晋升至 `content_opportunities` |
| `workbench/services/growth/services/track_discovery_engine.py` | 分平台赛道发现与生命周期状态机 | 严格按 `(track_id, platform)` 隔离状态（不跨平台混算）；基于平台 5 维基线（P50/P75）与有效独立发布样本数，驱动 `candidate -> testing -> validated -> scaling -> cooling -> retired` 状态流转 |
| `workbench/services/growth/services/experiment_engine.py` | 受控内容实验评估引擎 | 强制以独立发布记录（`publication_id`）为样本，防止同一作品多次快照重复计数；严格校验每组最小样本量门控（`min_sample_per_arm`），仅样本达标后输出 `win` / `lose` / `inconclusive` 判定 |
| `workbench/services/growth/services/publish_decision_engine.py` | 动态发布节奏决策引擎与不可变快照审计 | 显式支持零发布（`recommended_count = 0`, `decision_action = 'hold_zero'`），拒绝低质凑数；接入 `resource_constraints` Schema 校验与缺省降级；每次决策自动将 5 份输入切片（`resource_constraints`、`market_signal_set`、`track_state`、`platform_baseline`、`experiment_state`）按规范化 JSON + UTF-8 SHA-256 写入不可变快照表 `decision_input_snapshots` 并通过 `decision_inputs` 绑定 |
| `workbench/services/growth/services/__init__.py` | 阶段 2 服务统一导出 | 导出全部 Stage 1 & Stage 2 服务与数据类 |
| `workbench/services/growth/tests/test_s2_growth_engines.py` | 阶段 2 四大引擎单元测试 | 覆盖信号质量门控/去重/晋升、赛道分平台状态隔离、实验样本门控与胜负判定、动态发布 `hold_zero`/`scale_up` 及不可变快照严格哈希校验 |

---

## 二、全量单元测试结果（29 / 29 通过）

执行命令：
```bash
PYTHONPATH=/Users/USER/project/leo-studio python3 -m unittest discover -s workbench/services/growth/tests -v
```

- **结果**：`Ran 29 tests in 1.044s — OK`（Stage 1 全部 25 项回归测试 + Stage 2 新增 4 项引擎测试全部通过，0 失败、0 跳过）。
- **新增 4 项 Stage 2 测试**：
  1. `test_market_signal_quality_gate_dedup_and_promotion` — 通过
  2. `test_track_discovery_per_platform_state_isolation` — 通过
  3. `test_experiment_engine_sample_gate_and_win_verdict` — 通过
  4. `test_dynamic_publish_decision_hold_zero_scale_up_and_immutable_audit` — 通过

---

## 三、正式库（`data/growth.sqlite3`）冒烟验证

### 1. 本地热点信号入库与幂等验证
- **输入源**：`public/x-scan/2026-12-17.md`
- **批次 ID**：`sig_xscan_2026-12-17`
- **结果**：成功解析并入库 `32` 条 `market_signals`（`ingestion_batches` 增至 `16`）；重复执行第二次入库返回 `total_count=32, inserted_count=0, skipped_duplicate=32, failed_count=0`，100% 幂等。

### 2. 四平台动态发布决策与不可变内容寻址快照验证（`2026-12-17`）
在当前尚未人工/自动晋升任何 `content_opportunities`（`0` 条）且无待发 `content_platform_targets` 的真实状态下，针对四平台执行 `generate_daily_publish_decision`：

| 平台 | 决策 ID | 推荐发布数 | 决策动作 | `platform_baseline` 快照 SHA-256 前缀 | 5 项输入快照严格校验 (`strict=True`) |
| :--- | :--- | :---: | :---: | :--- | :---: |
| `douyin` | `dec_20261217_douyin_s2_smoke` | `0` | `hold_zero` | `8a544f0af06fa599` | 5 / 5 `ok=True` |
| `wechat_channels` | `dec_20261217_wechat_channels_s2_smoke` | `0` | `hold_zero` | `84aece0c54ed7a2f` | 5 / 5 `ok=True` |
| `wechat_mp` | `dec_20261217_wechat_mp_s2_smoke` | `0` | `hold_zero` | `e3d175f5936240af` | 5 / 5 `ok=True` |
| `toutiao` | `dec_20261217_toutiao_s2_smoke` | `0` | `hold_zero` | `ede6def2c3016e75` | 5 / 5 `ok=True` |

- **内容寻址去重验证**：4 个平台 × 5 份输入切片共产生 `20` 条 `decision_inputs` 关联记录，但在 `decision_input_snapshots` 中自动去重收敛为 `8` 条唯一快照（4 份跨平台一致的 `resource_constraints`/`market_signal_set`/`track_state`/`experiment_state` 共享 4 条快照 + 4 份各自独立的 `platform_baseline` 快照），所有 `20 / 20` 关联快照均通过 `verify_input_snapshot(..., strict=True)`。

---

## 四、阶段 2 在线备份与隔离恢复演练

- **备份目录**：`data/backups/post_s2_engines/`（已由 `.gitignore` 隔离，不入 Git）
- **备份文件大小**：`1,986,560` bytes
- **SHA-256**：`bbfbb9f99b28d502581695b6b4d0cbc100d9147785fe489ff6b866614ef21199`
- **隔离恢复演练结果**：
  - `PRAGMA integrity_check`：`ok`
  - `PRAGMA foreign_key_check`：`0` errors
  - 全库 21 张表行数完全一致：`table_count_match = True`
  - 核心非空表行数：`contents=352`、`content_publications=184`、`publication_metrics_snapshots=725`、`account_daily_snapshots=14`、`platform_baselines=57`、`ingestion_batches=16`、`market_signals=32`、`daily_publish_decisions=4`、`decision_inputs=20`、`decision_input_snapshots=8`、`schema_migrations=1`。
