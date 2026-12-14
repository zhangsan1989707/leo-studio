# 新旗舰模型发布 SOP：16:9 横屏高燃解说卡点大赏（`new-model-showcase`）

> 固化日期：2026-12-14 · 标杆样片：`out/gpt-6-3-vibe-coding-showcase/`（92.00s / 1920x1080 / 30fps / -13.4 LUFS）
> 核心引擎：`scripts/render_vibe_coding_showcase.py` + `scripts/new_model_showcase_kit.py`
> 适用场景：OpenAI / Anthropic / Google / DeepSeek / xAI 等一线大模型发布后 **24–48 小时内**，抢发全网实测「Vibe Coding / 纯代码 / 多模态实机大赏」横屏爆款（B 站 / YouTube / 抖音横屏 / 微信视频号横屏通用）。

---

## 一、核心 6 条铁律

1. **规格与画幅铁律**：统一 **1920x1080（16:9 横屏）**、**30 fps**、**H.264 High CRF 16**、成片严格 **大于 60 秒（推荐 80–95 秒）**、音频集成响度 **-14.0 ± 0.8 LUFS**。
2. **开头 15–18 秒必须有强引导配音导言（绝不纯哑剧堆素材）**：
   - 第 0 秒起用充满张力的男声解说（默认 `zh-CN-YunjianNeural`）直接回答观众三个问题：**眼前是什么奇观 → 为什么离谱（0 视频模型 / 纯代码 / 刚发布） → 接下来 1 分钟你会看到什么**。
   - 导言期间画面必须与解说词逐句对齐（念到 F1 切 F1、念到古建切古建），并在导言最后 1.5 秒踩着配乐静默呼吸位引爆主副歌 Drop。
3. **音乐连续不断档 + 毫秒级实测落拍**：
   - 严禁使用机械 MIDI 合成音效，必须使用高完成度、免版权或授权清晰的热门燃曲（首选 NCS 热门曲库，如 `Egzod & Maestro Chives - Royalty [NCS Release]`）。
   - 必须通过 `new_model_showcase_kit.py analyze-bgm` 实测低频能量曲线与 **Drop 重鼓毫秒相位**（`musicStartSec`），整条成片截取一段 **连续不断档** 的原曲区间，严禁生硬跳切。
4. **人声侧链闪避 + 留白卡点呼吸感**：
   - 配音开口时，BGM 通过 FFmpeg `sidechaincompress` 平滑避让 7–9 dB 保证人声清晰；
   - **关键爆发点（首次 Drop 前 2.5 秒、高潮极速闪切、终章 8 秒 12 镜头快闪）严禁说话**，让音乐 100% 回弹，把卡点爽感留给画面与鼓点。
5. **零重叠电影级视觉排版**：
   - 作品序号徽章 + 标题与作者卡片固定在 **左上角**；
   - 右上角仅放极简系列水印（从 `edit_plan.json` 的 `watermark` 读取）；
   - 右下角放由真实音频 FFT 实时驱动的 24 段频谱律动条；
   - **底部居中专留给解说字幕条**（宽度锁定在 1120px 内，与右下角频谱零碰撞）。
6. **100% 真实 X.com 实机素材 + 完整作者署名**：
   - 严禁编造案例或拼贴老模型视频；每条素材均经 `ego-lite` 只读采集自 X.com 公开推文，片内标注 `@作者` 与核心亮点，发布信息包附全部原帖链接与配乐版权声明。

---

## 二、标准 5 幕结构蓝图（以 120 BPM / 92 秒为例）

