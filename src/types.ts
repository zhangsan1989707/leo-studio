/**
 * 分镜数据协议 v2 —— 「黑底黄字」爆款知识区风格
 * 所有带 `at` 字段的元素：当配音念到该关键词时才出现（音画逐字同步）。
 */
export type SceneType =
  | 'hook' // 黄金3秒：大字砸屏 + 数字冲击 + 表情贴纸
  | 'versus' // 对比 PK：上下对撞 + VS 爆闪
  | 'flow' // 原理流程：SVG 连线生长 + 光点流动
  | 'bignumber' // 巨型数字：环形仪表盘 + 计数滚动
  | 'bars' // 数据柱状对比：计数滚动 + 柱子生长
  | 'analogy' // 人话翻译：A → B 比喻变形
  | 'code' // 极客终端：逐字打字机
  | 'timeline' // 技术演进：垂直发光时间轴 + 里程碑节点
  | 'quote' // 大字金句：大佬原话 / 核心洞察引述卡片
  | 'media' // 图文展示：截图 / AI 配图 / 图表容器 + 动态推镜
  | 'video' // 全屏/画中画动态视频（Google Flow / Veo 奇观片段 + 字幕动效叠层）
  | 'stickman' // 火柴人小剧场：声画同步角色表演 + 道具 + 对话气泡
  | 'diagram' // Motion Canvas 风格高级 MG 动态架构/光流对比（取代火柴人）
  | 'collage' // 商业杂志风黄底报纸拼贴 B-roll（适合商业反转/社会实验/新闻实证）
  | 'riemann' // 黎曼猜想专属数学可视化动效：素数星点 → 波浪 → 1/2 临界线 → 零点吸附
  | 'showcase' // 工具清单/开源平替展示卡：项目标题 + 星标 + 英雄 UI + 亮点胶囊 + 优缺点实评 + 弹幕
  | 'beforeafter' // 前后对比拉帘：收费软件痛点 vs 开源免费平替实景拉帘对比
  | 'psych' // 极简暗黑心理隐喻场景：博物馆级 SVG 隐喻 + 衬线大字 + 节拍高亮
  | 'curve' // 自我认知曲线：多条流体丝带 + 达克效应动态双曲线 + 镜面/靶环/螺旋阶段动效
  | 'hexmap' // 六维人性弱点图谱：暗黑建筑感阶梯底座 + 六边形节点逐一揭示 + 光束汇聚中心
  | 'dramastage' // 暗黑剧场演绎：聚光灯轮廓人物 + 雪夜/博弈多幕分镜 + 闪白破局/剪断假设
  | 'outro'; // 总结清单 + 关注引导 + 评论区提问

export type StickmanPose =
  | 'idle'
  | 'point'
  | 'shock'
  | 'think'
  | 'shrug'
  | 'facepalm'
  | 'typing'
  | 'celebrate'
  | 'panic';

export type StickmanFace = 'happy' | 'shock' | 'think' | 'smug' | 'sweat' | 'angry' | 'deadpan';

export type StickmanProp = 'none' | 'blackboard' | 'warning' | 'lightbulb' | 'card' | 'chart';

export interface StickmanBeat {
  at?: string; // 念到该关键词时切换表情、动作、气泡与道具
  pose: StickmanPose;
  face?: StickmanFace;
  speaker?: 'host' | 'guest'; // 双人小剧场时指定发言角色
  bubble?: string; // 头顶手绘漫画气泡文案
  prop?: StickmanProp;
  propEmoji?: string;
  propTitle?: string;
  propText?: string;
  tone?: Tone;
}

export interface StickmanConfig {
  hostLabel?: string; // 主角标签，如 "科普君"
  guestLabel?: string; // 配角标签（填写后自动启用双人小剧场），如 "好奇路人"
  guestPose?: StickmanPose;
  stageTag?: string; // 右上角手绘舞台标签
  beats: StickmanBeat[];
}

export interface DiagramNode {
  icon: string;
  label: string;
  sub?: string;
}

