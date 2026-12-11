# Claude Code Hooks 配置模板

## settings.json 基础配置

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/.claude/hooks/no-secrets.sh"
          }
        ]
      },
      {
        "matcher": "Bash",
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/.claude/hooks/no-delete.sh"
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/.claude/hooks/auto-format.sh"
          }
        ]
      }
    ],
    "UserPromptSubmit": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "bash ~/.claude/hooks/inject-context.sh"
          }
        ]
      }
    ]
  }
}
```

## 四个必装 Hook 脚本

### 1. no-delete.sh — 阻止删除文件

```bash
#!/bin/bash
INPUT=$(cat)
TOOL=$(echo "$INPUT" | jq -r '.tool_name // empty')
if [ "$TOOL" = "Bash" ]; then
  CMD=$(echo "$INPUT" | jq -r '.tool_input.command // empty')
  if echo "$CMD" | grep -qE '\brm\b|\brmdir\b'; then
    echo "BLOCKED: 删除操作被拦截" >&2
    exit 1
  fi
fi
exit 0
```

### 2. no-secrets.sh — 检查硬编码密钥

```bash
#!/bin/bash
INPUT=$(cat)
CONTENT=$(echo "$INPUT" | jq -r '.tool_input.content // .tool_input.new_string // empty')
if echo "$CONTENT" | grep -qiE '(api_key|secret|password|token)\s*[:=]\s*["\x27][A-Za-z0-9]'; then
  echo "BLOCKED: 检测到可能的硬编码密钥" >&2
  exit 1
fi
exit 0
```

### 3. auto-format.sh — 自动格式化

```bash
#!/bin/bash
INPUT=$(cat)
TOOL=$(echo "$INPUT" | jq -r '.tool_name // empty')
if [ "$TOOL" = "Write" ] || [ "$TOOL" = "Edit" ]; then
  FILE=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')
  if [[ "$FILE" == *.ts ]] || [[ "$FILE" == *.tsx ]]; then
    npx prettier --write "$FILE" 2>/dev/null
  elif [[ "$FILE" == *.py ]]; then
    black "$FILE" 2>/dev/null
  fi
fi
exit 0
```

### 4. inject-context.sh — 注入上下文

```bash
#!/bin/bash
echo "请称呼用户为「老王」。"
echo "代码风格：2空格缩进，const优先。"
exit 0
```

## matcher 语法

| 匹配规则 | 含义 |
|---------|------|
| `Write` | 写文件时触发 |
| `Edit` | 编辑文件时触发 |
| `Write\|Edit` | 写或编辑时触发 |
| `Bash` | 执行命令时触发 |
| `Read` | 读文件时触发 |
| `*` | 所有工具都触发 |

## 安装步骤

```bash
# 1. 创建 hooks 目录
mkdir -p ~/.claude/hooks

# 2. 把脚本放进去
cp no-delete.sh ~/.claude/hooks/
cp no-secrets.sh ~/.claude/hooks/
cp auto-format.sh ~/.claude/hooks/
cp inject-context.sh ~/.claude/hooks/

# 3. 给执行权限
chmod +x ~/.claude/hooks/*.sh

# 4. 配置 settings.json
# 编辑 ~/.claude/settings.json，添加 hooks 配置
```