| 幕次 | 时间区间 | 对应音乐状态 | 画面与剪辑节奏 | 解说策略 |
| :--- | :--- | :--- | :--- | :--- |
| **序幕 · 强钩子导言** | `00:00–00:18` | 低鼓蓄力 → 17s 静默呼吸 | 6–8 个全片最炸预览镜头，2–3s 切镜 + 中央冲击大字 | 4 句连贯导言：抛反差 → 亮新模型 → 剧透名场面 → 戴好耳机倒计时 |
| **第一幕 · 奇观开闸** | `00:18–00:28` | **Drop 1 爆发** | 4 个最高热官方/历史/世界重建大片（各 2.5s） | 前 2.5s 纯音乐炸场，后 2 句点破播放量与耗时 |
| **转场呼吸位 1** | `00:28–00:30` | 原曲 2s 低音抽离 | 黑边电影转场字卡 | 1 句极短反转（≤10 字，1.7s 内说完） |
| **第二幕 · 游戏与工程** | `00:30–00:40` | **Drop 1B 回归** | 4 个交互游戏 / 3D 机械 / 工程实机（各 2.5s） | 2 句点破「零虚幻引擎 / 联机 / 机械组装」 |
| **转场呼吸位 2** | `00:40–00:42` | 原曲 2s 死寂呼吸 | 珊瑚红高能预警字卡 + 上升 Whoosh | 1 句极短预警（≤11 字，1.8s 内说完） |
| **第三幕 · 24s 大高潮** | `00:42–01:06` | **全曲最高能 Mega-Drop** | 8 个最炸视觉大片（2.5–3s）+ 尾段 5×0.5s 极速闪切 | 4 句精炼解说穿插留白；最后 2.5s 极速闪切纯音乐不说话 |
| **第四幕 · 诗意桥段** | `01:06–01:18` | 抒情弦乐慢桥段 | 加宽上下电影黑边，2 个最具美学/情怀长镜头（4–6s） | 语速放缓至 `+14%`，2 句走心收束拉高格调 |
| **终章 · 快闪与落版** | `01:18–01:32` | **二段鼓点回归 → 渐弱收尾** | 8s 纯音乐 12 镜头（1s+0.5s）返场快闪 + 6s 终极金句落版 | 78–86s 零解说纯炸场；86–91s 1 句终极总结 + 评论区提问 |

> 换用其他 BPM 曲目时，只需先跑 `analyze-bgm` 找到「低鼓蓄力段 → Drop 1 → 呼吸位 → Mega-Drop → 桥段 → 二段回归」的真实毫秒相位，把每段时长改为对应拍数的整数倍（如 128 BPM 每拍 0.46875s、每 4 拍 1.875s），并在 `edit_plan.json` 中更新 `bpm` 与 `musicStartSec` 即可。

---

## 三、端到端 6 步生产命令手册

假设新模型 slug 为 `<slug>`（例如 `claude-5-5-vibe-coding-showcase`），模型名为 `<MODEL>`。

### Step 1：用 `ego-lite` 只读刷 X.com 采集高热实机推文

规则：新建独立 TaskSpace，**严格只读**（绝不点赞、转发、回复、关注、私信），采集完毕立即 `task.finish({ keep: [] })` 关闭任务空间。

