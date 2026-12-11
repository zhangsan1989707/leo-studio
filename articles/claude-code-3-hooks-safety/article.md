# Claude Code 乱删文件？加上这 3 个 Hook，每次操作强制过安检

> 你写在规则里的禁令 AI 会忘，但写进 Hook 里的安检脚本不会。

上周五改线上配置时，我明明在 `CLAUDE.md` 开头加粗写了一句“禁止执行 `rm` 删除任何文件”。结果对话跑到第 40 轮、上下文触发自动压缩后，Claude Code 在清理重构产物时，顺手把一个环境配置文件给删了。

如果你也遇到过类似情况，问题多半不在模型笨，而在你用错了约束机制：**`CLAUDE.md` 只是“软提醒”，上下文一压缩就可能被稀释；能把高危操作死死按住的，是写进 `~/.claude/settings.json` 里的 `Hooks` 硬安检。**

这篇不讲虚的概念，直接给出我实测跑通的 3 个必装 Hook 脚本、完整 JSON 配置和终端拦截测试记录，复制过去就能用。

## 01 // 为什么 CLAUDE.md 拦不住 AI 失控？

很多人把 `CLAUDE.md` 当成配置文件来用，其实它说到底就是一段“每次开对话自动塞进系统提示词的文本”。对话短的时候很听话，一旦遇到长任务、多文件重构或者 `/compact` 压缩，注意力权重一分散，禁令就变成了“建议”。

`Hooks` 完全是另一套逻辑。它是挂在 Claude Code 工具调用链路上的系统级钩子——只要 AI 准备调用 `Bash`、`Write`、`Edit` 这些工具，系统就会先起一个本地进程把参数喂给你的脚本。脚本返回 `exit 2`，操作直接被物理阻断，连弹确认框的机会都不给。

| 对比维度 | CLAUDE.md / 提示词约束 | Hooks 脚本安检（PreToolUse） |
| --- | --- | --- |
| 约束性质 | 上下文软提醒（概率遵守） | 进程级硬拦截（100% 执行） |
| 上下文压缩后 | 容易遗忘或被覆盖 | 完全不受上下文长度影响 |
| 拦截方式 | 靠模型自觉不调用 | 返回 `exit 2` 物理阻断并报错给模型 |
| 适用场景 | 代码风格、项目背景、目录说明 | 禁删文件、防密钥泄露、禁强推主干 |

![CLAUDE.md软提醒与Hooks硬安检对比](assets/01-hooks-checkpoint.png)

## 02 // 3 个必装 Hook 配置（直接复制可用）

日常开发和运维里，90% 的翻车都集中在这三件事上：**误删文件/强推仓库、把 `.env` 或密钥写进代码、改完代码忘了跑格式化和语法检查**。下面这 3 个脚本直接放进 `~/.claude/hooks/` 目录，加上可执行权限（`chmod +x`）就能接管。

### 1. 拦截高危命令（`PreToolUse` · `Bash`）

专门盯住 `Bash` 工具。只要命令里出现 `rm -rf`、`rm -r`、`rmdir`、`git reset --hard` 或 `git push --force`，直接返回 `exit 2` 拦截，并把拦截原因吐给 Claude，逼它改用安全方案（比如移动到回收目录或只删单个明确路径）。

```bash
#!/bin/bash
# ~/.claude/hooks/block-dangerous-bash.sh
INPUT=$(cat)
TOOL=$(echo "$INPUT" | jq -r '.tool_name // empty')

if [ "$TOOL" = "Bash" ]; then
  CMD=$(echo "$INPUT" | jq -r '.tool_input.command // empty')
  if echo "$CMD" | grep -qE '(^|[;&|[:space:]])(rm[[:space:]]+-rf|rm[[:space:]]+-r|rmdir|git[[:space:]]+reset[[:space:]]+--hard|git[[:space:]]+push[[:space:]]+--force)'; then
    echo "BLOCKED: 高危删除/强推命令已被 PreToolUse Hook 拦截 -> $CMD" >&2
    exit 2
  fi
fi
exit 0
```

### 2. 防硬编码密钥与敏感文件改写（`PreToolUse` · `Write|Edit`）

每次 AI 准备写新文件或改代码时，提前扫描两件事：一是目标路径是不是 `.env`、`.pem`、`id_rsa` 这类敏感文件；二是写入内容里有没有明文 `api_key`、`secret`、`password`、`sk-` 开头的密钥片段。

