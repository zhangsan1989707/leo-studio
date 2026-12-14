# Google Flow (Veo) 镜头生成清单 — `space-without-suit`

> 本期采用 **路线 B（`dark_yellow` 硬核黑底黄字 + 火柴人小剧场 + AI 奇观混剪）**，全片约 **53 秒**，仅需 **2 条 Veo 3 Fast（9:16 竖屏）** 镜头，预计总消耗仅 **40 点**。

---

## 镜头 1：黄金 3 秒太空奇观（`clip1_space_hook.mp4`）

- **用途**：`scene-1-video-hook`（全屏 9:16 沉浸开场）
- **推荐设置**：Google Flow → **Text to Video** → **Veo 3 Fast** → **9:16 Portrait**（~20 credits）
- **保存路径**：`public/episodes/space-without-suit/clips/clip1_space_hook.mp4`
- **复制 Prompt**：

```text
Vertical 9:16 epic cinematic shot in low Earth orbit. An astronaut floats silently against the pitch-black void of space with the glowing blue curve of Earth beneath. Subtle shimmering ice crystals and faint vapor particles drift away from the edge of the astronaut's helmet into the vacuum. Dramatic rim sunlight cuts across the spacesuit and visor reflection. Ultra-realistic IMAX sci-fi documentary cinematography, crisp details, slow dramatic push-in camera movement, no text, no watermark.
```

---

## 镜头 2：常温真空沸腾奇观（`clip2_vacuum_boil.mp4`）

- **用途**：`scene-3-video-boil`（第 1 秒失压沸腾实景）
- **推荐设置**：Google Flow → **Text to Video** → **Veo 3 Fast** → **9:16 Portrait**（~20 credits）
- **保存路径**：`public/episodes/space-without-suit/clips/clip2_vacuum_boil.mp4`
- **复制 Prompt**：

```text
Vertical 9:16 ultra-sharp macro laboratory shot inside a dark studio. A clear glass beaker of room-temperature water sits inside a vacuum chamber. Suddenly the water begins violently boiling and bubbling at room temperature without any heat, creating dramatic rising vapor bubbles and delicate frost crystals forming on the rim of the beaker. Moody dark background with dramatic yellow-white backlight illuminating the bubbles, high-speed science documentary style, no text, no watermark.
```

---

## 生成后如何合片

1. 将 2 个 MP4 保存到 `public/episodes/space-without-suit/clips/`（分别命名 `clip1_space_hook.mp4` 和 `clip2_vacuum_boil.mp4`）。
2. 把 `episodes/space-without-suit/script.json` 里的 `TODO:` 删掉后运行：

```bash
npm run pipeline -- render episodes/space-without-suit/script.json
```
