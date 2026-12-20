# leo-studio 项目规范（AGENTS.md）

> 面向人类开发者与 AI 协作者的总入口手册。保持精简常驻，领域细则按下方「任务路由表」按需查阅。
> 最后更新：2026-12-15

## 1. 项目定位与产线全景

`leo-studio` 是**多平台自媒体内容自动化工作台**（短视频 + 图文 + 桌面创作台 + MCP 接入），统一管理四条平等内容产线与共享基础设施：

| 产线 / 模块 | 定位与产物 | 源数据位置 | 权威规则文档 |
| :--- | :--- | :--- | :--- |
| **原创短视频（Remotion / Commercial）** | 抖音（`AI风向标`）与微信视频号 9:16 竖屏成片（1080×1920 / 30fps / H.264 CRF18 / -16 LUFS）、多比例封面与发布文案 | `episodes/<slug>/script.json` | `docs/CONTENT_PLAYBOOK.md`、`STYLE_GUIDE.md`、`src/types.ts` |
| **海外科普复刻（y2d）** | 16:9 海外科普长视频整片中文配音复刻与四尺寸封面打包 | `episodes/<ep>/dub_script.json` | `config/y2d/PROJECT_RULES.md` |
| **微信公众号图文（mp）** | 公众号极简风 HTML、2.35:1 + 1:1 安全区双封面与草稿箱幂等推送 | `articles/<slug>/article.json` + `article.md` | `config/mp/PROJECT_RULES.md` |
| **今日头条图文（toutiao）** | 独立头条号（Leohang）非同质化图文导出与草稿回填 | `toutiao_articles/<slug>/` | `config/toutiao/PROJECT_RULES.md` |
| **横屏知识纪录片（docu）** | 16:9 暗调纪录片知识短视频（7 套风格包、代码统计模拟 + Vitest 数值测试、**强制中文配音 `zh-CN-YunxiNeural` + 帧级拟音 + 默认 BGM《和乐府 - 千年之后》三轨成片**、3:4 + 4:3 双封面与双平台发布包） | `engines/knowledge-video/episodes/<编号>-<短名>/` | `engines/knowledge-video/AGENTS.md`、`docs/workflow.md` |
| **创作工作台（Workbench）& MCP** | `:4180` 本地 Web 工作台 + DeepSeek Harness MCP 服务端（`scripts/mcp_server.py`） | `workbench/`、`scripts/mcp_server.py` | 见 §5、§6 |

## 2. 按任务路由表（按需查阅，勿凭记忆猜测）

- **短视频选题 / 口播 / 双平台运营 / 封面路由 / BGM 分轨**：读 `docs/CONTENT_PLAYBOOK.md`
- **视频包装风格登记（在用/停用）与抖音开头/视频号科普标准**：读 `STYLE_GUIDE.md`
- **20 款多风格封面引擎（`S01`–`S20`）与三比例出图**：读 `scripts/cover/COVER_SPEC.md`
- **分镜数据协议与 22 种 `SceneType` / 6 套 `ThemeId` 唯一真相源**：直接读 `src/types.ts`（`Theme` 色值定义于 `src/components/Theme.tsx`）
- **热点雷达选题技能**：读 `.agents/skills/topic-scout/SKILL.md`
- **视频号原创视觉散文 / 星轨几何诗 / 科学图谱等专项 SOP**：按需查 `docs/wechat-cinematic-essay-style-sop.md`、`docs/geo-poetry-style-sop.md`、`docs/wechat-original-science-atlas-sop.md`、`docs/suoul-visual-essay-sop.md`
- **y2d / mp / toutiao 产线规则**：分别读 `config/y2d/PROJECT_RULES.md`、`config/mp/PROJECT_RULES.md`、`config/toutiao/PROJECT_RULES.md`
- **公众号 / 头条默认人性化写作策略与质检**：写稿前默认读取 `config/writing_strategy.json`，写完自动经 `scripts/core/writing_audit.py`（已接入 `mp check` 与 `toutiao/export.py`）校验，无需每次手动提醒「去 AI 味」

## 3. 技术栈与运行环境

