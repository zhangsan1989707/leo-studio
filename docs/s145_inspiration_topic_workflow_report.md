# S1.4.5 交付报告 · 灵感 → 选题 → 视频生产闭环

> 交付日期：2026-12-19 · 阶段：S1.4.5（内容增长转化链路）
> 原则：先侦察、给数据关系设计、再实施；首期只打通「视频生产」闭环，不扩展公众号/视频号/抖音全链路。

## 一、结论先行

S1.4.5 已按「真正的内容增长转化链路」落地，而非简单新增一个 promote API。核心成果：

| 交付项 | 状态 | 说明 |
| :--- | :---: | :--- |
| 数据模型：新增 `inspiration_topics` 候选选题表 + `video_production_tasks.topic_id` 最小扩展 | ✅ | 迁移 `0004_topics.sql`，幂等 |
| 后端：TopicRepo + topic service + 6 个路由端点 | ✅ | 审核状态机 / 幂等 / 人工修改保护 |
| 追溯链：素材 → 洞察 → 选题 → 视频任务 全链路可追溯 | ✅ | 继承 asset_id + topic_id + insight_id |
| 前端：灵感中心新增「候选选题」Tab + 视频生产页反向追溯 | ✅ | typecheck + build 通过 |
| 端到端测试：10 步闭环 + 幂等 + 人工修改保护 + 驳回拦截 | ✅ | 4 个测试全绿，26 项套件回归通过 ×3 |
| 正式库保护 | ✅ | 未写正式库，SHA 未变化（详见 §8） |

## 二、数据关系设计

新增一张人工审核层表，并对视频任务表做最小扩展（一个可空列，无 FK，应用层保证引用完整性）：

| 表 | 角色 | 关键字段 | 不可变性 |
| :--- | :--- | :--- | :--- |
| `inspiration_assets` | 素材（已存在） | `asset_id` PK | 不可变 |
| `inspiration_analysis_runs` | AI 分析运行（已存在） | `run_id`、`asset_id` | 不可变日志 |
| `inspiration_insights` | 洞察（已存在） | `insight_id`、`insight_kind`、`status` | 每次 run 新增行 |
| `inspiration_topics` | **候选选题（新增）** | `topic_id`、`UNIQUE(insight_id)`、`review_status` | 首次快照后与 insight 解耦，人工可编辑 |
| `video_production_tasks` | 视频任务（已存在，加列） | `topic_id`（可空） | 幂等（slug 唯一） |

**四条核心设计约束（均已落地）：**

1. **幂等**：`UNIQUE(insight_id)` 保证「同一条洞察最多生成一条选题」；选题转任务沿用 `create_video_task` 的 slug 唯一约束 + 稳定 slug（`topic-<hex10>`），重复点击复用已存在任务。
2. **人工修改保护**：选题字段在首次从 insight 快照后即与 insight 解耦，后续 AI 导入只新增/迭代 insight，**绝不覆盖已存在的选题**（`auto_generate_topics` 用 `existing_ids` 精确跳过）。
3. **AI 判断 ≠ 实际结果**：`expected_value`（拉流量/涨粉/变现/提效）是 AI 观点，仅存于选题作预期，绝不混入运营复盘实际数据。
4. **状态机**：`pending_review → adopted / rejected`；`reviewed_by` / `reviewed_at` 记录审核痕迹；仅 `adopted` 可创建视频任务。

## 三、迁移清单

| 文件 | 内容 |
| :--- | :--- |
| `workbench/services/inspiration/migrations/sql/0004_topics.sql` | 建 `inspiration_topics` 表 + 两个索引；`ALTER TABLE video_production_tasks ADD COLUMN topic_id TEXT`（可空、无 FK）+ 索引 |

- 迁移基于 `schema_migrations` + checksum 的 `MigrationRunner`，`apply_all()` 幂等，与 0001-0003 顺序一致。
- 新增 `create_video_task` 对 `topic_id` 列做了**向后兼容**（PRAGMA 探测列是否存在），即便 0004 未应用，S1.4.1 的手工建任务路径也不受影响。

## 四、API 清单（新增 6 个端点）

| 方法 | 路径 | 作用 |
| :--- | :--- | :--- |
| GET | `/api/inspiration/topics` | 候选选题列表（审核状态筛选 + 分页） |
| POST | `/api/inspiration/topics/generate` | 幂等扫描 active growth_opportunity 洞察，生成缺失选题 |
| GET | `/api/inspiration/topics/{topic_id}` | 详情（含来源素材 + 洞察 + 关联视频任务） |
| PUT | `/api/inspiration/topics/{topic_id}` | 人工编辑（仅可编辑字段，title 非空校验） |
| POST | `/api/inspiration/topics/{topic_id}/review` | 审核通过/驳回（状态机 + 审核人/时间） |
| POST | `/api/inspiration/topics/{topic_id}/create-video-task` | 选题转视频任务（仅 adopted；继承 asset_id + topic_id） |

