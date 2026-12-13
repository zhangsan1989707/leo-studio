# `workbench` 与 `scripts/cover` 代码质量审查报告

> 审查范围：`~/project/kepu-video/workbench/`（Python 后端 + React 前端）及 `~/project/kepu-video/scripts/cover/`（`cover_gen.py`、`batch_covers.py`）。
> 审查原则：仅输出问题清单（Bug、缺错误处理、重复代码），按严重度排序，**不修改任何已有代码**。

---

## P0 · 严重 Bug（必现崩溃 / 静默丢数据 / 核心显示失效）

### 1. 公众号构建接口参数名不匹配，调用必报 `TypeError` 500
- **位置**：`workbench/routes/articles.py:173` vs `workbench/services/wechat_mp.py:34`
- **现象**：路由层调用 `launch_mp_build(slug, with_cover=bool(...))`，但服务层函数签名是 `def launch_mp_build(slug: str, also_cover: bool = False)`。
- **影响**：前端点击「构建文章」触发 `POST /api/articles/{slug}/build` 时必抛出 `TypeError: launch_mp_build() got an unexpected keyword argument 'with_cover'`，接口直接返回 500。

### 2. 抖音定时发布首评字段名不一致，定时投稿会静默丢失置顶首评
- **位置**：`workbench/routes/douyin.py:179`、`workbench/services/douyin_cli.py:107`、`workbench/web/src/api.ts:125`
- **现象**：创建定时任务（`create_douyin_schedule`）把首评存入 `payload["commentText"]`；但到点执行时 `_launch_douyin_publish_job` 读取的是 `body.get("comment")`，而前端 `api.ts` 声明的字段也是 `comment`。
- **影响**：所有通过工作台排期的抖音定时发布任务，首评内容全部被静默丢弃。

### 3. `slim_episode_summary()` 资产字段键名写错，总览页缺素材统计永久为 0
- **位置**：`workbench/services/episodes.py:287` vs `workbench/services/episodes.py:567-573`
- **现象**：`_scan_episode_assets()` 返回的字典键是 `totalClips` / `missingClips` / `clips`；但 `slim_episode_summary()` 却按 `assets.get("total", 0)`、`assets.get("ready", 0)`、`assets.get("missing", 0)` 取值并输出新键 `total/ready/missing/items`。
- **影响**：`/api/overview` 默认走 `slim=True`，导致总览看板上所有剧集的素材总数与缺失数全部恒为 `0`，缺素材告警失效。

### 4. `cover_gen.py` 的 `vs` 模板左右两侧贴同一张截图
- **位置**：`scripts/cover/cover_gen.py:55`
- **现象**：`vs(cfg)` 中连续调用 `shot(d,cfg,[50,300,490,700]); shot(d,cfg,[590,300,1030,700])`，没有区分 `left_screenshot` 与 `right_screenshot`。
- **影响**：左右对比模板生成的封面两侧永远显示同一张图，对比视觉失效。

---

## P1 · 高危 Bug / 安全边界 / 核心逻辑缺陷

### 5. 工作台封面解析未兼容新标准 `cover.png`，导致绝大多数剧集显示无封面或误读旧封面
- **位置**：`workbench/services/episodes.py:322-331`（`_resolve_remotion_cover`）
- **现象**：候选列表仅检查 `{slug}_cover_custom.{png,webp,jpg,jpeg}` 与 `{slug}_cover.jpeg`，遗漏了 `COVER_SPEC.md` 和 `batch_covers.py` 定版后的标准文件名 `out/<slug>/cover.png`。
- **影响**：使用 `cover_gen.py` 生成的新封面 `cover.png` 在工作台概览和抖音 CLI 自动选封面时无法被识别。

### 6. 素材上传接口 `targetRel` 未限制在当前剧集目录，且未校验目标扩展名
- **位置**：`workbench/routes/episodes.py:209-221`（`upload_episode_asset`）
- **现象**：校验扩展名只检查 `filename` 参数，却允许通过 `targetRel` 指定 `public/` 下任意相对路径（仅检查 `safe_under(PUBLIC_DIR, rel_path)`，未限制在 `public/episodes/{slug}/` 下，也未校验 `targetRel` 的后缀）。
- **影响**：前端传参异常或误操作时可覆盖 `public/brand/`、`public/bgm/` 或其他剧集的素材文件，且可绕过白名单写入非媒体后缀文件。

