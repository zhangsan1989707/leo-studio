# 抖音封面规范（定版 2026-12-10，hang 批准）

适用：抖音「AI 风向标」工具类视频。视频号不套此规范。

## 字体（定版，不许换）
- 主标题：优设标题黑（免费商用） `fonts/YouSheBiaoTiHei.ttf`
- 副字/标签/数字说明：阿里巴巴普惠体 3.0 Heavy（永久免费商用；不可改字形、不可注册商标、不可转售字体文件） `fonts/AlibabaPuHuiTi-Heavy.ttf`
- 备选（年轻向选题才用）：得意黑 Smiley Sans（SIL OFL 1.1） `fonts/SmileySans.ttf`
- 禁止：微软雅黑、苹方、方正收费字库、剪映会员字体直接商用。
- 字体文件随工程走（放 kepu-video/scripts/cover/fonts/），不依赖某台电脑装没装。

## 画布与安全区
- 尺寸 1080×1440（3:4），单独上传，不用截帧直出。
- 四周留白 ≥60px；上下各留 10% 安全区（底部文案条、右侧按钮会压图）。
- 配色只用：黑 #0A0A0F + 黄 #FFD400 + 青 #00E5D4（红 #FF3B30 仅 VS/警示点缀）。

## 文案规则
- 只讲一个信息。主标题 ≤7 字，副标题 ≤9 字，不加标点堆叠。
- 封面与发布标题不重复：封面给钩子，标题给承诺（星数/步骤/结果）。
- 不放个人 logo、不放账号名、不放二维码/联系方式。

## 四个模板（cover_gen.py）
| template | 用途 | 必填字段 |
|---|---|---|
| stars | 神器类主力（60%） | star, main, sub |
| vs | 免费vs收费/对比类 | left_*/right_*, main, sub |
| hook | 对比类的强钩子变体 | main, sub, left_name/right_name |
| result | AI替你干活/结果类 | main(可\n分两行), checklist(3项), star, sub |

## 生产流程（并入 kepu-video 每集）
1. 写 TASK.md 时同步定封面：选模板、先写好 cover.json 的主/副字（想不出封面钩子的选题先换选题）。
2. 成片落盘后，从成片钩子帧（第 2–4 秒或结果帧）截一张真实截图存 `assets/cover_src.png`，填进 cover.json 的 screenshot 字段。**正式封面必须用真实截图，示意框只许出现在样板阶段。**
3. 生成：`python3 scripts/cover/cover_gen.py --config episodes/<slug>/cover.json --out out/<slug>/cover.png`
4. QC 三项（不过不许排期）：
   - 缩到 200px 宽，主标题还能读清；
   - 0.3 秒测试：给没看过的人看 1 秒，能说出「讲什么」；
   - 安全区检查：文字没贴边、没被裁、主体没被播放键位置盖住。
5. 发布时上传 cover.png 作封面，并在 douyin_publish_info.txt 里写明封面文件名；发布后在复盘里记封面点击率/5 秒完播，与账号近 30 条均值比。

## 每集目录新增文件
- `episodes/<slug>/cover.json`
- `out/<slug>/cover.png`（与 final.mp4、douyin_publish_info.txt 并列）

---

# 微信视频号 · 实时新闻/突发快讯封面规范（定版 2026-12-11，hang 批准）

适用：微信视频号「实时新闻 / 突发快讯 / 科技财经大事件」类视频（如国会听证、财报暴雷、巨头反转等）。**严禁直接套用抖音工具类封面。**

## 模板与画布
- 模板名：`channels_news`（标准版型：**突发快讯红黑警报风**，即 `cover_v2_reuters_breaking` 样板）
- 尺寸：`1080×1260`（6:7 微信视频号黄金竖版比例），深黑底 `#0A0A0E`

## 字体（100% 无版权免费商用，严禁替换）
- 爆炸主标题（`main`）：优设标题黑 `fonts/YouSheBiaoTiHei.ttf`
- 顶部红条快讯（`top_bar`）、深红底框副标（`highlight`）、底部核心事实条（`summary`）：阿里巴巴普惠体 3.0 Heavy `fonts/AlibabaPuHuiTi-Heavy.ttf`
- 禁止使用苹方、微软雅黑、方正等系统/收费字体。

