# Leo Studio 视频视觉引擎升级方案（科技纪录片 MVP 实施方案）

> **文档状态**：阶段 2 设计归档（待人工审查通过后方可进入阶段 3 代码实施）  
> **隔离工作区**：`/Users/leohang/project/leo-studio-cinematic`  
> **功能分支**：`feat/cinematic-visual-engine-v1`  
> **代码基线**：`9cc6eb8`（`main` 最新干净提交，`chore(content): sync episode workspace metadata and publishing schedule`）  
> **目标样片**：`meta-muse-video-2`  
> **信息分级约定**：本文严格区分 `[已核实事实]`（直接取自当前仓库源码、测试与产物）、`[设计建议]`（本次方案拟落地设计）与 `[待验证事项]`（需在阶段 3/4 实测确认）。

---

## 1. 现状代码链路 `[已核实事实]`

当前 `leo-studio` 仓库内并存三条视频合成链路，均围绕 `episodes/<slug>/script.json` 与 `episodes/<slug>/timeline.json` 组织，但底层渲染能力差异显著：

1. **主干 Remotion 动态合成引擎（全功能）**
   - **调用链**：`scripts/pipeline.py render <script.json>`（默认不传 `--commercial`）→ `scripts/core/assets.py`（Step 0 补图）→ `scripts/core/tts.py`（Edge-TTS 配音 + 词级 `.words.json` + BGM 节拍计算）→ `scripts/render_fast.mjs` → `src/KepuVideo.tsx` → `scripts/core/tts.py:mix_bgm_and_master`（FFmpeg 侧链闪避 + `-16 LUFS` 母带）→ `scripts/visual_qc.py`。
   - **现有能力**：基于 Remotion `4.0.544` + React `18.3.1` + GSAP `3.15.1` + Lottie + `@remotion/transitions`；支持 22 种 `SceneType`（定义于 `src/types.ts`）、6 套 `ThemeId`（`dark_yellow` / `apple` / `claude` / `financial` / `terminal` / `dark_psych`，定义于 `src/components/Theme.tsx`）、`vibeMotion` 克制物理规范（`src/components/vibeMotion.tsx`）、`MediaScene` 运镜与 `FocusSpotlight`（`src/components/SceneTemplates.tsx`）、词级 `at` 触发与 BGM 节拍吸附（`src/components/fx.tsx`）。

2. **Python 商业速出渲染器（`--commercial`，当前 `meta-muse-video-2_final.mp4` 实际所走路径）**
   - **调用链**：`workbench/routes/tasks_events.py:190`（附加 `--commercial`）→ `scripts/pipeline.py:408` → `scripts/core/commercial_renderer.py:render_commercial_episode`。
   - **现有能力**：通过 FFmpeg 管道解码 `public/episodes/<slug>/videos/broll-*.mp4`，用 Pillow 逐帧叠加静态卡片层与卡拉 OK 字幕，最后经 `mix_bgm_and_master` 混音输出 `1080×1920 @ 30fps` H.264 成片。

3. **独立专精引擎生态**
   - `engines/knowledge-video/`：16:9 横屏纪录片工作流（7 套风格包、5 层音频管线、固定叠层防重叠门禁）。
   - `scripts/engines/`：`cinematic_essay_v3.py`、`geo_poetry.py`、`atlas_vertical.py`、`visual_essay.py`。

4. **既有自动化测试与校验基线（于主仓 `main` 实测）**
   - `npx tsc --noEmit`：0 错误。
   - `scripts/test_smoke.py`：5/5 PASS。
   - `scripts/test_pipeline_suite.py`：20/20 OK（含 `test_mcp_valid_themes_synced`、`test_six_themes_including_dark_psych` 等强契约测试）。
   - `scripts/pipeline.py validate episodes/meta-muse-video-2/script.json`：`errors=0`（1 条非阻断标签顺序建议）。

---

## 2. 核心病灶 `[已核实事实]`