export interface DiagramLane {
  label: string;
  status?: string;
  tone?: Tone;
  at?: string;
  nodes: DiagramNode[];
  metrics?: string[];
  blocked?: boolean;
}

export interface DiagramConfig {
  stageTag?: string;
  lanes: DiagramLane[];
  summary?: CueText;
}

export interface CollageItem {
  title: string;
  text?: string;
  stat?: string;
  tag?: string;
  src?: string; // 可选剪报配图（public/ 相对路径或外链）
  tone?: Tone;
  at?: string;
}

export interface CollageConfig {
  masthead?: string; // 报头大字，如 "AI风向标 · 深度特刊"
  issue?: string; // 期号/角标，如 "ISSUE 2026.12"
  headline: string; // 头版主标题（第 0 帧立现）
  subhead?: string; // 副标题
  palette?: 'yellow' | 'dark' | 'cream'; // 默认 'yellow'（黄底黑字商业杂志风）
  stamp?: { text: string; at?: string }; // 红色倾斜印章，如 "实测核验" / "颠覆常识"
  items: CollageItem[]; // 2~3 张剪报拼贴卡
  summary?: CueText; // 底部总结黑底黄字条
}

export interface VideoClipConfig {
  src?: string; // public/ 相对路径，如 "episodes/xxx/clips/hook.mp4"；未生成时可留空或写 "TODO:..."
  fallbackImage?: string; // 视频未就位时的兜底静图（带电影级动态推镜与缓动漂移）
  fallbackImages?: string[]; // 多张 9:16 静图自动交叉淡入切换（0 额度模拟多机位动态镜头）
  motion?: 'zoom-in' | 'zoom-out' | 'pan-up' | 'pan-down' | 'cinematic'; // 静图运镜模式，默认 cinematic
  placeholderPrompt?: string; // 占位卡片上显示的镜头提示摘要
  layout?: 'fullscreen' | 'framed'; // fullscreen: 9:16 满屏沉浸；framed: 卡片画框
  badge?: string; // 左上角角标，如 "微观视角" / "Veo 奇观还原"
  caption?: string;
  playbackRate?: number;
  muted?: boolean;
  loop?: boolean;
  startFromSec?: number;
  sourceDurationSec?: number; // 本地原片时长（秒），由 pipeline 自动探测并写入供 <Loop> 使用
}

export type PsychMetaphor =
  | 'crab_bucket'
  | 'spotlight_crowd'
  | 'eyes'
  | 'mask_detach'
  | 'ring_timer'
  | 'prism'
  | 'wave_calm'
  | 'mirror_reversal';

export interface PsychBeat {
  text: string;
  highlight?: string;
  at?: string;
  tone?: Tone;
}

export interface PsychConfig {
  metaphor: PsychMetaphor;
  headline: string;
  enSub?: string;
  subline?: string;
  citation?: string;
  highlightWord?: string;
  accentColor?: string;
  beats?: PsychBeat[];
}

export interface CurveStage {
  startSec: number;
  endSec: number;
  tag: string;           // e.g. "第一个道理"
  title: string;         // e.g. "达克效应"
  citation?: string;     // e.g. "Dunning & Kruger · 1999"
  headline?: string;     // e.g. "成绩垫底的人，以为自己超过六成人"
  stageBadge?: string;   // e.g. "愚昧山峰" | "绝望之谷" | "开悟之坡"
  badgeColor?: string;   // e.g. "#FBBF24" | "#A855F7" | "#34D399"
  perceivedStart: number; // 0..100
  perceivedEnd: number;
  actualStart: number;    // 0..100
  actualEnd: number;
  effect?: 'peak' | 'crowd_waves' | 'mirrors' | 'impostor_ring' | 'helix' | 'panorama';
  mirrorLabels?: string[]; // e.g. ["爸妈眼里的我","老师眼里的我","喜欢的人眼里的我","同事眼里的我"]
  ringText?: string;       // e.g. "都是装出来的"
}

export interface CurveConfig {
  topLabel?: string;       // e.g. "自我认知曲线"
  closingQuestion: string; // e.g. "你现在，在曲线的哪一段？"
  closingStartSec?: number;
  stages: CurveStage[];
}