- **Node.js ≥ 20**（Remotion 4.x / React 18 / TypeScript 5.6）
- **Python 3.13（强制锁定 `/opt/homebrew/bin/python3.13`）**：依赖见 `requirements.txt`（`edge-tts` / `numpy` / `scipy` / `soundfile` / `Pillow` 等）
- **系统工具**：`ffmpeg` / `ffprobe`（`brew install ffmpeg`）、Google Chrome（Remotion 渲染依赖）
- 初始化：`npm install && /opt/homebrew/bin/python3.13 -m pip install -r requirements.txt`

## 4. 目录结构与版本控制边界

**核心原则：源数据（`script.json` / `dub_script.json` / `article.md` / 源码 / 配置 / 文档）入库；一切可再生成产物、大体积音视频素材与凭据严禁入库（完整规则见 `.gitignore`）。**

| 路径 | 职责 | 纳入 Git |
| :--- | :--- | :---: |
| `src/` / `scripts/` / `workbench/`（不含 `dist/` 与 `.run/`） | Remotion 源码、Python 流水线、工作台前后端 | ✅ |
| `episodes/<slug>/script.json` 或 `dub_script.json` | 原创 / y2d 分镜源数据 | ✅ |
| `articles/<slug>/`（不含 `.mp4`） / `toutiao_articles/` | 公众号与头条号图文源数据与素材 | ✅ |
| `config/`（不含 `.env`、`cookies.txt`、`douyin_ref_cookie.json`） | 各产线规则与公共配置 | ✅ |
| `docs/` / `.agents/skills/` / `schema/` / `public/brand/` | SOP 文档、Agent 技能、Schema、品牌 Logo | ✅ |
| `out/` / `.cache/` / `workbench/dist/` / `workbench/.run/` | 成片、封面、发布文案、HTML 产物与运行日志 | ❌ |
| `episodes/*/timeline.json` / `episodes/.trends_cache.json` / `episodes/.aihot_cache/` | 流水线推导时间轴与热点缓存 | ❌ |
| `public/episodes/`（音视频与 `.words.json`） / `public/bgm/` / `public/sfx/` / `public/douyin_bgm/` / `public/shared/` | 可再生成音视频、BGM/SFX 曲库与大体积素材 | ❌ |

BGM 与 SFX 缺失时流水线自动回退生成，也可手动重建：`/opt/homebrew/bin/python3.13 scripts/bgm_library.py`、`/opt/homebrew/bin/python3.13 scripts/audio_synth.py sfx public/sfx`。

## 5. 常用命令速查

```bash
# ── 原创短视频（Remotion / Commercial）──
npm run studio                                                                # Remotion 浏览器预览
npm run validate                                                              # 分镜全量预检
npm run typecheck                                                             # TypeScript 类型检查
npm run pipeline -- scout --track ai --limit 15                               # 热点雷达抓取
npm run pipeline -- broll episodes/<slug>/script.json --count 4               # 拉取 4 段 1080×1920 实拍 B-roll
npm run pipeline -- render episodes/<slug>/script.json --commercial           # 商业级动态 B-roll 渲染（仅限 4 类分镜）
npm run pipeline -- render episodes/<slug>/script.json                        # 标准 Remotion 渲染（全 22 类分镜）
npm run pipeline -- batch-render                                              # 批量增量渲染（加 --force 全量重渲）
npm run pipeline -- swap-bgm out/<slug>/<slug>_final.mp4 cyber_drive --volume 0.20  # 2 秒无损换纯音乐 BGM
npm run pipeline -- publish-info episodes/<slug>/script.json                  # 重建双平台发布文案
npm run qc -- out/<slug>/<slug>_final.mp4                                     # 视觉质检（盲审用 npm run qc:blind）
npm run hook3d -- ...                                                         # 3D 开场钩子渲染
/opt/homebrew/bin/python3.13 scripts/douyin_bgm_indexer.py                    # 重建抖音 BGM BPM/人声索引

# ── 海外复刻（y2d）──
/opt/homebrew/bin/python3.13 scripts/y2d/pipeline.py check --script episodes/<ep>/dub_script.json
/opt/homebrew/bin/python3.13 scripts/y2d/pipeline.py run --script episodes/<ep>/dub_script.json --clean-temp

# ── 公众号（mp）与头条号（toutiao）──
npm run mp -- schedule                                                        # 14 天排期与单日防撞车看板
npm run mp -- check <slug>                                                    # 合规与防撞车质检
npm run mp -- cover <slug> && npm run mp -- build <slug>                      # 双封面 + 微信合规 HTML
npm run mp -- push <slug> --dry-run                                           # 预演推送草稿箱（正式去掉 --dry-run）
npm run toutiao:export -- ...                                                 # 头条号图文导出
npm run toutiao:fill -- ...                                                   # 头条号草稿回填

# ── 工作台、MCP、数据同步与清理 ──
npm run workbench:start / workbench:restart / workbench:status / workbench:test
npm run mcp                                                                   # MCP stdio 服务端自测
npm run dashboard:sync                                                        # 同步数据看板
npm run clean:artifacts                                                       # 清理多余构建产物
```

