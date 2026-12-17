# Git 工作区完整备份与哈希校验报告（`GIT_WORKSPACE_BACKUP_REPORT.md`）

生成时间：2026-12-17 14:40:04（严格只读源仓库，未修改/删除/覆盖任何源文件，未执行任何 Git 写操作）

## 1. 备份概览与校验结果

- **源 Git 仓库**：`/Users/USER/project/leo-studio`（分支 `feat/merge-docu-workbench`，HEAD `99c540a`）
- **外部独立备份目录**：`/tmp/leo-studio-backups/pre-growth-v2.1_20261217_144004`（完全位于 Git 仓库之外，不会被误提交）
- **备份覆盖范围**：全部 14 个已修改受跟踪文件 + 全部 8 个未跟踪项（递归展开 2 个目录共 25 个内部文件，含 14 个 `.gitignore` 忽略文件一并备份）
- **备份文件总数**：**45 个文件**
- **备份总大小**：**9,047,850 字节（约 8.63 MB）**
- **校验清单文件**：
  - `/tmp/leo-studio-backups/pre-growth-v2.1_20261217_144004/manifest.sha256`
  - `/tmp/leo-studio-backups/pre-growth-v2.1_20261217_144004/manifest.json`
- **逐项大小与 SHA-256 校验结果**：**45 / 45 全部通过（`mismatches = 0`）**

## 2. 逐文件备份清单与 SHA-256 校验明细（45 个文件）

### 2.1 已修改的受跟踪文件（14 个）

| # | 相对路径 | 大小 (Bytes) | SHA-256（前 16 位，完整值见 `manifest.sha256`） | 校验状态 |
|---|---|---:|---|---|
| 1 | `config/evolution_log.md` | 7,498 | `af0ff49ba1ae4ca7` | PASS |
| 2 | `config/mp/PROJECT_RULES.md` | 15,335 | `c7f75f5ffff94d4a` | PASS |
| 3 | `config/toutiao/PROJECT_RULES.md` | 13,718 | `f9e9a8c237d7819e` | PASS |
| 4 | `engines/knowledge-video/AGENTS.md` | 7,541 | `c374a3ace028b138` | PASS |
| 5 | `engines/knowledge-video/CLAUDE.md` | 7,541 | `c374a3ace028b138` | PASS |
| 6 | `engines/knowledge-video/docs/workflow.md` | 7,741 | `cf579b32934167c4` | PASS |
| 7 | `engines/knowledge-video/scripts/check-episode.ts` | 7,531 | `9f3a729de0b462d2` | PASS |
| 8 | `engines/knowledge-video/src/components/Documentary.tsx` | 6,990 | `826d9bc5e84d8872` | PASS |
| 9 | `engines/knowledge-video/src/episodes/002-braess-paradox/Stages.tsx` | 9,574 | `1582a32cdbe3f1ee` | PASS |
| 10 | `engines/knowledge-video/src/episodes/005-birthday-paradox/Stages.tsx` | 7,894 | `3118fcbea30072fe` | PASS |
| 11 | `episodes/workspace_meta.json` | 64,644 | `b3beb858f93aa8d7` | PASS |
| 12 | `inbox/handoff.md` | 14,847 | `e98dca78af890e5d` | PASS |
| 13 | `scripts/mp/pipeline.py` | 30,164 | `d35f731fea175c60` | PASS |
| 14 | `workbench/services/dashboard/brief.py` | 75,670 | `d18f4f5f6ee08b42` | PASS |

### 2.2 未跟踪单文件（6 个）

| # | 相对路径 | 大小 (Bytes) | SHA-256（前 16 位） | 校验状态 |
|---|---|---:|---|---|
| 15 | `inbox/x_post.txt` | 49 | `675a064d0f9e7d72` | PASS |
| 16 | `inbox/x_waterkk0720.txt` | 0 | `e3b0c44298fc1c14` | PASS |
| 17 | `inbox/如何用AI来10倍速学会任何技能.md` | 13,691 | `740f347e5e1d95dc` | PASS |
| 18 | `inbox/快速让公众号10万+的4个技巧.md` | 6,383 | `c4532ac9d5463168` | PASS |
| 19 | `public/x-scan/2026-12-17.md` | 34,447 | `52e671861d3e5510` | PASS |
| 20 | `scripts/cover/.recent_styles.json` | 104 | `61625a29f871444f` | PASS |

### 2.3 未跟踪目录 `public/episodes/freefall-skydive-alt/`（递归展开 18 个文件）