export interface HexMapNode {
  type: string;     // e.g. "暴躁者"
  method: string;   // e.g. "激将法，拿下"
  revealSec: number;
  accent?: string;
}

export interface HexMapConfig {
  title: string;         // e.g. "如何拿下任何人"
  subtitle?: string;     // e.g. "读懂 6 种人性底层弱点"
  centerLabel: string;   // e.g. "拿下\n任何人"
  convergeSec: number;   // when all 6 rays converge to center
  nodes: HexMapNode[];   // 6 nodes clockwise from top
}

export interface DramaBeat {
  startSec: number;
  endSec: number;
  topText: string;       // e.g. "暴风雪夜，你开车经过一个车站"
  highlight?: string;    // crimson highlighted substring inside topText
  subText?: string;      // optional subtle caption below
  visualState:
    | 'snow_arrive'
    | 'elder_appear'
    | 'doctor_appear'
    | 'lover_appear'
    | 'dilemma_choice'
    | 'flash_mindset'
    | 'cut_assumption'
    | 'resolution_keys'
    | 'closing_quote'
    | 'table_dominant'
    | 'table_retreat'
    | 'truel_triangle'
    | 'truel_verdict';
  assumptionText?: string; // e.g. "必须我开车"
  bigTitle?: string;       // e.g. "思维定势" | "枪手博弈"
  bigEn?: string;          // e.g. "MINDSET" | "TRUEL"
}

export interface DramaStageConfig {
  story: 'blizzard_mindset' | 'table_truel';
  beats: DramaBeat[];
}

export interface SummaryCardConfig {
  title: string;
  subtitle?: string;
  items: Array<{ label: string; desc?: string; tone?: Tone }>;
}

export type ThemeId = 'dark_yellow' | 'apple' | 'claude' | 'financial' | 'terminal' | 'dark_psych';

export type Tone = 'yellow' | 'red' | 'white' | 'cyan' | 'green';

export interface WordTiming {
  text: string;
  startMs: number;
  endMs: number;
}

export interface CueText {
  text: string;
  tone?: Tone;
  at?: string;
}

export type SfxKindName =
  | 'whoosh'
  | 'swoosh'
  | 'hit'
  | 'subdrop'
  | 'pop'
  | 'tick'
  | 'ding'
  | 'chime'
  | 'riser'
  | 'cannon'
  | 'explosion'
  | 'drum'
  | 'sword';

export interface SfxCue {
  kind: SfxKindName;
  at?: string; // 念到该关键词时触发音效与震动/闪光动效
  volume?: number; // 默认 0.65
  shake?: boolean; // 是否触发镜头震动（适合炮火、爆炸、战鼓）
  flash?: boolean; // 是否触发瞬间强光闪屏（适合炮火、爆炸）
}

export interface SceneVisual {
  kicker?: string; // 角标，如「第1招」「真相」
  title?: string;
  titleAt?: string;
  emphasis?: string[]; // 字幕中需要黄色高亮的关键词
  redWords?: string[]; // 字幕中需要红色警示的关键词
  sticker?: { emoji: string; at?: string; text?: string };

  // hook / 背景路由模式（tech_docu 科技纪录片预设支持按镜切换）
  bgMode?: 'default' | 'matte' | 'image' | 'ambient';
  bgImage?: string; // 开场背景氛围实拍图（public/ 相对路径或外链）
  lines?: CueText[];
  stat?: { value: number; decimals?: number; prefix?: string; suffix?: string; label: string; at?: string };

  // versus
  left?: { name: string; tag?: string; badge?: string; points: CueText[]; at?: string };
  right?: { name: string; tag?: string; badge?: string; points: CueText[]; at?: string };
  verdict?: CueText;

  // flow
  nodes?: { icon: string; title: string; desc?: string; at?: string }[];

  // bignumber
  number?: { value: number; decimals?: number; prefix?: string; suffix?: string; label: string; ring?: number; at?: string };
  caption?: CueText;

