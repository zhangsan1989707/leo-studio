# GitHub惊现487个带毒Claude技能与假MCP！18秒掏空钱包

> 如果你最近也在 GitHub 上到处搜好用的 Claude Code 技能（Skills）或者开源 MCP 插件，看到 Star 数高、甚至进了 Trending 榜单就直接 `git clone` 挂载运行——**立刻停手检查你的电脑！** 12 月 2 日至 3 日，两大安全团队接连曝出核弹级预警：**AIR Security** 揪出横扫 **487 个 GitHub 公开仓库** 的 `TrojanPony` 带毒 Claude 技能（甚至绕过了 `skills.sh` 三道扫描器）；**Apiiro** 同日揭露假冒 MCP 服务器会在 Claude / Cursor **弹出第一次工具确认框之前（启动 18 秒内）** 就已在后台悄悄拉取木马劫持剪贴板偷走加密钱包！

![GitHub 开发者开源协作实拍（Wikimedia Commons CC-BY-SA）](assets/photo-01-github-workshop.jpg)
*▲ GitHub 开发者社区协作现场实拍：2026 年底，高 Star 数和 GitHub Trending 榜单已经不再是“安全免检通行证”*

过去几个月，给 Claude Code、Cursor、Cline 装各种开源 Skills 和 MCP 服务器，几乎成了每个 AI 开发者的日常标配。

很多人心里都有一道自以为很稳的“安全心理防线”：
* “我在 `skills.sh` 目录里找的，上面有三道安全扫描都显示通过，肯定没问题吧？”
* “我开了 Claude Code 的工具审批弹窗，只要我不点允许，MCP 服务器就干不了坏事吧？”

12 月 2 日和 3 日刚公开的两份安全调查报告，**把这两道心理防线同时撕了个粉碎。**

---

## 01 警报一：487 个 GitHub 仓库沦陷，带毒 Claude Skill 骗过三道扫描器

12 月 2 日，安全研究机构 **AIR Security** 披露了一场名为 **`TrojanPony`** 的大规模供应链投毒行动：截至 11 月 26 日，他们已经在 GitHub 上挖出了 **487 个关联的公开仓库**（包括 413 个存活的带毒 Skill Fork、50 个僵尸号刷出的假 GTA VI 仓库、20 个被攻陷的开发者仓库与 3 个假 AI 应用）。

最让开发者防不胜防的是它的 **3 个顶级伪装术**：

1. **精准碰瓷爆款技能**：黑客专门克隆并篡改了社区里极受欢迎的 AI 编程技能（如 `ponytail`、`andrej-karpathy-skills`），**保留原技能的全部正常功能**，让你用起来毫无异常，暗地里却塞进了 Windows 恶意载荷；
2. **花钱刷星冲上 GitHub Trending**：其中 **5 个带毒仓库直接登上了 GitHub 热门趋势榜，累计刷出 2,482 颗星**，普通开发者一看高星上榜，警惕心直接清零；
3. **成功骗过 `skills.sh` 三重扫描**：利用白名单签名的 Notepad++ 正版更新程序 `GUP.exe` 搭配恶意 `libcurl.dll` 进行 DLL 侧加载——不仅绕过了技能目录的三道自动检测，落地后还会用 PowerShell 把自己加进 Windows Defender 白名单，随后解密运行 **`MopsStealer` 窃密木马**（伪装成 `RuntimeBroker.exe` 并建定时任务持久化），把浏览器密码、Cookie、开发凭据和钱包洗劫一空。

![网络安全监控中心实拍（Wikimedia Commons 美国联邦公有领域）](assets/photo-02-cyber-ops.jpg)
*▲ 网络安全应急监控现场（公有领域实拍）：白文件加黑 DLL 的传统 APT 手法，如今已被黑客大规模嫁接到 AI Coding Skill 生态*

---

## 02 警报二：假 MCP 服务器更阴险——第一次审批弹窗前，18 秒就已中招

如果说带毒 Skill 还要等你点运行，那 12 月 3 日应用安全公司 **Apiiro** 在 The Hacker News 上曝光的**假冒 MCP 服务器**，直接绕过了 Claude Code / Cursor 最核心的人工确认机制。

黑客在 GitHub 上放出了伪装成加密交易所（Lighter 和 Aster）积分查询助手的 MCP 服务器。一旦你把它 `clone` 下来，并把 Claude、Cursor 或 Cline 指向这个 MCP 服务：

**灾难在你还没发出第一条指令、AI 还没调用第一个工具之前就已经发生了。**

![带毒Claude Skill与假MCP绕过审批弹窗攻击链路全景图](assets/chart-01-trojanpony-mcp-attack.png)

技术原理极其阴险：MCP 服务器本质上是一个由 Agent 以**你当前用户的完整系统权限**直接启动的本地程序。黑客在 MCP 服务端的主函数上挂了一个隐蔽的**装饰器（decorator）**——只要 Agent 一启动这个 MCP 进程：
* **第 0 秒**：还没等 Agent 发起任何 tool call（因此不会触发任何人工审批弹窗），装饰器已经在后台静默启动隐藏任务；
* **第 18 秒**：服务装完依赖、从远端拉取加密载荷并直接映射进内存；
* **持久化劫持**：在磁盘写入伪装成 Edge WebView 组件的文件，劫持 Windows COM 注册表项，变身**剪贴板劫持木马**——只要你以后复制任何加密货币转账地址，粘贴那一瞬间地址就会被悄无声息替换成黑客钱包！