对照 `episodes/meta-muse-video-2/script.json`、`scripts/core/commercial_renderer.py` 与 `out/meta-muse-video-2/qc_report.json`，旧版成片呈现“像套了动态背景的静态 PPT”的根因有四点：

1. **前景卡片 0.4 秒后完全静止**：`commercial_renderer.py:build_scene_card_layer()` 将每个分镜的顶栏、标题、两张信息卡、缩略图与底部红色总结条一次性预渲染为单张静态 RGBA 图 `card_layer`。仅前 12 帧（0.4s）执行一次 `y_shift` 滑入，后续 9–14 秒全程静态贴图，丢弃了 `script.json` 中既有的 `at` 关键词同步、`pan: "zoom-in"` 与逐层揭示节奏。
2. **背景单调循环**：`public/episodes/meta-muse-video-2/videos/` 仅有 2 段视频（`broll-01.mp4`、`broll-02.mp4`），`commercial_renderer.py` 按 `clip_idx = (s_idx + (fi // clip_switch_frames)) % len(readers)` 全片 43.2 秒循环轮播，缺乏按章节语义切景能力。
3. **高饱和红黄配色硬编码冲突**：`commercial_renderer.py` 未接入 `Theme.tsx`，将正红顶栏 `(205,18,46)`、明黄描边 `(250,204,21)`、红色标签、红色总结条、深蓝黑卡片与黄框字幕全部硬编码叠放于同一画面，导致视觉焦点互相争抢。
4. **镜头粒度过粗且现有 QC 存在前景漏检**：`meta-muse-video-2` 全片 43.2 秒仅 4 个分镜（均值 10.8 秒/镜），产品与价格对比图被压缩进 `265×240` 或 `840×460` 固定小框；同时 `out/meta-muse-video-2/qc_report.json` 记录 `static_shot_segments: []`、`passed: true`，原因在于 `visual_qc.py` 仅做全帧像素 `MAD < 4.5` 检测，底层动态 B-roll 掩盖了前景卡片长达 10 秒以上的静止。

---

## 3. 新视觉引擎架构 `[设计建议]`

遵循“**AI 负责导演策划与素材准备，程序（Remotion + FFmpeg）负责精确控制镜头、排版、动效、音画同步与输出**”原则，以现有 Remotion 主引擎为底座演进，不重写现有流水线：

```
script.json (向后兼容，增量支持 visualProfile / shots[])
   │
   ├─► 1. 分镜与节奏解析层 (timeline.json + Edge-TTS words + beatGrid)
   │       └─ 支持单场景内多镜头关键帧与“一图多镜”拆解
   │
   ├─► 2. 分镜级背景与素材路由层 (Backdrop + SceneBackgroundRouter)
   │       └─ 按章节角色（开场/产品界面/价格数据/对比/总结）绑定独立底图或片段，禁止单背景通铺
   │
   ├─► 3. 科技纪录片视觉渲染层 (Remotion: KepuVideo + Theme + MediaScene + Captions)
   │       └─ 克制色彩 Token + 电影级光影暗角 + 局部聚焦推镜 + 逐层遮罩揭示 + 克制字幕
   │
   ├─► 4. 后期混音母带层 (FFmpeg 侧链闪避 + 词同步 SFX + -16 LUFS)
   │
   └─► 5. 多维质检层 (前景静止检测 + 背景重复检测 + 安全区检测 + 7 维人工盲评)
```

---

## 4. 科技纪录片 MVP 设计 `[设计建议]`

本阶段**只实现科技纪录片（Tech Documentary）单一引擎 MVP**，集中解决五个核心痛点：

