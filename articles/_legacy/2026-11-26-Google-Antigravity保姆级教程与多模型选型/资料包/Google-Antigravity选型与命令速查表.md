# Google Antigravity 多模型选型与 CLI 命令速查卡（关键词：AGY指南）

## 一、模型分场景速查矩阵

| 场景 | 推荐模型 | 思考深度 | 说明 |
| --- | --- | :---: | --- |
| 改文案 / 调样式 / 一次性脚本 | `Gemini 4 Hydrogen` | `Low` / `Medium` | 极速省额度 |
| 日常业务开发 / 写单测 / 联调 | `Gemini 4 Neon` | `Medium` | 均衡主力 |
| 跨模块复杂功能 / 多步迭代 | `Orchestrator (Neon)` | 自动编排 | 强规划 + 快执行 |
| 架构设计 / 疑难 Bug 排错 | `Gemini 4 Carbon` / `Argon` | `High` | 长程深度推理 |
| 精准代码重构 / 限流平替 | `Claude Sonnet 5.5` / `Opus 5.5` | `Medium` / `High` | 同会话无缝切换 |
| 极端硬骨头 / 死磕算法 | `Gemini 4 Neon` | `Extra` (`xhigh`) | 最大推理预算 |

## 二、Antigravity CLI (`agy`) 高频命令

```bash
# 查看可用模型
agy models

# 规划模式启动主力模型
agy --model gemini-4-neon-medium --mode plan

# 沙箱 + 最大深度推理
agy --model gemini-4-neon-xhigh --sandbox

# 续接上次会话并切换模型
agy --continue --model claude-sonnet-5-5-medium

# 非交互式脚本批处理
agy -p "检查 git diff 中的潜在安全风险" --model gemini-4-hydrogen-low

# 管理 MCP 与插件
agy mcp list
agy plugin list
```

## 三、交互内置高频斜杠命令
- `/plan`：动手前先生成分步计划并确认
- `/grill-me`：先让 AI 反问澄清需求边界
- `/goal`：开启长程自主执行直到目标验收通过
- `/compact`：对话过长时压缩上下文
- `/schedule`：配置定时任务（Cron）或延时提醒
