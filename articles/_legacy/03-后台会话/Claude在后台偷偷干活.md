---
title: Claude在后台偷偷干活你都不知道
date: 2026-06-07
platform: 公众号
status: draft
tags: [Claude Code, 后台会话, Agent View, 公众号]
---

# Claude 在后台偷偷干活，你都不知道

> 你去喝咖啡，它在帮你改代码。

![后台会话](assets/01-background-session.png)

有一次我给 Claude Code 下了一个大任务：重构整个认证模块。

它说："这个任务比较大，我后台跑。"

我说行。

然后我去倒了杯咖啡，刷了会手机。

回来的时候，终端右下角弹了一条通知：任务完成。

我看了一下结果：47 个文件改动，全部测试通过，还附了一份变更说明。

我什么都没等，什么都没盯。

这就是 Claude Code 的后台会话功能。

## 什么是 Agent View

Agent View 是 Claude Code 的任务管理面板。打开方式：

```bash
claude agents
```

它会显示所有正在运行的会话：

- 哪些在跑
- 哪些需要你输入
- 哪些已经完成

你可以从这个面板进入任何一个会话，查看它的状态，或者在它卡住的时候介入。

## 怎么用后台会话

### 方式一：--bg 参数

```bash
claude --bg "重构认证模块，保持向后兼容"
```

直接后台启动一个会话，你可以继续在终端干别的。

### 方式二：! 命令

在会话里用 `!` 前缀执行 shell 命令，同时保持当前会话活跃：

```
! claude --bg "跑一下测试套件"
```

### 方式三：--exec 参数

```bash
claude --exec "检查所有 TODO 并生成报告"
```

执行完自动退出，适合一次性任务。

## 多项目并行

![多项目并行](assets/02-multi-project.png)

后台会话最爽的用法是多项目并行。

你可以同时开多个后台会话，每个处理不同的项目：

```bash
# 终端 1：项目 A 的 bug 修复
claude --bg "修复登录超时问题"

# 终端 2：项目 B 的代码审查
claude --bg "审查 PR #42 的代码质量"

# 终端 3：项目 C 的文档生成
claude --bg "给 API 接口生成文档"
```

然后你去做别的事情。每个任务完成时会通知你。

## 配置技巧

### 完成时播放提示音

在 `~/.claude/settings.json` 里：

```json
{
  "notifications": {
    "sound": true
  }
}
```

这样你离开电脑也能听到任务完成。

### 自动保存

配合编辑器的自动保存（比如 Zed 每 500ms 保存），Claude 改了文件你立刻能看到。

### tmux 集成

用 tmux 管理多个后台会话：

```bash
tmux new-session -d -s claude-work "claude --bg '任务1'"
tmux new-session -d -s claude-review "claude --bg '任务2'"
```

## 一张表带走

| 方式 | 命令 | 适合场景 |
| --- | --- | --- |
| --bg | `claude --bg "任务描述"` | 后台跑大任务 |
| ! 命令 | `! claude --bg "任务"` | 当前会话里开后台 |
| --exec | `claude --exec "任务"` | 一次性任务，跑完退出 |
| Agent View | `claude agents` | 查看和管理所有会话 |
| tmux | `tmux new-session` | 多终端多任务管理 |

## 最后留一句

以前写代码是一个人盯着一个终端。

现在是一个人管着一群 Claude 会话，每个都在后台干活。

你负责想清楚要做什么，它负责去做。做完了通知你。

回复【后台会话】，我会把 Agent View 配置和多项目并行方案整理出来。
