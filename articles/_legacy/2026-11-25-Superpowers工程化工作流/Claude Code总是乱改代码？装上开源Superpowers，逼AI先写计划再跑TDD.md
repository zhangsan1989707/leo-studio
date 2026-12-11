# Claude Code总是乱改代码？装上开源Superpowers，逼AI先写计划再跑TDD

> 用 AI 写代码最怕它听完一句话就闷头狂改 10 个文件。最近 GitHub 爆火的开源框架 `obra/superpowers`，用 15 个自动触发的工程 Skill，把 AI 强行拉回“先对齐需求、再隔离分支、最后跑测试”的正轨。

用过 Claude Code 或 Codex 写复杂需求的人，多半都见过这个名场面：你随口提了一个功能想法，AI 根本不问边界条件，直接埋头狂写 500 行，改完一堆文件后告诉你“已完成”。结果一跑测试，老功能坏了一半，你花在修补 AI 烂摊子上的时间，比自己手写还长。

问题出在工作方式上。我们把一个能力很强的 Coding Agent 当成了“给一句提示词就立刻吐代码的打字机”，却忘了人类资深工程师干活从来不是上来就敲代码，而是先拆需求、写方案、拉分支、写测试。

最近 GitHub 上热度很高的开源项目 **`obra/superpowers`**，干的就是这件事：它把一整套软件工程纪律打包成约 15 个模块化 Skill，装进 Claude Code 或 Codex 后**按场景自动触发**，逼着 AI 先反问澄清需求、再出步骤计划、进 `git worktree` 隔离开发，最后严格按 TDD（测试驱动开发）跑通验证才准收工。

这篇把它的安装方法、核心 Skill 链路和真实适用边界整理清楚，照着配 3 分钟就能用上。

## 01 安装与跨工具接入

`obra/superpowers` 支持通过官方插件市场一键装进 Claude Code，也支持同步到 Codex、OpenCode 等其他遵循 `~/.agents/skills/` 目录规范的终端工具里。

在 Claude Code 里直接敲两行命令即可：

```bash
# 添加插件市场并安装 superpowers
/plugin marketplace add obra/superpowers-marketplace
/plugin install superpowers@superpowers-marketplace
```

如果你用的是 Codex 或其他兼容 Skills 规范的工具，把仓库里的技能目录同步到全局 `~/.agents/skills/`（或项目内技能目录）即可生效。装好后不需要背诵一堆斜杠命令，对应的 Skill 会根据你的任务阶段自动激活。

## 02 它怎么管住 AI 不乱改代码？拆解 5 步工程闭环

装上 Superpowers 后，同样给 AI 丢一个模糊需求（比如“给现有服务加上限流和熔断”），它不再急着新建文件，而是会自动按下面 5 步走完闭环：

![Superpowers 5步自动触发工程闭环](assets/01-superpowers-loop.png)

**第一步：`brainstorming`（先反问，不写代码）。** 面对开放式需求，AI 会先停下来向你提问，把目标、约束、异常边界逐条对齐，确认出一份清晰的 Spec（需求规格书）。

**第二步：`writing-plans`（拆成原子步骤）。** 拿到确认的 Spec 后，它会按 DRY 和 YAGNI 原则把实现拆成细粒度步骤清单，每一步写清改哪个文件、预期行为是什么，避免过度设计和乱改无关模块。

**第三步：`using-git-worktrees`（隔离干净工作区）。** 动手前先拉出独立的 `git worktree` 和开发分支，哪怕中途改崩了也不会污染你当前的主干工作区。

**第四步：`subagent-driven-development` + `test-driven-development`（子 Agent + 严格 TDD）。** 你点头确认计划后，它会把子任务分发给子 Agent，并强制执行红-绿-重构循环：先写一个会失败的测试（Red），验证测试确实挂了，再写最少的代码让测试通过（Green），最后做清理提交。

**第五步：`verification-before-completion` + `requesting-code-review`（验证 + 审查）。** 禁止 AI 凭感觉说“应该好了”，必须实际跑完测试拿到通过证据，再对照最初的 Spec 做一轮审查，才允许收尾合并分支。

把这 15 个核心 Skill 按高频用途归类，日常最值钱的是这 4 组：

| 分类 | 核心 Skill | 解决什么痛点 |
| --- | --- | --- |
| 需求与规划 | `brainstorming` / `writing-plans` | 防止 AI 理解偏差、上来就盲目改 10 个文件 |
| 隔离与并行 | `using-git-worktrees` / `subagent-driven-development` | 隔离主干防污染，大任务拆给独立子 Agent 跑 |
| 质量与测试 | `test-driven-development` / `verification-before-completion` | 强制先写测试再写实现，杜绝“嘴上说修好了” |
| 排错与审查 | `systematic-debugging` / `requesting-code-review` | 强制定位根因不瞎猜，交付前按需求逐项验收 |

![裸跑提示词与挂载Superpowers对比](assets/02-raw-vs-superpowers.png)

## 03 哪些场景适合用，哪些场景别硬套？

这套框架很强，但千万别所有任务都无脑全开，用之前看清两个边界：

【非常适合的场景】新增中大型功能、改动涉及 3 个以上关联文件、重构核心业务模块、或者你要让 AI 在后台无人值守跑通宵任务。前期多花 3 分钟对齐 Spec 和计划，后面能省掉 1 小时返工。

【不适合硬套的场景】改一行界面文案、调一个 CSS 间距、或者写一个 30 行的一次性数据处理脚本。这种小活如果强行走“头脑风暴 → 写计划 → 建 worktree → 写红灯测试”，交互回合变多，耗时和 Token 消耗反而比直接改高出不少。遇到小改动时，直接明确告诉 AI “跳过规划流程，直接修改这一行”即可。

---

## 写在最后

过去大家总在找“一句话让 AI 写出完美代码的神奇提示词”，用久了就会发现那东西不存在。`obra/superpowers` 之所以在开发者圈子里火起来，是因为它把答案拉回了工程常识：**把写代码的纪律固化成自动触发的流程，比寄希望于模型一次蒙对靠谱得多。**

你平时让 AI 写代码时，是更喜欢它“先问清楚、出完计划再动手”，还是“先写出一版再慢慢改”？欢迎在评论区聊聊你的习惯。

需要我整理的 **`obra/superpowers` 常用 Skill 速查表与跳过规则提示词**，可以在公众号后台回复 **【Superpowers】** 获取；也可以点底部合集 **#Claude Code 实战**，把之前的 Hooks 安检和沙箱隔离篇一起看完。
