# 视频号科普片《为什么打哈欠会传染》生产笔记

- 分支：`exp/yawning-contagion`（从 `exp/viral-v2` 切出）
- 主线脚本：`episodes/yawning-contagion/script.json`
- 主线成片：`out/yawning-contagion/yawning-contagion_final.mp4`（1080×1920，30fps，45.33s / 1360 帧，`-16 LUFS`）
- 最终成片：`out/yawning-contagion/yawning-contagion_vibemotion.mp4`（1080×1920，30fps，45.40s / 1360 帧，14.52 MB）
- 封面图：`out/yawning-contagion/yawning-contagion_cover.jpeg`

## 一、每镜时长来源（`episodes/yawning-contagion/timeline.json`）

| 镜头 | 生产路径 | `startFrame` | `durationInFrames` | 时长（秒） | 对应目录 |
| :--- | :--- | ---: | ---: | ---: | :--- |
| 镜头 1（氛围钩子） | Remotion 主线 | 0 | 141 | 4.700s | 主线 `scene-1-video-hook` |
| 镜头 2（柱状图 55% vs 21%） | HyperFrames | 141 | 335 | 11.167s | `trials/yawning-contagion/scenes/scene-A` |
| 镜头 3（自动模仿系统流程图） | HyperFrames | 476 | 325 | 10.833s | `trials/yawning-contagion/scenes/scene-B` |
| 镜头 4（0→4 岁年龄轴） | HyperFrames | 801 | 270 | 9.000s | `trials/yawning-contagion/scenes/scene-C` |
| 镜头 5（会议室收尾互动） | Remotion 主线 | 1071 | 289 | 9.633s | 主线 `scene-5-video-outro` |
| **合计** | 两段式合成 | — | **1360** | **45.333s** | 音轨直接无损复用主线 `-c:a copy` |

## 二、执行记录与质检

1. **语速校准**：5 镜定稿配音共 181 字，为保证总时长落在 45~60 秒区间，将 `rate` 设为 `-12%`，主线成片总时长为 `45.33s`（1360 帧）。
2. **账号名惯例**：仓库全部 98 个已有 `script.json` 均统一使用 `accountName: "AI风向标"`，按任务书“如工程里视频号剧集另有惯例则从惯例”沿用 `AI风向标`。
3. **HyperFrames 校验与渲染**：3 个图解镜头均使用 `PUPPETEER_EXECUTABLE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"`、`system-ui, sans-serif` 与外置 `gsap.set` 初始状态。`scene-B` 初检发现 8 处低对比度告警（卡片未激活态透明度为 0.22），改为 `opacity: 0` 后 3 镜全部通过 `lint`（`errorCount: 0`）与 `validate`（`contrastErrors: 0`）。
4. **抽帧质检与精修**：抽取 9 张关键帧至 `out/yawning-contagion/qa_frames/`。核对核心数字与文字（`55%`、`21%`、`5分钟`、`约4岁后`、`看见 / 听见 / 读到「哈欠」`、`大脑自动模仿系统`、`开关`）全部零差错；发现 `scene-A` 的 Y 轴 `0%` 刻度线略低于柱底，修正 `.y-grid` 定位后重渲染并重新合成复检通过。
