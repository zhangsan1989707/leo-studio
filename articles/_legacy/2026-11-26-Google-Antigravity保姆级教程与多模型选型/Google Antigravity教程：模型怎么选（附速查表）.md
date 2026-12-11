# Google Antigravity教程：模型怎么选（附速查表）

> 装完 Google Antigravity 别只盯着默认模型硬跑。我把本机 `agy` CLI 里的 27 个模型档位、4 档思考深度和 Orchestrator 编排模式全部拆了一遍，整理出一张“看任务选模型”的实战速查表。

很多人刚装上 **Google Antigravity** 时，第一眼都会被它下拉菜单里的模型列表看懵：

Gemini 4 系列一口气摆着 Hydrogen、Neon、Carbon、Argon 四个元素周期表名字，下面还混着 `Orchestrator`、`Gemini 3.8 Flash`、Anthropic 的 `Claude Sonnet / Opus`，甚至还有 `GPT-OSS 120B`，每个模型后面还拖着 `Low / Medium / High / Extra` 四档思考级别。

![Google Antigravity 官网首页与最新 Gemini 4 Neon / Orchestrator 发布横幅](assets/01-antigravity-home.png)

结果大多数人的用法走向两个极端：要么全程挂着最贵的 Carbon / Opus High，改一行 CSS 都要等半分钟、额度半天见底；要么全程用免费轻模型，遇到跨文件重构反复翻车，修 Bug 的时间比自己手写还长。

**用好 Google Antigravity 的核心不是背参数，而是把“入口形态 + 模型档位 + 思考深度”按任务复杂度对号入座。** 这篇结合官方中文文档和我本机实测的 `agy` CLI（v1.5.16）真实截图，把安装入口、模型选型和避坑边界一次讲透。

## 01 先选对入口：Antigravity 的 4 种形态怎么挑？

在官网快速入门页能看到，Google Antigravity 不是单一软件，而是共享同一套 Agent 底座的 **4 个入口**：

![Google Antigravity 官方文档四种开发环境入口](assets/02-antigravity-surfaces.png)

**1. Antigravity App（桌面独立版，v2.5+）**：适合同时开多个项目、跑定时后台任务（Scheduled Tasks）、或者开多 Agent 并行干活。左侧管理项目和 Skills/MCP，主界面聊天执行，右侧辅助面板直接看子 Agent 进度、改动文件和终端。

**2. Antigravity CLI（`agy` 命令行，v1.2+）**：极客和 DevOps 最顺手的入口。轻量、启动快，支持直接在终端里指定模型、思考深度、沙箱和无头批处理（`agy -p`），非常适合接进自动化脚本或远程服务器。

**3. For IDEs（IDE 扩展与独立 IDE）**：覆盖 VS Code、JetBrains、Android Studio、Zed、Xcode 等 7 款主流编辑器，提供 Tab 补全、`⌘+I` 行内改写和侧边栏 Agent 模式，适合不想换编辑器习惯的人。

**4. Antigravity SDK（Python）**：面向二次开发，用代码直接调用 Agent 编排和自定义工具。

如果你是第一次上手，建议 **桌面端装 Antigravity App + 终端装 `agy` CLI**，写方案和多任务用 App，日常快修和脚本批处理敲 `agy`。

## 02 最关键一步：27 个模型档位，不同场景怎么选？

打开官方模型文档或直接在本机终端敲一行 `agy models`，能看到当前可用模型其实非常清晰：

![Google Antigravity 官方模型选择器与思考级别说明](assets/03-antigravity-models-doc.png)

![本机终端实测 agy models 返回的可用模型与档位](assets/04-agy-models-terminal.png)

别被 27 个组合吓到，真正决定你速度和账单的，其实是 **6 大类角色** + **4 档思考深度（`Low / Medium / High / Extra`）**：

**1. 日常 80% 工程主力：`Gemini 4 Neon`（默认 `Medium`，硬骨头切 `High`）**
11 月 18 日刚上的甜点主力，推理精度和响应速度最均衡。写常规业务功能、前后端联调、常规脚本开发、代码审查，闭眼挂 `Gemini 4 Neon (Medium)` 就够用，性价比最高。

**2. 极速高频琐碎活：`Gemini 4 Hydrogen`（`Low / Medium`）**
改字段名、调样式、写一次性清洗脚本、批量改配置文件这类“规则明确、要快不要慢”的活，直接切 `Hydrogen`。响应极快，额度消耗比旗舰低一截。注意别拿它去啃强约束的跨模块核心重构，容易顾头不顾尾。

**3. 硬核架构与疑难排错：`Gemini 4 Carbon` / `Argon` 或 `Claude Opus 5.5`**
涉及数据库迁移方案、并发死锁排查、大型老仓库重构时，再请旗舰出场。其中 `Carbon / Argon` 擅长长上下文全局推理；如果遇到极端讲究代码风格和精确修改的工程活，可以在同一对话里直接无缝切到 `Claude Opus 5.5` 或 `Claude Sonnet 5.5`，**上下文完全保留，不用重头解释背景**。

**4. 大任务既要稳又要快：`Orchestrator`（双模型编排）**
这是 Antigravity 里很多人忽略的隐藏王牌。选 `Orchestrator (Neon / Carbon / Argon)` 后，系统会在同一个对话里自动分工：**用顶级规划模型拆解方案、把控全局，把具体的代码读取和执行交给速度更快的执行模型**。跑复杂多步需求时，既不容易跑偏，又比全程挂旗舰省时间。