### 7. 文章/视频双向派生接口静默忽略前端传入的 `targetSlug`
- **位置**：`workbench/routes/articles.py:206-211`、`workbench/routes/episodes.py:424-430`
- **现象**：前端 `api.ts` 在 `deriveEpisodeFromArticle` 和 `deriveArticleFromEpisode` 中都 POST 了 `{ targetSlug }`，但两个后端路由都未读取请求体，直接无参调用 `launch_derive_from_article(slug)` / `launch_derive_from_episode(slug)`。
- **影响**：用户在界面上自定义的派生目标 slug 完全不生效。

### 8. `cover_gen.py` 访问 Pillow 私有属性 `d._image` 且 `shot()` 存在缩放裁切黑边风险
- **位置**：`scripts/cover/cover_gen.py:27-31`
- **现象**：
  1. 通过 `d._image = img` 和 `d._image.paste(...)` 访问 Pillow 内部属性，升级 Pillow 时极易破坏兼容；
  2. `im.resize((int(im.width*sc), int(im.height*sc)))` 未指定 `LANCZOS` 重采样，且 `int()` 向下取整可能导致缩放后尺寸比 `tw`/`th` 少 1px，随后 `crop` 会在边缘补 1px 黑边。

### 9. `batch_covers.py` 尺寸 QC 硬编码 `1080×1440` 且正则替换会误伤多尺寸封面与重复追加行
- **位置**：`scripts/cover/batch_covers.py:130-141`
- **现象**：
  1. `qc = (im.size == (1080, 1440))` 写死 3:4，若引入 `channels_news`（`1080×1260`）会被误判为 `FAIL`；
  2. `re.sub(r"[\w\-]*_cover(_landscape)?(_legacy)?\.(jpe?g|png)", "cover.png", txt)` 会把 `douyin_publish_info.txt` 中的横屏/B站/历史备份文件名一并改写为 `cover.png`；
  3. 当文案中已包含 `cover.png` 时触发 `elif new == txt:` 分支，每次重跑都会重复追加一行 `封面文件：cover.png（定版新封面 2026-12-10）`。

### 10. `_LazyPipeline` 懒加载非线程安全，并发请求可能重复执行 `pipeline.py`
- **位置**：`workbench/services/episodes.py:27-37`
- **现象**：`__getattr__` 中对 `self._mod is None` 的判断与 `exec_module(mod)` 无锁保护；而 `get_overview` 等接口通过 `asyncio.to_thread` 在线程池并发执行。
- **影响**：服务刚启动同时收到多个请求时，可能触发竞态条件重复导入执行 `scripts/pipeline.py`。

### 11. 任务队列淘汰逻辑会导致仍在运行的任务从 `TASK_ORDER` 消失并泄漏内存
- **位置**：`workbench/services/tasks.py:163-167`
- **现象**：当 `len(TASK_ORDER) > 40` 时，直接 `old = TASK_ORDER.pop(0)`，随后仅在 `status not in ("running", "queued")` 时才从 `TASKS` 删除。
- **影响**：若队首任务仍在运行或排队，它会被移出 `TASK_ORDER`（前端任务列表和 `find_running_task` 均不可见），却永久残留在 `TASKS` 字典中无法清理。

---

## P2 · 缺少错误处理与边界校验

### 12. `cover_gen.py` 缺少基础健壮性校验与文件句柄管理
- **位置**：`scripts/cover/cover_gen.py:14-16, 200-228, 300-310`
- **问题**：
  1. `json.load(open(a.config, encoding="utf-8"))` 未使用 `with` 上下文管理器，泄漏文件句柄；
  2. 未校验 `cfg.get("template")` 是否合法，非法模板名直接抛裸 `KeyError`；
  3. 未确保输出路径 `a.out` 的父目录存在（`os.makedirs(os.path.dirname(a.out), exist_ok=True)`），目标目录不存在时直接崩溃；
  4. `channels_science` / `channels_psych` 遇到 `screenshot` 路径不存在时静默降级为纯色/光晕底图且无任何警告（违背 `STYLE_GUIDE.md` 正式封面必须垫真实画面的红线）。

### 13. `batch_covers.py` 多处缺资源清理与依赖检查
- **位置**：`scripts/cover/batch_covers.py:67-95, 134-141`
- **问题**：
  1. `main()` 检查了 `shutil.which("ffmpeg")` 但未检查 `ffprobe`；`duration()` 吞掉所有异常返回 `0.0`，导致 `ffprobe` 不在 `PATH` 时默默退化为只截前 3.5 秒帧；
  2. `pick_frame()` 直接在 `out/<slug>/` 目录写 `_frame_{i}.png` 且无 `try/finally` 清理，中途异常或中断会在成片目录遗留垃圾临时图；
  3. 读写 `douyin_publish_info.txt`（135、141 行）未用 `with open(...)` 管理文件句柄。

