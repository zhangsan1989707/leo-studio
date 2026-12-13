# Claude Code新版指南：省85%上下文的5招（附配置）

> 11 月底 Anthropic 连续放出两个重磅更新：MCP 正式公测 Skills over MCP（配合 Tool Search 实测最高省 85%+ 上下文），紧接着官方重写了《Claude Code 最佳实践》。我把两份文档从头拆了一遍，整理出最值得立刻落地的 5 条配置与避坑清单。

![Claude Code 2026年11月底核心更新全景图](assets/01-overview.png)

过去半年用 Claude Code 写项目，很多人都有同款崩溃瞬间：

明明在 `CLAUDE.md` 里加粗写了三遍“别动 `.env`、改完代码一定要跑 `tsc`”，结果会话一长，它该忘还是忘；多挂几个 MCP 服务，一句话还没说，上下文窗口先被工具定义吃掉一大半，Token 账单蹭蹭往上涨。

11 月 24 日和 28 日，Anthropic 接连更新了两份官方文档——先是给 MCP 生态补上了 **Skills over MCP、Tasks 和 Elicitation**，紧接着直接重写了 **《Claude Code 最佳实践》**。

把这两份新文档合在一起看，我才发现：**以前我们之所以觉得 AI“不听话、烧 Token”，不是模型不够聪明，而是把该用硬规则锁死的事，全写进了软提示词里。**

这篇不念新闻通稿，直接把官方最新划清的底层逻辑、MCP 四大生产级能力，以及 3 份可直接照抄的配置文件摊开讲透。

## 01 官方划清的生死线：软建议归模型，硬底线归代码

新版最佳实践一上来就抛出了一个极关键的概念：**非确定性指令（Non-deterministic）** vs **确定性指令（Deterministic）**。

以前大家习惯把所有规矩全塞进 `CLAUDE.md`，甚至在前面狂加 `IMPORTANT`、`MUST`。官方文档这次说得很直白：**只要写在提示词、`CLAUDE.md` 或普通 Skill 里的规则，都是“非确定性”的——模型大概率会听，但永远不保证 100% 执行。**

如果你在一行规则前面反复加感叹号，它还是偶尔会漏掉，那不是提示词写得不够狠，而是这条规则**本来就不该留在 `CLAUDE.md` 里，应该立刻迁进 Hook 或 `deny` 权限规则**。

下面这张对照表，建议直接保存或转给一起用 Claude Code 的同事：

![软规则与硬规则分工对照图](assets/02-deterministic-vs-nondeterministic.png)

| 控制维度 | 软规则（模型自己判断） | 硬规则（Claude Code 强制执行） |
| --- | --- | --- |
| **做什么事** | 提示词、`CLAUDE.md`、自动触发的 Skills | Hooks、`disable-model-invocation` 手动 Skill |
| **能碰什么文件** | `auto` 模式的分类器判断 | `permissions.deny` 拒绝规则、严格沙箱 `/sandbox` |
| **什么时候算做完** | 让 AI 贴证据、`/goal`、`/code-review` | 单元测试、`typecheck`、`Stop` Hook 拦截 |
| **花多少钱** | 调整思考深度（effort）、模型节奏 | `-p` 配合 `--max-turns` 或 `--max-budget-usd` |
| **谁拍板合并** | AI 给出的改动总结 | Git 分支保护、人工 Code Review 批准 |

把这张表吃透，你的配置思路瞬间就清爽了：**凡是允许有例外的偏好（比如代码风格、命名习惯），留给模型自己拿主意；凡是绝对不能破的底线（比如严禁读 `.env`、改完必须过类型检查），全部交给确定性配置锁死。**

## 02 MCP 生态四大新能力：省 85% 上下文，终于敢进生产了

聊完本地规则，再看 11 月 24 日 Anthropic 刚放出的 MCP 重大升级。

目前 MCP 的月度 SDK 下载量已经突破 **7 亿次**，可用连接器超过 **10,000 个**。但过去在真实项目里挂 MCP 有四个老大难：工具定义太占上下文、复杂流程 AI 不会连贯调用、耗时任务会卡死对话、删库或扣费操作不敢放手让它跑。

