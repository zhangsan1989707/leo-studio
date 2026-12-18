# 横屏知识纪录片（`engines/knowledge-video`）视频号发布排期

> **权威排期表**（供其他发布 Agent / 工作台直接读取执行）  
> **最后核对**：2026-12-18（已结合工作台 Growth OS 配额、4 周格式冻结规则与近 14 天实测数据完成最优时段校准）

## 一、排期策略与工作台规则核对

1. **今日（2026-12-18）不加发，明日（周六）正式起跑**
   - 今日午间 `12:00 BJT` 已实发《自然子刊重磅：不是饿死癌细胞，而是用糖撑爆它》（占满 `hard_max = 1`）。近 14 天后台实测显示单日双发 5 次全被分流（晚间第 2 条均在 262–467 播），因此严格执行**单日单发**。
2. **分时段最优配置（已全部同步至工作台与 Growth OS）**
   - **周六 / 周日 / 元旦假期 → `10:30 BJT` 单发**：对标账号周末上午单发破千纪录（周六 `11:31` 1,449 播、周日 `10:00` 《灯塔》3,624 播），吃满全天 + 晚间长尾流量。
   - **周一 ～ 周五工作日 → `20:00 BJT` 单发**：吃晚间通勤后与睡前深度观看窗口。
   - 全程任意相邻两条发布间隔 **14.5h ～ 33.5h**（严格大于工作台 `min_interval_hours = 12.0h`）。
3. **目标平台锁定：仅发微信视频号（`leohang·现象背面`）**
   - 依据 `config/growth/format_lock.json`（冻结期 `2026-12-16` ～ `2027-01-13`），本批 16:9 深度知识片不排抖音。
4. **历史已发防重**
   - `001-friendship-paradox`：`2026-12-17 12:00` 视频号已发（保留不删，3–4 周后可评估“听劝返场”）。
   - `002-braess-paradox`：`2026-12-17 17:00` 抖音已发、**视频号未发**，排入 `12-20（周日）10:30 BJT`。

## 二、14 天视频号排期表（2026-12-19 ～ 2027-01-01）

| 发布日期（BJT） | 黄金时段 | 期号 / Slug | 视频标题 | 风格 | 成片与发布包目录 | 备注 |
| :--- | :---: | :--- | :--- | :---: | :--- | :--- |
| **2026-12-19（周六）** | **10:30** | `004-waiting-paradox` | 为什么你等公交，总是刚走一辆？ | `spotlight` | `engines/knowledge-video/out/004-waiting-paradox/` | **明日首推**（周末上午档，已目视复核，调速仅8句） |
| **2026-12-20（周日）** | **10:30** | `002-braess-paradox` | 为什么多修一条路，反而更堵车？ | `noir-gold` | `engines/knowledge-video/out/002-braess-paradox/` | 周末出行痛点（仅发视频号，调速仅8句） |
| **2026-12-21（周一）** | 20:00 | `006-berkson-paradox` | 为什么越优秀的人，反而越容易单身？ | `spotlight` | `engines/knowledge-video/out/006-berkson-paradox/` | 婚恋高转发钩子 |
| **2026-12-22（周二）** | 20:00 | `008-regression-mean` | 为什么你夸他一句他就考砸，骂他一顿反而进步？ | `amber` | `engines/knowledge-video/out/008-regression-mean/` | 亲子/职场教育强共鸣 |
| **2026-12-23（周三）** | 20:00 | `003-survivorship-bias` | 为什么二战战机，要给没弹孔的地方加装甲？ | `atlas` | `engines/knowledge-video/out/003-survivorship-bias/` | 经典神钩子（调速仅6句） |
| **2026-12-24（周四）** | 20:00 | `005-birthday-paradox` | 为什么 23 个人里，就有一半概率同月同日生？ | `lineart` | `engines/knowledge-video/out/005-birthday-paradox/` | 平安夜聚会/饭桌破冰神题 |
| **2026-12-25（周五）** | 20:00 | `013-secretary-problem` | 为什么找对象或跳槽，错过前 37% 才是最优解？ | `moonlit` | `engines/knowledge-video/out/013-secretary-problem/` | 年底跳槽/择偶强痛点（发前建议抽听语速） |
| **2026-12-26（周六）** | **10:30** | `007-100-prisoners` | 100 个人被关进密室，为什么有 31% 的概率全员生还？ | `atlas` | `engines/knowledge-video/out/007-100-prisoners/` | 周六上午烧脑高停留神题 |
| **2026-12-27（周日）** | **10:30** | `010-kelly-criterion` | 为什么一个必赢的赌局，梭哈的人反而全都会破产？ | `noir-gold` | `engines/knowledge-video/out/010-kelly-criterion/` | 周日上午投资/凯利公式高收藏 |
| **2026-12-28（周一）** | 20:00 | `015-benford-law` | 为什么财务造假的账本，逃不过一个「数字 1」的追杀？ | `amber` | `engines/knowledge-video/out/015-benford-law/` | 年底财报/审计热点（发前建议抽听语速） |
| **2026-12-29（周二）** | 20:00 | `011-parrondo-paradox` | 两个必输的烂游戏，为什么交替玩反而能稳赢？ | `spotlight` | `engines/knowledge-video/out/011-parrondo-paradox/` | 强反常识反转 |
| **2026-12-30（周三）** | 20:00 | `014-six-degrees` | 为什么你和世界上任何一个陌生人，最多只隔 6 个人？ | `lineart` | `engines/knowledge-video/out/014-six-degrees/` | 年末人脉/社交共鸣（发前建议抽听语速） |
| **2026-12-31（周四）** | 20:00 | `009-simpson-paradox` | 为什么两项指标都输的方案，合并起来反而赢了？ | `noir-gold` | `engines/knowledge-video/out/009-simpson-paradox/` | 数据陷阱/年终复盘（发前建议抽听语速） |
| **2027-01-01（元旦）** | **10:30** | `012-schelling-model` | 为什么你只想要一点点同温层，整个城市就彻底分裂了？ | `atlas` | `engines/knowledge-video/out/012-schelling-model/` | 元旦上午深度社会思考收官 |

## 三、给发布 Agent 的标准执行说明

1. **发布前硬性核对**：确认当天视频号尚未发布其他作品（`hard_max = 1`），且距上一条发布时间 `≥ 12h`。
2. **上传与文案填写**：成片 `<slug>.mp4`、3:4 主封面 `cover.png`、4:3 分享封面 `cover-landscape.png` 及文案 `wechat_publish_info.txt` 均在对应 `out/<slug>/` 目录；**禁止**在视频号后台曲库叠加第二层 BGM（成片已内置中文配音 + 帧级拟音 + 《和乐府 - 千年之后》）。
3. **发布后回写工作台**：
   - 将 `episodes/workspace_meta.json` 对应 `<slug>.platforms.wechat` 更新为 `{"published": true, "publishedAt": "YYYY-MM-DD HH:MM"}`；
   - 将 `data/growth.sqlite3` 中 `content_platform_targets` 对应记录的 `target_status` 更新为 `'published'`。