  // bars
  bars?: { label: string; value: number; display?: string; decimals?: number; suffix?: string; tone?: Tone; at?: string }[];

  // analogy
  from?: { emoji: string; label: string; at?: string };
  to?: { emoji: string; label: string; at?: string };
  explain?: CueText;

  // code
  file?: string;
  code?: string[];

  // timeline
  events?: { year: string; title: string; desc?: string; highlight?: boolean; at?: string }[];

  // quote
  quote?: { text: string; author?: string; role?: string; badge?: string; at?: string };

  // media
  media?: {
    src: string;
    caption?: string;
    aspect?: '16:9' | '4:3' | '1:1';
    fit?: 'cover' | 'contain';
    badge?: string;
    zoom?: boolean;
    pan?: 'zoom-in' | 'zoom-out' | 'pan-left' | 'pan-right';
    maskReveal?: boolean;
    cameraKeyframes?: Array<{ t: number; scale: number; focusX: number; focusY: number }>;
    callouts?: Array<{ x: number; y: number; text: string; tone?: Tone; at?: string }>;
    at?: string;
    spotlight?: {
      x: number;
      y: number;
      size?: number;
      width?: number;
      height?: number;
      shape?: 'circle' | 'rect';
      label?: string;
      tone?: Tone;
      at?: string;
    };
  };

  // video (Google Flow / Veo / 抖音随变 动态镜头)
  video?: VideoClipConfig;

  // 新闻速报卡片叠层（可叠加在 video 分镜上）
  newsCard?: {
    source: string; // 如 "BREAKING NEWS · 2026.11.20"
    headline: string; // 新闻主标题
    subline?: string; // 副标题/人物
    status?: string; // 状态徽章，如 "Lean & Mathlib 核验 PASS ✓"
    at?: string;
  };

  // 黎曼猜想专属动效关键词触发点
  riemann?: {
    primesAt?: string; // 素数星点出现
    waveAt?: string; // 黎曼波浪展开
    lineAt?: string; // 1/2 临界线劈开
    zerosAt?: string; // 零点逐个吸附到 1/2 直线
    counterAt?: string; // 10 万亿零点计数器出现
    counterLabel?: string;
  };

  // stickman (火柴人小剧场)
  stickman?: StickmanConfig;

  // diagram (Motion Canvas 风格高级 MG 动态架构/光流对比)
  diagram?: DiagramConfig;

  // collage (商业杂志风黄底报纸拼贴 B-roll)
  collage?: CollageConfig;

  // showcase (工具清单 / 开源平替展示卡)
  showcase?: {
    indexLabel: string;
    totalCount?: number;
    currentIndex?: number;
    name: string;
    stars: string;
    replaces: string;
    priceBefore?: string;
    priceAfter?: string;
    uiImage: string;
    highlights: Array<{
      text: string;
      at?: string;
      tone?: 'yellow' | 'cyan' | 'green' | 'red';
    }>;
    pro: string;
    con: string;
    conAt?: string;
    macosChrome?: boolean; // Style C: 拟真 macOS 红黄绿三点窗口顶栏
    windowTitle?: string;  // macOS 窗口标题
    seriesBanner?: string; // 窗口下方挂星标与栏目横幅文案
    danmaku?: {
      text: string;
      at?: string;
      emoji?: string;
    };
  };

  // beforeafter (前后对比拉帘)
  beforeAfter?: {
    title: string;                // Top hook headline (max 2 crisp lines)
    badge?: string;               // Optional stamp pill e.g. "实测对比"
    beforeImage?: string;         // Optional image under public/
    beforeLabel: string;          // e.g. "❌ 收费软件"
    beforePoints?: string[];      // Shown if no beforeImage, or as painful overlay chips
    afterImage: string;           // Crisp real UI screenshot under public/
    afterLabel: string;           // e.g. "✅ 开源免费平替"
    afterPoints?: string[];       // Optional green chips on after side
    revealAt?: string;            // Narration keyword when curtain sweeps open
    beforeStat?: string;          // Bottom strip left e.g. "¥1,500+/年 · 广告弹窗"
    afterStat?: string;           // Bottom strip right e.g. "¥0 开源 · 秒开无水印"
    macosChrome?: boolean;        // Style C: 拟真 macOS 红黄绿三点窗口顶栏
    windowTitle?: string;         // macOS 窗口标题
    starsBadge?: string;          // 窗口下方星标胶囊 e.g. "★ 2.2万星"
    seriesBanner?: string;        // 窗口下方栏目横幅文案
  };

