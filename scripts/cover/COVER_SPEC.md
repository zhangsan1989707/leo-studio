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