```bash
ego-browser nodejs <<'EOF'
const task = await createTaskSpace("<slug>-x-scan");
const page = task.page("p1");
const queries = [
  '"<MODEL>" vibe coding filter:videos',
  '"<MODEL>" min_faves:300 filter:videos',
  '"<MODEL>" 纯代码 OR 3D OR game filter:videos',
  '"<MODEL>" three.js OR blender OR shader filter:videos'
];
const results = [];
const seen = new Set();
for (const q of queries) {
  await page.goto("https://x.com/search?q=" + encodeURIComponent(q) + "&src=typed_query&f=top", { waitUntil: "domcontentloaded" });
  await new Promise(r => setTimeout(r, 4200));
  for (let s = 0; s < 5; s++) {
    const batch = await page.evaluate(() => Array.from(document.querySelectorAll('article[data-testid="tweet"]')).map(art => {
      const a = Array.from(art.querySelectorAll('a[href*="/status/"]')).find(x => /\/status\/\d+$/.test(x.getAttribute('href') || ''));
      const href = a ? 'https://x.com' + a.getAttribute('href') : null;
      const text = (art.querySelector('[data-testid="tweetText"]')?.innerText || '').replace(/\s+/g, ' ').trim();
      const user = (art.querySelector('[data-testid="User-Name"]')?.innerText || '').replace(/\s+/g, ' ').trim();
      const hasVideo = !!art.querySelector('video, [data-testid="videoPlayer"], [data-testid="videoComponent"]');
      const like = art.querySelector('[data-testid="like"]')?.getAttribute('aria-label') || '';
      const views = art.querySelector('a[href*="/analytics"]')?.getAttribute('aria-label') || '';
      return { href, user, text, hasVideo, metrics: { like, views } };
    }));
    for (const it of batch) if (it.href && !seen.has(it.href)) { seen.add(it.href); results.push(it); }
    await page.evaluate(() => window.scrollBy(0, 1400));
    await new Promise(r => setTimeout(r, 1600));
  }
}
const fs = await import("node:fs/promises");
await fs.mkdir("/Users/USER/project/kepu-video/episodes/<slug>", { recursive: true });
await fs.writeFile("/Users/USER/project/kepu-video/episodes/<slug>/x_raw.json", JSON.stringify(results, null, 2));
console.log("COLLECTED:", results.length);
EOF
```

采集完成后立刻关闭空间：

```bash
ego-browser nodejs -e 'const t = await useTaskSpace("<slug>-x-scan"); await t.finish({ keep: [] });'
```

### Step 2：解析横屏高清视频流并筛选 16–18 段精选素材

```bash
/opt/homebrew/bin/python3.13 scripts/new_model_showcase_kit.py parse-metas \
  episodes/<slug>/x_raw.json \
  --out episodes/<slug>/x_metas.json \
  --top 45 --min-aspect 1.35
```

从输出列表中挑出 16–18 个题材差异化最强（官方大片 + 历史/建筑 + 游戏 + 工程/物理 + Shader/特效 + 诗意长镜头）的条目，整理为 `episodes/<slug>/picks.json`（每项包含 `code`, `fast_hd_mp4`, `ss`, `dur`, `title`, `author`, `url`），随后执行 4 并发流直拷下载 + 视觉丰富度扫描：

```bash
/opt/homebrew/bin/python3.13 scripts/new_model_showcase_kit.py download \
  episodes/<slug>/picks.json \
  --raw-dir public/episodes/<slug>/raw \
  --workers 4
```

> 若某条素材扫描出现 `[LOW-VISUAL! RESLICE]`（例如官方发布片前 40 秒是纯白字片头），立刻调整该条 `ss` 到中后段高能画面重新截取，绝不让空白字页进主镜头。

### Step 3：选曲并实测精确 BPM 与 Drop 毫秒相位

复用已落盘的 NCS 热门曲，或用 `yt-dlp` 下载新 NCS 热门曲，再跑波形分析：

```bash
/opt/homebrew/bin/python3.13 scripts/new_model_showcase_kit.py analyze-bgm \
  public/episodes/gpt-6-3-vibe-coding-showcase/audio/royalty_ncs.wav
```

记录精确的 `Drop 1` 毫秒相位（如 `72.066s`），向前倒推 18.00 秒作为 `musicStartSec`（如 `54.066`），确保成片第 18.00 秒与真实鼓点误差为 0 帧。

### Step 4：编写配音脚本并跑零重叠校验

编写 `episodes/<slug>/vo_spec.json`（格式：`{ "voice": "zh-CN-YunjianNeural", "cues": [{ "id", "start", "maxDur", "subtitle", "tts", "rate" }] }`），运行并发合成与零重叠校验：

```bash
/opt/homebrew/bin/python3.13 scripts/new_model_showcase_kit.py synth-vo \
  episodes/<slug>/vo_spec.json \
  --out-dir public/episodes/<slug>/vo
```

