# Leo Studio 2.0 阶段 3（Stage 3）Workbench 只读 API 与增长决策看板集成报告

- **分支**：`feat/growth-s3-workbench`（基于阶段 2 提交 `546902a`）
- **验证日期**：`2026-12-17`
- **隔离边界**：全部新增 `/api/growth/*` 接口均为 **100% 只读 GET 接口**（严格经由 `GrowthDB.read_conn()` + `asyncio.to_thread` 执行），零侵入既有渲染、封面、音频、公众号/头条生产、自动发布或既有 Workbench 数据看板接口。

---

## 一、交付清单

| 模块文件 | 核心职责 |
| :--- | :--- |
| `workbench/services/growth/services/read_model.py` | 只读查询投影层：提供总览健康度/四平台摘要、动态决策与在线 SHA-256 校验、不可变快照 JSON 检视、5 维平台基线、市场信号与机会、分平台赛道与实验、干净校准审计 |
| `workbench/routes/growth.py` | 7 个只读 aiohttp GET 接口（使用 `web.AppKey` 支持测试期干净依赖注入） |
| `workbench/server.py` | 注册 `setup_growth_routes(app)`（仅增 2 行，未改任何既有路由） |
| `workbench/web/src/components/GrowthOSView.tsx` | 懒加载前端页面「🌱 增长决策 OS」，复用既有暗黑/日间主题与组件样式，含 5 个子视图：动态决策与快照审计、5 维平台基线、市场信号与机会、赛道与实验、干净校准审计 |
| `workbench/web/src/types.ts` & `workbench/web/src/api.ts` | 新增 Growth OS 2.0 完整 TypeScript 类型与只读 API 调用封装 |
| `workbench/web/src/App.tsx` | 在左侧导航 `03 · 资产与复盘` 挂载懒加载入口「🌱 增长决策 OS」 |
| `workbench/services/growth/tests/test_s3_workbench_api.py` | 阶段 3 只读投影与 aiohttp 路由端到端单元测试 |

---

## 二、新增只读 API 清单（7 个 GET 端点）

1. `GET /api/growth/overview?platform=all|douyin|wechat_channels|wechat_mp|toutiao`
2. `GET /api/growth/decisions?platform=...&limit=20&verify=1`
3. `GET /api/growth/snapshots/{snapshot_sha256}`（64 位十六进制哈希路由约束 + 实时 `verify_input_snapshot(..., strict=True)`）
4. `GET /api/growth/baselines?platform=...&limit=100`
5. `GET /api/growth/signals?platform=...&limit=50`
6. `GET /api/growth/tracks-experiments?platform=...`
7. `GET /api/growth/calibration`

---

## 三、构建、单元测试与全链路冒烟验证

1. **前端构建与类型检查**：
   - `npm run workbench:build`：`app.js 158.7KB`、`styles.css 53.3KB`、`22` 个按需懒加载 chunk（含独立 `GrowthOSView-*.js`），无警告。
   - `npx tsc -p workbench/tsconfig.json --noEmit`：退出码 `0`，零类型错误。
2. **增长系统全量单元测试**：
   - `Ran 31 tests in 1.144s — OK`（Stage 1 25 项 + Stage 2 4 项 + Stage 3 2 项全部通过，零告警）。
3. **既有 Workbench 自动化冒烟测试（`workbench/test_smoke.py`）**：
   - `All 7 workbench smoke checks PASSED`（总路由数 `158`，gzip/ETag 304、SSE、既有 `/api/overview?lite=1` 与详页全部正常）。
4. **正式库（`data/growth.sqlite3`）全 7 端点端到端实时校验**：
   - `/api/growth/overview`：`db_ready=true`，`schema_version="0001"`，`latest_backup_id="post_s2_engines"`
   - `/api/growth/decisions?verify=1`：`total=4`，`all_decisions_verified=true`（全部 `hold_zero`）
   - `/api/growth/snapshots/{sha256}`：`verification.ok=true`
   - `/api/growth/baselines`：`total=57`
   - `/api/growth/signals`：`signal_total=32`
   - `/api/growth/tracks-experiments`：`HTTP 200`
   - `/api/growth/calibration`：`douyin (n=26, ρ=-0.0512, ineffective)`、`wechat_channels (n=24, ρ=-0.1192, ineffective)`