**5. 思考深度（Thinking / `--effort`）怎么调？**
大多数 Gemini 模型提供 `Low`、`Medium`（默认）、`High` 三档；`Gemini 4 Neon` 和 `Hydrogen` 额外多了第四档 **`Extra`**（CLI 里用 `--effort xhigh` 触发）。原则很简单：**90% 场景留 `Medium`；只有在写核心算法、复杂状态机或多次修不好同一个 Bug 时，才临时拉到 `High` 或 `Extra`。**

**6. 关于 `Gemini 3.8 Flash` 和 `GPT-OSS 120B`**
官方模型选择器里已经给 `Gemini 3.8 Flash` 打上了 `Leaving Soon` 标签，日常轻活直接迁移到 `Gemini 4 Hydrogen` 即可；`GPT-OSS 120B` 更适合作为特定开源偏好或备用对照。

## 03 一屏可抄：Google Antigravity 模型选型与命令速查表

建议直接收藏下面两张卡片，用的时候对照挑，基本不会再踩“杀鸡用牛刀”或“小马拉大车”的坑：

| 真实开发场景 | 推荐模型 | 思考深度 | 为什么选它 |
| --- | --- | :---: | --- |
| 改文案、调样式、写小脚本 | `Gemini 4 Hydrogen` | `Low` / `Medium` | 响应极快、额度最省，改完立刻验收 |
| 日常业务功能、接口联调、写单测 | `Gemini 4 Neon` | `Medium` | 速度与准确度最稳的“甜点主力” |
| 跨多文件复杂功能、前后端联动 | `Orchestrator (Neon)` | 自动编排 | 强模型做规划 + 快模型落地，稳且不拖沓 |
| 核心架构设计、疑难并发 Bug 排查 | `Gemini 4 Carbon` / `Argon` | `High` | 长程推理深，能看清多模块隐性依赖 |
| 极高精度代码修改 / Gemini 限流备选 | `Claude Sonnet 5.5` / `Opus 5.5` | `Medium` / `High` | 同窗口无缝切换，不丢上下文 |
| 极难算法 / 反复修不通的死磕场景 | `Gemini 4 Neon` | `Extra` (`xhigh`) | 开启最大推理预算，专为硬骨头留的底牌 |

终端党（`agy` CLI）最常用的 5 条启动与切换命令，直接复制就能跑：

```bash
# 1. 查看当前账号可用的全部模型与档位
agy models

# 2. 日常主力模式：指定 Neon + 先规划模式（动手前先给你看计划）
agy --model gemini-4-neon-medium --mode plan

# 3. 啃硬骨头：开启 Extra High 推理深度 + 沙箱隔离防误操作
agy --model gemini-4-neon-xhigh --sandbox

# 4. 接续上一次未完成的对话，无缝切到 Claude Sonnet 继续改
agy --continue --model claude-sonnet-5-5-medium

# 5. 非交互式批处理（适合放进 CI/CD 或本地定时脚本）
agy -p "检查当前目录 git diff 是否有硬编码密钥" --model gemini-4-hydrogen-low
```

进入交互界面后，还有 4 个高频斜杠命令非常实用：复杂需求先敲 `/plan` 出方案再动手；需求模糊时敲 `/grill-me` 让 AI 反过来把边界问清楚；长任务跑通宵用 `/goal`；对话太长变慢时敲 `/compact` 压缩上下文。

## 04 上手前看清这 3 个避坑边界

**坑 1：别把 `High / Extra` 当默认配置。** 推理预算拉满后，简单任务也会强行“想半天”，不仅等待体感极差，还容易过度设计——让你改个按钮颜色，它顺手帮你把整个组件库重构了一遍。

**坑 2：运行中切换模型不会立刻打断当前回合。** 官方文档明确写着：如果 Agent 正在执行当前步骤时你切了模型，它会先把当前这一步用旧模型跑完，下一轮才生效；如果想立刻切，必须先取消当前执行。

**坑 3：免费版与付费版可见模型不同。** `Free` 档位默认以轻量模型为主，想解锁 `Gemini 4 Carbon / Argon`、高配 `Claude Opus / Sonnet` 或更高的配额上限，需要绑定 Google AI Pro / Ultra 订阅或按量计费的 Google Cloud 项目。

---

## 写在最后

Google Antigravity 最大的优势，不是某一个单点模型有多无敌，而是它把 **桌面 App、终端 CLI、主流 IDE 插件、多厂商前沿模型和 Orchestrator 编排** 揉进了同一套工作流里。

花 2 分钟建好自己的选型直觉：**小活找 Hydrogen，主力用 Neon，大活开 Orchestrator，卡壳切 Carbon 或 Claude**，你会明显感觉干活节奏顺畅一大截。

如果这份选型速查表帮到了你，**顺手转给团队里正在折腾 Google Antigravity 或纠结怎么挑模型的同事和技术群**，省得大家一个个去试错烧额度。

你现在用 Antigravity 最顺手的主力模型是哪一个？有没有遇到过某个模型突然犯傻的翻车现场？欢迎在评论区聊聊。

---

**延伸获取与系列阅读：**
- 需要文中整理的 **《Google Antigravity 多模型选型矩阵 + `agy` CLI 高频命令速查卡》**（Markdown 完整版），在公众号后台回复 **【AGY指南】** 直接领取。
- 想查看最新的官方模型列表与订阅额度说明，点击文末左下角 **【阅读原文】** 直达 Google Antigravity 官方模型文档。
- 还没看前几篇实测的同学，点底部合集 **#Claude Code 实战**，把《Gemini 4 三模型 4 项目翻车实测》《Claude Code 挂完 MCP 上下文瘦身》连起来看，多工具搭配效果最好。
- **下一篇预告**：把 Google Antigravity 的 `Skills + Rules + MCP` 和本地工作区打通，打造一套真正能替你跑日常巡检和自动写周报的后台定时 Agent，关注不迷路。
