---
title: 让Claude Code每次操作都过安检
date: 2026-06-07
platform: 公众号
status: draft
tags: [Claude Code, Hooks, 安全, 公众号]
---

# 让 Claude Code 每次操作都过安检

> 你写的规则它可能忘，但 Hook 不会。

![Hooks安检](assets/01-hooks-checkpoint.png)

我之前在 CLAUDE.md 里写了"不要删除任何文件"。

Claude 大部分时候都遵守了。

直到有一天，它在重构的时候，顺手把一个它觉得"没用"的配置文件删了。

那个文件是线上环境的。

从那以后，我就不用 CLAUDE.md 来管这种"绝对不能犯"的规则了。

我用 Hooks。

## Hooks 是什么

Hooks 是 Claude Code 的"硬规则"系统。

CLAUDE.md 是"建议"——Claude 会尽力遵守，但上下文压缩后可能忘。

Hooks 是"强制检查"——每次工具调用之前或之后，自动执行一段脚本。不管 Claude 的上下文里还记不记得你的规则，这个脚本都会跑。

官方文档的原话：

> CLAUDE.md 是上下文，不是配置。要阻止某个行为，不管 Claude 怎么决定，用 PreToolUse Hook。

## Hook 的三种类型

![三种Hook](assets/02-hook-types.png)

**PreToolUse — 操作前检查**

在 Claude 调用工具之前执行。可以拦截、修改参数、或者直接拒绝。

用处：
- 阻止删除文件
- 验证代码风格
- 检查是否有硬编码的密钥

**PostToolUse — 操作后检查**

在 Claude 调用工具之后执行。可以做格式化、验证结果、自动提交。

用处：
- 自动运行 lint
- 检查测试是否通过
- 自动格式化代码

**UserPromptSubmit — 用户发消息时**

在你每次发消息的时候执行。可以注入上下文、修改输入。

用处：
- 重新注入名字（解决"称呼消失"问题）
- 添加项目上下文
- 记录对话日志

## 怎么配置

在 `~/.claude/settings.json` 里添加 hooks：

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/.claude/hooks/check-no-secrets.sh"
          }
        ]
      }
    ]
  }
}
```

`matcher` 决定什么时候触发。`Write|Edit` 表示在写文件或编辑文件时触发。

## 实战：四个必装 Hook

### 1. 阻止删除文件

```bash
#!/bin/bash
# ~/.claude/hooks/no-delete.sh
INPUT=$(cat)
TOOL=$(echo "$INPUT" | jq -r '.tool_name // empty')
if [ "$TOOL" = "Bash" ]; then
  CMD=$(echo "$INPUT" | jq -r '.tool_input.command // empty')
  if echo "$CMD" | grep -qE '\brm\b|\brmdir\b'; then
    echo "BLOCKED: 删除操作被 Hook 拦截" >&2
    exit 1
  fi
fi
exit 0
```

### 2. 检查硬编码密钥

```bash
#!/bin/bash
# ~/.claude/hooks/no-secrets.sh
INPUT=$(cat)
CONTENT=$(echo "$INPUT" | jq -r '.tool_input.content // .tool_input.new_string // empty')
if echo "$CONTENT" | grep -qiE '(api_key|secret|password|token)\s*[:=]\s*["\x27][A-Za-z0-9]'; then
  echo "BLOCKED: 检测到可能的硬编码密钥" >&2
  exit 1
fi
exit 0
```

### 3. 自动格式化代码

```bash
#!/bin/bash
# ~/.claude/hooks/auto-format.sh
INPUT=$(cat)
TOOL=$(echo "$INPUT" | jq -r '.tool_name // empty')
if [ "$TOOL" = "Write" ] || [ "$TOOL" = "Edit" ]; then
  FILE=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')
  if [[ "$FILE" == *.ts ]] || [[ "$FILE" == *.tsx ]]; then
    npx prettier --write "$FILE" 2>/dev/null
  fi
fi
exit 0
```

### 4. 注入名字上下文

```bash
#!/bin/bash
# ~/.claude/hooks/inject-name.sh
echo "请称呼用户为「老王」。"
exit 0
```

配合 UserPromptSubmit 使用，每次发消息都重新注入。

## 一张表带走

| Hook 类型 | 触发时机 | 典型用途 | 配置位置 |
| --- | --- | --- | --- |
| PreToolUse | 工具调用前 | 拦截危险操作、验证规则 | settings.json |
| PostToolUse | 工具调用后 | 自动格式化、运行测试 | settings.json |
| UserPromptSubmit | 用户发消息时 | 注入上下文、记录日志 | settings.json |

## 最后留一句

CLAUDE.md 是"请你这样做"，Hooks 是"必须这样做"。

对于那些"绝对不能犯"的规则——不删文件、不泄密钥、不改线上配置——用 Hooks 来强制执行。

规则写在上下文里会被压缩，写在 Hook 里永远不会忘。

回复【Hooks进阶】，我会把四个必装 Hook 的完整脚本和配置模板整理出来。
