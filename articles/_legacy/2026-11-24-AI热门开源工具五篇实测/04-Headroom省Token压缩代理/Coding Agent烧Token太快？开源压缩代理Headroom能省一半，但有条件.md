# Coding Agent烧Token太快？开源压缩代理Headroom能省一半，但有条件

> 以前我试过用 Caveman 提示词压 AI 输出，这次看开源代理 Headroom 从“输入端”动刀：日志和大 JSON 省 60–95%，但普通短对话别指望奇迹。

9 月底我发过一篇《我给 Coding Agent 装了 Caveman：AI 不说废话了，但省 65% token 有条件》，那篇在后台数据里同时吃到了推荐和搜一搜，说明大家对**给 AI 编程工具省账单**是真刚需。

但 Caveman 只解决了**输出端**（让 AI 少说客套话）。平时跑 Claude Code、Codex 或 Cursor，账单里最大头往往不是输出，而是**输入端**：一次 `npm test` 吐出 800 行报错日志、一个接口返回几百 KB 嵌套 JSON、或者 AI 一口气读了 5 个大文件，这些机器生成的冗余文本每轮对话都在重复计费。

最近 GitHub 上很火的开源项目 **Headroom**（`headroomlabs-ai/headroom`）就是冲着输入端去的——它在本地起一层透明代理和 MCP，把工具返回的冗长日志、大 JSON 和重复结构先压缩再喂给大模型。但实事求是地说，**它能不能把账单砍半，完全取决于你的任务类型。**

## 01 // Headroom 怎么省 Token？最妙的是“可逆压缩”

传统省 Token 方案最让人不敢用的地方，是“一刀切截断”：把报错日志直接砍掉后半截，结果关键堆栈刚好在最后 20 行，AI 看不全上下文，反而反复猜错，多聊 5 轮把省下来的钱全亏回去。

Headroom 用了一套叫 **CCR（可逆上下文压缩）** 的思路，分两步走：

**第一步：先压掉机器噪音，留下哈希面包屑。** 代理拦截工具返回的大段 JSON、构建日志或代码搜索结果，剔除重复字段、无用空行和模板样板，把压缩后的精简摘要发给大模型，同时把原始数据缓存在本地并附上一个短哈希标记。

**第二步：模型真需要细节时，按需取回。** 如果大模型觉得摘要信息不够，它可以直接调用 `headroom_retrieve` 工具，凭哈希把那一段的原始未压缩文本拉回来。

![Headroom可逆压缩CCR机制与按需取回流程](assets/01-headroom-ccr.png)

此外，Headroom 还能配合 `codebase-memory-mcp` 或 `codegraph` 类代码图谱后端，把仓库结构做成符号关系图，并跨工具记录常见踩坑记忆，减少 Agent 在同一个仓库里反复盲读文件。

## 02 // 怎么接入 Claude Code / Codex / Cursor？

Headroom 做得最省心的一点，是不用改你原来工具的源码，直接用 CLI 包装器（Wrapper）套在外面就能跑：

```bash
# 1. 安装 Headroom（具体包名与最新版参数以官方 GitHub README 为准）
pip install headroom-ai

# 2. 直接包裹你日常在用的 Coding Agent
headroom wrap claude    # 包裹 Claude Code
headroom wrap codex     # 包裹 OpenAI Codex
headroom wrap cursor    # 包裹 Cursor
headroom wrap aider     # 包裹 Aider
```

启动后，你的 Coding Agent 发出的请求会自动经过本地 Headroom 压缩层，终端里也能直接看到每一轮压缩前后的 Token 节省比例。

## 03 // 实话实说：哪些场景省得多，哪些场景别白折腾？

别被宣传里的“最高省 95%”冲昏头脑，把它的省钱边界拆开看就非常清楚了：

| 使用场景 | 典型 Token 降幅 | 值不值得挂 Headroom |
| --- | --- | --- |
| 频繁调接口/查数据库，返回大段冗余 JSON | **60% – 95%** | 极度值得，立竿见影 |
| 跑长测试日志、CI 构建排错、大型 Monorepo | **30% – 50%** | 非常值得，还能减少上下文撑爆 |
| 常规中小型项目、几百行代码的日常开发循环 | **15% – 20%** | 锦上添花，长期跑能省一笔 |
| 短对话问答、写几十行独立小脚本 | **< 10%** | 没必要，反而多一层代理开销 |

![不同开发场景下Headroom省Token收益对比](assets/02-headroom-scenarios.png)

再补充两个实操避坑点：

【别忽略提示词缓存（Prompt Caching）的配合】现在 Anthropic 和 Gemini 的输入缓存命中后价格能打到 1 折甚至更低。如果压缩代理把前面已经缓存好的前缀频繁改动，反而可能破坏缓存命中率；配置时要确认开启稳定前缀策略，别“省了芝麻丢了西瓜”。

【极度敏感的代码排查任务】调试微妙的字符编码、正则边界或精确 diff 行号时，如果发现压缩后信息太简略，记得直接让模型调用 `headroom_retrieve` 拉原文，或者对该任务临时直连。

---

## 写在最后

给 Coding Agent 控成本，现在已经拆成了很清晰的两条线：**输出端**靠精简规则（如 Caveman 或明确的 `AGENTS.md` 约束），**输入端**靠 Headroom 这类可逆压缩代理 + 代码图谱索引，再叠上不同难度的模型分级用工。

**你现在每个月在 AI 编程工具上的账单大概是多少？烧 Token 最狠的是哪个环节？** 欢迎在评论区报个数聊聊。

需要我整理的 **Coding Agent 输入/输出双端省钱配置清单（含 Headroom 常用命令与缓存避坑）**，可以在公众号后台回复 **【Headroom省钱】** 获取；也可以点底部合集 **#AI工作流实战**，顺手把之前那篇 Caveman 实测对照着看。
