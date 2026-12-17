// 用法：npm run publish-pack -- <期> [<期2> ...]
// 自动生成抖音 + 微信视频号双平台发布物料包（标题、简介、精准章节、纯净话题标签、封面路径、纯音效配乐建议、置顶首评）
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { EPISODES_DIR, resolveEpisodes, ROOT } from "./episodes";

interface BeatTiming {
  id: string;
  startSec: number;
  durationSec: number;
}
interface TimingJson {
  totalSec: number;
  beats: BeatTiming[];
}
interface ScriptJson {
  id: string;
  title: string;
  subtitle?: string;
  style?: string;
  beats: { id: string; lines: string[]; emphasis?: boolean }[];
}

interface PublishMeta {
  douyinTitle: string;
  wechatShortTitle: string;
  wechatFullTitle: string;
  hookIntro: string;
  highlights: string[];
  shareCta: string;
  tags: string[];
  bgmSuggestion: string;
  pinnedComment: string;
  followupComment: string;
  chapters: { beatId: string; label: string }[];
}

const META_PRESETS: Record<string, PublishMeta> = {
  "001-friendship-paradox": {
    douyinTitle: "为什么你总觉得朋友比你受欢迎？数学证明不是你不够好",
    wechatShortTitle: "朋友总比你受欢迎 数学揭秘",
    wechatFullTitle: "《为什么你总觉得朋友比你受欢迎？》",
    hookIntro:
      "深夜刷完朋友圈，总觉得别人的生活比你热闹、好友比你多？先别焦虑，这不是你的错觉，也不是你社交能力差，而是图论里的「友谊悖论」——数学上几乎所有人都会撞上的结构性偏差。",
    highlights: [
      "1991 年社会学家 Scott Feld 论文实证：大多数人的朋友平均拥有更多朋友",
      "核心机制：社交达人节点度数极高，被重复计入了无数人的朋友圈分母",
      "破局方法：用「自己比去年」做参照系，看穿社交平台的天然放大镜",
    ],
    shareCta: "👉 转给那个老觉得自己人缘不够好的朋友，别再被算法和数学错觉内耗了",
    tags: ["友谊悖论", "硬核科普", "数学思维", "社交焦虑", "反直觉"],
    bgmSuggestion: "轻悬疑钢琴 / 极简纪录片纯音乐（抖音/视频号上传页添加，BGM 音量调至 25%–35%，保留原片 100% 碰撞与翻页音效）",
    pinnedComment:
      "💬 说实话：你刷朋友圈时，有没有突然觉得「怎么大家好像都比我热闹」？扣 1 有过，扣 2 早就免疫了。",
    followupComment:
      "💡 友谊悖论不仅出现在朋友圈，在职场人脉、微博粉丝数、甚至传染病预警模型里全都成立——高连接节点永远更容易被你「抽样」到。",
    chapters: [
      { beatId: "b01", label: "深夜刷朋友圈的错觉" },
      { beatId: "b05", label: "1991 年友谊悖论论文" },
      { beatId: "b11", label: "社交网络模型实测推演" },
      { beatId: "b25", label: "为什么大V拉高了你的参照系" },
      { beatId: "b35", label: "走出比较焦虑的 3 个方法" },
    ],
  },
  "002-braess-paradox": {
    douyinTitle: "为什么多修一条路反而更堵车？布雷斯悖论颠覆常识",
    wechatShortTitle: "多修一条路为何反而更堵车",
    wechatFullTitle: "《为什么多修一条路，反而更堵车？》",
    hookIntro:
      "早高峰堵在高架上，你一定骂过「怎么不多修一条路」。但 1968 年德国数学家布雷斯证明：在路网里加修一条 0 分钟捷径，反而会让所有人的通勤时间从 65 分钟飙升到 80 分钟——1990 年纽约封路、2003 年首尔拆高架都验证了这件事。",
    highlights: [
      "4000 辆车路网推演：修通 0 分钟捷径后，全员涌入导致耗时从 65 分钟涨到 80 分钟（+23.1%）",
      "纳什均衡陷阱：哪怕知道更堵，也没人敢独自绕回老路（单独换路耗时 85 分钟）",
      "真实城市验证：1990 年纽约封掉 42 街、2003 年首尔拆除清溪川 6 车道高架，交通反而变顺",
    ],
    shareCta: "👉 转给每天早晚高峰被堵在路上的朋友，看看为什么「越拓宽越堵」",
    tags: ["布雷斯悖论", "硬核科普", "博弈论", "纳什均衡", "反直觉"],
    bgmSuggestion: "冷峻极简电子 / 悬疑纪录片配乐（如低沉弦乐或脉冲节奏，BGM 音量调至 25%–35%，突出原片车流与高架合龙金属音效）",
    pinnedComment:
      "💬 你们城市有没有哪条「越扩建越堵」的神奇路段？评论区报个路名，看看谁最堵。",
    followupComment:
      "💡 布雷斯悖论不只发生在马路上，在电网输电、互联网路由、甚至团队协作加「快捷审批通道」时也会出现——个体最优叠加起来，常常变成集体最差。",
    chapters: [
      { beatId: "b01", label: "早高峰的灵魂拷问：多修路一定不堵吗" },
      { beatId: "b05", label: "1968 论文与 1990 纽约 42 街封路奇观" },
      { beatId: "b11", label: "4000 辆车路网模型：从 65 分钟到 80 分钟" },
      { beatId: "b24", label: "为什么没人敢回头？纳什均衡锁死" },
      { beatId: "b29", label: "首尔拆高架实证与 3 条现实破局思路" },
    ],
  },
  "003-survivorship-bias": {
    douyinTitle: "为什么二战战机要给没弹孔的地方加装甲？幸存者偏差",
    wechatShortTitle: "二战战机为何给无弹孔处加甲",
    wechatFullTitle: "《为什么二战战机，要给没弹孔的地方加装甲？》",
    hookIntro:
      "一架满身弹孔的返航轰炸机，机翼和机身每平方英尺高达 1.73–1.80 个弹孔，引擎却只有 1.11 个。军方本想给弹孔最密的地方加装甲，统计学家瓦尔德却力排众议：装甲必须加在「最干净的引擎」上——因为引擎中弹的飞机，根本没飞回来。",
    highlights: [
      "1943 年哥伦比亚大学 SRG 真实数据：返航战机引擎 1.11 / 燃油 1.55 / 机身 1.73 / 其余 1.80 孔/平方英尺",
      "200 架次模拟还原：抹掉坠毁机后，你看到的「安全区」恰恰是致命区",
      "现代三大翻车现场：辍学创业暴富、好评率陷阱、只晒盈利不晒亏损的理财分享",
    ],
    shareCta: "👉 转给爱看「成功学」或准备做重大决定的朋友，先看清看不见的分母",
    tags: ["幸存者偏差", "硬核科普", "统计学", "二战历史", "思维认知"],
    bgmSuggestion: "历史纪录片氛围弦乐 / 克制史诗脉冲（BGM 音量调至 25%–35%，让原片 36 发金属弹着点与装甲锁死音效清晰透出）",
    pinnedComment:
      "💬 你在生活或工作里，踩过最深的一次「幸存者偏差」的坑是什么？评论区聊聊避避雷。",
    followupComment:
      "💡 做任何重大决策前问自己一句：「这组样本里，哪些失败者已经沉默退场、根本没进统计表？」这一句话就能帮你避开 80% 的决策陷阱。",
    chapters: [
      { beatId: "b01", label: "满身弹孔的返航战机，装甲该加哪" },
      { beatId: "b05", label: "1943 年瓦尔德与真实弹孔密度表" },
      { beatId: "b13", label: "200 架战机模拟：消失的坠毁样本" },
      { beatId: "b25", label: "现代三大幸存者偏差陷阱" },
      { beatId: "b35", label: "看穿看不见的分母：3 步自检法" },
    ],
  },
  "004-waiting-paradox": {
    douyinTitle: "为什么你等公交总是刚走一辆？不是运气差是数学必然",
    wechatShortTitle: "等公交总刚走一辆的数学真相",
    wechatFullTitle: "《为什么你等公交，总是刚走一辆？》",
    hookIntro:
      "站牌写着「平均 10 分钟一班车」，你以为平均只要等 5 分钟，结果每次一到站就眼睁睁看它开走，一等就是十来分钟。这不是你倒霉，而是概率论里的「检查悖论」——发车间隔越不均匀，你撞进超长空窗期的概率就越大。",
    highlights: [
      "60 分钟时间尺实测：2 分钟与 18 分钟交替发车时，90% 的随机乘客都会落进 18 分钟大空窗",
      "更新理论精确公式：E[W] = μ/2 + σ²/(2μ)，泊松随机到达时平均等待直接翻倍到 10 分钟",
      "2018 年西雅图公交 GPS 实测验证：前车稍慢载客更多、后车越追越近，最终导致两车串车",
    ],
    shareCta: "👉 转给那个老抱怨自己「等车必刚走、排队必最慢」的倒霉蛋朋友",
    tags: ["等车悖论", "检查悖论", "硬核科普", "概率论", "反直觉"],
    bgmSuggestion: "都市轻快极简节拍 / 剧场感钢琴纯音乐（BGM 音量调至 25%–35%，保留原片时间尺落点雨滴与公交串车碰撞音效）",
    pinnedComment:
      "💬 等公交、等电梯、超市选收银台，哪一个最让你觉得「宇宙在针对我」？评论区投一票。",
    followupComment:
      "💡 同样是「检查悖论」，也解释了为什么你总觉得同班同学的班级人数比学校平均数大、或者为什么你随机抽查一根电池寿命总觉得比标称长——因为长区间天然更容易被随机撞中。",
    chapters: [
      { beatId: "b01", label: "站牌写 10 分钟一班，为何总等不止 5 分钟" },
      { beatId: "b05", label: "1966 费勒检查悖论与时间轴拉扯" },
      { beatId: "b10", label: "40 位乘客随机落点模拟与精确公式" },
      { beatId: "b26", label: "公交串车机制与西雅图 GPS 实测" },
      { beatId: "b35", label: "不再被等待折磨的 3 个实用策略" },
    ],
  },
  "005-birthday-paradox": {
    douyinTitle: "为什么23个人里就有一半概率同天生日？密码学也在用",
    wechatShortTitle: "23人竟有一半概率同天生日",
    wechatFullTitle: "《为什么 23 个人里，就有一半概率同月同日生？》",
    hookIntro:
      "一年 365 天，房间里只有 23 个人，你直觉觉得同月同日生的概率顶多 6%？但真实答案是 50.73%——2014 年巴西世界杯 32 支 23 人大名单里，恰好有整整 16 支球队队内撞了生日！秘密就藏在「22 次比较」和「253 对组合」的巨大落差里。",
    highlights: [
      "组合爆炸：不是「别人和你撞」（22 对，5.9%），而是「任意两人撞」（23×22÷2 = 253 对，50.73%）",
      "2014 世界杯神级实证：32 支 23 人球队中，恰好 16 支存在同月同日生队员",
      "硬核延伸：密码学「生日攻击」把哈希碰撞成本从 N 暴降到 √N，逼得安全哈希必须升到 256 位",
    ],
    shareCta: "👉 转给你们班群或部门群，只要超过 23 个人，现在就可以验证一下有没有人同一天生日",
    tags: ["生日悖论", "硬核科普", "概率论", "密码学", "反直觉"],
    bgmSuggestion: "极简科技感合成器 / 轻节奏思考纯音乐（BGM 音量调至 25%–35%，凸显原片 253 条星网连线与哈希碰撞音效）",
    pinnedComment:
      "💬 评论区现场做个实验：报出你的「月/日」，看看前 23 条评论里会不会立刻撞出同天生日！",
    followupComment:
      "💡 当人数涨到 50 人时，配对数飙到 1225 对，同日概率高达 97.04%；到 70 人就是 99.92%，几乎是必然事件。",
    chapters: [
      { beatId: "b01", label: "365 天里 23 个人，撞生日概率有多高" },
      { beatId: "b05", label: "1939 论文与 2014 世界杯 32 队实证" },
      { beatId: "b11", label: "22 条射线 vs 253 对全配对星网" },
      { beatId: "b21", label: "概率曲线拉升：23 / 50 / 70 人临界点" },
      { beatId: "b27", label: "密码学生日攻击与 3 条概率直觉升级" },
    ],
  },
};