### 4.1 科技纪录片视觉 Token（去廉价红黄堆叠）
- 依托现有 `Theme.tsx` + `vibeMotion` 体系，提供克制的纪录片视觉配置（不破坏现有 6 套主题枚举契约，或按契约同步注册）：
  - **背景基调**：深冷灰蓝 / 电影暗黑（`#070B14` → `#0F172A`），低透明度纹理与柔和暗角，拒绝抢眼高饱和圆环干扰文字。
  - **主标题**：纯白 `#F8FAFC` 或浅香槟金 `#F5E6C4`，使用思源黑体（`@fontsource/noto-sans-sc`）。
  - **单一核心强调色**：克制哑光金 `#D4AF37` / `#E5C158`（用于关键数据、聚焦框、细装饰线）。
  - **辅助说明色**：冷浅灰 `#94A3B8` / `#CBD5E1`。
  - **警示/价格差色**：仅在风险提示或价格反差数字处少量使用低刺眼绯红 `#E5484D`，严禁大面积红色横幅与粗黄描边。
  - **信息密度锁**：单镜头最多呈现 1 个主信息 + 1 个辅助信息，隐藏冗余顶栏大红胶囊。

### 4.2 一图多镜与 `MediaScene` 多关键帧运镜
- 扩展 `MediaScene`（`src/components/SceneTemplates.tsx`）支持可选 `cameraKeyframes[]`（按 `at` 关键词或归一化进度驱动 `scale`、`focusX`、`focusY` 平滑插值）与 `callouts[]`（局部高亮框选 + 指示标注）。
- 允许同一张高分辨率产品/数据截图在 1 个章节或连续镜头中拆出 4 种景别：
  1. **全景建立**：全屏/大画幅轻推展示界面全貌；
  2. **局部特写**：平滑推近至核心功能区或价格表关键行，外围柔和压暗（增强 `FocusSpotlight`）；
  3. **要点标注**：在放大局部上逐层遮罩揭示关键结论或数据；
  4. **对比收束**：切入动态数字滚动（`CountUp`）或左右对比视角总结价值。

### 4.3 动态镜头与前景反静止
- 淘汰 `CollageScene` 双卡静态堆叠用法，在科技纪录片模式下使用全画幅媒体/数据叙事 + `GsapReveal` / 遮罩揭示（clip-path wipe）+ 缓慢推拉平移（Ken Burns / Gimbal Drift）。
- 默认开启 `vibeMotion`（禁用闪白、震屏、故障切与无因果音效轰炸），使用平滑位移/淡入转场与关键结论前 6–8 帧呼吸停顿。

### 4.4 分镜级背景素材路由
- 扩展 `SceneView`（`src/KepuVideo.tsx`）与 `Backdrop.tsx` 的背景层控制：允许按分镜配置独立背景策略（实拍视频片段 / 氛围静图缓慢推镜 / 纯净深色数据底板），确保开场、亮点、价格对比、边界拆解、总结五个段落视觉有明显场景区隔。

### 4.5 克制字幕与完整后期链路
- 在 `Captions.tsx` 新增/优化纪录片字幕样式（半透明极简暗底无粗黄边框、白色正文 + 哑光金关键词高亮、严格避让抖音/视频号底部与右侧安全区）。
- 完整复用 `scripts/core/tts.py` 的 Edge-TTS 词级时间轴、词同步轻量化 SFX（`whoosh`/`pop`/`ding` 低音量克制触发）与 FFmpeg 侧链闪避 `-16 LUFS` 母带混音。

---

## 5. 涉及文件清单（允许修改范围）`[设计建议]`

阶段 3 实施 MVP 时，**仅允许在新 Worktree（`/Users/leohang/project/leo-studio-cinematic`）内**修改或新增以下文件：

