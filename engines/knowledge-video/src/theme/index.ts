// 视觉规范“暗房”的全部常量。数值来源：docs/style-guide.md

export const CHANNEL_NAME = "leohang·现象背面"; // 频道名（视频号横屏知识纪录片线）

export const VIDEO = { width: 1920, height: 1080, fps: 30 } as const;
export const COVER = { width: 1080, height: 1440 } as const;

export const COLORS = {
  bg: "#07080B",
  text: "#EDE6D6",
  gold: "#E8C27A",
  blue: "#7FA7C9",
  red: "#C8553D",
  muted: "#5E626C",
} as const;

export const FONTS = {
  serifSC: '"Noto Serif SC", serif',
  serifEN: '"Cormorant Garamond", serif',
  mono: '"JetBrains Mono", monospace',
} as const;

export const TYPE = {
  subtitleSize: 56,
  subtitleWeight: 500,
  quoteSizeMin: 96,
  quoteSizeMax: 120,
  quoteWeight: 900,
  enSize: 22,
  enTracking: "0.3em",
} as const;

export const SPACE = {
  gutter: 120,
  lineGap: 18,
  subtitleRise: 16,
} as const;

// 主缓动 cubic-bezier(0.22, 1, 0.36, 1)
export const EASE_MAIN = [0.22, 1, 0.36, 1] as const;

// 节奏
export const CROSSFADE_SEC = 0.4;
// 画面整体推近：每 10 秒放大 3%
export const PUSH_IN_PER_10S = 0.03;
// 单个画面（Scene）累计推近上限：约 20 秒后停止放大
export const PUSH_IN_MAX = 0.06;

// 金色辉光：两层 drop-shadow（小半径实、大半径虚）
export const glow = (color: string = COLORS.gold, strength = 1) =>
  `drop-shadow(0 0 ${4 * strength}px ${color}) drop-shadow(0 0 ${22 * strength}px ${color}88)`;

export const MAX_PARTICLES = 4000;

// 竖屏版（抖音信息流）
export const VIDEO_V = { width: 1080, height: 1920, fps: 30 } as const;
// 竖屏安全区：避开抖音顶部状态栏、底部文案区、右侧按钮列
export const SAFE_V = { top: 200, bottom: 1600, left: 60, right: 940 } as const;
