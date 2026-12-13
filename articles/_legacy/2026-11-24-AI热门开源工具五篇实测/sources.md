# 资料来源内参（不进入任何公众号正文）

本文件仅用于批量生产过程的事实核验与溯源记录，严禁出现在最终推送的 Markdown / HTML 正文中。

## 01 - AWS Strands Box & Strands Decider
- AWS 开源 Apache 2.0 本地 Coding Agent 沙箱：Strands Box（macOS Seatbelt / Linux 进程级隔离），支持包裹 Claude Code、Codex CLI、Kiro CLI 等。
- Dogwood：AWS 开源语义策略引擎，支持有状态规则（Stateful Rules）与外部凭证注入（Credential Injection）。
- Strands Decider v2：基于 Gemma 4 开放权重的低延迟决策模型，用于工具路由、策略护栏判断与升级。

## 02 - OpenCode
- MIT 开源终端 Coding Agent（TUI/CLI），主打 BYOK（支持 75+ 模型商与本地 Ollama）。
- 安装方式：`curl -fsSL https://opencode.ai/install | bash`、`brew install anomalyco/tap/opencode`、`npm install -g opencode-ai`。
- 核心交互：`/connect`、`/models`、`/init`（生成 `AGENTS.md`）、`Tab` 键切换 Plan（只读）与 Build（执行）模式、`opencode.json`。

## 03 - MCP 2026 新规范与开源 MCP 三件套
- MCP 已捐赠给 Linux Foundation 旗下 Agentic AI Foundation (AAIF)，2026-07-28 新规范引入无状态协议核心与 Header 路由。
- Google 官方 `chrome-devtools-mcp`：`claude mcp add chrome-devtools -- npx -y chrome-devtools-mcp@latest`，支持 `--autoConnect`（需 `chrome://inspect/#remote-debugging`）与 `--isolated`。
- 代码图谱预索引类 MCP（如 `codebase-memory-mcp` / `codegraph`）与最新文档/GitHub MCP。

## 04 - Headroom (`headroomlabs-ai/headroom`)
- 开源上下文压缩层与 MCP 代理，支持 `headroom wrap claude/codex/cursor/aider`。
- 可逆压缩 CCR：压缩冗长 JSON/日志（重度 JSON 60–95%，常规编码循环 15–20%+），保留哈希面包屑，通过 `headroom_retrieve` 按需拉取原文。

## 05 - Alibaba Open Code Review (`alibaba/open-code-review`)
- Apache 2.0 开源混合架构 AI 代码审查工具（CLI `ocr`），阿里内部运行 2 年，处理数百万代码缺陷。
- 架构：确定性管道（Harness：Git diff 解析、上下文隔离、多语言内置规则如 NPE/线程安全/XSS/SQL 注入） + LLM Agent（Brain），精确行号锚定。
- 设计取舍：高准确率（Precision）优先于高召回（Recall），AACR-Bench（50 开源库 / 200 PR / 10 语言）下 Token 消耗约通用 Agent 的 1/9；支持 Diff / Scan / Delegation 模式。
