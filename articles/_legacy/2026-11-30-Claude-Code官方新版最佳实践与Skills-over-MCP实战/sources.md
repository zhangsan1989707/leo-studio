# 资料来源（内部留档，不进正文）

1. Anthropic 官方博客（2026-11-24）：*MCP servers can now ship skills, run tasks, and more with Claude*
   - URL: https://claude.com/resources/articles/skills-over-mcp-tasks-and-more
   - 关键核验事实：Skills over MCP 公测（Pro/Max/Ultra 默认开启，按需加载、随服务端更新）、Tasks 与 Elicitation 正式上线（Supabase/Railway/GitHub 案例）、File Uploads 陆续推出、MCP 月度 SDK 下载超 7 亿次、10,000+ 连接器、Tool Search 多服务场景最高削减 85%+ 上下文。

2. Anthropic 官方文档（2026-11-28 更新）：*Best practices for Claude Code*
   - URL: https://code.claude.com/docs/en/best-practices
   - 关键核验事实：Non-deterministic vs Deterministic 分类表、CLAUDE.md 建议 <200 行、`/doctor` 与 `/doctor prompt-audit`、`.claude/rules/` 配合 `paths:` 过滤、`.claude/skills/<name>/SKILL.md` 与 `disable-model-invocation: true`、`/code-review`、`/verify`、Stop Hook (`exit 2` + `1>&2`)、`PostToolUse` Prettier hook、`permissions.deny` + `/sandbox`。
