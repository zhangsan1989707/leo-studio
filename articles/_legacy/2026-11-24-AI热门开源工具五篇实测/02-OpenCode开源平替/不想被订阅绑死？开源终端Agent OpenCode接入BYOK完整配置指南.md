# 不想被订阅绑死？开源终端Agent OpenCode接入BYOK完整配置指南

> 订阅制封号焦虑、额度限流、模型锁死——MIT 开源的 OpenCode 用一套终端壳子接了 75 家模型商，怎么配最顺手？

用了一年 AI 编程工具，最让人头疼的早就不是“AI 能不能写出代码”，而是**被单一厂商锁死**：Claude 账号时不时风控限流、Codex 额度月底见底、想把简单重构切到本地 Ollama 或便宜 API 省钱，却得来回切换好几个客户端。

最近 GitHub 上热度一直居高不下的终端开源项目 **OpenCode**（MIT 协议），戳中的正好是这个痛点。它不卖模型，只做一套极轻的终端界面（TUI/CLI），主打 **BYOK（Bring Your Own Key，自带密钥）**，直接对接 75+ 模型提供商——Anthropic、OpenAI、Google Gemini、GitHub Copilot 甚至本地 Ollama 全都能往里插。

这篇把 OpenCode 的安装方式、BYOK 三种配置路径、`Plan / Build` 双模式切换和它跟 Claude Code 的真实分工边界整理成一份可直接照抄的手册。

## 01 // OpenCode 和 Claude Code 到底什么关系？

一句话定位：**Claude Code 是 Anthropic 自家的精装样板间，OpenCode 是开源社区搭的通用毛坯房，水电管线全通，你想装哪家大模型自己选。**

| 对比维度 | Claude Code | OpenCode（开源 MIT） |
| --- | --- | --- |
| 模型绑定 | 强绑定 Anthropic 模型体系 | **BYOK 支持 75+ 模型商** + 本地 Ollama |
| 计费方式 | 官方订阅或 Anthropic API | 自带任意 Key / 已有订阅 / 本地免费模型 |
| 规则文件 | `CLAUDE.md` | `/init` 自动生成 `AGENTS.md` |
| 安全模式 | 需配合权限设置或 Hooks | 原生 Tab 键秒切 **Plan（只读）/ Build（执行）** |
| 最优场景 | 深度复杂重构，预算充足 | 多模型混用、防封号兜底、私有代码跑本地模型 |

![OpenCode多模型BYOK架构与双模式切换](assets/01-opencode-byok.png)

## 02 // 3 分钟安装与 BYOK 配置（可直接照抄）

### 1. 安装 OpenCode

macOS、Linux 和 WSL 推荐直接用官方脚本或 Homebrew 安装，Node 用户也可以走 npm 全局装：

```bash
# 方式 A：官方一键脚本（推荐）
curl -fsSL https://opencode.ai/install | bash

# 方式 B：macOS / Linux Homebrew
brew install anomalyco/tap/opencode

# 方式 C：npm 全局安装
npm install -g opencode-ai

# 验证安装成功
opencode --version
```

### 2. 三种接入密钥（BYOK）的方法

装完后进入你的项目根目录，直接运行 `opencode` 就能拉起终端界面（TUI）。接模型有三种办法，按习惯选一种就行：

【交互式配置（最省事）】在 TUI 里直接敲 `/connect` 或 `/models`，列表里选厂商（Anthropic / OpenAI / Gemini / Ollama 等），粘贴 API Key 回车即用。

【环境变量注入（适合 DevOps / 多项目）】直接写进 `~/.zshrc` 或 `~/.bashrc`，OpenCode 启动时会自动识别：

```bash
export ANTHROPIC_API_KEY="sk-ant-xxx"
export OPENAI_API_KEY="sk-xxx"
export GEMINI_API_KEY="AIza-xxx"
```

【配置文件 `opencode.json`（适合分级用工）】在项目根目录或全局配置目录建一个 `opencode.json`，把“规划”和“干活”拆给不同性价比的模型：

```json
{
  "provider": "anthropic",
  "model": "claude-sonnet-4-5",
  "agents": {
    "plan": {
      "model": "google/gemini-2.5-pro"
    },
    "build": {
      "model": "anthropic/claude-sonnet-4-5"
    }
  }
}
```

### 3. 上手必用的 2 个核心指令

刚把 OpenCode 拉进一个老仓库，别急着让它改代码，先走这两步能少踩一半坑：

**第一步：敲 `/init` 自动扫描仓库。** OpenCode 会把目录结构、构建命令、测试入口自动整理成一份 `AGENTS.md` 放在根目录，后面每次对话都能直接继承项目上下文，不用反复解释“我们这个项目怎么跑测试”。

**第二步：善用 `Tab` 键切换 Plan / Build 模式。** 这是 OpenCode 我最喜欢的交互设计：按一下 `Tab` 切到 **Plan Agent（只读模式）**，它只能看代码、画方案，物理禁止改文件和跑破坏性命令；等方案确认没问题，再按一下 `Tab` 切回 **Build Agent** 放手落地。

![OpenCode Plan只读规划与Build执行切换流程](assets/02-opencode-plan-build.png)

## 03 // 哪些情况下别硬切 OpenCode？

开源平替很香，但有两个边界得提前说清楚，免得白折腾：

【重度依赖官方最新专属特性】比如 Claude Code 深度绑定的某些原生插件生态或专属上下文缓存策略，官方客户端往往迭代最快；如果你已经稳稳用着官方高阶订阅且没有封号顾虑，没必要为了开源而迁移。

【模型选型需要自己把关】BYOK 给了自由，也把“调模型”的责任交给了你。如果接了一个工具调用（Tool Calling）能力弱的小模型，OpenCode 照样会反复改错文件、陷入死循环——底盘再好，干活的模型也不能太拉胯。

我现在的用法是**主力 + 备胎双轨制**：平时深度重构继续用主力工具，但电脑里常备 OpenCode 挂着 Gemini 和本地 Ollama——一旦主力限流、或者遇到涉及公司内网敏感代码不方便传外网的活，切到 OpenCode 就能无缝续上。

---

## 写在最后

工具本身不该变成锁链。把规则沉淀在仓库的 `AGENTS.md` 里，把执行壳子换成支持 BYOK 的开源终端，哪家模型性价比高就切哪家，主动权才在自己手里。

**你现在主力用的是 Claude Code、Codex、Cursor 还是已经切到 OpenCode 这类开源平替了？最让你想换工具的痛点是什么？** 欢迎在评论区聊聊。

需要我整理的 **`opencode.json` 分级用工配置模板与常用指令速查表**，可以在公众号后台回复 **【OpenCode配置】** 获取；也可以点底部合集 **#AI工作流实战**，看更多多模型分工实战。