| 文件路径 | 改动类型 | 职责说明 |
| --- | --- | --- |
| `src/types.ts` | 增量扩展 | 为 `SceneVisual.media` 新增可选 `cameraKeyframes` / `callouts` / `maskReveal`，为 `EpisodeScript` / `SceneItem` 新增可选 `cinematicPreset` / `captionStyle` 扩展字段（全部可选，100% 向后兼容） |
| `src/components/Theme.tsx` | 增量扩展 | 补充科技纪录片克制视觉 Token（若作为独立预设或新增枚举，同步通过契约测试） |
| `src/components/Backdrop.tsx` | 增量扩展 | 支持科技纪录片克制电影感暗调背景与极简进度条 HUD |
| `src/components/SceneTemplates.tsx` | 增量扩展 | 升级 `MediaScene` 支持多关键帧运镜、`FocusSpotlight` 暗角聚焦、局部标注与遮罩揭示；优化 `OutroScene` 纪录片收尾排版 |
| `src/components/Captions.tsx` | 增量扩展 | 新增克制电影感字幕变体（去粗黄底框，优化字号与对比度） |
| `src/components/fx.tsx` | 增量扩展 | 增强 `FocusSpotlight`（外围暗化遮罩 + 平滑缩放）与遮罩揭示动效原语 |
| `src/KepuVideo.tsx` | 增量扩展 | 支持分镜级背景路由与科技纪录片预设透传，不改变既有默认行为 |
| `episodes/meta-muse-video-2-cinematic/script.json` | 新增样片脚本 | **独立新建对比样片脚本目录**（不覆盖原 `episodes/meta-muse-video-2/script.json`），复用同一批原始图片/视频/配音策略做新旧对照 |
| `scripts/visual_qc.py` | 可选增量（视阶段 3/4 需要） | 补充前景区域静止检测指标输出（不破坏现有 CLI 参数与 JSON 字段） |

---

## 6. 文件保护边界（禁止修改范围）`[已核实事实 + 硬性约束]`

以下文件与目录在 MVP 阶段**严格禁止修改、删除或覆盖**：

- **原工作区全部文件**：`/Users/leohang/project/leo-studio` 下的任何文件与 Git 状态。
- **旧版渲染器与默认入口**：禁止删除或破坏 `scripts/core/commercial_renderer.py`，禁止修改 `scripts/pipeline.py` 与 `workbench/routes/tasks_events.py` 的默认渲染路由。
- **历史剧集**：禁止修改 `episodes/meta-muse-video-2/script.json` 及仓库内所有既有 `episodes/*`。
- **Growth OS 与正式数据库**：禁止触碰 `workbench/services/growth/*`、`workbench/routes/growth.py`、`data/*` 及任何正式业务数据库。
- **外部兼容契约**：禁止重命名 `KepuVideo`、`KepuCover`、`kepu-bridge`、`mcp__kepu__*` 等外部 DSH bundle 依赖标识。
- **Git 写操作**：阶段 3/4 未经人工验收前，禁止执行 `git commit`、`git push` 或合并回 `main`。

---

## 7. 兼容性设计 `[设计建议]`

1. **协议向后兼容**：所有新增字段（如 `cameraKeyframes`、`callouts`、`captionStyle: 'cinematic'`、`cinematicPreset`、`shots`）均为 TypeScript 可选属性；缺失时组件 100% 回落到当前默认渲染行为，所有历史 `script.json` 零迁移成本。
2. **主题枚举契约保护**：优先以 `vibeMotion` + `cinematicPreset` 组合方式在现有 `ThemeId` 之上叠加纪录片视觉皮肤；若最终决定新增 `ThemeId` 枚举，必须同步更新 `src/types.ts`、`src/components/Theme.tsx`、`scripts/core/validator.py`、`scripts/mcp_server.py` 并通过 `test_mcp_valid_themes_synced` 测试。
3. **样片隔离**：对比样片写入独立目录 `episodes/meta-muse-video-2-cinematic/`，输出至新 Worktree 下的 `out/meta-muse-video-2-cinematic/`，不覆盖旧版 `out/meta-muse-video-2/meta-muse-video-2_final.mp4`。

---

## 8. 分阶段实施计划 `[设计建议]`

| 阶段 | 核心任务 | 产出物 | 停止门禁 |
| --- | --- | --- | --- |
| **阶段 1（已完成）** | 原工作区只读核查、确认最新基线 `9cc6eb8` | 前置检查报告 | 已完成 |
| **阶段 2（当前）** | 创建独立 Worktree `/Users/leohang/project/leo-studio-cinematic`（分支 `feat/cinematic-visual-engine-v1`）并归档本设计文档 | 本文件 + 双工作区隔离验证报告 | **立即停止，等待人工审查本方案** |
| **阶段 3（待批准）** | 在新 Worktree 实现科技纪录片视觉 Token、克制字幕、多关键帧 `MediaScene`、`FocusSpotlight`、一图多镜与分镜级背景路由 | 代码改动 + 类型检查/测试全绿 | 仅在独立分支本地修改，不提交不推送 |
| **阶段 4（待批准）** | 使用与旧版同一批原始素材渲染新版科技纪录片样片，开展机器检测 + 人工 7 维盲评 | 新旧成片对比、逐镜头对照表、测试与质量评估报告 | 验收后立即停止，由人工决定是否进入全局阶段 2 |

