# PROJECT_RULES.md — youtube2douyin 生产规范与架构指南

本项目用于半自动化生产发布在**抖音、微信视频号与 B 站**的中文科普视频，当前包含两条生产管线：
1. **主力管线（16:9 海外科普长视频整片中文复刻 + 多平台打包）**：`src/pipeline.py` 串联 `douyin_compliance.py` → `dub_full_video.py` → `package_full_zh.py`，数据驱动输出 1080p 成片、四尺寸封面与全平台发布文案包。
2. **早期管线（9:16 竖屏纸片人/火柴人短视频）**：`render_video.py` / `render_explainer.py` / `localize_video.py`（依赖见 `requirements-legacy.txt`）。

---

## 1. 主力管线工作流（16:9 整片复刻与全平台打包）

所有项目级参数集中于 `config/settings.json`（支持环境变量 `VOICESTUDIO_BASE_URL`、`VOICESTUDIO_VOICE`、`Y2D_BGM_PATH`、`Y2D_FONT_PATH` 覆盖）。

### 1.1 标准执行命令

```bash
# 1. 合规红线与标题字数质检
python3 src/pipeline.py check --script scripts_json/<ep>.json

# 2. 一键全流程（合规拦截 -> VoiceStudio 配音与 1080p 主片 -> 四尺寸封面/Cold Open/BGM 母带 -> 发布文案终检）
python3 src/pipeline.py run --script scripts_json/<ep>.json --clean-temp

# 3. 仅重出四尺寸封面或发布文案（不重跑音视频）
python3 src/pipeline.py package --script scripts_json/<ep>.json --covers-only
python3 src/pipeline.py package --script scripts_json/<ep>.json --publish-only
```

### 1.2 音视频母带与编码规范

- **避免二次有损重编码**：`dub_full_video.py` 统一输出 `1920×1080 @30fps yuv420p` 标准主片，`package_full_zh.py` 拼接 Cold Open + 主片 + Outro 时优先使用 `-c:v copy` 无损拼接。
- **单次响度标准化**：`dub_full_video.py` 阶段分批混音（默认每批 35 段，避免超长视频 `amix` 句柄瓶颈）并保留无损干声；仅在 `package_full_zh.py` 混入侧链闪避 BGM 输出 `_final.mp4` 时执行一次 `-16 LUFS / TP -1.5 / LRA 11` 母带标准化。
- **Cold Open / Outro 动效**：默认启用 `zoompan` 轻微推镜（`--no-zoompan` 可关闭），提升前 3 秒留存。
- **四尺寸亮黄封面**：由 `scripts_json/<ep>.json` 的 `package.cover` 字段数据驱动，统一生成 9:16（抖音）、3:4（视频号）、16:9（B 站/微信群）、4:3（B 站）。

---

## 2. 本地中文配音集成（VoiceStudio / `voicestudio-zh`）

- 默认 OpenAI 兼容接口地址：`http://localhost:3900/v1`（配置于 `config/settings.json`，可通过 `VOICESTUDIO_BASE_URL` 覆盖）。
- **项目默认音色**：`40f46a34`（`中文科普旁白-1分20秒固定男声`，`kind=clone` 锁定参考音频，杜绝逐句音色漂移）。
- 常用调试命令：
  - `python3 src/tts_voicestudio.py health`
  - `python3 src/tts_voicestudio.py voices`

---

## 3. 中文字体与 BGM 管理

- **字体**：将免费商用中文字体（如 `SourceHanSansCN-Heavy.otf`、`SmileySans-Oblique.ttf`）放入 `assets/fonts/`，由 `src/common/typography.py` 自动优先加载，缺失时回退 macOS 系统字体。
- **BGM**：将常用背景音乐放入项目内 `assets/bgm/`，并在 `config/settings.json` 或脚本 `package.bgm` 中使用相对路径引用，避免硬编码外部仓库绝对路径。

---

## 4. 抖音 / 微信视频号审核风控与内容脱敏规范（必遵红线）