  // 场景级音画同步音效（炮火、爆炸、战鼓、刀剑等）
  sfxCues?: SfxCue[];

  // 互动弹幕 / 站队投票胶囊（中段或片尾触发，直接拉升抖音评论率与视频号推荐/转发率）
  engagePrompt?: {
    text: string; // 如 "你猜对了吗？评论区扣 1 或 2 👇"
    at?: string; // 念到该关键词时弹出（不填则场景第 12 帧弹出）
    icon?: string; // 默认 "💬"
    tone?: 'yellow' | 'red' | 'cyan'; // 默认 'yellow'
  };

  // outro
  checklist?: CueText[];
  question?: string;
  cta?: string;

  // psych & summaryCard
  psych?: PsychConfig;
  summaryCard?: SummaryCardConfig;

  // dark cognition clone templates
  curve?: CurveConfig;
  hexmap?: HexMapConfig;
  dramastage?: DramaStageConfig;
}

export type TensionLevel = 'low' | 'build' | 'peak' | 'release';

export interface BeatGridMeta {
  trackId?: string;
  bgm?: string;
  bpm: number;
  beatIntervalSec?: number;
  beatIntervalFrames?: number;
  beatsPerBar?: number;
  bgmStartSec?: number;
  beatOffsetSec?: number;
  beatOffsetFrames?: number;
  rmsDb?: number;
  analyzed?: boolean;
  beatFrames: number[];
  downbeatFrames: number[];
  dropFrame?: number | null;
  enabled?: boolean;
  snappedTransitions?: Array<{
    sceneId: string;
    cutFrame: number;
    deltaFrames: number;
    snapKind: 'beat' | 'downbeat' | 'drop';
  }>;
}

export interface FactSource {
  title: string;
  url?: string;
  date?: string;
  publisher?: string;
}

export interface FactCheckItem {
  claim: string;
  source?: string;
  verified?: boolean;
  note?: string;
}

export interface SceneItem {
  id: string;
  type: SceneType;
  narration: string;
  durationSec?: number; // 可选：无口播纯BGM定时场景时长（秒）
  prePauseFrames?: number; // 可选：场景内音频与字幕开始前的 0.25s 静默呼吸停顿
  tensionLevel?: TensionLevel; // 情绪张力曲线：low | build | peak | release（驱动转场与暗角脉冲）
  ttsOverrides?: Record<string, string>; // 可选：单镜中文多音字发音覆写（如 { "一行": "一航" }），字幕自动还原原字
  visual: SceneVisual;
  // pipeline 自动填充
  audioFile?: string;
  durationInFrames?: number;
  startFrame?: number;
  words?: WordTiming[];
}

export interface VibeMotionConfig {
  enabled?: boolean; // 默认 true（当以对象形式传入时）
  noBombardFx?: boolean; // 禁用闪白/震屏/故障切/无因果 whoosh，默认 true
  bgDriftPxPerSec?: number; // 背景连续对角微漂移速度（px/s），默认 14
  motionBlur?: boolean; // 180° 快门速度耦合动态模糊，默认 true
  textSoftGlow?: boolean; // 密集文字局部柔焦底光，默认 true
  bgmDuckVolume?: number; // 口播期 BGM 自动闪避音量（0..1），默认 0.10
  conclusionPauseFrames?: number; // 关键结论/片尾前的静默呼吸帧数，默认 8（≈0.25s@30fps）
}