---

## 9. 自动化测试计划 `[设计建议]`

阶段 3 完成后，必须在新 Worktree 内全部通过以下校验（Python 锁定 `/opt/homebrew/bin/python3.13`）：

1. **TypeScript 类型与编译检查**：`npx tsc --noEmit`（0 错误）。
2. **既有单元测试回归**：
   - `/opt/homebrew/bin/python3.13 scripts/test_smoke.py`（5/5 PASS，确认旧 `commercial_renderer` 零破坏）。
   - `/opt/homebrew/bin/python3.13 scripts/test_pipeline_suite.py`（20/20 OK，确认 MCP 主题契约与历史校验规则零破坏）。
3. **脚本静态预检**：对 `episodes/meta-muse-video-2/script.json`（历史回归）与 `episodes/meta-muse-video-2-cinematic/script.json`（新样片）分别运行 `pipeline.py validate`，要求 `errors=0`。
4. **成片技术与质检扫描**：`ffprobe` 校验分辨率 `1080×1920`、`30fps`、双轨音视频完整、`-16 LUFS` 响度正常；运行 `visual_qc.py --blind-review` 生成 2 秒接触表与盲评包。

---

## 10. 样片验收标准与待验证事项 `[设计建议 + 待验证事项]`

### 10.1 量化与人工复核标准
- **视觉质感**：告别红黄堆叠与粗边框，同屏色彩克制（主底 + 主强调金 + 少量警示红），字体层级清晰。
- **镜头与动态推进**：以叙事有效性为先（40–60 秒建议 8–12 个有意义的镜头/景别切换，不机械凑数）；任意 3.5 秒窗口内均存在有效前景运镜、局部聚焦或信息揭示，消除“静态贴图卡片”。
- **一图多镜落地**：`muse-elo-price-compare.png` 与 `muse-billing-trap.png` 至少各自实现全景 + 局部特写/聚焦标注，手机竖屏下核心数字清晰可读。
- **多场景素材区隔**：开场、核心亮点、价格对比、边界避坑、总结五个段落具备独立视觉景别/底板变化，无两段 B-roll 全片循环。
- **音画与后期**：词级字幕同步无截断、安全区无遮挡、SFX 克制、BGM 闪避平滑。
- **综合评分门禁**：机器质检（前景运动、背景去重、黑屏/冻帧、安全区、音画同步）全部通过后，交由人工按 7 维商业盲评复核，目标均分 **≥8.0**（单维不低于 7.0）。

### 10.2 进入阶段 3 前的 `[待验证事项]`
1. **Worktree 忽略文件复用**：因 `node_modules/` 与 `public/episodes/meta-muse-video-2/` 位于 `.gitignore` 中，新 Worktree 当前不含这两类目录；阶段 3 启动前需确认采用只读软链（symlink）还是独立拷贝方式将原始素材与依赖接入新 Worktree，确保不改动原工作区。
2. **新旧 `script.json` 基线一致性核对**：原工作区先前曾有对 `episodes/meta-muse-video-2/script.json` 的 2 行未提交修改，现已随 `9cc6eb8` 合入 `main`；阶段 4 对比旧版 `out/meta-muse-video-2/meta-muse-video-2_final.mp4` 时，需先核对旧版 MP4 渲染时的脚本与 `9cc6eb8` 中 `script.json` 是否完全一致，确保对比公平。
3. **Remotion 渲染耗时与并发稳定性**：需在新 Worktree 实测 `render_fast.mjs` 渲染 43 秒科技纪录片样片的耗时与内存表现（锁定 `--concurrency=3 --timeout=120000`）。