另有：`import_external_analyses` 导入成功后自动调用 `auto_generate_topics()`（仅 `imported_count > 0` 时触发），实现「导入分析 → 自动沉淀候选选题」。

## 五、前端改动

| 文件 | 改动 |
| :--- | :--- |
| `workbench/web/src/types.ts` | 新增 `InspirationTopic` / `InspirationTopicDetail` / `InspirationTopicsResponse` 等类型；`VideoProductionTaskItem` 加 `topic_id` |
| `workbench/web/src/api.ts` | 新增 6 个选题 API 客户端方法 |
| `workbench/web/src/components/InspirationHubView.tsx` | 新增第 4 个 Tab「🎯 候选选题」：列表 / 详情 / 编辑 / 通过 / 驳回 / 创建视频任务 / 关联任务状态 |
| `workbench/web/src/components/VideoTasksView.tsx` | 反向追溯：任务带 `topic_id` 时展示「来源选题与原始灵感」面板 |

## 六、端到端测试结果

`test_s145_topic_workflow.py`（真实 aiohttp 路由 + 临时库），4 个测试全绿：

| 测试 | 覆盖点 |
| :--- | :--- |
| `test_full_closed_loop_topic_to_video` | 10 步闭环：扫描→导入→自动生成选题→列表→详情→编辑→待审核/驳回拦截建任务→通过→建任务→幂等复用→反向追溯 |
| `test_idempotency_and_human_edit_protection` | 重复 generate 不新建、重复导入跳过、人工改标题不被覆盖 |
| `test_review_invalid_status_400` | 非法审核状态返回 400 |
| `test_uninitialized_safety` | 未初始化时选题端点不创建库文件 |

完整 Inspiration 套件（4 个测试文件，26 项）连续 3 次运行 `OK`。另修复了 S1.4.4 测试 `test_s144` 的一处**既有顺序依赖缺陷**（`list_assets()[0]` 偶发取到空文件导致 raw 预览断言失败，现显式定位 `note.md`）。

## 七、幂等与人工修改保护验证要点

- **幂等（洞察级）**：`UNIQUE(insight_id)` + `auto_generate_topics` 的 `existing_ids` 集合精确区分「已存在跳过」与「新建」。
- **幂等（任务级）**：稳定 slug `topic-<hex10>` + `create_video_task` 的 slug 唯一约束，重复点击复用原 task_id。
- **人工修改保护**：`update_topic` 仅接受 `EDITABLE_FIELDS`（title/summary/target_platform/target_audience/angle/expected_value/rationale/evidence），只读字段（review_status、agent_provider 等）被忽略；AI 导入永不回写已存在选题。

## 八、正式库 SHA 对比

| 项 | 值 |
| :--- | :--- |
| 正式库路径 | `data/inspiration/inspiration.sqlite3`（434,176 字节） |
| SHA-256 | `231b9dbf71ba2fd5e26ec5f77a2706fa58fef5952ea1d8a9e29a798e3f24b884` |
| 已应用迁移 | 仅 `0001 / 0002 / 0003`（`inspiration_topics` 表不存在） |
| S1.4.5 是否写正式库 | ❌ 未写入，全程临时库 |

**说明**：正式库现有 12 份素材、9 份已分析、16 条 active `growth_opportunity` 洞察。**迁移 0004 仅「建表 + 加列 + 建索引」，不含任何数据回填**——应用迁移后这 16 条洞察**不会自动**变为候选选题，需额外手动触发生成（入口见 §10）。此迁移属交付物，由你确认后再对正式库执行（见 §10）。

## 九、未打通环节（首期明确不扩展）

| 环节 | 状态 |
| :--- | :--- |
| 公众号（mp）链路 | ❌ 未接入（首期仅视频生产闭环） |
| 视频号 / 抖音发布链路 | ❌ 未接入（沿用 S1.4.1 既有边界） |
| 运营复盘（实际播放/涨粉数据回填选题） | ❌ 未接入（`expected_value` 仅作 AI 预期，不混入实际结果） |
| 正式库迁移 0004 应用 | ⏳ 待你确认后执行（不自动、不代执行） |

## 十、下一步（需你确认）

1. 对正式库执行迁移（幂等、原子、checksum 保护）：
   ```bash
   /opt/homebrew/bin/python3.13 scripts/inspiration_analyze.py --apply-migrations
   ```
   迁移只建表，**不会自动生成选题**。生成 16 条候选选题需额外手动触发（二选一，均幂等、只生成 `pending_review`）：
   - 前端：重启工作台 → 灵感中心 → 🎯 候选选题 → 点击「✨ 生成候选选题」；
   - 或 `curl -X POST http://127.0.0.1:4180/api/inspiration/topics/generate`。
2. 是否需要我在确认后继续接入公众号/视频号/抖音的其他链路（属后续阶段）。
