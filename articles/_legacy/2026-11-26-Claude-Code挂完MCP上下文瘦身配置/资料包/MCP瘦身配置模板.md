# Claude Code 上下文瘦身配置资料包（关键词：MCP瘦身）

## 1. 全局开启 MCP Tool Search（延迟加载）

写入 `~/.claude/settings.json`：

```json
{
  "env": {
    "ENABLE_TOOL_SEARCH": "true"
  }
}
```

## 2. 分场景项目级 `.mcp.json` 模板

### 场景 A：纯后端 / 脚本仓库
```json
{
  "mcpServers": {
    "github": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-github"]
    }
  }
}
```

### 场景 B：前端 / 全栈调试仓库
```json
{
  "mcpServers": {
    "chrome-devtools": {
      "command": "npx",
      "args": ["-y", "chrome-devtools-mcp@latest", "--isolated"]
    }
  }
}
```

## 3. 100 行以内精简版 `CLAUDE.md` 骨架

```markdown
# 项目开发约束（精简版）

## 项目结构
- `src/`：核心业务逻辑
- `tests/`：单元测试与集成测试
- `docs/`：按需查阅的详细规范文档

## 常用命令
- 本地测试：`pytest tests/ -q`
- 代码检查：`ruff check .`

## 硬红线
- 严禁直接修改 `migrations/` 下已上线的历史迁移脚本
- 涉及鉴权与支付逻辑改动，必须补齐单元测试并跑通

## 按需查阅文档（不要预加载，用到再读）
- 数据库表结构：`docs/schema.md`
- 外部接口约定：`docs/api-spec.md`
```

## 4. 日常上下文操作口诀
- 开局异常慢：敲 `/context` 查分布
- 精准改文件：用 `@文件路径` 代替模糊全局提问
- 切换独立任务：直接 `/clear`
- 复杂任务接近 70%–80%：执行 `/compact`
