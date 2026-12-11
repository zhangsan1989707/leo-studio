# MCP Server 安装指南

## 常用 Server

```bash
# GitHub
claude mcp add github -- npx @modelcontextprotocol/server-github

# PostgreSQL
claude mcp add postgres -- npx @modelcontextprotocol/server-postgres

# Slack
claude mcp add slack -- npx @modelcontextprotocol/server-slack

# 文件系统
claude mcp add fs -- npx @modelcontextprotocol/server-filesystem
```

## 自定义开发
参考 MCP SDK 文档，实现 tools/list 和 tools/call 接口。
