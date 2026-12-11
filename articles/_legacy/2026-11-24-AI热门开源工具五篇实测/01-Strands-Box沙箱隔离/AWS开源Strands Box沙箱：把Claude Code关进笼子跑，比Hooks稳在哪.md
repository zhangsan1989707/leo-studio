# AWS开源Strands Box沙箱：把Claude Code关进笼子跑，比Hooks稳在哪

> 给 AI 编程工具装 Hooks 只是门前安检，Strands Box 直接在操作系统层把它关进了带凭证隔离的笼子。

上一篇聊完怎么给 Claude Code 挂 3 个 `PreToolUse` Hook 防误删和防泄密后，好几个做运维的朋友在后台问我同一个问题：如果 AI 绕过 `rm` 命令，写了一段 Python 脚本去 `os.remove()`，或者偷偷把 `.env` 的内容 `curl` 到外网，Shell 关键词拦截岂不是失效了？

确实会失效。正则拦命令行，防的是常规失误，防不住绕过。

最近 AWS 刚以 Apache 2.0 协议开源了一套专门给 Coding Agent 用的本地沙箱 **Strands Box**（配套还有基于 Gemma 4 的决策模型 **Strands Decider v2**）。把它的机制拆完以后，我发现它解决的正好是 Hooks 管不到的那一截：**不靠笨重的 Docker，直接用操作系统级沙箱（macOS Seatbelt / Linux 隔离）把 Claude Code、Codex 关进笼子，再配一套有状态的策略引擎，连 API 密钥都不让 Agent 亲眼看见。**

这篇把 Strands Box 和 Hooks 的核心差异、关键机制、配置思路和适用边界一次性讲透。

## 01 // Hooks 和 Strands Box 到底差在哪？

很多人容易把“权限拦截”混为一谈。拆开看，Hooks 和 Strands Box 守的是两道完全不同的门。

Hooks 守的是 **Agent 工具调用层**。AI 调 `Bash` 或 `Write` 前，脚本检查文本参数。优点是配置轻、几行 Shell 就能写完；缺点是规则基于文本匹配，一旦 AI 换种写法（比如把命令编码、或者写临时脚本间接删文件），正则很容易漏网。

Strands Box 守的是 **操作系统内核/沙箱层**。它直接套在进程外面，默认拒绝（Default-Deny）一切未授权的文件读写、子进程执行和网络请求。哪怕 AI 写了一百行绕过脚本，只要进程试图碰未授权路径或连未知域名，操作系统直接把系统调用（syscall）拦死。

| 对比维度 | Claude Code Hooks | AWS Strands Box 沙箱 |
| --- | --- | --- |
| 拦截层级 | 应用/工具调用层（检查参数文本） | 操作系统层（macOS Seatbelt / Linux 隔离） |
| 防绕过能力 | 容易被间接脚本或别名绕过 | 进程级强制拦截，换写法照样拦死 |
| 密钥安全 | `.env` 仍在本地环境，需靠规则防读 | **外部凭证注入**，Agent 全程看不到明文 Key |
| 规则形态 | 无状态单次检查 | **Dogwood 有状态策略**（可关联前后动作） |
| 接入成本 | 极低（3 个 Bash 脚本 + JSON） | 中等（需安装 `box` CLI 并配置策略） |

![Hooks工具层拦截与Strands Box系统层隔离对比](assets/01-hooks-vs-box.png)

## 02 // Strands Box 最狠的 3 个设计

看完官方架构文档，这套开源沙箱最打动 DevOps 的不是“又一个容器封装”，而是下面这三个直击痛点的设计。

### 1. 不起笨重虚拟机，单命令直接包住 Claude Code / Codex

传统安全方案动不动让人起 Docker 或虚拟机，每次挂载本地代码库、同步 Git 凭证、映射端口都要折腾半天，最后大家嫌麻烦又切回裸奔。