> 抖音 `[画面]` 机审会同时扫描 **视频原画、首帧大字、封面文字、烧录硬字幕（OCR）**，叠加语音转写（ASR）双重风控。**所有脚本、封面文案与发布文案均须通过 `src/douyin_compliance.py` 合规与字数质检，规则库托管于 `config/compliance_rules.json`。**

### 4.1 分级拦截机制

- **`block`（高危红线，默认阻断流水线）**：死亡/自毁、动物伤害/血腥、暴力/恐慌、涉政/涉宗教敏感词、禁用标签（`#作品由ai生成` 等），以及标题字数超限（抖音标题 `≤30` 字、视频号短标题 `6~16` 字）。
- **`warn`（风格提示，默认警告）**：夸张惊悚情绪词（如「毛骨悚然」「细思极恐」），可通过 `--strict-warn` 升格为强拦截。
- 如确需跳过阻断，必须显式传入 `--force`。

### 4.2 封面与发布红线

- 保留亮黄 `#FFE600` + 粗黑描边 + 红底黄边冲击条的高点击视觉结构，用**数字 + 反常识反差**制造吸引力，严禁出现红线词与英文。
- 抖音/视频号务必手动上传对应竖版封面（`9:16` / `3:4`），避免系统截取 16:9 首帧导致裁切变形。

---

## 5. 早期 9:16 竖屏纸片人短视频规范（Legacy）

- 画幅固定为 `1080×1920 @30fps`：顶部黑边 `0~320px`（≤12 字中文钩子标题）、中间舞台 `320~1540px`（`1080×1220`）、底部黑边 `1540~1920px`（偏上居中字幕，左右留白 ≥64px）。
- 若使用「いらすとや」插画素材，单条视频严格控制在 **20 个以内**（可用 `src/asset_utils.py check` 校验）。

---

## 6. 目录结构与版本控制规范

| 目录 / 文件 | 职责 | 存放内容 | 版本控制 |
| :--- | :--- | :--- | :--- |
| `src/common/` | 公共基础模块 | `config.py`（配置）、`typography.py`（字体/封面绘制）、`media.py`（FFmpeg/分批混音） | 纳入 |
| `src/` | 生产脚本 | `pipeline.py`、`dub_full_video.py`、`package_full_zh.py`、`douyin_compliance.py`、`tts_voicestudio.py` 等 | 纳入 |
| `src/archive/` | 历史脚本归档 | 早期单期 `upgrade_*_package.py` 脚本（已由 `package_full_zh.py` 替代） | 纳入 |
| `config/` | 配置与凭据 | `settings.json`、`compliance_rules.json`（纳入）；`cookies.txt`（**严禁提交**） | 配置纳入 / 凭据忽略 |
| `scripts_json/` | 分镜与打包配置 | `<ep>.json`（含 `segments` 与 `package` 字段） | 纳入 |
| `assets/fonts/` | 中文字体 | 免费商用中文字体 | 纳入 |
| `assets/bgm/` | 本地 BGM | 项目自持背景音乐 | 忽略，保留 `.gitkeep` |
| `assets/characters/` | 角色素材 | 透明底 PNG，按情绪分目录 | 纳入 |
| `input_audio/` | 配音中间产物 | `<ep>_dub.wav`、`<ep>_tts/seg_*.wav` | 忽略，保留 `.gitkeep` |
| `output/<ep>/` | 最终交付物 | 成片、四尺寸封面、字幕、发布文案、质检截图 | 忽略，保留 `.gitkeep` |
| `downloads/` | 原始下载素材 | yt-dlp 原视频、字幕、封面候选图 | 忽略，保留 `.gitkeep` |
| `requirements.txt` | 核心依赖 | 主力流水线精简依赖（早期依赖见 `requirements-legacy.txt`） | 纳入 |

**归位约定：**
1. yt-dlp Cookie 必须存放在 `config/cookies.txt`，禁止放入根目录或提交至 Git。
2. 新作品统一在 `scripts_json/<ep>.json` 中配置 `package` 字段并调用 `src/pipeline.py`，禁止再复制新建 `upgrade_*_package.py`。
3. 交付完成后可运行 `python3 src/pipeline.py clean --ep <ep>` 清理 `_dry.mp4` 及可重算的中间 WAV 释放磁盘空间。
