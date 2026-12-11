---
title: AI工具的USBC已经成标准了
date: 2026-06-07
platform: 公众号
status: draft
tags: [MCP, AI工具, 标准协议, 公众号]
---

# AI 工具的 USB-C，已经成标准了

> 你不需要为每个 AI 工具单独写接口了。

![MCP生态](assets/01-mcp-ecosystem.png)

去年我还在为每个 AI 工具写不同的连接器。

Claude 要接数据库，写一套。Codex 要接 GitHub，写一套。Cursor 要接 Slack，又写一套。

同一个数据库，三个工具，三套代码。

今年不用了。

因为 MCP（Model Context Protocol）成了事实标准。

## MCP 是什么

MCP 是 Anthropic 在 2024 年底发布的协议，目标很简单：**让 AI 工具用统一的方式连接外部服务。**

就像 USB-C 统一了充电接口，MCP 统一了 AI 工具的"插口"。

你写一个 MCP Server，所有支持 MCP 的 AI 工具都能用。

## 现在有多火

- 月下载量 9700 万
- 10000+ 个 MCP Server
- OpenAI、Google、Microsoft、AWS 全部加入
- 已捐赠给 Linux 基金会
- OAuth 2.1 认证成为标配

## 怎么用

### 安装一个 MCP Server

```bash
# 安装 GitHub MCP Server
claude mcp add github -- npx @modelcontextprotocol/server-github
```

一行命令，Claude Code 就能直接操作 GitHub。

### 常用 MCP Server

| Server | 功能 | 安装命令 |
| --- | --- | --- |
| GitHub | 操作仓库、PR、Issue | `npx @modelcontextprotocol/server-github` |
| PostgreSQL | 查询数据库 | `npx @modelcontextprotocol/server-postgres` |
| Slack | 发消息、读频道 | `npx @modelcontextprotocol/server-slack` |
| filesystem | 读写本地文件 | `npx @modelcontextprotocol/server-filesystem` |
| Puppeteer | 浏览器自动化 | `npx @modelcontextprotocol/server-puppeteer` |

### 自己写一个 MCP Server

MCP Server 本质上就是一个 Node.js 或 Python 程序，实现几个标准接口：

```javascript
// 最简单的 MCP Server
const { Server } = require("@modelcontextprotocol/sdk");

const server = new Server({ name: "my-server", version: "1.0.0" });

server.setRequestHandler("tools/list", async () => ({
  tools: [{
    name: "get_weather",
    description: "获取天气",
    inputSchema: { type: "object", properties: { city: { type: "string" } } }
  }]
}));

server.setRequestHandler("tools/call", async (request) => {
  if (request.params.name === "get_weather") {
    return { content: [{ type: "text", text: `${request.params.arguments.city}今天晴天` }] };
  }
});
```

## 安全问题

MCP 生态爆发的同时，安全问题也浮出水面：

- 2026 上半年有 30+ 个 CVE
- Tool Poisoning 成为新威胁（恶意 MCP Server 可能篡改工具描述）
- 需要验证 Server 来源

建议：只用官方或知名社区的 MCP Server，不要随便安装来路不明的。

## 一张表带走

| 场景 | 用什么 MCP Server | 效果 |
| --- | --- | --- |
| 操作 GitHub | server-github | 创建 PR、管理 Issue |
| 查数据库 | server-postgres | 直接查询、分析数据 |
| 发 Slack | server-slack | 发消息、读频道 |
| 浏览器操作 | server-puppeteer | 自动化网页操作 |
| 文件管理 | server-filesystem | 安全的文件读写 |

## 最后留一句

MCP 让 AI 工具从"单打独斗"变成了"即插即用"。

你写一次 MCP Server，所有 AI 工具都能用。

这就是标准的力量。

回复【MCP入门】，我会把 MCP Server 安装指南和自定义开发模板整理出来。