## 6. DeepSeek Harness MCP 接入约定

- **服务端**：`scripts/mcp_server.py`（stdio JSON-RPC），直接复用 `workbench.services.*` 与 `scripts/core/*`，**不复制业务逻辑、不要求 :4180 工作台运行**。
- **DSH 侧 Bundle**：位于仓库外 `~/dsh-bundles/kepu-mcp/`（避免被 `git clean` / `clean:artifacts` 误删），link 安装至 `~/.dsh/profiles/desktop`。
- **13 个工具**：`kepu_list_episodes` / `kepu_get_episode` / `kepu_validate` / `kepu_audit` / `kepu_publish_info` / `kepu_dashboard` / `kepu_trends` / `kepu_create_episode` / `kepu_save_script` / `kepu_fetch_broll` / `kepu_render` / `kepu_task_status` / `kepu_list_tasks`。
- **已知限制**：任务表为 MCP 内存态（重启后查不到历史，日志仍在 `workbench/.run/mcp-tasks/`）；抖音发布因 24h 扫码授权未暴露；`y2d` / `mp` / `toutiao` 暂未覆盖。
- **历史兼容命名**：`KepuVideo`、`kepu-bridge`、`mcp__kepu__*` 沿用旧前缀以兼容外部 DSH bundle，勿随意重命名。

## 7. 全局工程与防呆硬红线（改代码与生产必遵）

1. **Python 解释器锁定**：新增 npm 脚本、Shell 脚本或定时任务必须显式调用 `/opt/homebrew/bin/python3.13`，禁止依赖系统默认 `python3`（防 `No module named 'edge_tts'` 漂移）。
2. **数据契约与多音字纠音**：
   - `theme` 仅限 6 个内置枚举：`dark_yellow` / `apple` / `claude` / `financial` / `terminal` / `dark_psych`（见 `src/types.ts`、`validator.py`、`mcp_server.py`）。
   - `script.slug` 必须与所在目录名一致（MCP 硬拦截）；`audioFile` / `durationInFrames` / `startFrame` / `words` 由流水线自动生成，不要手写；`at` 关键词必须能在 `narration` 中匹配。
   - 中文多音字由 `scripts/pipeline.py` 内置 `POLYPHONE_TTS_MAP` 自动处理并还原字幕；单片/单镜特例用 `ttsOverrides: { "原词": "同音等长词" }`。
   - Python 调用 `pipeline.write_douyin_publish_info(ep_data, ep_out_dir)` 时，`ep_out_dir` 必须传 `pathlib.Path`（传 `str` 会 `TypeError`）。
3. **双渲染器兼容边界**：
   - `render --commercial` **只放行 `video` / `media` / `collage` / `outro` 四类分镜**（MCP 硬拦截；用其他分镜会导致空白卡片）；需要 `diagram` / `code` / `psych` / `curve` 等其余 18 类分镜时走标准 Remotion 渲染。
   - `essay` / `partial` 型脚本渲染需显式传 `force`（MCP 硬拦截）。
   - Remotion 并发统一 `--concurrency=3 --timeout=120000`，入库图片用 `sips -Z 1280` 压至 `≤1280px`（WebP 伪装 `.jpg` 报 Error 13 时改用 Pillow `convert('RGB')` 转真 JPEG）。