这次官方一口气给出了四把钥匙：

![MCP 2026年11月底四大生产级升级架构图](assets/03-mcp-upgrades.png)

**第一，Skills over MCP（公测中，Pro/Max/Ultra 默认开启）**
以前 MCP 服务器只能告诉 Claude“我有哪些工具”，却教不会它“遇到具体业务该按什么步骤串联”。现在 MCP 服务端可以直接随工具一起下发 Skills（操作手册与最佳实践），而且**按需加载，不占平时上下文**，服务端更新后本地零配置自动同步。Shopify、HubSpot、Atlassian 已经率先接入。

**第二，Tool Search 按需检索工具定义（上下文直降 85%+）**
多服务场景下，以前一开会话所有 MCP 工具说明全灌进上下文；现在开启工具按需检索后，只在真正需要时加载对应定义，官方实测在多 MCP 场景下**最高可削减 85% 以上的工具定义上下文占用**。

**第三，Tasks 异步长任务（正式上线）**
以前调用一个耗时工具，整个对话只能干等。现在通过 Tasks，MCP 服务可以在后台跑长时间任务甚至完整 Agent 循环，Claude 先继续干别的活，等结果跑完再自动回收。

**第四，Elicitation 关键动作中途弹窗确认（正式上线）**
这是最让开发者安心的功能：遇到花钱、删库、停服务等高危动作时，MCP 服务可以**中途暂停**，直接弹出表单或确认链接让人工拍板，确认后再从断点继续执行。比如 Supabase 在创建付费项目或执行破坏性 SQL 前会强制核验费用，Railway 在移除服务前会二次确认，GitHub 删仓库前会要求你亲手输入仓库名。此外，**File Uploads**（直接把 PDF、表格、图片传给 MCP 服务而不塞进上下文窗口）也正在陆续推送。

## 03 立刻改掉的 3 个旧习惯：瘦身、分域、加闭环

对照 11 月 28 日的新版最佳实践，下面 3 个旧习惯现在就可以直接扔掉：

**习惯一：把 `CLAUDE.md` 写成几百行的项目百科全书**
`CLAUDE.md` 每次开新会话都会全量加载，每一行都在抢模型注意力。官方明确建议**压到 200 行以内**，只写模型翻代码看不出来的东西（精确的测试/构建命令、历史遗留坑位、团队口头约定）。如果你不确定的话，可以直接在会话里跑 `/doctor` 和 `/doctor prompt-audit`，让官方自检把过时指令和矛盾规则直接揪出来删掉。

**习惯二：把所有模块的规矩混在一个文件里**
如果某条规范只针对 `src/api/` 目录下的 TypeScript 文件，别写进根目录 `CLAUDE.md`。直接建一个 `.claude/rules/api.md`，在头部加上 `paths: ["src/api/**/*.ts"]`，只有改到接口代码时才会自动加载，平时零 Token 消耗。团队的发版流程、排障手册则统统放进 `.claude/skills/<名称>/SKILL.md`，有副作用的发版 Skill 记得加上 `disable-model-invocation: true`，防止模型自作主张帮你发版。

**习惯三：等 AI 说“我改完了”，自己再手动跑测试**
模型没有可执行的校验命令时，只能凭感觉判断“看着差不多了”。新版文档最推荐的做法，是给它一个**明确返回通过或失败的检查闭环**：要么在会话里用 `/code-review`（拉起一个没看过当前对话的干净子 Agent 审 Diff）和 `/verify`（构建运行并看实际效果），要么直接用 **Stop Hook** 把类型检查锁死——只要 `tsc` 报错，Hook 返回退出码 `2` 并把报错重定向到 `stderr`，Claude Code 就会强制把它拦回去改到通过为止。

## 04 一屏可抄：3 份官方级核心配置模板（建议收藏）