```bash
#!/bin/bash
# ~/.claude/hooks/block-secrets.sh
INPUT=$(cat)
FILE=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')
CONTENT=$(echo "$INPUT" | jq -r '.tool_input.content // .tool_input.new_string // empty')

if echo "$FILE" | grep -qiE '(\.env|\.pem|id_rsa|secrets\.)'; then
  echo "BLOCKED: 禁止直接修改敏感凭证文件 -> $FILE" >&2
  exit 2
fi

if echo "$CONTENT" | grep -qiE '(api_key|secret|password|token)[[:space:]]*[:=][[:space:]]*["'\''][A-Za-z0-9_\-]{8,}'; then
  echo "BLOCKED: 检测到疑似硬编码密钥，请改用环境变量" >&2
  exit 2
fi
exit 0
```

### 3. 改完代码自动质检（`PostToolUse` · `Write|Edit`）

前两个是“门前安检”，这一个是“出门质检”。每次 Claude 改完 `.py` 或 `.ts/.tsx` 文件，自动在后台静默跑一次 `ruff` 或 `prettier`，把格式和明显语法错误顺手修掉，省得人工一遍遍打回去重改。

```bash
#!/bin/bash
# ~/.claude/hooks/auto-check.sh
INPUT=$(cat)
FILE=$(echo "$INPUT" | jq -r '.tool_input.file_path // empty')

if [[ "$FILE" == *.py ]] && command -v ruff >/dev/null 2>&1; then
  ruff check --fix "$FILE" >/dev/null 2>&1 || true
elif [[ "$FILE" == *.ts || "$FILE" == *.tsx ]] && command -v npx >/dev/null 2>&1; then
  npx prettier --write "$FILE" >/dev/null 2>&1 || true
fi
exit 0
```

![Claude Code工具调用安检流水线](assets/02-hooks-pipeline.png)

### 4. 一键挂载到 `~/.claude/settings.json`

把上面三个脚本放好后，在 `~/.claude/settings.json` 里加上这段 `hooks` 配置，重启会话立刻生效：

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "bash ~/.claude/hooks/block-dangerous-bash.sh" }]
      },
      {
        "matcher": "Write|Edit",
        "hooks": [{ "type": "command", "command": "bash ~/.claude/hooks/block-secrets.sh" }]
      }
    ],
    "PostToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [{ "type": "command", "command": "bash ~/.claude/hooks/auto-check.sh" }]
      }
    ]
  }
}
```

## 03 // 终端实测与不适合的场景

配置完别直接上生产，先用模拟的 JSON payload 在本地终端跑一遍，确认 `jq` 解析和退出码完全符合预期。下面是我刚刚在终端里实测拦截 `rm -rf ./dist` 和放行 `ls -la ./dist` 的真实返回：

```text
[危险命令 rm -rf] exit=2, stderr='BLOCKED: 高危删除/强推命令已被 PreToolUse Hook 拦截 -> rm -rf ./dist'
[安全命令 ls -la] exit=0, stderr=''
```

最后说清楚边界，**有两类场景不适合把这套 Hook 全部开死**：

【一次性原型目录】如果你正在 `/tmp/` 或全新空目录里做快速实验，频繁要删重建目录，可以给脚本开头加一条白名单判断，或者临时注释掉 `block-dangerous-bash.sh`。

【极度追求单步响应速度】每次 `PostToolUse` 调 `npx prettier` 会有几百毫秒到 1 秒的冷启动开销；大型前端项目改用项目本地 `biome` 或 `eslint_d` 会更顺滑。

顺便提一句，如果你同时在用 **Codex**，原理也一样：Codex 的 `approval_policy` 和 `sandbox_mode`（如 `workspace-write`）负责权限边界，关键仓库再配合 Git `pre-commit` hook 做密钥扫描，两套工具就能共用同一条防线。

---

## 写在最后

规则写在对话里，早晚会被长上下文冲掉；把安检写进 Hook 脚本，才是给 AI 编程工具装上物理刹车。

**你平时用 Claude Code 或 Codex 时，最怕它偷偷干哪件危险操作？** 欢迎在评论区聊聊，踩坑最多的场景我后面单独拆一期脚本模板。

需要上面这 3 个完整脚本和 `settings.json` 配置模板的，可以在公众号后台回复 **【Hooks安检】** 直接领取；想看更多工程化实战，可以点底部合集 **#Claude Code 实战**。