| # | 相对路径 | 大小 (Bytes) | `.gitignore` 状态 | 资产性质 | SHA-256（前 16 位） | 校验状态 |
|---|---|---:|---|---|---|---|
| 21 | `public/episodes/freefall-skydive-alt/images/freefall-01.jpg` | 107,977 | 未忽略 | 必要画面源图 | `36726ade8a338cc0` | PASS |
| 22 | `public/episodes/freefall-skydive-alt/images/freefall-02.jpg` | 93,808 | 未忽略 | 必要画面源图 | `39d1924af7accab7` | PASS |
| 23 | `public/episodes/freefall-skydive-alt/images/freefall-03.jpg` | 133,963 | 未忽略 | 必要画面源图 | `5119ad2bce3acfdd` | PASS |
| 24 | `public/episodes/freefall-skydive-alt/images/hero-macbook.jpg` | 2,210,131 | 未忽略 | 必要画面源图 | `a7d8980e4eea5419` | PASS |
| 25 | `public/episodes/freefall-skydive-alt/scene-1-video-hook.mp3` | 49,248 | 已忽略 | 可再生 TTS 缓存 | `f112b70664d48b4d` | PASS |
| 26 | `public/episodes/freefall-skydive-alt/scene-1-video-hook.words.json` | 2,591 | 已忽略 | 可再生时间戳缓存 | `63c24ccc61cf4a72` | PASS |
| 27 | `public/episodes/freefall-skydive-alt/scene-2-versus-cost.mp3` | 65,808 | 已忽略 | 可再生 TTS 缓存 | `5c404451441cd97a` | PASS |
| 28 | `public/episodes/freefall-skydive-alt/scene-2-versus-cost.words.json` | 2,997 | 已忽略 | 可再生时间戳缓存 | `a3166d0fe3f1f22a` | PASS |
| 29 | `public/episodes/freefall-skydive-alt/scene-3-media-safety.mp3` | 71,136 | 已忽略 | 可再生 TTS 缓存 | `a79feeac98488267` | PASS |
| 30 | `public/episodes/freefall-skydive-alt/scene-3-media-safety.words.json` | 3,678 | 已忽略 | 可再生时间戳缓存 | `92b7975ed46949f6` | PASS |
| 31 | `public/episodes/freefall-skydive-alt/scene-4-media-bounds.mp3` | 61,488 | 已忽略 | 可再生 TTS 缓存 | `305c184d50b1e240` | PASS |
| 32 | `public/episodes/freefall-skydive-alt/scene-4-media-bounds.words.json` | 2,886 | 已忽略 | 可再生时间戳缓存 | `b98da4188c549b39` | PASS |
| 33 | `public/episodes/freefall-skydive-alt/scene-5-outro.mp3` | 44,208 | 已忽略 | 可再生 TTS 缓存 | `6d351cc71a7e1be6` | PASS |
| 34 | `public/episodes/freefall-skydive-alt/scene-5-outro.words.json` | 2,038 | 已忽略 | 可再生时间戳缓存 | `b4a8322cdf4678fd` | PASS |
| 35 | `public/episodes/freefall-skydive-alt/videos/broll-01.mp4` | 2,693,304 | 已忽略 | 可再生 B-roll 视频 | `f835e4786a86f3e9` | PASS |
| 36 | `public/episodes/freefall-skydive-alt/videos/broll-02.mp4` | 712,764 | 已忽略 | 可再生 B-roll 视频 | `9aab944ea4ccef18` | PASS |
| 37 | `public/episodes/freefall-skydive-alt/videos/broll-03.mp4` | 805,927 | 已忽略 | 可再生 B-roll 视频 | `9b106a73e4e5b190` | PASS |
| 38 | `public/episodes/freefall-skydive-alt/videos/broll-04.mp4` | 714,597 | 已忽略 | 可再生 B-roll 视频 | `81f4d51a0d72d871` | PASS |

### 2.4 未跟踪目录 `toutiao_articles/ai-learning-trap-wharton-harvard/`（递归展开 7 个文件）

| # | 相对路径 | 大小 (Bytes) | `.gitignore` 状态 | 资产性质 | SHA-256（前 16 位） | 校验状态 |
|---|---|---:|---|---|---|---|
| 39 | `toutiao_articles/ai-learning-trap-wharton-harvard/article.json` | 1,546 | 未忽略 | 最终文章元数据 | `89b6ce4337378138` | PASS |
| 40 | `toutiao_articles/ai-learning-trap-wharton-harvard/article.md` | 7,877 | 未忽略 | 最终文章正文 | `9ddce0cfdf13ca50` | PASS |
| 41 | `toutiao_articles/ai-learning-trap-wharton-harvard/assets/01-wharton-vs-harvard-chart.png` | 159,060 | 未忽略 | 最终文章配图 | `01f2bf40e6fac498` | PASS |
| 42 | `toutiao_articles/ai-learning-trap-wharton-harvard/assets/02-three-step-loop.png` | 146,466 | 未忽略 | 最终文章配图 | `ffbb76af7524cae1` | PASS |
| 43 | `toutiao_articles/ai-learning-trap-wharton-harvard/assets/cover-bg.jpg` | 340,161 | 未忽略 | 最终封面底图 | `e26e4ae1a0d99628` | PASS |
| 44 | `toutiao_articles/ai-learning-trap-wharton-harvard/assets/cover.jpg` | 281,380 | 未忽略 | 最终成品封面 | `e9c8f8cc73d7a4ed` | PASS |
| 45 | `toutiao_articles/ai-learning-trap-wharton-harvard/sources.md` | 1,449 | 未忽略 | 引用来源清单 | `9531620dd81e1b75` | PASS |

## 3. 备份恢复验证说明

- 随时可在 `/tmp/leo-studio-backups/pre-growth-v2.1_20261217_144004` 下运行 `shasum -a 256 -c manifest.sha256` 复验全部 45 个文件完整性。
- **提示**：`/tmp` 在 macOS 重启后可能被系统清理；若需跨重启长期留存，建议在执行 Git 提交前将该目录手动复制一份至 `~/Desktop` 或其他持久化目录（本次受只读边界约束未访问未连接目录）。