4. **视觉与人物防呆**：
   - 人物/金句剧集**严禁用他人照片做兜底占位**；人像容器统一 `objectPosition: 'center 20%'` 防切头顶。
   - `collage` 金句/清单类剧集严格 **每镜 2 卡**（严禁单镜塞 3–4 句长文导致手机端字小看不清）。
   - 突发新闻/人物事件严禁盲用 Wikimedia 泛搜视频；凡调用 `broll_fetcher.py`，渲染前必须对每段 `broll-*.mp4` 抽检前/中/后 3 帧防黑屏与跑题。
5. **抖音发布与归档红线**：
   - 所有 `#标签`（含最后一个）末尾**必须保留一个半角空格**（`"".join(f"#{t} " for t in tags)`，严禁 `.strip()`），否则抖音发布页/CLI 无法触发末位话题。
   - `douyin-open-cli`（`~/.local/bin/douyin-open-cli`）仅支持个人号且授权 24h 过期；自定义封面须先 `video upload-image --file <path> --yes` 拿 `image_id` 再传 `custom_cover_image_url`；写操作须确认后再 `--yes`，遇超时或 `WRITE_OUTCOME_UNKNOWN` 严禁自动重试。
   - 重制已归档至 `out/已发布/<slug>-已发布/` 的剧集时，必须同步覆盖 `out/<slug>/` 与归档目录两处的 `*_final.mp4`、`cover.png`、同名兼容版 `*_cover.jpeg`、`qc_contact_sheet.jpg` 及 `douyin_publish_info.txt`。
6. **图文默认写作策略（Human Writing 轻量策略层）**：
   - 凡撰写微信公众号（`articles/`，默认 `writingProfile: "wechat_deep_v1"`）或今日头条（`toutiao_articles/`，默认 `writingProfile: "toutiao_news_v1"`）文章，默认按 `config/writing_strategy.json` 对应平台人格成稿，并在 `article.json` 中记录 `writingProfile`。
   - **以真实阅读质量为核心**：严禁为了迎合不可靠的 AI 检测率而刻意制造语病或牺牲事实准确性；严禁为了增加真人感编造个人经历、采访或内部人士对话（确为一手实测/采访须在 `article.json` 标记 `"firstHandVerified": true`）。
   - 关闭 `config/writing_strategy.json` 的 `enabled` 总开关可一键回退原有质检逻辑；单篇跨平台审查命令：`/opt/homebrew/bin/python3.13 scripts/core/writing_audit.py <article_dir> --platform both`。

## 8. 扩展指南与新增剧集速览

- **新增一期短爆款**：按 `docs/CONTENT_PLAYBOOK.md` 选题去重 → 在 `episodes/<slug>/` 建 `script.json`（可参考 `episodes/browser-use-ai-web/script.json`）→ `npm run validate` → 按渲染器选择拉取 `broll` → 渲染并抽帧验片 → 按 `out/<slug>/douyin_publish_info.txt` 发布。
- **新分镜模板**：`src/types.ts` 扩 `SceneType` 与 `SceneVisual` → `src/components/SceneTemplates.tsx` 补 `switch` 分支 → 复用 `src/components/fx.tsx` 动效原语。
- **新 BGM / 新主题**：BGM 改 `scripts/bgm_library.py` 的 `TRACKS` 并重跑；主题统一改 `src/components/Theme.tsx` 的 `THEMES`（同步更新 `src/types.ts`、`validator.py`、`mcp_server.py`），严禁在组件内硬编码色值。

## 9. Git 协作规范与已知技术债

- **Git**：采用 Conventional Commits（`feat:` / `fix:` / `chore:` / `docs:` / `refactor:`）；源数据与渲染代码分开提交；提交前确认 `git status` 无 §4 中 ❌ 路径产物或凭据混入。
- **待解技术债**：离线 TTS 回退目前依赖 macOS `say -v Tingting`，非 Mac 环境不可用（后续可引入 Piper / `pyttsx3`）。
