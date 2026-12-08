# 抖音硬核科技/AI科普视频全自动流水线 (`kepu-video`)

基于 **AI (Antigravity / Gemini / Claude) + Edge-TTS + Remotion + FFmpeg** 构建的 9:16 竖屏科普短视频生产系统。

---

## 一、核心架构与工作流

```text
[科普主题 / 选题]
       │
       ▼
1. AI 编导与分镜拆解 (对话内直接生成 0 成本 / 或 Gemini API 独立 CLI)
   └── 产出结构化分镜数据: episodes/<slug>/script.json
       │
       ▼
2. Edge-TTS 逐词语音合成 + FFprobe 帧级对齐 + 主题/BGM 解析
   ├── 逐镜头生成高自然度配音 (默认: zh-CN-YunxiNeural, +18% 抖音快节奏语速)
   ├── 利用 WordBoundary 精确记录每个词的毫秒级起止时间（驱动 Karaoke 字幕与音画同步）
   ├── 支持 5 套视觉主题（dark_yellow / apple / claude / financial / terminal）与 24 首免版权 BGM
   └── 产出精确帧数配置: episodes/<slug>/timeline.json
       │
       ▼
3. Remotion 9:16 竖屏动态图形渲染 (1080x1920 @ 30fps)
   ├── 严格适配抖音竖屏安全区 (避开顶部状态栏、右侧互动栏、底部文案区)
   ├── 11 大硬核科普动画模板组件库自动匹配分镜，输出干声视频 (<slug>_dry.mp4)
   └── 同步导出 9:16 竖屏高清封面图 (<slug>_cover.jpeg)
       │
       ▼
4. FFmpeg 后期母带级处理与发布包生成
   ├── 人声侧链闪避（sidechain ducking）混入 BGM + EBU R128 (-16 LUFS) 响度标准化
   ├── 输出成片: out/<slug>/<slug>_final.mp4（保留 _dry.mp4 以支持 2 秒无损换 BGM）
   └── 自动生成抖音标题、简介与热门话题标签: out/<slug>/douyin_publish_info.txt
```

---

## 二、内置 11 大硬核科技动画模板 (`src/types.ts` / `src/components/SceneTemplates.tsx`)

| 模板类型 (`type`) | 适用场景 | 视觉动效特点 |
| :--- | :--- | :--- |
| `hook` | 黄金前 3 秒爆款开场 | 大字砸屏 + 屏幕冲击抖动 + 核心反差数字大卡 + 表情贴纸 |
| `versus` | 双雄对比 / 新旧方案 PK | 上下双卡片对撞 + VS 爆闪 + 淘汰印章与结论高亮 |
| `flow` | 架构流转 / 原理步骤拆解 | SVG 连线生长 + 光点流动 + 随配音依次点亮节点卡片 |
| `bignumber` | 巨型数字冲击 | 环形仪表盘进度动画 + 数字计数滚动 + 结论横幅 |
| `bars` | 硬核实测数据对比 | 动态增长柱状条 + 计数滚动 + 斜纹流动光效 |
| `analogy` | 人话翻译 A → B 比喻 | 左侧晦涩概念 → 动态箭头 → 右侧生活化比喻砸屏 + 解读卡 |
| `code` | 底层机制极客终端 | 仿真 Mac 终端逐字打字机 + 下方高亮「人话解读」卡片 |
| `timeline` | 技术演进 / 事件发展史 | 垂直发光时间轴生长 + 年份徽章 + 里程碑节点依次弹入 |
| `quote` | 大字金句 / 大佬原话 | 高对比引述卡片 + 衬线大引号 + 作者铭牌与下方解读卡 |
| `media` | 截图 / AI 配图 / 图表展示 | 自适应比例容器 + 微弱推镜缩放 + 角标与底部说明 |
| `outro` | 结尾总结清单 + 涨粉引导 | 勾选动画清单 + 评论区提问气泡 + 关注引导胶囊 |

---

## 三、常用命令

```bash
# 从已有分镜脚本渲染成片（0 成本免 API Key）
npm run pipeline -- render episodes/deepseek-moe/script.json
npm run pipeline -- render episodes/deepseek-moe/script.json --theme apple --bgm tech_pulse

# 批量增量渲染全部剧集（自动跳过已是最新产物的剧集）
npm run pipeline -- batch-render

# 终端独立一键从选题生成分镜并渲染（需 GEMINI_API_KEY）
GEMINI_API_KEY="你的API_Key" npm run pipeline -- topic "为什么量子计算机能瞬间破解传统密码？" --slug quantum-crypto

# 2 秒极速无损替换已有成片的 BGM（自动使用 *_dry.mp4 干声母版，不叠播）
npm run pipeline -- swap-bgm out/deepseek-moe/deepseek-moe_final.mp4 cyber_drive --volume 0.24

# 浏览器可视化预览与微调 (Remotion Studio)
npm run studio

# TypeScript 类型检查 & 分镜静态预检
npm run typecheck
npm run validate

# 本地创作工作台（默认端口 4180，可用 WORKBENCH_PORT 覆盖）
npm run workbench:start
npm run workbench:status
npm run workbench:restart
npm run workbench:stop
```