function fmtTime(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const r = s % 60;
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
}

function buildFallbackMeta(script: ScriptJson, timing: TimingJson): PublishMeta {
  const cleanTitle = script.title.replace(/[？?]$/, "");
  const shortTitle = cleanTitle.slice(0, 15).replace(/[，,！!？?：:]/g, "");
  const n = timing.beats.length;
  const pick = (ratio: number) => timing.beats[Math.min(n - 1, Math.floor(n * ratio))].id;
  return {
    douyinTitle: script.title.slice(0, 30),
    wechatShortTitle: shortTitle.length >= 6 ? shortTitle : `${shortTitle}硬核拆解`,
    wechatFullTitle: `《${script.title}》`,
    hookIntro: `${script.beats[0]?.lines.join("") ?? ""}${script.beats[1]?.lines.join("") ?? ""}`,
    highlights: [
      `全片 ${Math.round(timing.totalSec)} 秒硬核可视化推演`,
      "全程帧级物理碰撞与动效拟音（纯音效版，无配音无BGM）",
      "结尾附可直接落地的 3 条认知自检法则",
    ],
    shareCta: "👉 转给需要的朋友，一起升级反直觉思维模型",
    tags: ["硬核科普", "思维模型", "反直觉", "知识短视频", "逻辑思维"],
    bgmSuggestion: "纪录片极简纯音乐（上传页添加，BGM 音量调至 25%–35%，保留原片 100% 碰撞与转场音效）",
    pinnedComment: "💬 看完这期，你最意外的是哪一个反转？评论区聊聊。",
    followupComment: "💡 完整公式与参考资料都已附在片尾，欢迎收藏回看。",
    chapters: [
      { beatId: timing.beats[0].id, label: "反常识开场" },
      { beatId: pick(0.15), label: "真实历史与文献出处" },
      { beatId: pick(0.35), label: "核心模型可视化推演" },
      { beatId: pick(0.72), label: "现实延伸与反转" },
      { beatId: pick(0.88), label: "3 条实用自检法则" },
    ],
  };
}

