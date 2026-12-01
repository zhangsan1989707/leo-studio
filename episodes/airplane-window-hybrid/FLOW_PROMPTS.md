# Google Flow (Veo) 镜头生成清单 — `airplane-window-hybrid`

> 本期采用 **路线 B（火柴人小剧场 + AI 奇观混剪）**，全片仅需 **2 条 Veo 3 Fast（9:16 竖屏）** 镜头，预计总消耗仅 **40 点**（占月度 1,000 点的 4%）。

---

## 镜头 1：黄金 3 秒开场奇观（`clip1_hook.mp4`）

- **用途**：`scene-1-video-hook`（全屏 9:16 沉浸开场）
- **推荐设置**：Google Flow → **Text to Video** → **Veo 3 Fast** → **9:16 Portrait**（~20 credits）
- **保存路径**：`public/episodes/airplane-window-hybrid/clips/clip1_hook.mp4`
- **复制 Prompt**：

```text
Vertical 9:16 ultra-cinematic macro shot inside a commercial airplane cabin at 35,000 feet. The camera smoothly pushes in toward the tiny 1mm breather hole at the bottom of the rounded acrylic airplane window. Golden sunset sunlight pierces through the tiny hole, illuminating delicate microscopic ice crystals forming around the hole while glowing wispy airflow particles drift subtly between the window layers. Outside the window, a breathtaking endless sea of clouds stretches under a deep blue stratosphere sky. Hyper-realistic, shallow depth of field, crisp optical glass reflections, dramatic volumetric lighting, 4K documentary style, no text, no watermark.
```

---

## 镜头 2：零下 55°C 除湿结霜延时奇观（`clip2_frost.mp4`）

- **用途**：`scene-4-video-frost`（高空除湿第二神技）
- **推荐设置**：Google Flow → **Text to Video** → **Veo 3 Fast** → **9:16 Portrait**（~20 credits）
- **保存路径**：`public/episodes/airplane-window-hybrid/clips/clip2_frost.mp4`
- **复制 Prompt**：

```text
Vertical 9:16 hyper-realistic close-up time-lapse of an airplane passenger window cruising at -55 degrees Celsius high altitude. Intricate geometric frost crystals begin creeping inward from the outer edge of the window glass, then a subtle clear circular halo stays magically fog-free around the tiny bottom breather hole as moisture vents out, revealing a crystal-clear glowing sunrise over dramatic fluffy white clouds outside. Crisp macro optics, cold blue and warm gold color contrast, BBC science documentary cinematography, smooth camera drift, no text, no watermark.
```

---

## 生成后如何一键合片

1. 将上面 2 个 MP4 下载保存到 `public/episodes/airplane-window-hybrid/clips/`（同时建议备份一份到 Google Drive 的 `kepu-video-assets/04_Flow_Raw_Clips/`）。
2. 把 `episodes/airplane-window-hybrid/script.json` 里两处 `"TODO:episodes/..."` 前面的 `TODO:` 删掉。
3. 运行：

```bash
npm run pipeline -- render episodes/airplane-window-hybrid/script.json
```

> 💡 **提示**：即使现在还没生成这 2 个 MP4，也可以直接跑上面的命令或 `npm run studio` 预览——`VideoScene` 会自动用 `fallbackImage` 动态推镜兜底，0 报错出片！