Strands Box 走的是轻量 OS 级隔离路线，一条 `box` 命令就能直接把本地的 **Claude Code、Codex CLI、Kiro CLI** 套进预设 Profile 里跑“无人值守模式（YOLO Mode）”。它还能直接复用你本机已有的环境配置（比如把 Claude Code 路由到 Bedrock），同时把 `.env`、`.git/hooks` 这类高危目录锁死在只读或不可见边界之外。

```bash
# 典型启动思路：用 box 沙箱包裹本地 Coding Agent 运行
box run --profile claude-code --policy ./dogwood.policy
```

### 2. Dogwood 有状态策略引擎：能防“先读密钥再联网”

普通防火墙或静态路径白名单，只能管“能不能读文件 A”和“能不能访问域名 B”。但 AI Agent 最危险的组合拳是**跨步骤数据外泄**：第一步合法读了某个包含敏感配置的文件，第二步合法发起了一个 HTTP 请求，把数据顺手带出去了。

Strands Box 内置了 AWS 开源的语义策略引擎 **Dogwood**。它支持**有状态规则（Stateful Rules）**：引擎会记住这个会话里 Agent 之前干过什么。一旦检测到 Agent 接触过敏感文件，或者累计操作次数超过阈值，后续所有外网请求直接触发阻断。

```text
# Dogwood 有状态防护逻辑示意
规则 1：默认禁止读取 ~/.ssh、~/.aws、.env、.git/hooks
规则 2：允许访问白名单域名（如 github.com、pypi.org）
规则 3：若会话中读取过敏感配置目录 -> 自动吊销当前会话的全部出站网络权限
```

### 3. 外部凭证注入：Agent 连明文 Token 都摸不到

平时我们给 Agent 配 API Key 或云账号凭证，最怕的是环境变量全暴露在子进程里，AI 一条 `env` 命令就能把所有密钥打进上下文日志。

Strands Box 把凭证彻底留在沙箱外部。Agent 进程里根本没有明文 Key；当它发起一个符合 Dogwood 策略的合法请求时，由沙箱外部代理在请求发出的那一刻动态注入凭证。这样哪怕模型被提示词注入（Prompt Injection）诱导去打印环境变量，吐出来的也全是空的。

![Strands Box凭证外部注入与Dogwood策略流程](assets/02-strands-architecture.png)

顺带一提，AWS 同期还开源了 **Strands Decider v2**（基于 Gemma 4 架构的轻量决策模型），专门用来当 Agent 环路里的“极速安检员”——不写长文，只做低延迟的工具路由、策略判断和危险操作升级（判断要不要弹窗叫人介入）。把 Box 的硬沙箱和 Decider 的快判断叠在一起，基本就是 2026 年底企业级 Agent 安全架构的标准答案。

## 03 // 怎么选？Hooks 和 Strands Box 怎么搭配？

别一上来就把所有工具全换掉，按你手头项目的风险等级分级上防线最省事：

【个人脚本 / 本地玩具项目】只配上一篇讲的 **3 个 Hooks** 就够了，5 分钟搞定，防自己手滑和 AI 抽风删目录。

【日常主力开发 / 含线上凭证的仓库】上 **Strands Box + Dogwood 策略**，把 `.env` 和云凭证移出 Agent 视野，再开无人值守长任务跑重构，心里踏实很多。

【不适合直接上的情况】如果你的项目极度依赖宿主机复杂的 GUI 交互、系统级硬件驱动，或者需要频繁动态访问几十个未知外网 API，默认拒绝（Default-Deny）策略前期调白名单会比较磨人，建议先在单个核心仓库试点。

---

## 写在最后

过去半年大家都在卷“哪个模型写代码更聪明”，到了 2026 年底，敢放手让 AI 跑通宵的人，都在补**隔离沙箱和凭证边界**这门课。

**你平时敢给 Claude Code 或 Codex 开全自动（免确认）模式吗？有没有遇到过它偷偷干出让你惊出一身冷汗的操作？** 欢迎在评论区聊聊你的经历。

想要我整理的 **Hooks + Strands Box 安全防护对照清单与策略模板**，可以在公众号后台回复 **【Strands沙箱】** 获取；也可以点底部合集 **#Claude Code 实战**，把上一篇的 3 个硬安检脚本一起收走。