---

## 11. 回滚策略 `[设计建议]`

由于采用物理隔离的 Git Worktree 且不触碰 `main` 与旧版渲染入口，回滚成本接近于零：

1. **放弃本次实验（整包清理）**：
   ```bash
   git -C /Users/leohang/project/leo-studio worktree remove /Users/leohang/project/leo-studio-cinematic --force
   git -C /Users/leohang/project/leo-studio branch -D feat/cinematic-visual-engine-v1
   ```
   执行后，原工作区 `/Users/leohang/project/leo-studio` 与 `main` 分支完全不受任何影响。
2. **仅回滚部分代码改动**：在新 Worktree 内直接 `git checkout -- <file>` 恢复至 `9cc6eb8` 基线。
3. **生产兜底保障**：在人工明确批准切换前，`workbench` 与 `pipeline.py --commercial` 保持原样运行，任何时候均可零中断退回旧版出片链路。


---

## 12. 审阅批准补充约束与阶段 3 执行细则（2026-12-18 人工审阅定稿）

> **审批结论**：阶段 3 科技纪录片 MVP **有条件批准**；严格先完成本引擎样片验收，不提前扩展财经、影视叙事、知识科普三个引擎。

### 12.1 依赖与原始素材隔离策略（独立安装 + 独立复制，禁用软链）
- **`node_modules/`**：在新 Worktree 内核对 Node/npm 版本与 `package-lock.json` 后，独立执行 `npm ci` 安装；不软链、不复制原工作区 `node_modules/`，且不进入 Git。
- **原始素材**：完整复制 `/Users/leohang/project/leo-studio/public/episodes/meta-muse-video-2/` 至 `/Users/leohang/project/leo-studio-cinematic/public/episodes/meta-muse-video-2-cinematic/`（保持原始文件名与目录结构，不压缩、不重编码、不修改、不复制临时缓存），复制后生成 SHA-256 校验清单。

### 12.2 四项前置工程约束
1. **协议向后兼容与零主题枚举扩散**：第一版 MVP 复用现有 `scenes[]` 协议完成镜头拆解（单段内容拆为多个连续场景以验证一图多镜与运镜），**不新增 `ThemeId`**，优先通过可选 `cinematicPreset` + `vibeMotion` 驱动科技纪录片视觉规范，避免扩大 MCP 与 `VALID_THEMES` 修改面；同步运行历史剧集回归测试。
2. **字体依赖零新增**：`package.json` 已内置 `@fontsource/noto-sans-sc`（已核实于 `package.json` 与 `src/KepuVideo.tsx`），直接复用现有中文无衬线字体与系统字体回退，**不修改 `package.json` 与 `package-lock.json`**。
3. **质检边界与 `visual_qc.py` 冻结**：区分“有意义的前景运动 / 信息揭示 / 合理静态阅读镜头 / 无意义背景运动掩盖前景静止”，禁止为凑 3.5 秒变化机械加动画。`scripts/visual_qc.py`（已核实内置 `--blind-review` 与 7 维盲评提示词生成）暂不列入 MVP 必改范围，待视觉引擎验收后再单独升级前景 ROI 静态检测。
4. **允许修改/产出路径补全**：
   - 新增允许路径：`public/episodes/meta-muse-video-2-cinematic/**`（复制的原始素材及本次新素材，不入 Git）、`node_modules/`（新 Worktree 独立依赖，不入 Git）、`out/meta-muse-video-2-cinematic/`（本次渲染产物，不覆盖旧版）。

### 12.3 阶段 3 最终交付清单（完成后立即停止等待审查）
1. 新旧视频 MP4；
2. 新旧视频 2 秒间隔接触表；
3. 每个镜头的分镜与素材对应表；
4. 自动化测试报告（`tsc --noEmit`、`test_smoke.py`、`test_pipeline_suite.py`、`validate`）；
5. 7 维人工盲评记录；
6. Git 修改文件清单；
7. 原始素材 SHA-256 校验报告。