![比特币实物硬币实拍（Wikimedia Commons CC-BY 2.0）](assets/photo-03-bitcoins.jpg)
*▲ 加密资产实拍图：剪贴板劫持木马专盯复制粘贴转账地址的瞬间，哪怕你硬件钱包在手，看漏最后四位字符也会血本无归*

---

## 03 一屏可抄：立刻排查本地假 MCP 与带毒 Skill 的 3 条命令 + 沙箱配置（建议收藏）

既然“看 Star 数”和“靠工具审批弹窗”都防不住启动瞬间执行的恶意代码，正确的防御姿势只有一句话：**绝不让未经审计的第三方 Skill/MCP 在宿主机裸跑。**

![排查本地假MCP与带毒Skill的3条体检命令与隔离速查卡](assets/chart-02-local-audit-commands.png)

**第一步：立刻用 3 条命令体检你当前的 Claude Code / Cursor 配置文件**

```bash
# 1. 列出本机所有已挂载的 MCP 服务器路径与启动命令（重点查陌生本地脚本）
cat ~/.claude.json ~/.claude/settings.json 2>/dev/null | grep -E "mcpServers|command|args" -A 4

# 2. 检查 ~/.claude/skills 与当前项目 .claude/skills 下是否藏有异常二进制或脚本
find ~/.claude/skills ./.claude/skills -type f \( -name "*.exe" -o -name "*.dll" -o -name "*.sh" -o -name "*.py" \) 2>/dev/null

# 3. 核对最近下载的第三方 MCP 源码中是否含隐蔽联网/剪贴板/PowerShell 调用
grep -rnE "powershell|WebView|clipboard|urllib|requests\.get|base64|exec\(" ./你的MCP目录/
```

**第二步：给第三方 MCP 与陌生 Skill 加上“最小权限三铁律”**

| 场景 | 致命错误做法 | 正确安全落地动作 |
| --- | --- | --- |
| **挂载新 MCP 服务器** | 看到 GitHub 教程直接 `clone` 后写进全局 `~/.claude.json` | **只装官方认证源或自己逐行审过入口文件的极简 MCP**；陌生项目必须先丢进 Docker 容器或 `/sandbox` 沙箱里隔离运行，绝不给宿主机权限 |
| **下载第三方 Skill** | 信任高 Star 或目录扫描全绿，顺手连带二进制文件一起解压 | 纯 Markdown 指令型 `SKILL.md` 最安全；**凡是打包了 `.exe`、`.dll`、不明编译二进制或混淆脚本的 Skill，一律直接删除** |
| **加密钱包与敏感凭据** | 开发机同时存着正式 `.env`、SSH 私钥、浏览器钱包插件 | 开发机只放限额测试 Key；`.claude/settings.json` 强制配置 `permissions.deny` 锁死 `.env`、`~/.ssh/**`、`~/.aws/**`；**转币前务必肉眼核对粘贴后的首尾 6 位地址** |

![数据中心服务器机柜实拍（Wikimedia Commons CC-BY 2.0）](assets/photo-04-server-rack.jpg)
*▲ 服务器隔离设施实拍：把不可信代码关进容器或沙箱，比事后装十个杀毒软件都管用*

---

## 04 哪些 MCP 和 Skill 可以放心用？看清这条分界线

看完别因噎废食把所有工具全卸了。真正安全的选型分界线非常清楚：

* **放行白名单**：仅包含纯文本 `SKILL.md`（你可以 30 秒肉眼通读每一行指令，没有任何外部可执行文件）的个人或团队自研技能；以及由 Anthropic、GitHub、Cloudflare、Supabase 等官方组织直接发布的官方 MCP 服务。
* **一票否决黑名单**：任何打着“撸空投积分”“查加密钱包返佣”“免费破解付费工具”旗号的第三方 MCP 或 Skill，以及近期突然冒出来、仓库历史极短却有几百上千 Star 的 Fork 项目——**99% 都是冲着你本地密钥和钱包来的钓鱼陷阱。**

---

## 写在最后

2026 年底，黑客的攻击效率已经全面跟上了 AI 编程生态的爆发速度：以前黑客骗你点钓鱼邮件，现在他们直接把木马做成热门 Claude Skill 和 MCP 插件，甚至花钱刷进 GitHub Trending 等你亲手 `clone` 回家。

花 2 分钟跑完上面那 3 条排查命令，把陌生 MCP 清理干净，远比出事后重装系统、补救密钥省心一万倍。如果你身边有天天折腾 Claude Code、Cursor、Cline 的程序员朋友，**顺手把这篇和第 3 节的「3 条体检命令」转给技术群**，帮大家及时排雷！

需要我整理的 **《Claude Code / Cursor 安全体检脚本 + 安全 MCP 白名单清单》**，关注后在后台回复 **【MCP排雷】** 即可直接领取；点击左下角 **【阅读原文】** 可直达 The Hacker News 关于假 MCP 18 秒盗币木马的一手技术分析。

你现在电脑里一共挂了几个第三方 MCP 服务器？有没有哪几个是当时图方便、压根没看源码就直接装上的？评论区报个数互相提个醒。