## 画面与视觉结构（自上而下 5 层）
1. **顶部通栏突发红条**（`y=0..94`，`#CD122E` 红底 + 8px `#FACC15` 金色底边）：居中白字写时间/场次/事件背景（如 `突发快讯  |  10天3场国会听证累计15小时`）。
2. **新闻主体人物真实网络现场图**（`y=98..818`，`1080×720`）：必须使用真实新闻现场高清照片（禁止 AI 假脸或无关人物兜底）；通过 `focus_x` / `focus_y` 保证人物面部完整居中不被遮挡，底部 `y=530..720` 平滑渐隐至 `#0A0A0E` 暗底。
3. **爆炸主标题**（`y=748`）：纯白粗黑描边 + 阴影，优设标题黑自动适配字号（建议 6~8 字，强冲击结论，如 `老黄彻底认栽！`）。
4. **深红高亮圆角块副标**（`y=920..1062`，`#D71634` 底 + `#FEF08A` 亮黄字）：普惠体 Heavy，给核心反转或规则变化（建议 7~10 字，如 `英伟达改写芯片规则`）。
5. **底部信息压缩条**（`y=1122`）：普惠体 Heavy 浅灰白字，用 `·` 分隔 3 个硬核数字/事实（如 `年薪1美元 · 弃1.89亿股权 · 海外保留永久产权`）。

## `cover.json` 配置示例与生成命令
```json
{
  "template": "channels_news",
  "top_bar": "突发快讯  |  10天3场国会听证累计15小时",
  "main": "老黄彻底认栽！",
  "highlight": "英伟达改写芯片规则",
  "summary": "年薪1美元 · 弃1.89亿股权 · 海外保留永久产权",
  "screenshot": "out/<slug>/news_photos/<photo>.jpg",
  "focus_x": 0.52,
  "focus_y": 0.42
}
```
生成命令：
```bash
/opt/homebrew/bin/python3.13 scripts/cover/cover_gen.py --config episodes/<slug>/cover.json --out out/<slug>/cover.png
```

---

# 20 款多风格封面库与按题材防重随机引擎 SOP（定版 2026-12-14，hang 批准）

为彻底解决账号主页封面同质化问题，所有新制作视频的封面统一接入 `scripts/cover/style_engine.py`（已集成进 `scripts/cover/cover_gen.py`），共内置 **20 款全网高点击热门版型（S01–S20）**，全部使用仓库内置 100% 免费商用字体（`YouSheBiaoTiHei.ttf` / `AlibabaPuHuiTi-Heavy.ttf` / `SmileySans.ttf`），并内置自动字号缩放防裁切与「近 4 期防连续撞款」随机引擎（状态记录于 `scripts/cover/.recent_styles.json`）。