function buildForEpisode(ep: string): void {
  const epDir = join(EPISODES_DIR, ep);
  const outDir = join(ROOT, "out", ep);
  mkdirSync(outDir, { recursive: true });

  const script = JSON.parse(readFileSync(join(epDir, "script.json"), "utf8")) as ScriptJson;
  const timing = JSON.parse(readFileSync(join(epDir, "timing.json"), "utf8")) as TimingJson;
  const byId = new Map(timing.beats.map((b) => [b.id, b]));
  const meta = META_PRESETS[ep] ?? buildFallbackMeta(script, timing);

  const chapterLines = meta.chapters
    .map((c) => {
      const b = byId.get(c.beatId);
      const t = b ? fmtTime(b.startSec) : "00:00";
      return `${t} ${c.label}`;
    })
    .join("\n");

  // 每个标签后严格保留一个半角空格（含最后一个）
  const tagLine = meta.tags.map((t) => `#${t} `).join("");
  const durStr = `${Math.floor(timing.totalSec / 60)}分${Math.round(timing.totalSec % 60)}秒`;
  const videoFile = `engines/knowledge-video/out/${ep}/${ep}.mp4`;
  const coverPortrait = `engines/knowledge-video/out/${ep}/cover.png`;
  const coverLandscape = `engines/knowledge-video/out/${ep}/cover-landscape.png`;

  const douyinTxt = `============================================================
零、发布前 5 秒防呆自检（纯音效版 · 抖音上传规范）
============================================================
[ ] 成片核验：${videoFile}（1920×1080 横屏 · ${durStr} · 纯帧级碰撞/打击音效，无 BGM、无配音）
[ ] 平台配乐：在抖音发布页曲库选配 BGM，并将「原声（纯音效）」保持 100%，「配乐」音量调至 25%–35%，避免盖过画面碰撞音效
[ ] 封面上传：手动上传 3:4 竖版封面 ${coverPortrait}（绝不用系统自动截帧）
[ ] 唯一标题：直接复制下方主标题，不加营销后缀
[ ] 话题纯净：每个 #标签 后已保留半角空格（含最后一个），无 #作品由ai生成
[ ] 视频章节：>60 秒横屏知识视频务必填入下方章节时间戳，助推搜索流量
[ ] 首评破冰：发布后 1 分钟内发置顶首评

============================================================
一、抖音创作者中心（Douyin）发布配置
============================================================

【1. 作品标题（≤30 字，直接复制使用）】
${meta.douyinTitle}

【2. 作品简介 + 话题标签（整段直接复制到「添加作品简介」）】
${meta.hookIntro}

核心看点：
${meta.highlights.map((h) => `• ${h}`).join("\n")}

${tagLine}

【3. 扩展信息 → 视频章节（直接逐行填入）】
${chapterLines}

【4. 封面与配乐建议】
• 推荐封面（3:4 竖版）：${coverPortrait}
• 备用封面（4:3 横版）：${coverLandscape}
• 平台配乐建议：${meta.bgmSuggestion}

【5. T+1 分钟置顶首评】
${meta.pinnedComment}

【6. T+5 分钟补刀神评】
${meta.followupComment}
`;

  const wechatTxt = `============================================================
微信视频号（WeChat Channels）发布配置 · ${ep}
============================================================

【1. 视频号短标题（严格 6–16 字，无逗号感叹号，直接填「短标题」栏）】
${meta.wechatShortTitle}

【2. 视频号完整主标题】
${meta.wechatFullTitle}

【3. 视频描述（直接复制到「视频描述」，含章节与 #话题）】
${meta.wechatFullTitle}
${meta.hookIntro}

核心要点：
${meta.highlights.map((h) => `• ${h}`).join("\n")}

${meta.shareCta}

视频章节：
${chapterLines}

${tagLine}

【4. 封面与配乐建议】
• 成片路径：${videoFile}（${durStr} · 纯帧级音效版）
• 首选封面（横屏信息流 4:3）：${coverLandscape}
• 备用封面（主页列表 3:4）：${coverPortrait}
• 平台配乐建议：${meta.bgmSuggestion}

【5. T+1 分钟置顶首评】
${meta.pinnedComment}

【6. T+5 分钟补刀神评】
${meta.followupComment}

【7. 发布破冰自检】
• 勾选「声明原创」
• 发布后 1 分钟内自点「推荐(👍)」并转发 1–2 个活跃群撬动「朋友♡」推荐池
• 同平台与上一条发布间隔 ≥ 6 小时
`;

  writeFileSync(join(outDir, "douyin_publish_info.txt"), douyinTxt, "utf8");
  writeFileSync(join(outDir, "wechat_publish_info.txt"), wechatTxt, "utf8");
  console.log(`[${ep}] 发布物料包已生成 -> out/${ep}/douyin_publish_info.txt & wechat_publish_info.txt`);
}

const args = process.argv.slice(2);
const targets = args.length ? resolveEpisodes(args) : resolveEpisodes([]);
if (!targets.length) {
  console.log("用法：npm run publish-pack -- <期> [<期2> ...]");
  process.exit(1);
}
for (const ep of targets) {
  if (ep.startsWith("000-")) continue;
  if (!existsSync(join(EPISODES_DIR, ep, "timing.json"))) continue;
  buildForEpisode(ep);
}
