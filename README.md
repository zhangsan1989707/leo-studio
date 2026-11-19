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
2. Edge-TTS 语音合成 + 字幕切分 + FFprobe 帧级对齐
   ├── 逐镜头生成高自然度配音 (默认: zh-CN-YunxiNeural, +15% 抖音快节奏语速)
   ├── 自动按标点语义切分短句字幕并计算毫秒级时间轴
   ├── FFmpeg 合成 100% 无版权赛博科技感低频氛围 BGM
   └── 产出精确帧数配置: episodes/<slug>/timeline.json
       │
       ▼
3. Remotion 9:16 竖屏动态图形渲染 (1080x1920 @ 30fps)
   ├── 严格适配抖音竖屏安全区 (避开顶部状态栏、右侧互动栏、底部文案区)
   ├── 8 大硬核科普动画模板组件库自动匹配分镜
   └── 同步导出 9:16 竖屏高清封面图 (<slug>_cover.jpeg)
       │
       ▼
4. FFmpeg 后期母带级处理与发布包生成
   ├── EBU R128 (-16 LUFS) 抖音标准响度标准化 (loudnorm)
   ├── 输出成片: out/<slug>/<slug>_final.mp4
   └── 自动生成抖音标题、简介与热门话题标签: out/<slug>/douyin_publish_info.txt
```

---

## 二、内置 8 大硬核科技动画模板 (`src/components/SceneTemplates.tsx`)

| 模板类型 (`type`) | 适用场景 | 视觉动效特点 |
| :--- | :--- | :--- |
| `hook_title` | 黄金前 3 秒爆款开场 | 超大悬念主标题 + 核心反差数字大卡脉冲动画 + 痛点提问框 |
| `versus_battle` | 双雄对比 / 新旧方案 PK | 上下双卡片对比，高亮优胜方案指标与核心结论 |
| `architecture_flow` | 架构流转 / 原理步骤拆解 | 随配音进度依次点亮节点卡片与流转箭头，最适合讲 AI/系统原理 |
| `code_terminal` | 底层机制透视 + 人话翻译 | 仿真 Mac 极客终端逐行浮现底层逻辑 + 下方高亮「人话翻译」卡片 |
| `data_comparison` | 硬核实测数据对比 | 动态增长进度条 + 倍数/百分比发光高亮 + 结论横幅 |
| `key_insight` | 核心洞察 / 知识三连卡 | 3 张玻璃拟态卡片依次弹出，配图标、指标徽章与精炼解读 |
| `timeline_evolution` | 技术演进时间轴 | 垂直发光时间轴，依次点亮各代技术里程碑节点 |
| `summary_cta` | 结尾金句总结 + 涨粉引导 | 核心金句框 + 3 大记忆点回顾 + 抖音点赞收藏关注引导栏 |

---

## 三、两种使用方式

### 方式 1：直接在 Antigravity 对话中驱动（推荐，完全免费、免 API Key）
只需在聊天框中对我说：
> **“帮我做一期关于【为什么 GPU 比 CPU 更适合跑 AI 大模型】的科普视频”**

我会自动完成资料搜集、编写 `episodes/<slug>/script.json`，并自动运行渲染流水线，直接把渲染好的 `.mp4` 成片交付给你。

如果你手动微调了某个剧集的 `script.json`，也可以随时运行：
```bash
npm run pipeline -- render episodes/deepseek-moe/script.json
```

### 方式 2：终端命令行独立一键生成（支持免费额度 Gemini API Key）
前往 Google AI Studio 获取免费的 `GEMINI_API_KEY`，在终端一行命令即可从主题直出成片：
```bash
GEMINI_API_KEY="你的API_Key" npm run pipeline -- topic "为什么量子计算机能瞬间破解传统密码？" --slug quantum-crypto
```

### 可视化预览与微调 (Remotion Studio)
想在浏览器里实时预览动画帧、调整配色或排版：
```bash
npm run studio
```
