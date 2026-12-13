# 一人管十个AI？谷歌Antigravity教程（附配置）

> 还在编辑器里一次只盯一个 AI 敲代码、改完自己手动刷网页找 Bug？用上 **Google Antigravity 2.0** 的开发者，早就切换到“包工头模式”了——同时派出几个 AI 并行写代码、让它自己拉起 Chrome 点按钮验收、甚至定好闹钟让 AI 每天定时巡检干活。

更香的是，**只要有一个个人 Gmail 账号就能直接免费起步**（内置 Starter Pack 额度，订阅 Google AI Pro / Ultra 会自动拉高配额），还能**一键把你原来在 Claude Code、Cursor、Codex 里的 MCP、Skills 和 Rules 全搬过来**。

这篇最新版保姆级教程，不讲虚头巴脑的概念，直接拆解 **5 步上手流程、3 个最提效的王炸功能、90% 新手会踩的 Rules 静默失效大坑**，文末送你一套**一屏可抄的 `.agents/rules/` 黄金配置模板**，建议先收藏再看。

---

## 01 别再把它当普通编辑器：30 秒看懂 Antigravity 4 大形态

很多人第一次打开 Google Antigravity，以为它只是“谷歌版 Cursor”。其实升级到 2.0 之后，它已经是一整套**多智能体中央指挥部**，分成 4 个核心入口：

![Google Antigravity 官方四大形态与开发环境入口](assets/02-antigravity-surfaces.png)

- **Antigravity App（旗舰独立桌面端）**：你的总指挥中心，不依赖任何代码编辑器，专门用来**并行管理多个本地/云端 Agent**、审批计划、跑定时任务，写代码和做日常知识工作都能用。
- **Antigravity IDE 与 For IDEs 插件**：习惯传统写代码界面的，既可以装独立版 Antigravity IDE，也可以直接在 **VS Code、JetBrains、Zed、Xcode** 等 7 款主流编辑器里装官方扩展，不用换掉顺手的环境。
- **Antigravity CLI（`agy`）**：轻量级终端命令行，适合重度键盘党在 Terminal 里秒级审批代码 Diff。
- **Antigravity SDK（Python）**：给高阶玩家用代码把 Agent 编排嵌进自己的自动化系统。

**一句话选型建议**：日常主力开发，装 **Antigravity App + Antigravity IDE（或 VS Code 插件）** 组合就够了——App 负责统筹派活，IDE 负责随时切进去看代码。

---

## 02 新手 5 步极速上手：从安装到“一键搬家”只要 5 分钟

![Google Antigravity 5 步搭好 AI 军团全流程速查卡](assets/chart-01-antigravity-5steps.png)

按下面 5 步走，零踩坑跑通第一条全自动任务：

1. **下载安装**：前往 `antigravity.google/download` 下载对应 macOS / Windows / Linux 安装包。macOS 拖进应用程序即可（升级旧版时记得选“取代”而不是“保留两者”）。
2. **个人 Gmail 一键登录**：启动后点 `Continue with Google`，用个人 Gmail 登录即可拿到起步额度；企业用户再选 `Use Business Account` 绑定 Google Cloud 项目。
3. **选工作角色 + 一键迁移旧配置**：新版首次登录会让你选角色（软件工程 / 知识工作 / 数据分析 / 设计等）。选“软件工程”时，直接勾选**导入其他 AI 代理工具配置**，就能把你原本在 **Claude Code、Cursor、Codex、Gemini CLI** 配好的 MCP、Skills 和 Rules 一键迁移进来，不用重头折腾。
4. **打开界面与核心面板**：如果你装了独立 IDE，App 右上角会出现 `Open IDE` 按钮，随时在“指挥中心”和“代码编辑器”之间秒切。
5. **挂上常用 MCP 服务**：点击左下角 `Settings → Customizations`，找到 MCP Server 配置页，把你常用的 GitHub、数据库或文档检索 MCP 接进去，Agent 立刻就能读写外部系统。

![谷歌开发者生态与工程实景（Wikimedia Commons CC-BY-SA）](assets/photo-googleplex.jpg)

---

## 03 真正拉开 10 倍效率差的 3 个王炸功能

如果只拿 Antigravity 当右侧问答聊天框，那就浪费了它 80% 的功力。真正让它爽到飞起的，是下面这 3 个异步协作能力：

### 王炸 1：Artifacts（制品）异步验收，不当“监工”

传统 AI 编程最累的地方，是你得死死盯着终端滚动的每一行输出。

在 Antigravity 里，Agent 进入 Planning 模式后，会把思考过程和交付物打包成结构化的 **Artifacts（制品）**——包括 **Markdown 实施计划、可视化 Code Diff、架构图、甚至用 `/generative_ui` 生成的交互式网页小组件**。

它会在关键节点停下来等你审阅，你看完计划没问题点一下 `Proceed` 放行，有偏差直接评论打回。人只负责拍板，脏活累活全交给后台并行跑。

### 王炸 2：内置 Chrome 浏览器子代理，写完自己点按钮测

写完一个网页或后台仪表盘，以前还得你自己启动服务、打开浏览器、挨个点按钮看有没有报错。

Antigravity 可以直接拉起一个 **Chrome 浏览器子代理**（首次运行会向你申请调试权限）：它自己打开本地页面、点击搜索框、测试筛选和暗黑模式切换、抓控制台报错，并把整个**操作截图和录屏存成 Artifact** 交给你验收。有没有修好，看录屏一眼就知道，彻底告别 AI 嘴上说“已修复”的敷衍。

### 王炸 3：Schedule 定时自动任务，让 AI 到点自己干活