为了方便直接落地，我把新版最佳实践里最核心的三份配置整理成可直接复制的最小可用版，照着放进项目根目录就能跑起来。

**模板 1：瘦身版 `CLAUDE.md`（只留 AI 翻代码找不到的 3 类信息）**

```markdown
# Commands
- Install: pnpm install
- Single test: pnpm vitest run path/to/file.test.ts
- Typecheck: pnpm tsc --noEmit

# Conventions
- 统一使用 src/lib/errors.ts 里的错误封装，禁止直接 throw 原始字符串
- src/legacy/ 仍在运行，但新功能禁止照抄里面的旧写法

# Gotchas
- 跑集成测试前必须先配置 DATABASE_URL（参考 .env.example）
```

**模板 2：`.claude/settings.json`（权限锁死敏感文件 + 改完自动格式化 + Stop Hook 强制过类型检查）**

```json
{
  "permissions": {
    "allow": ["Bash(pnpm tsc --noEmit)"],
    "ask": ["Bash(git push *)"],
    "deny": [
      "Read(./.env)",
      "Read(./.env.local)",
      "Read(./secrets/**)"
    ]
  },
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "f=$(jq -r '.tool_input.file_path') && npx prettier --write --ignore-unknown \"$f\""
          }
        ]
      }
    ],
    "Stop": [
      {
        "hooks": [
          {
            "type": "command",
            "command": "pnpm tsc --noEmit 1>&2 || exit 2"
          }
        ]
      }
    ]
  }
}
```

**模板 3：`.claude/skills/release/SKILL.md`（防误触的手动发版 Skill）**

```markdown
---
name: release
description: 执行版本发布、生成变更日志并推送 Tag 触发 CI
disable-model-invocation: true
---
1. 检查当前是否在 main 分支且工作区干净，否则立刻停下询问。
2. 运行版本更新命令并提交变更。
3. 汇总上一个 Tag 以来合并的 PR 到 CHANGELOG.md，每条一行，只写面向用户的变化。
4. 打上 v<版本号> Tag 并推送，由 CI 完成发布，禁止在本地直接 publish。
```

小贴士：如果涉及文件系统或网络级别的安全隔离，在会话里敲 `/sandbox` 开启操作系统级沙箱，配合上面的 `deny` 规则一起用，连脚本绕过读取也能一并拦住。

## 05 哪些情况下，其实没必要折腾这些配置？

配置不是越多越好。官方文档里也特别提醒了一句：**如果你手里攒了三四十条 Hook 和权限规则，多半说明你把偏好写成了硬约束，维护成本反而高于收益。**

下面两种情况，直接用 Claude Code 默认的 `auto` 模式开干就行：

**一次性小脚本或探索性原型**：写完就扔的脚本，没必要配 Stop Hook 和分域 Rules，先让它快速出结果更重要。

**纯代码阅读与方案头脑风暴**：不涉及改文件和跑命令时，直接让 Claude 采访你把需求理清并输出 `SPEC.md`，等真正开写代码时再另起一个干净会话加载配置。

---

## 写在最后

回头看 11 月底这波更新，思路其实非常清晰：**用 Skills over MCP 和按需加载把上下文压到极致，用 Hooks、Deny 规则和 Elicitation 把安全底线交给确定性代码兜底，把模型的脑力全留给真正需要判断的工程问题。**

如果你团队里也有人天天吐槽 Claude Code 烧 Token、记不住规矩，**顺手把这篇和第 1 节的「软硬规则对照表」转给同事或技术群**，帮大家少踩一半坑。

需要这套完整的配置文件包（含 `CLAUDE.md` 瘦身模板、`.claude/settings.json` 完整注释版与 Skill 模板），关注后在后台回复 **【新版配置】** 即可直接领取；也可以点左下角 **【阅读原文】** 直达 Anthropic 官方最新英文文档核对细节。

你平时用 Claude Code 最头疼的是**上下文爆炸烧钱**，还是**改完代码总漏边界条件**？欢迎在评论区聊聊，点赞最高的问题我下篇直接出实测解法。