## 20 款风格速查表（高清样板见 `scripts/cover/style_gallery/`）
| ID | 风格名称 | 视觉与排版特征 |
| :--- | :--- | :--- |
| `S01_editorial_magazine` | 01 杂志大刊·高定大片 | 全出血人物/主图 + 刊头细线 + 左对齐暖金大字 |
| `S02_cream_note` | 02 奶油手账·荧光干货 | 暖白方格纸底 + 荧光笔高光 + 软阴影卡片 + 彩色胶囊 |
| `S03_breaking_alert` | 03 突发红黑·硬核快讯 | 顶部警报红条 + 现场图 + 红底黄字反转框 + 事实底条 |
| `S04_diagonal_vs` | 04 斜切红蓝·极限对决 | 15° 动态斜切青红撞色 + 闪电白线 + 居中 VS 徽章 |
| `S05_big_number` | 05 巨型数字·数据震撼 | 科研蓝网格底 + 超大发光数字锚点 + 横幅配图 + 双行结论 |
| `S06_apple_bento` | 06 极简白底·Bento 卡片 | 浅灰白底 + 黑蓝极简大字 + 1+2 指标卡片网格 |
| `S07_cinematic` | 07 电影宽银幕·暗夜情绪 | 上下纯黑电影遮幅 + 宽幅画面 + 暖金字幕式排版 |
| `S08_acid_cyber` | 08 酸性荧光·街头潮酷 | 炭黑底 + 荧光绿倾斜贴纸 + 得意黑斜体 + 复古窗口框 |
| `S09_newspaper` | 09 复古头版·深度揭秘 | 颗粒感做旧报纸底 + 经典报头 + 黑框图 + 红色斜盖印章 |
| `S10_aurora_checklist` | 10 极光毛玻璃·清单痛点 | 弥散极光渐变底 + 毛玻璃卡片 + 01/02/03 彩色序号 |
| `S11_big_char_poster` | 11 抖音大字报·白底暴击 | 纯白底 + 黑框 + 超大黑红撞色文字 + 荧光黄下划线 |
| `S12_ios_notes` | 12 苹果备忘录·原生干货 | 拟真 iOS 备忘录 + 荧光高光 + 金色勾选清单 |
| `S13_torn_paper` | 13 撕纸拼贴·胶带手账 | 牛皮纸底 + 锯齿撕纸白边 + 半透明胶带 + 黄色便利贴 |
| `S14_red_yellow_viral` | 14 红黄吸睛·爆款大字人像 | 正红渐变底 + 亮黄粗描边大字 + 居中圆形人像 + 底部黄条 |
| `S15_mac_terminal` | 15 极客终端·命令行代码 | macOS 终端窗 + 绿色命令提示行 + 暗色界面嵌图 + 双指标卡 |
| `S16_polaroid` | 16 宝丽来拍立得·故事感 | 莫兰迪暗绿底 + 微倾拍立得相纸 + 得意黑手写感金句 |
| `S17_popup_warning` | 17 系统弹窗·强提醒避坑 | 暗化背景 + 拟真系统警示弹窗 + 红字提醒 + 双按钮 |
| `S18_video_frame` | 18 视频号画框·横嵌竖剧场 | 藏蓝暗金竖版外框 + 中间 16:9 宽屏视频窗 + 3 词亮点标签 |
| `S19_book_quote` | 19 书页金句·留白高级感 | 米白书页底 + 红色印章 + 巨型淡灰引号 + 大留白金句 |
| `S20_quad_grid` | 20 四宫格矩阵·多图盘点 | 2×2 四图网格 + 独立编号角标 + 中央悬浮黑金标题横幅 |

## 按题材自动随机风格池（`GENRE_STYLE_POOLS`）
| `genre` | 适用题材 | 随机风格池 |
| :--- | :--- | :--- |
| `ai_tool` | AI / GitHub 开源神器 | `S06`, `S02`, `S08`, `S15`, `S12` |
| `science` | 好奇科普 / 生命 / 物理 | `S05`, `S18`, `S09`, `S13`, `S02` |
| `math_geo` | 数学 / 几何奇观 | `S05`, `S18`, `S04`, `S09` |
| `psych` | 人性心理 / 认知痛点 | `S11`, `S07`, `S19`, `S17`, `S09` |
| `emotion` | 情感治愈 / 亲情 / 视觉散文 | `S07`, `S16`, `S19`, `S01`, `S13` |
| `news` | 实时新闻 / 财经大事件 | `S03`, `S09`, `S14` |
| `bio` | 人物传记 / 名人金句 | `S01`, `S14`, `S19`, `S11` |
| `vs` | 横评对比 / 真相辟谣 | `S04`, `S11`, `S17`, `S05` |
| `list` | 合集盘点 / 避坑清单 | `S10`, `S12`, `S20`, `S02`, `S17` |

## 新剧集标准调用命令（SOP）
```bash
# 按题材自动随机选风格（自动避开最近 4 期用过的版型），并一键生成 3:4 + 6:7 + 4:3 全尺寸封面
/opt/homebrew/bin/python3.13 scripts/cover/cover_gen.py \
  --config episodes/<slug>/cover.json \
  --out out/<slug>/cover.png \
  --genre science \
  --all-ratios
```
- `cover.json` 填 `"template": "auto"` 与 `"genre": "<题材>"` 即可自动随机；如需锁定某款版型，直接填 `"template": "S05_big_number"` 或传 `--template S05_big_number`。
- `--all-ratios` 会同步在输出目录生成 `cover.png`（3:4 1080×1440）、`cover_shipinhao_3x4.png`、`cover_shipinhao_6x7.png`（1080×1260 无损边沿延展）与 `cover_shipinhao_4x3.png`（1440×1080 分享卡）。


