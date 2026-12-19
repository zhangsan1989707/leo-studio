# Leo Studio 双工作区 Git 架构只读审查报告

> 审查日期：2026-12-18  
> 归档位置：`/Users/leohang/project/leo-studio-cinematic/docs/GIT_PARALLEL_DEVELOPMENT_REVIEW.md`  
> 修订说明：按人工审查决策，将集成验收策略修正为**独立第三临时 Worktree**（`/Users/leohang/project/leo-studio-integration-video-blur`），避免在主工作区切换分支。

---

## 1. 仓库关系判定

| 检查项 | 实测结论 |
| --- | --- |
| 是否属于同一 Git 仓库 | **是**，标准 **Git Worktree** 结构（非独立 Clone，非手动拷贝） |
| 主项目工作目录 | `/Users/leohang/project/leo-studio`（`.git` 主对象库） |
| 视频项目工作目录 | `/Users/leohang/project/leo-studio-cinematic`（`git-dir` 指向主库 `.git/worktrees/leo-studio-cinematic`） |
| 共享公共对象库 (`git-common-dir`) | `/Users/leohang/project/leo-studio/.git`（两边完全一致） |
| 远端仓库 (`origin`) | `git@github.com:zhangsan1989707/leo-studio.git`（fetch/push 完全一致） |
| 共同提交祖先 (`merge-base`) | `9cc6eb8a323dce369ed435181a9d084d23f5a254`（与两边当前 `HEAD` 完全重合） |
| 历史残留 worktree | 存在 1 条失效记录 `/Users/leohang/orca/workspaces/kepu-video/自媒体工作项目 @ fb404c3 [prunable]` |

---

## 2. 两边 Git 基线

| 维度 | 主项目 (`leo-studio`) | 视频项目 (`leo-studio-cinematic`) |
| --- | --- | --- |
| 当前分支 | `main` | `feat/cinematic-visual-engine-v1` |
| 当前 `HEAD` | `9cc6eb8` (`chore(content): sync episode workspace metadata and publishing schedule`) | `9cc6eb8`（与 `main` 同基线） |
| 与 `origin/main` 同步度 | `0 ahead / 0 behind`（完全同步） | 无远端跟踪分支，本地 0 个未推送提交 |
| 已修改跟踪文件 | **0 个**（工作区 100% 干净） | **9 个**（全部在 `src/` 下，`+815 / -90` 行） |
| 未跟踪文件（未被 `.gitignore` 忽略） | **0 个** | **6 个**（1 份设计文档、1 份实验脚本、1 份校验清单、3 张实验图片） |

---

## 3. 文件级差异清单

| 目录 | 主分支独有更新 | 视频分支新增/修改 | 两边同时修改 |
| --- | --- | --- | --- |
| `src/` | 无 | **修改 9 个文件**：`src/types.ts`、`src/KepuVideo.tsx`、`src/components/Theme.tsx`、`src/components/Transitions.tsx`、`src/components/fx.tsx`、`src/components/Backdrop.tsx`、`src/components/Captions.tsx`、`src/components/SceneTemplates.tsx`、`src/components/VideoScene.tsx` | **0 个** |
| `scripts/` | 无 | 无 | **0 个** |
| `workbench/`（含 Growth OS） | 无 | 无 | **0 个** |
| `episodes/` | 无 | **新增 1 个未跟踪文件**：`episodes/meta-muse-video-2-cinematic/script.json` | **0 个** |
| `docs/` | 无 | **新增 1 个未跟踪文件**：`docs/VIDEO_VISUAL_ENGINE_UPGRADE_PLAN.md`（及本报告） | **0 个** |
| `public/` | 无 | **新增 4 个未跟踪文件**：`public/episodes/meta-muse-video-2-cinematic/{SHA256SUMS.txt, images/hero-muse-lens.jpg, images/muse-billing-trap.png, images/muse-elo-price-compare.png}`（其余切片 MP3/words.json、4 条共 172MB 官方 MP4、`out/` 成片及 `bgm/sfx` 均已被 `.gitignore` 屏蔽） | **0 个** |

---

## 4. 功能依赖关系分析

1. **单元 A — 转场清晰度 Bug 修复（独立修复，待 diff 逐行核验后优先回流）**
   - 文件：`src/components/Transitions.tsx`
   - 作用：修复 `VibeSmoothComp` 在 `exiting` 静止帧残留 `blur(4.20px)` 的缺陷。
