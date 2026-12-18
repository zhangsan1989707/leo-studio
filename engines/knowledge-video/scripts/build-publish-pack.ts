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
  "006-berkson-paradox": {
    douyinTitle: "为什么越优秀的人反而越容易单身？伯克森悖论扎心真相",
    wechatShortTitle: "越优秀越易单身 伯克森悖论",
    wechatFullTitle: "《为什么越优秀的人，反而越容易单身？》",
    hookIntro:
      "总有人吐槽「好看的人都花心，性格好的都不好看」，好像老天故意把优点拆开发。其实颜值和人品本来毫无关系，让你产生互斥错觉的，是 1946 年统计学家伯克森发现的「碰撞偏倚」——你的筛选门槛，亲手切掉了左下角。",
    highlights: [
      "1946 年梅奥诊所伯克森论文：住院样本里两种独立疾病竟呈现虚假关联（4.86% vs 3.28%，全社会差 0%）",
      "200 人散点模拟：原本无关（r = +0.08），加上总分 ≥ 115 门槛后瞬间变成强烈负相关（r = -0.50）",
      "现实迁移：相亲、名企招聘、高分电影评价里的「互斥错觉」，全都是筛选框制造的假象",
    ],
    shareCta: "👉 转给那个老吐槽「好对象怎么都绝种了」的朋友，帮 TA 拆掉筛选滤镜",
    tags: ["伯克森悖论", "硬核科普", "统计学", "恋爱心理", "反直觉"],
    bgmSuggestion: "轻悬疑都市钢琴 / 极简脉冲纯音乐（BGM 音量 25%–35%，保留原片散点入场与斜线切割音效）",
    pinnedComment: "💬 你在择偶、找工作或看剧时，有没有过「怎么两样好东西总不能兼得」的错觉？评论区聊聊。",
    followupComment: "💡 200 人样本里，颜值≥80 且性格≥80 的「双高」其实有 10 人，并没有消失——只是门槛把你视野锁死在了那条倾斜的带状区里。",
    chapters: [
      { beatId: "b01", label: "为什么好看与专一似乎总不能兼得" },
      { beatId: "b05", label: "1946 梅奥诊所伯克森真实发现" },
      { beatId: "b11", label: "200 人散点模拟：r 从 +0.08 暴跌到 -0.50" },
      { beatId: "b27", label: "亲密关系、招聘与口碑里的筛选陷阱" },
      { beatId: "b35", label: "打破碰撞偏倚的 3 条清醒法则" },
    ],
  },
  "007-100-prisoners": {
    douyinTitle: "100人被关密室抽盲盒，为什么数学能给出31%全员生还率",
    wechatShortTitle: "100囚徒密室如何31%全员生还",
    wechatFullTitle: "《100 个人被关进密室，为什么有 31% 的概率全员生还？》",
    hookIntro:
      "100 个人依次进密室，每人只能翻 50 个抽屉找自己编号，只要有 1 人失败全员淘汰。随机乱抽全员生还率小数点后整整 30 个零，但 2003 年数学家竟发现一个逆天策略，把生还率硬生生拉到了 31.18%！",
    highlights: [
      "随机盲抽 vs 置换闭环：从 (1/2)^100（几乎绝对归零）暴涨到精确 31.18%（渐近 1 - ln2 = 30.69%）",
      "1000 局代码实战验证：闭环策略硬生生赢下 329 局（32.9%），核心在于把 100 次独立赌博绑成 1 次共同命运",
      "终极彩蛋：若允许提前偷偷交换任意 2 个抽屉，就能把唯一超过 50 的致命长环一刀两断，达成 100% 生还",
    ],
    shareCta: "👉 转给喜欢烧脑谜题和数学逻辑的朋友，看看他们第一反应能猜对多少生还率",
    tags: ["100囚徒问题", "硬核科普", "数学奇迹", "烧脑逻辑", "概率论"],
    bgmSuggestion: "悬疑解谜弦乐 / 科幻紧张脉冲（BGM 音量 25%–35%，突出原片 100 抽屉机械开锁与拆环切割音效）",
    pinnedComment: "💬 在看到「顺号追踪」之前，你第一反应觉得全员生还概率最高能到多少？评论区诚实作答。",
    followupComment: "💡 这道题 2003 年由计算机科学家 Anna Gál 与 Peter Bro Miltersen 提出，至今仍被公认为概率论里最反直觉的「神级脑洞」之一。",
    chapters: [
      { beatId: "b01", label: "100 人密室必死局的残酷规则" },
      { beatId: "b05", label: "2003 论文起源与随机盲抽 30 个零" },
      { beatId: "b11", label: "10×10 抽屉矩阵：顺号追踪闭环法" },
      { beatId: "b21", label: "1000 局蒙特卡洛实战验证 329 胜" },
      { beatId: "b27", label: "只换 2 个抽屉 100% 生还与 3 条启示" },
    ],
  },
  "008-regression-mean": {
    douyinTitle: "为什么你夸他一句他就考砸，骂他一顿反而进步？回归均值",
    wechatShortTitle: "夸完退步骂完进步 回归均值",
    wechatFullTitle: "《为什么你夸他一句他就考砸，骂他一顿反而进步？》",
    hookIntro:
      "孩子考了高分你一夸下次就掉分，考砸了骂一顿下次反而涨了——于是无数家长和老板深信「不能夸、得靠骂」。1973 年诺贝尔奖得主卡尼曼在以色列空军揭穿了真相：这和夸骂毫无因果，全是统计学里的「回归均值」。",
    highlights: [
      "1973 卡尼曼空军教官经典案例：完美降落背后夹着好运，下次自然回落；糟糕降落夹着霉运，下次自然反弹",
      "120 名飞行员两次成绩模拟：无任何表扬训斥，高分组（≥88）仍 92% 退步（-14.0 分），低分组（≤62）86% 进步（+14.1 分）",
      "现实三大魔咒：体育杂志封面魔咒、冠军基金次年垫底、打击式教育错觉",
    ],
    shareCta: "👉 转给家里总忍不住「夸完怕骄傲、考砸就开骂」的爸妈或团队管理者",
    tags: ["回归均值", "硬核科普", "丹尼尔卡尼曼", "心理学", "教育思维"],
    bgmSuggestion: "温暖纪录片钢琴 / 轻沉思大提琴（BGM 音量 25%–35%，保留原片 120 飞行员轨迹滑落音效）",
    pinnedComment: "💬 你有没有买过「去年第一名基金」结果今年套牢，或者小时候考好了被夸完下次就掉分？扣 1 举个手。",
    followupComment: "💡 记住一个万能公式：任何单次表现 = 真实实力 + 随机运气。评价人或资产，永远看 5 次以上的长期均值，别被单次极值牵着鼻子走。",
    chapters: [
      { beatId: "b01", label: "夸完考砸、骂完进步的诡异现象" },
      { beatId: "b05", label: "1973 卡尼曼与以色列空军教官" },
      { beatId: "b11", label: "120 名飞行员两次飞行模拟实证" },
      { beatId: "b27", label: "封面魔咒、冠军基金与教育错觉" },
      { beatId: "b35", label: "识破回归均值的 3 条实用法则" },
    ],
  },
  "009-simpson-paradox": {
    douyinTitle: "为什么两项指标都输的方案，合并起来反而赢了？辛普森悖论",
    wechatShortTitle: "分组全输合并反赢 辛普森悖论",
    wechatFullTitle: "《为什么两项指标都输的方案，合并起来反而赢了？》",
    hookIntro:
      "1986 年《英国医学杂志》公布 700 例肾结石临床对照：总账上 B 方案成功率 82.6% 碾压 A 方案 78.0%；可一旦按结石大小拆开看，小结石 A 赢（93.1% vs 86.7%），大结石 A 还赢（73.0% vs 68.8%）！到底该选谁？",
    highlights: [
      "BMJ 1986 真实临床 700 例数据：A 在小/大结石两项全胜，却在合并总表上输给 B",
      "隐藏混淆变量揭秘：A 方案接手了 75% 极难治的大结石，B 方案只接了 23% 重症，挑软柿子拉高了总均值",
      "现实高危场景：1973 伯克利招生性别歧视乌龙、电商流量结构变化、职场只看总 KPI 的考核陷阱",
    ],
    shareCta: "👉 转给天天看报表、做数据分析或写复盘 PPT 的同事，别再被合并均值骗了",
    tags: ["辛普森悖论", "硬核科普", "数据分析", "统计学", "职场思维"],
    bgmSuggestion: "暗黑财经纪录片节拍 / 冷静弦乐脉冲（BGM 音量 25%–35%，突出原片对比柱拉升与权重翻转重击音效）",
    pinnedComment: "💬 看完这组 700 人真实医院数据，如果现在你是医生，你会选总表 82.6% 的 B，还是分组全胜的 A？",
    followupComment: "💡 记住辛普森悖论的防坑口诀：看到任何「总体胜率/平均数」，先追问一句——「拆开核心难度分组后，结论还成立吗？」",
    chapters: [
      { beatId: "b01", label: "两项全输却合并反赢的临床怪象" },
      { beatId: "b05", label: "1986《英国医学杂志》700 例总账" },
      { beatId: "b11", label: "拆开大小结石：A 方案两项全胜" },
      { beatId: "b18", label: "混淆变量揭晓：75% vs 23% 重症权重" },
      { beatId: "b27", label: "伯克利乌龙、商业报表与 3 条防坑法则" },
    ],
  },
  "010-kelly-criterion": {
    douyinTitle: "为什么一个必赢的赌局，梭哈的人反而全都会破产？凯利公式",
    wechatShortTitle: "必赢赌局梭哈为何破产 凯利公式",
    wechatFullTitle: "《为什么一个必赢的赌局，梭哈的人反而全都会破产？》",
    hookIntro:
      "一枚硬币：正面资产 +50%，反面 -40%，算术期望高达 +5%，看起来是稳赚不赔的印钞机。但如果你每轮全仓梭哈，连抛 60 次后不仅发不了财，56% 的人还会跌穿本金 10% 濒临归零！1956 年贝尔实验室凯利公式给出了唯一救命仓位。",
    highlights: [
      "加法假象 vs 乘法真相：算术平均 +5%，但一赢一输连乘是 1.5 × 0.6 = 0.90，每两轮净亏 10%",
      "60 轮对数演化模拟：群体算术均值飙到 1867.9，梭哈玩家跌到 1.71，凯利最优 25% 仓位稳步涨到 116.15",
      "实战护身符：懂遍历性与「半凯利」仓位，哪怕面对正期望机会也绝不押上全部底牌",
    ],
    shareCta: "👉 转给正在投资、创业或动不动想「一把梭哈翻身」的朋友，先算清几何复利",
    tags: ["凯利公式", "硬核科普", "投资思维", "复利", "仓位管理"],
    bgmSuggestion: "金融纪录片深沉电子 / 极简紧迫弦乐（BGM 音量 25%–35%，保留原片梭哈爆仓低频撞击与金线爬升音效）",
    pinnedComment: "💬 如果真给你一个「正面 +50%、反面 -40%」的硬币，看完之前你敢押几成仓位？评论区说说。",
    followupComment: "💡 很多投资大师实战中甚至不用全凯利（25%），而是用「半凯利（12.5%）」——用极小的收益折让，换取波动率直接砍半。",
    chapters: [
      { beatId: "b01", label: "+50%/-40% 必赢硬币为何让梭哈者归零" },
      { beatId: "b05", label: "1956 贝尔实验室约翰·凯利论文" },
      { beatId: "b11", label: "60 轮模拟：1867.9 假象 vs 1.71 破产" },
      { beatId: "b22", label: "凯利 25% 最优解如何稳健复利" },
      { beatId: "b27", label: "投资、创业与人生下注的 3 条仓位法则" },
    ],
  },
  "011-parrondo-paradox": {
    douyinTitle: "两个必输的烂游戏，为什么交替玩反而能稳赢？帕隆多悖论",
    wechatShortTitle: "两个必输游戏交替竟稳赢",
    wechatFullTitle: "《两个必输的烂游戏，为什么交替玩反而能稳赢？》",
    hookIntro:
      "游戏 A 胜率 49.5% 长期必输，游戏 B 有 3 的倍数毒硬币陷阱也必输。按直觉，两个亏钱游戏混着玩只会继续亏钱——但 1996 年西班牙物理学家帕隆多证明：每步随机交替玩 A 和 B，竟然凭空生出稳定的正收益！",
    highlights: [
      "400 轮×120 步代码实测：单玩 A 平均亏 -1.20，单玩 B 平均亏 -1.29，随机交替 A+B 反赢 +0.62",
      "底层物理机制：布朗棘轮效应——坏游戏 A 的随机扰动把你推离 3 的倍数陷阱，立刻吃到游戏 B 74.5% 的好硬币",
      "跨界迁移：细胞分子马达运输、投资里的香农恶魔再平衡、用刻意扰动打破人生平台期",
    ],
    shareCta: "👉 转给喜欢硬核物理、博弈论和反常识策略的朋友，刷新对「1+1」的认知",
    tags: ["帕隆多悖论", "硬核科普", "布朗棘轮", "博弈论", "反直觉"],
    bgmSuggestion: "精密机械节拍 / 科幻极简合成器（BGM 音量 25%–35%，突出原片布朗棘轮齿轮推进与反超碰撞音效）",
    pinnedComment: "💬 两个长期必输的游戏交替玩居然能赢——你觉得现实生活里还有哪些「负负得正」的系统？",
    followupComment: "💡 帕隆多悖论最早是为了给物理学里的「布朗棘轮」找一个通俗的博弈模型，没想到直接引爆了金融再平衡、种群演化与控制论的跨界研究。",
    chapters: [
      { beatId: "b01", label: "负负得正？两个必输游戏如何交替稳赢" },
      { beatId: "b05", label: "1996 帕隆多论文与 A/B 双规则拆解" },
      { beatId: "b11", label: "400 轮×120 步实测：-1.20/-1.29 到 +0.62" },
      { beatId: "b24", label: "布朗棘轮揭秘：坏游戏 A 如何帮你脱坑" },
      { beatId: "b27", label: "分子马达、再平衡与 3 条破局思维" },
    ],
  },
  "012-schelling-model": {
    douyinTitle: "为什么你只想要一点点同温层，整个城市就彻底分裂了？",
    wechatShortTitle: "只要34%同类为何城市彻底分裂",
    wechatFullTitle: "《为什么你只想要一点点同温层，整个城市就彻底分裂了？》",
    hookIntro:
      "如果每个人都是温和派，并不排斥异类，只是希望周围邻居里至少有 1/3（34%）和自己相似——整座城市会保持和谐混居吗？1971 年诺贝尔经济学奖得主谢林用棋盘证明：只要十几轮连锁搬家，同类占比就会从 49% 暴涨到 81%，城市彻底撕裂。",
    highlights: [
      "1971 托马斯·谢林经典模型（2005 诺贝尔奖）：极度温和的微观偏好，也能涌现出极端的宏观隔离",
      "16×16 城市棋盘逐轮演示：仅设 34% 温和门槛，20 轮内同类邻居比例从 49% 飙升至 81%",
      "当代镜像：短视频信息茧房、社群温和派退场连锁反应、职场团队同质化盲区",
    ],
    shareCta: "👉 转给关心社会学、推荐算法或团队文化的朋友，看懂「信息茧房」是怎么自动锁死的",
    tags: ["谢林模型", "信息茧房", "硬核科普", "诺贝尔经济学奖", "社会学"],
    bgmSuggestion: "克制都市弦乐 / 极简思考电子（BGM 音量 25%–35%，保留原片 16×16 格子连锁搬家涟漪音效）",
    pinnedComment: "💬 你现在刷短视频或朋友圈，有没有感觉推荐给你的观点越来越像同一个同温层？",
    followupComment: "💡 谢林模型最震撼的一课：看到群体严重割裂时，不要立刻归咎于「人人都是极端分子」——很多时候，温和偏好叠加上连锁迁移，就足够把系统推过临界相变点。",
    chapters: [
      { beatId: "b01", label: "只要一点点同温层，为何城市彻底分裂" },
      { beatId: "b05", label: "1971 诺奖得主谢林与 34% 温和规则" },
      { beatId: "b11", label: "16×16 城市棋盘现场演化：49% → 81%" },
      { beatId: "b27", label: "信息茧房、温和派退场与团队盲区" },
      { beatId: "b35", label: "给世界留一扇窗：3 条破茧法则" },
    ],
  },
  "013-secretary-problem": {
    douyinTitle: "为什么找对象或跳槽，错过前37%才是最优解？秘书问题",
    wechatShortTitle: "找对象跳槽为何错过前37%最优",
    wechatFullTitle: "《为什么找对象或跳槽，错过前 37% 才是最优解？》",
    hookIntro:
      "找对象、跳槽、租房买房，最折磨人的永远是同一个问题：现在这个不错，但后面会不会有更好的？1960 年《科学美国人》著名的「秘书问题」给出了惊人的数学最优解——前 37% 只观察不拍板，之后遇到第一个打破纪录的立刻拿下！",
    highlights: [
      "精确曲线验证（n=100）：观察太短（10%）胜率仅 23%，太挑剔（80%）跌回 18%，唯独 37% 冲上 37.1% 峰顶",
      "黄金常数 1/e = 36.79%：无论候选池是 100 人还是 10 万人，最优观察期都精准锁死在前 37%",
      "现实宽容升级：若允许 50% 概率回头，观察期可缩到 25%；若只要前 10% 优秀人选，胜率超八成",
    ],
    shareCta: "👉 转给正在看房、面试或纠结「要不要再等等」的朋友，送 TA 一把 37% 标尺",
    tags: ["37%法则", "秘书问题", "硬核科普", "决策思维", "数学之美"],
    bgmSuggestion: "深夜月光钢琴 / 治愈思考纯音乐（BGM 音量 25%–35%，突出原片 24 候选人扫描与 37% 金钟锁定音效）",
    pinnedComment: "💬 你在做重要决定（找工作/租房/恋爱）时，更偏向「看太少早早定下来」，还是「挑太久错过了最好的」？",
    followupComment: "💡 37% 法则的真正智慧不是冷冰冰地拒绝前任，而是把人生决策拆成两段：前 37% 安心校准尺子、不焦虑拍板；后 63% 一旦遇到破纪录的，果断出手不内耗。",
    chapters: [
      { beatId: "b01", label: "选太早怕将就，选太晚怕错过" },
      { beatId: "b05", label: "1960 马丁·加德纳单向不可逆难题" },
      { beatId: "b11", label: "24 位候选人标杆扫描与 n=100 精确曲线" },
      { beatId: "b20", label: "自然常数倒数 1/e = 36.79% 揭秘" },
      { beatId: "b27", label: "现实宽容版与 3 条决策不内耗法则" },
    ],
  },
  "014-six-degrees": {
    douyinTitle: "为什么你和世界上任何陌生人，最多只隔6个人？小世界网络",
    wechatShortTitle: "你和任何陌生人为何只隔6人",
    wechatFullTitle: "《为什么你和世界上任何一个陌生人，最多只隔 6 个人？》",
    hookIntro:
      "地球 80 亿人，为什么 1967 年哈佛寄信实验里，一封信穿过半个美国中位数只转了 6 次手？1998 年《自然》杂志的瓦茨-斯托加茨小世界模型给出了答案：不是因为你朋友多，而是几条不起眼的「跨界弱连接」，瞬间折叠了整个地球。",
    highlights: [
      "1967 米尔格拉姆哈佛寄信实验（中位数 6 步）+ 1998《自然》小世界网络开创性论文",
      "40 节点环网代码实测：纯熟人环网平均距离 5.38 步，只需随机加 6 条跨界捷径就暴跌到 3.47 步（-36%）",
      "现实启示：职场关键机会、内容破圈爆款、乃至人类大脑神经网络，全靠「熟人高聚类 + 极少数弱连接」",
    ],
    shareCta: "👉 转给你通讯录里那位不同行业的「跨界朋友」，TA 可能就是你通往新世界的虫洞",
    tags: ["六度分隔", "小世界网络", "硬核科普", "弱连接", "复杂科学"],
    bgmSuggestion: "极简几何电子 / 空灵科技脉冲（BGM 音量 25%–35%，突出原片 6 条金色虫洞弦线弹射与折叠音效）",
    pinnedComment: "💬 回想一下：你人生里最关键的一次机会（工作、合作或贵人），是来自天天见面的密友，还是不太熟的「弱连接」？",
    followupComment: "💡 40 节点环网里只改 6 条边，平均距离就能缩短 36%——这就是为什么维护几个跨行业、跨圈层的「点头之交」，回报率常常远超在原圈子里无限内卷。",
    chapters: [
      { beatId: "b01", label: "80 亿人为何最多只隔 6 步" },
      { beatId: "b05", label: "1967 米尔格拉姆哈佛寄信实验" },
      { beatId: "b11", label: "1998《自然》小世界模型：6 条捷径缩距 36%" },
      { beatId: "b27", label: "职场弱连接、爆款破圈与大脑网络" },
      { beatId: "b35", label: "构建个人虫洞网络的 3 条建议" },
    ],
  },
  "015-benford-law": {
    douyinTitle: "为什么财务造假的账本，逃不过一个数字1的追杀？本福德定律",
    wechatShortTitle: "财务造假为何逃不过数字1追杀",
    wechatFullTitle: "《为什么财务造假的账本，逃不过一个「数字 1」的追杀？》",
    hookIntro:
      "如果让你随手翻开一本真实的公司账本，数字 1 到 9 作为首位出现的概率一样吗？直觉是各占 11.1%，可真实世界里「1 开头」竟高达 30.1%，「9 开头」只有 4.6%！美国税局和法务审计正是靠这个「本福德定律」，一抓一个准。",
    highlights: [
      "1881 纽科姆发现对数表前页最黑 + 1938 本福德收集 20,229 组真实数据证实 P(d) = log10(1 + 1/d)",
      "1000 笔自然复利账本模拟：1 开头 30.0%、9 开头 4.1%；人工假账 1 暴跌到 11.4%，4 和 5 异常凸起",
      "尺度不变性：把账本从人民币换算成美元，首位 1 依然精准锁死 30.1%——因为真实增长是「乘法」而非加法",
    ],
    shareCta: "👉 转给做财务、审计、数据分析或喜欢硬核数学探案的朋友，看看数字里的隐形指纹",
    tags: ["本福德定律", "硬核科普", "财务审计", "数学思维", "反直觉"],
    bgmSuggestion: "探案悬疑弦乐 / 财经纪录片节奏（BGM 音量 25%–35%，保留原片 1-9 瀑布柱落锤与假账警报撞击音效）",
    pinnedComment: "💬 如果让你凭空编 10 个四位数报销金额，你第一反应会写哪几个数字开头？大概率就掉进「4/5 凸起」的假账指纹里了。",
    followupComment: "💡 本福德定律背后还有一句很戳人的成长隐喻：从 1 万涨到 2 万要涨 100%，从 9 万涨到 10 万只需涨 11%——很多事都是开头最慢，熬过 1 到 2，后面就会越跑越快。",
    chapters: [
      { beatId: "b01", label: "账本首位数字不是各占 11.1%？" },
      { beatId: "b05", label: "1881 对数表奇案与 1938 本福德 20229 组数据" },
      { beatId: "b11", label: "1000 笔自然账本模拟与乘法尺度不变性" },
      { beatId: "b23", label: "假账原形毕露：1 暴跌到 11.4%" },
      { beatId: "b27", label: "法务审计实战与 3 条乘法思维法则" },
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
      "全程帧级物理碰撞拟音 + 内置背景音乐《和乐府 - 千年之后》",
      "结尾附可直接落地的 3 条认知自检法则",
    ],
    shareCta: "👉 转给需要的朋友，一起升级反直觉思维模型",
    tags: ["硬核科普", "思维模型", "反直觉", "知识短视频", "逻辑思维"],
    bgmSuggestion: "已内置默认 BGM《和乐府 - 千年之后》+ 帧级碰撞音效（上传时保持原声 100%，无需重复叠平台音乐）",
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

  const defaultBgmNote = "已内置中文配音 + 帧级碰撞音效 + 默认 BGM《和乐府 - 千年之后》（人声侧链闪避，上传时保持原声 100%，切勿重复叠加平台配乐）";

  const douyinTxt = `============================================================
零、发布前 5 秒防呆自检（中文配音 + 默认 BGM + 帧级音效 · 抖音上传规范）
============================================================
[ ] 成片核验：${videoFile}（1920×1080 横屏 · ${durStr} · 中文配音 + 帧级碰撞/打击音效 + 默认 BGM《和乐府 - 千年之后》）
[ ] 音频核验：发布页保持「原声」100%，不要再额外叠加平台 BGM（避免双轨打架）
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

【4. 封面与音频配置】
• 推荐封面（3:4 竖版）：${coverPortrait}
• 备用封面（4:3 横版）：${coverLandscape}
• 内置背景音乐：${defaultBgmNote}
• 备选纯音效配乐参考：${meta.bgmSuggestion}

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

【4. 封面与音频配置】
• 成片路径：${videoFile}（${durStr} · 中文配音 + 帧级音效 + 默认 BGM《和乐府 - 千年之后》）
• 首选封面（横屏信息流 4:3）：${coverLandscape}
• 备用封面（主页列表 3:4）：${coverPortrait}
• 内置音轨配置：${defaultBgmNote}
• 备选纯音效配乐参考：${meta.bgmSuggestion}

【5. T+1 分钟置顶首评】
${meta.pinnedComment}

【6. T+5 分钟补刀神评】
${meta.followupComment}

【7. 发布破冰自检】
• 勾选「声明原创」
• 发布后 1 分钟内自点「推荐(👍)」并转发 1–2 个活跃群撬动「朋友♡」推荐池
• 同平台与上一条发布间隔 ≥ 6 小时
`;

  const chaptersStructured = meta.chapters.map((c) => {
    const b = byId.get(c.beatId);
    const time = b ? fmtTime(b.startSec) : "00:00";
    return { beatId: c.beatId, time, label: c.label };
  });

  const douyinDescBody = `${meta.hookIntro}\n\n核心看点：\n${meta.highlights.map((h) => `• ${h}`).join("\n")}\n\n${tagLine}`;
  const wechatDescBody = `${meta.wechatFullTitle}\n${meta.hookIntro}\n\n核心要点：\n${meta.highlights.map((h) => `• ${h}`).join("\n")}\n\n${meta.shareCta}\n\n视频章节：\n${chapterLines}\n\n${tagLine}`;

  const publishMetaJson = {
    episodeId: ep,
    style: script.style ?? "classic",
    durationSec: Number(timing.totalSec.toFixed(1)),
    douyinTitle: meta.douyinTitle,
    douyinDesc: douyinDescBody,
    wechatShortTitle: meta.wechatShortTitle,
    wechatFullTitle: meta.wechatFullTitle,
    wechatDesc: wechatDescBody,
    chapters: chaptersStructured,
    chaptersText: chapterLines,
    tags: meta.tags,
    tagsLine: tagLine,
    bgmTip: defaultBgmNote,
    bgmSuggestion: meta.bgmSuggestion,
    pinnedComment: meta.pinnedComment,
    followupComment: meta.followupComment,
  };

  writeFileSync(join(outDir, "douyin_publish_info.txt"), douyinTxt, "utf8");
  writeFileSync(join(outDir, "wechat_publish_info.txt"), wechatTxt, "utf8");
  writeFileSync(join(outDir, "publish_meta.json"), JSON.stringify(publishMetaJson, null, 2) + "\n", "utf8");
  console.log(`[${ep}] 发布物料包已生成 -> out/${ep}/douyin_publish_info.txt & wechat_publish_info.txt & publish_meta.json`);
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
