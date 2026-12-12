# P0 代码修复与回归验证报告（2026-12-12）

- **修复分支**：`overnight-20261212-p0`（未触碰主分支，未 push）
- **修复依据**：`docs/code-review.md` P0 清单（共 4 项）
- **验证环境**：`/opt/homebrew/bin/python3.13`
- **回归结论**：**4 / 4 全部 PASS**

---

## P0-1 · 公众号构建接口参数名不一致（`with_cover` vs `also_cover`）

- **修改文件**：`workbench/routes/articles.py`（`build_article`）
- **根因**：路由层调用 `launch_mp_build(slug, with_cover=...)`，而服务层 `workbench/services/wechat_mp.py` 定义签名为 `launch_mp_build(slug: str, also_cover: bool = False)`，触发必现 `TypeError` 500。
- **修复内容**：将 `workbench/routes/articles.py` 中参数名改为 `also_cover=bool(body.get("withCover") or body.get("alsoCover"))`。
- **最小回归实测**：
  - 端到端调用异步路由 `articles.build_article(FakeReq("demo-slug", {"withCover": True}))`，Mock `start_task` 捕获命令。
  - **实测结果**：`PASS P0-1: POST /api/articles/demo-slug/build -> HTTP 202 ok= True cmd_has_cover= True`（命令成功携带 `--cover` 且不再抛 `TypeError`）。

---

## P0-2 · 抖音定时发布首评字段不一致（`commentText` vs `comment`）

- **修改文件**：
  - `workbench/routes/douyin.py`（`create_douyin_schedule`）
  - `workbench/services/douyin_cli.py`（`_launch_douyin_publish_job`）
- **根因**：创建定时任务将首评写入 `payload["commentText"]`，但前端 `api.ts` 传 `comment` 且调度执行 `_launch_douyin_publish_job` 读取 `body.get("comment")`，导致所有定时发布任务静默丢失置顶首评。
- **修复内容**：
  1. `create_douyin_schedule` 兼容读取 `body.get("comment") or body.get("commentText")`，并在 `payload` 中同时写入 `"comment"` 与 `"commentText"`；
  2. `_launch_douyin_publish_job` 改为读取 `body.get("comment") or body.get("commentText")`，确保历史上已落盘的 `commentText` 定时任务也能正常发送首评。
- **最小回归实测**：
  - 端到端调用 `create_douyin_schedule` 分别传入 `comment` 和 `commentText`，再将新 payload 与仅含 `commentText` 的历史 payload 分别喂给 `_launch_douyin_publish_job`。
  - **实测结果**：`PASS P0-2: route + launcher preserved comments -> ['前端comment首评', '历史落盘首评']`。

---

## P0-3 · `slim_episode_summary()` 资产统计键名写错导致恒为 0

- **修改文件**：`workbench/services/episodes.py`（`slim_episode_summary`）
- **根因**：`_scan_episode_assets()` 返回 `totalClips` / `missingClips` / `clips`，前端 `OverviewBoard.tsx` 与 `types.ts` 消费的也是 `totalClips` / `missingClips`；但 `slim_episode_summary()` 错误读取了 `assets.get("total", 0)` / `assets.get("missing", 0)` 且输出 `total/ready/missing/items`，导致 `/api/overview` 默认 `slim=True` 时缺素材统计恒为 0。
- **修复内容**：从 `totalClips`/`missingClips`（带 `total`/`missing` 兜底）准确提取数量，返回同时包含 `totalClips`、`missingClips`、`clips: []` 与兼容字段 `total`、`ready`、`missing` 的精简资产字典。
- **最小回归实测**：
  - 输入 `{"totalClips": 5, "missingClips": 2, "clips": [{"sceneId": "s1"}, {"sceneId": "s2"}]}` 调用 `episodes.slim_episode_summary()`。
  - **实测结果**：`PASS P0-3: slim_episode_summary -> {'totalClips': 5, 'missingClips': 2, 'clips': [], 'total': 5, 'ready': 3, 'missing': 2}`。

---

## P0-4 · `scripts/cover/cover_gen.py` 的 `vs` 模板左右同图

- **修改文件**：`scripts/cover/cover_gen.py`（`shot`、`vs`）
- **根因**：`shot(d, cfg, box)` 写死读取 `cfg.get("screenshot")`，`vs(cfg)` 连续调用两次 `shot` 导致左右对比框永远贴同一张图。
- **修复内容**：为 `shot(d, cfg, box, key="screenshot")` 增加 `key` 参数（`p = cfg.get(key) or cfg.get("screenshot")`），在 `vs(cfg)` 中左框传 `key="left_screenshot"`、右框传 `key="right_screenshot"`，同时保持仅传 `screenshot` 时的向后兼容。
- **最小回归实测**：
  - 生成左侧纯蓝 `(0, 60, 240)`、右侧纯红 `(240, 40, 20)` 两张测试图调用 `cover_gen.vs()`，并测试仅传 `screenshot` 的回退路径。
  - **实测结果**：`PASS P0-4: left_px=(0, 60, 240), right_px=(240, 40, 20), size=(1080, 1440), fallback=OK`。