2. **单元 B — `tech_docu` 科技纪录片视觉引擎 MVP（强耦合核心组，暂缓回流）**
   - 文件：`src/types.ts`、`src/components/Theme.tsx`、`src/components/fx.tsx`、`src/components/Backdrop.tsx`、`src/components/Captions.tsx`、`src/components/SceneTemplates.tsx`、`src/components/VideoScene.tsx`、`src/KepuVideo.tsx`
   - 结论：8 个文件强耦合且继续留在视频分支优化画面占比、素材分辨率门禁、防裁切运镜与章节节奏，暂不回流 `main`。
3. **单元 C — 架构设计文档（独立文档）**
   - 文件：`docs/VIDEO_VISUAL_ENGINE_UPGRADE_PLAN.md`、`docs/GIT_PARALLEL_DEVELOPMENT_REVIEW.md`
4. **单元 D — 实验样片脚本与图片资产（隔离保留，不混入代码提交）**
   - 文件：`episodes/meta-muse-video-2-cinematic/script.json`、`public/episodes/meta-muse-video-2-cinematic/*`

---

## 5. 推荐分支与三 Worktree 协作模型

| Worktree 目录 | 分支 | 职责 |
| --- | --- | --- |
| `/Users/leohang/project/leo-studio` | `main` | 正式主线：工作台、Growth OS、生产发布，**不因视频验收切换分支** |
| `/Users/leohang/project/leo-studio-cinematic` | `feat/cinematic-visual-engine-v1` | 视频引擎独立研发线：持续迭代视觉布局与镜头语言 |
| `/Users/leohang/project/leo-studio-integration-video-blur` | `integration/video-blur-fix` | 临时集成验收区：仅 cherry-pick 已审定的清晰度修复并运行回归验证 |

---

## 6. 选择性合并方案（第一阶段：仅清晰度修复）

1. 先只读审查 `src/components/Transitions.tsx` 完整 diff，人工确认无外部依赖。
2. 仅暂存并提交 `src/components/Transitions.tsx`（严禁 `git add .`），生成原子 Commit。
3. 使用 `git worktree add /Users/leohang/project/leo-studio-integration-video-blur -b integration/video-blur-fix main` 建立独立集成 Worktree（主工作区保持在 `main` 不动）。
4. 在集成工作区 `git cherry-pick <Commit-SHA>`，核对 `git diff --name-only main...HEAD` 仅包含 `src/components/Transitions.tsx`，运行 TypeScript 检查与相关测试。
5. 暂不合入 `main`、不推送远端、不删除任何 Worktree，等待人工最终验收。

---

## 7. 风险清单

| 风险项 | 等级 | 说明与防控措施 |
| --- | --- | --- |
| 整包提交导致无法按功能回流 | 高 | 严禁 `git add .`，必须显式按文件路径暂存。 |
| 清晰度修复隐含跨文件依赖或改变转场观感 | 中 | 提交前逐行审查 `Transitions.tsx` diff，核对 `VibeSmoothComp` 及所有调用点。 |
| 实验大素材/样片图片误入库 | 中 | `episodes/meta-muse-video-2-cinematic/` 与 `public/episodes/meta-muse-video-2-cinematic/` 严禁进入代码提交。 |
| 未来多线并行修改 `src/` 共享组件冲突 | 中 | 后续回流统一经临时集成 Worktree 验收，合并前核验 `git diff --name-only main...HEAD` 排除 `workbench/`、`scripts/`、`data/`。 |

---

## 8. 后续操作命令（受控分阶段执行）

```bash
# 阶段三（需人工确认 diff 后执行）
cd /Users/leohang/project/leo-studio-cinematic
git add src/components/Transitions.tsx
git commit -m "fix(video): eliminate residual blur on static frames in VibeSmoothComp"

# 阶段四（不切换主工作区分支，新建独立集成 Worktree）
cd /Users/leohang/project/leo-studio
git worktree add \
  /Users/leohang/project/leo-studio-integration-video-blur \
  -b integration/video-blur-fix main

cd /Users/leohang/project/leo-studio-integration-video-blur
git cherry-pick <清晰度修复Commit-SHA>

# 阶段五（验收核查）
git diff --name-only main...HEAD
git status --short
git log --oneline -5
```
