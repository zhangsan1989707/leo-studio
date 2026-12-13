# ultracode 动态工作流配置指南

## 开启方式

### 方式一：关键词触发
在提示词里加入 `ultracode` 关键词：
```
ultracode 帮我扫描整个项目的安全漏洞
```

### 方式二：effort 设置
```
/effort ultracode
```
整个会话自动启用，Claude 自动判断哪些任务用工作流。

### 前置条件
- Claude Code v2.1.154+
- Pro / Max / Team / Enterprise 计划
- 在 `/config` 中开启 Dynamic workflows

## 五种模式模板

### 1. 扇出-汇聚
```
ultracode 扫描项目 src/ 目录下所有文件的 TypeScript 类型错误，
每个子目录一个 Agent 并行检查，最后汇总报告。
```

### 2. 对抗验证
```
ultracode 审查 auth 模块的安全性，
每个发现由独立 Agent 交叉验证，只报告确认的问题。
```

### 3. 锦标赛
```
ultracode 对比 React 和 Vue 在我们项目里的适配度，
从性能、生态、团队熟悉度三个维度评判，给出推荐。
```

### 4. 循环迭代
```
ultracode 修复所有 failing tests，
每个失败测试分配一个 Agent，直到全部通过。
```

### 5. 分类路由
```
ultracode 处理 GitHub issues 列表，
先按类型分类（bug/feature/question），再用不同策略处理。
```

## 成本控制

### 设定 token 预算
```
ultracode 用 10k token 做一次代码审查
```

### 先跑小范围测试
```
ultracode 先只扫描 src/utils/ 目录，看看效果
```

### 查看消耗
`/workflows` 面板实时显示每个 Agent 的 token 用量。

## 保存和复用

1. 工作流跑完后，在 `/workflows` 面板按 "s" 保存脚本
2. 脚本存放在 `~/.claude/workflows/`
3. 下次类似任务直接复用

## 配合其他命令

- `/loop` + ultracode：定时运行工作流
- `/goal` + ultracode：设定完成目标
- `/deep-research`：内置的深度研究工作流

## 注意事项

- token 消耗是普通模式的数倍
- 最多 16 个并发 Agent（受 CPU 核心数限制）
- 单次运行最多 1000 个 Agent
- 运行中断可以恢复，不需要重头开始