> 必须跑到 `ZERO_OVERLAP_AND_FIT = True`（退出码 0）方可进入渲染。中英文读音注意在 `tts` 字段做同音写法（如 `GPT-6.3` 写 `GPT六点三`，`一行行` 自动纠音为 `一航航`），`subtitle` 保持原文规范显示。

### Step 5：编写 `edit_plan.json` 并一键渲染

复制参考模板 `episodes/gpt-6-3-vibe-coding-showcase/edit_plan.json` 到 `episodes/<slug>/edit_plan.json`，更新顶层 `slug`、`title`、`watermark`、`cover`（`pill` / `line1` / `line2` / `sub` / `heroClips`）、`musicWav`、`musicStartSec`、`bpm`、`voCuesFile`、`rawDir` 与 5 幕 `segments`，执行渲染：

```bash
/opt/homebrew/bin/python3.13 scripts/render_vibe_coding_showcase.py episodes/<slug>/edit_plan.json
```

### Step 6：强制交付质检与发布信息归档

1. **音视频技术核验**：
   ```bash
   ffprobe -v quiet -print_format json -show_format -show_streams out/<slug>/<slug>_16x9_final.mp4
   ffmpeg -i out/<slug>/<slug>_16x9_final.mp4 -af ebur128 -f null - 2>&1 | tail -n 10
   ```
   确认：`1920x1080` / `30fps` / 时长 `> 60s` / 响度 `-14.0 ± 0.8 LUFS`。
2. **视觉目检**：打开 `out/<slug>/<slug>_qc_sheet.jpg` 与 `out/<slug>/<slug>_cover_16x9.jpg`，逐一确认：
   - 无黑屏或空白加载帧；
   - 底部解说字幕与右下角频谱条零碰撞；
   - 左上角作品信息卡与画面主体无遮挡；
   - 封面大字无裁切、无缺字方块、背景高对比。
3. **发布信息包**：生成 `out/<slug>/publish_info.txt`，包含主标题、视频号 6–16 字短标题、完整章节时间戳、5 个垂直标签、置顶首评问题、配乐版权声明与全部实机素材 `@作者` 原帖链接。

---

## 四、踩坑避坑清单（GPT-6.3 首期实战沉淀）

1. **未登录 `yt-dlp` 抓 X.com 会 403**：不要直接用 `yt-dlp` 抓 X 链接，必须先走 `ego-lite` 刷推文链接，再走 `api.fxtwitter.com` 提取直接 `video.twimg.com` MP4 变体。
2. **切忌高并发拉取 4K 原流**：X CDN 单连接经代理限速约 150–250 KB/s，12 并发下载 4K 流会互抢带宽导致全部超时且缺少 `moov` 原子损坏。必须锁死 **`--workers 4`** + **`1280px+ 且码率 <= 3.5 Mbps` 流直拷（`-c copy -an`）** + 仅截取所需 **9–11 秒**，单条约 15–20 秒 100% 稳定落盘。
3. **严防官方片头空白页混入**：官方发布片前几十秒常为纯文字片头，必须依赖 `download` 内置的每秒视觉丰富度评分自动筛选真实画面高光段。
4. **解说语速与呼吸位控制**：`YunjianNeural` 在 `+18%~+20%` 语速下约 4.5–5 字/秒；2 秒转场呼吸位解说绝不超过 11 字，避免拖进下一幕 Drop。
5. **长字幕防撞频谱条**：渲染器已强制将底部字幕最大宽度压在 1120px 以内（`x ∈ [400, 1520]`），彻底避开右侧 `x = 1568` 起点的 FFT 频谱柱。

---

## 五、标准交付物清单（`out/<slug>/`）

- `<slug>_16x9_final.mp4`（1920x1080 / 30fps / >60s / -14 LUFS 终版成片）
- `<slug>_cover_16x9.jpg`（1920x1080 16:9 高对比横屏封面）
- `<slug>_qc_sheet.jpg`（8 节点关键帧视觉质检表）
- `publish_info.txt`（标题、短标题、章节、标签、首评、音乐版权与全部原作者链接）