在主界面打开 **Schedule**，你可以像设闹钟一样给 Agent 安排一次性提醒或周期性任务——比如每天早上 9 点自动拉取 GitHub Issue 汇总优先级、每周五下午跑一遍依赖安全扫描，后台静默执行完直接把报告交到你手上。

---

## 04 90% 新手都会踩的 2 个大坑：Rules 写错直接被静默丢弃！

用久了你会发现，想让 Agent 长期遵守团队规范，不能靠每次聊天重复唠叨，得配 **Rules（规则文件）**。Antigravity 会自动扫描工作区（`AGENTS.md`、`GEMINI.md`、`.agents/rules/*.md`）和全局目录（`~/.gemini/`）的规则并注入上下文。

![Google Antigravity Rules 4 种触发模式与 2 大静默失效避坑卡](assets/chart-02-rules-4-triggers.png)

Antigravity 的 Rules 支持 **4 种精准触发机制**，选对模式能直接省掉一大半上下文 Token：

| 触发模式 (`trigger`) | 生效方式 | 最适合写什么？ |
| :--- | :--- | :--- |
| **`model_decision`** | **渐进披露（最推荐）**：默认只注入路径和一句描述，任务匹配时 Agent 才按需读取全文 | 数据库迁移、部署清单、复杂业务规范等长文档 |
| **`always_on`** | 每轮对话全量塞进系统提示词 | 极简核心铁律（建议精简后直接放根目录 `AGENTS.md`） |
| **`glob`** | 读写匹配后缀的文件时自动激活（如 `*.proto, **/*.pb.go`） | 特定语言/框架的代码风格、接口协议约束 |
| **`manual`** | 默认绝不加载，只有你在对话里手动 `@规则名` 才注入 | 发版前自查、上线审计等低频高危清单 |

**重点来了！官方明确点名、90% 新手都会默默中招的 2 个坑**：

1. **`.agents/rules/` 只扫描一级平铺目录**：如果你强迫症发作，在里面建了 `.agents/rules/frontend/react.md` 这种子文件夹，Antigravity **默认直接忽略**（除非你在 `.agents/rules.json` 里手动注册）。所有规则 `.md` 文件请直接平铺放在 `.agents/rules/` 下一层。
2. **漏写 frontmatter 或拼错大小写，直接静默丢弃且不报错**：`trigger` 必须严格用下划线小写（`model_decision`、`always_on`、`glob`、`manual`）。如果你手滑写成驼峰 `alwaysOn` 或 `modelDecision`，系统不会弹窗提醒，而是**默默把整份规则扔掉**——你以为 AI 不听话，其实是它压根没读到！

另外记住一条黄金分工：**Rule 用来写“不能破的硬约束”**（比如“禁止裸写 `useEffect`”“校验必须用 Zod”），**Skill 用来写“多步骤标准动作”**（比如“如何执行数据库迁移并回滚”），别把两者混成一锅粥。

---

## 05 一屏可抄：Antigravity 黄金目录与 Rules 配置模板（建议收藏）

下面这套结构直接建在你的项目根目录，既省 Token 又 100% 避免静默失效：

```text
your-project/
├── AGENTS.md                        # 全项目核心铁律（控制在 50 行以内，始终生效）
└── .agents/
    └── rules/
        ├── db-migration.md          # 按需加载（model_decision）
        ├── typescript-style.md      # 按文件后缀激活（glob）
        └── release-checklist.md     # 发版时手动 @ 召唤（manual）
```

**模板 1：按需加载的数据库规范（`.agents/rules/db-migration.md`）**

```yaml
---
trigger: model_decision
description: "编写或评审数据库迁移脚本、修改 SQL 表结构时自动应用"
---
# 数据库迁移铁律
1. 严禁在单次发布中直接 DROP 或重命名线上字段，必须拆分为扩列、双写、切流、清理四步。
2. 给 PostgreSQL 大表加索引必须显式加上 CONCURRENTLY，防止锁表。
3. 每次提交迁移脚本前，必须附带可执行的回滚 SQL 并在测试库验证通过。
```

**模板 2：按文件后缀自动生效的代码规范（`.agents/rules/typescript-style.md`）**

```yaml
---
trigger: glob
globs: "**/*.ts, **/*.tsx"
description: "TypeScript 与 React 前端代码硬约束"
---
# TypeScript 编写规范
1. 所有外部接口入参必须使用 zod 做运行时校验，禁止用 any 绕过类型检查。
2. 禁止在业务组件中跨模块直接引入 internal/ 内部实现。
3. 修改完组件后必须运行本地类型检查与构建命令，把真实输出贴进 Artifact 再请求验收。
```

**模板 3：交给 Antigravity 跑通端到端验收的万能指令**

```prompt
请先在 Planning 模式下给出实施计划（包含要改动的文件清单和风险点），等我点 Proceed 确认后再动手。
代码改完后，请启动本地开发服务，调用 Chrome 浏览器子代理逐项测试核心交互流程，把真实终端测试输出和关键页面截图放进 Artifacts 供我验收。
```

---

## 写在最后

从“一个对话框问一句答一句”，到用 **Google Antigravity 2.0** 同时调度多 Agent、看 Artifacts 制品拍板、靠浏览器子代理自检交付，AI 编程的玩法已经彻底换代了。

你现在主力用的是 **Cursor、Claude Code 还是 Google Antigravity**？上手过程中有没有踩过 Rules 不生效或浏览器权限的坑？欢迎在评论区聊聊，顺手把这篇和第 5 节的 **Rules 避坑模板**收藏转发给开发群！