export interface EpisodeScript {
  slug: string;
  title: string;
  shortTitle?: string; // 微信视频号短标题（严格 6~16 字）
  vibeMotion?: boolean | VibeMotionConfig; // 开启 Vibe Motion 视觉物理与克制美学规范（完全向后兼容，默认关闭）
  cinematicPreset?: 'tech_docu'; // 可选：电影级科技纪录片视觉预设（默认关闭，完全兼容历史剧集）
  coverTitle?: string[]; // 封面大字（2~3 行）
  coverImage?: string; // 封面专属主视觉图（public/ 相对路径，展示在 3D 发光展示框内，避免直接裁切 16:9 录屏）
  coverChips?: { icon: string; label: string; color?: string }[]; // 封面底部 4~5 个霓虹玻璃能力徽章
  listicleCover?: {
    variant?: 'dark' | 'editorial' | 'apple'; // default 'dark'
    stamp?: string;                 // e.g. "附避坑清单" (tilted red-orange rubber stamp)
    seriesLabel?: string;           // e.g. "开源平替 · 第 01 期"
    headlineTop?: string;
    headlineMain?: string;
    mascotImage?: string;
    items: Array<{
      name: string;
      stars: string;
      desc: string;
      emoji: string;
      accent?: 'yellow' | 'cyan' | 'purple' | 'green' | 'red';
    }>;
  };
  topic: string;
  tags?: string[]; // 精准垂直中文话题标签（不含 #，严禁英文 slug 与跨垂类标签）
  pinQuestion?: string; // 双平台置顶首评高互动提问（二选一/反常识讨论）
  contentTrack?: 'extreme_science' | 'ai_frontier' | 'ai_tools' | 'history_deep'; // 内容赛道（自动匹配合集、标签与标题风格）
  contentFormat?: 'short' | 'deep'; // short: 48~62s 爆款短片（默认）；deep: 90~180s 深度中视频
  accountName?: string;
  accountTag?: string;
  hideBrandLogo?: boolean; // 隐藏成片左上角与封面顶部的个人头像/品牌徽章（避免跨平台串台）
  progressSteps?: string[]; // 可选：顶部全局步骤胶囊条
  minimalChannelsMode?: boolean; // 极简视频号模式：严格隐藏个人头像/账号水印，仅保留干净“关注我”引导
  captionStyle?: 'default' | 'capsule' | 'cinematic';
  styleC?: {
    seriesName: string;       // 栏目名，如 "开源3分钟"
    tagline: string;          // 定位语，如 "每天拆一个开源工具"
    episodeBadge: string;     // 红色 EP 期数胶囊，如 "EP.02"
    avatar?: string;          // 顶栏头像路径（public/ 相对路径）
    captionAvatar?: string;   // 底部对话胶囊头像路径
    captionStyle?: 'capsule'; // 底部圆角白色对话胶囊字幕
    maxCaptionChars?: number; // 每句字幕最大字数（默认 10，实现 6-10 字超短句）
  };
  theme?: ThemeId; // 视觉风格：dark_yellow(黑底黄字) | apple(苹果极简白) | claude(暖米人文风) | financial(华尔街黑金) | terminal(极客黑客绿)
  voice?: string;
  rate?: string;
  ttsOverrides?: Record<string, string>; // 可选：全片中文多音字发音覆写，字幕自动还原原字
  fps?: number;
  width?: number;
  height?: number;
  totalDurationInFrames?: number;
  bgm?: string; // public/bgm/ 下的曲目名，如 "tech_pulse" | "suspense_reveal" | "cyber_drive" | "future_minimal" | "epic_breakthrough"
  bgmFile?: string;
  bgmVolume?: number;
  beatSync?: boolean; // 默认开启：按 BGM 节拍网格微调分镜切换帧并驱动镜头节拍呼吸
  beatGrid?: BeatGridMeta; // pipeline 自动计算的 BGM 节拍帧网格
  sources?: FactSource[]; // 数据准确性核验来源列表
  factChecks?: FactCheckItem[]; // 关键数据声明核验记录
  sfx?: Partial<Record<SfxKindName, string>>;
  scenes: SceneItem[];
}