### 14. 后端多处路由参数缺少校验，非法输入会触发未捕获 500
- **位置**：
  - `workbench/routes/tasks_events.py:124`：`since = int(request.rel_url.query.get("since", "0") or 0)` 无 `ValueError` 捕获，传 `?since=abc` 直接 500；
  - `workbench/routes/tasks_events.py:187`：`volume = float(...)` 无数值范围限制（允许负数或极大值传给 ffmpeg）；
  - `workbench/routes/douyin.py:177`：`privateStatus = int(body.get("privateStatus", 0))` 未校验是否在 `(0, 1, 2)` 内（立即投稿时有校验，定时创建时缺失）。

### 15. 后台线程与缓存层静默吞异常（`except Exception: pass`），故障难以排查
- **位置**：
  - `workbench/services/tasks.py:135-138`：`on_complete` 回调异常被完全吞掉且无日志；
  - `workbench/services/douyin_scheduler.py:173-174`：定时调度主循环外层 `except Exception: pass` 无任何告警日志，调度器异常停摆时无从察觉；
  - `workbench/services/cache_db.py:42-76`：SQLite 读写和失效全部静默吞异常；且 `invalidate()` 使用 `LIKE '%/{slug}/%'`，当 `slug` 含下划线 `_`（如 `life_peak_full_zh`）时会被 SQLite 当作单字符通配符误匹配。

### 16. 前端 SSE 断线重连后缺少状态对齐与错误处理
- **位置**：`workbench/web/src/store.ts:110-173`
- **问题**：`connectEventStream()` 未监听 `onerror` 也未处理后端在 `connected` 事件中推送的 `rev` 版本号；当工作台后端重启或短暂断网重连后，断线期间漏掉的 `task.update` / `episode.patch` 不会自动触发全量刷新，前端界面可能停留在过期的「运行中」状态。

---

## P3 · 重复代码与规范漂移

### 17. Python 解释器路径 `Y2D_PYTHON` / `MP_PYTHON` 在 3 个模块重复定义且回退不一致
- **位置**：`workbench/routes/common.py:21`、`workbench/services/douyin_cli.py:32`、`workbench/services/wechat_mp.py:22`
- **现象**：三处分别硬编码 `/opt/homebrew/bin/python3.13` 判断逻辑，但 fallback 不统一（一处回退 `os.environ.get("WORKBENCH_PYTHON", "python3")`，另两处回退 `sys.executable`），应收敛到单一配置模块。

### 18. `cover_gen.py` 存在多套重复的图片裁切、文字描边阴影与路径解析逻辑
- **位置**：`scripts/cover/cover_gen.py`
  - 图片 cover-crop 逻辑重复实现了 3 次：`shot()`（26–30 行）、`_cover_crop()`（84–88 行）、`_fit_cover_focus()`（212–218 行）；
  - 居中描边阴影文字绘制重复实现了 2 套：`_draw_shadowed_center()`（98–107 行）与 `_draw_stroke_shadow()` + `_center_x()`（232–245 行）；
  - 相对仓库根路径解析仅写在 `channels_news()`（253–256 行），`shot()`、`channels_science()`、`channels_psych()` 均缺失，导致同类配置行为不一致。

### 19. 剧集路由与文章路由存在大量重复的异常捕获和 `ROOT_DIR` / `sys.path` 注入样板
- **位置**：`workbench/server.py`、`workbench/services/{episodes,douyin_cli,wechat_mp,storage,tasks}.py`
- **现象**：每个服务模块各自重复计算 `ROOT_DIR = Path(__file__).resolve().parent.parent.parent` 并手工修改 `sys.path`；各路由处理器重复编写大段相同的 `try ... except Exception as exc: return json_err(...)`，缺少统一异常中间件。

### 20. 代码内置默认模板与最新业务规范（`STYLE_GUIDE.md` 2026-12-10/11）漂移
- **位置**：
  - `workbench/services/episodes.py:488-503`（`_build_starter_script`）：新建 `ai_tools` 剧集仍默认生成已停用的 `"刚刚飙破万星！"` 首句和 `"X万星神器"` 封面字，科普线仍默认生成 `"评论区扣 1 或 2！"` 旧首评；
  - `scripts/cover/batch_covers.py:17-65`：硬编码的 43 条 `CFG` 字典仍大量使用已停用的 `stars`（星数压顶）模板，且把视频号心理/科普片误配成抖音 `hook` 模板。

完成时间：2026-12-11 08:19:00 (-08:00)
