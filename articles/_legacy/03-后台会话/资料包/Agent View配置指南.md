# Agent View 配置指南

## 开启后台会话

```bash
# 后台启动
claude --bg "任务描述"

# 一次性任务
claude --exec "任务描述"

# 查看所有会话
claude agents
```

## 配置通知

```json
{
  "notifications": {
    "sound": true,
    "desktop": true
  }
}
```

## tmux 多任务管理

```bash
tmux new-session -d -s task1 "claude --bg '任务1'"
tmux new-session -d -s task2 "claude --bg '任务2'"
tmux ls
```
