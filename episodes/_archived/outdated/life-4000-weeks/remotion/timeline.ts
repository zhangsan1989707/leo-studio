export const FPS = 30;
export const WIDTH = 1280;
export const HEIGHT = 720;
export const DURATION_IN_FRAMES = 1650; // 55.0 seconds

export const GRID_COLS = 80;
export const GRID_ROWS = 52;
export const TOTAL_CELLS = GRID_COLS * GRID_ROWS; // 4160 exact
export const ANCHOR_AGE = 30;
export const USED_CELLS = ANCHOR_AGE * GRID_ROWS; // 1560 exact
export const REMAINING_CELLS = TOTAL_CELLS - USED_CELLS; // 2600 exact
export const WANDERING_PERCENT = 46.9;

export const COLORS = {
  bgDeep: '#14102E',
  bgMid: '#1F1746',
  horizonPurple: '#56296E',
  horizonRose: '#B84B78',
  horizonOrange: '#F39058',
  horizonGold: '#FFE099',
  futureCell: '#7E93E8',
  futureCellGlow: '#A5B7FF',
  usedCell: '#DE8549',
  usedCellGlow: '#F5AA68',
  presentGold: '#FFD76A',
  presentGoldBright: '#FFF0B3',
  dimCell: '#252148',
  textWhite: '#FFFFFF',
  textSub: 'rgba(236, 240, 255, 0.86)',
  textMuted: 'rgba(210, 218, 245, 0.62)',
};

export interface CaptionSegment {
  text: string;
  gold?: boolean;
}

export interface Beat {
  id: number;
  startFrame: number;
  endFrame: number;
  segments: CaptionSegment[];
  en: string;
}

export const BEATS: Beat[] = [
  {
    id: 1,
    startFrame: 0,
    endFrame: 105,
    segments: [
      { text: '就算活到80岁，人生也只有约' },
      { text: '4000', gold: true },
      { text: '个星期' },
    ],
    en: 'Even if you live to 80, life is only about 4,000 weeks',
  },
  {
    id: 2,
    startFrame: 105,
    endFrame: 210,
    segments: [{ text: '一格，就是一个星期' }],
    en: 'One single square is one whole week',
  },
  {
    id: 3,
    startFrame: 210,
    endFrame: 315,
    segments: [{ text: '每列52格，就是一年' }],
    en: '52 squares per column make one year',
  },
  {
    id: 4,
    startFrame: 315,
    endFrame: 420,
    segments: [{ text: '30岁，已经用掉了1500多格' }],
    en: 'By age 30, over 1,500 squares are already spent',
  },
  {
    id: 5,
    startFrame: 420,
    endFrame: 525,
    segments: [{ text: '剩下的，还有2600多格' }],
    en: 'What remains are just over 2,600 squares',
  },
  {
    id: 6,
    startFrame: 525,
    endFrame: 630,
    segments: [{ text: '心理学家随机问了2250人：此刻，你在想什么？' }],
    en: 'Psychologists asked 2,250 people: What are you thinking right now?',
  },
  {
    id: 7,
    startFrame: 630,
    endFrame: 735,
    segments: [
      { text: '46.9%', gold: true },
      { text: '的时间，心思不在眼前' },
    ],
    en: '46.9% of the time, our minds are wandering',
  },
  {
    id: 8,
    startFrame: 735,
    endFrame: 840,
    segments: [{ text: '而走神的时候，人更不开心' }],
    en: 'And a wandering mind is an unhappy mind',
  },
  {
    id: 9,
    startFrame: 840,
    endFrame: 930,
    segments: [{ text: '我们的心，总在“以后”' }],
    en: 'Our hearts always live in "someday"',
  },
  {
    id: 10,
    startFrame: 930,
    endFrame: 1050,
    segments: [{ text: '我们总说：等以后，就好了' }],
    en: 'We keep saying: once later comes, I’ll be fine',
  },
  {
    id: 11,
    startFrame: 1050,
    endFrame: 1170,
    segments: [{ text: '于是，今天成了“过渡”' }],
    en: 'So today becomes merely a waiting room',
  },
  {
    id: 12,
    startFrame: 1170,
    endFrame: 1260,
    segments: [{ text: '可到了“以后”，又在等下一个' }],
    en: 'Yet when "later" arrives, we wait for the next one',
  },
  {
    id: 13,
    startFrame: 1260,
    endFrame: 1350,
    segments: [{ text: '你在等的那一格，在哪里？' }],
    en: 'Where is that one square you’ve been waiting for?',
  },
  {
    id: 14,
    startFrame: 1350,
    endFrame: 1485,
    segments: [
      { text: '你等的“以后”，也是由一个个' },
      { text: '今天', gold: true },
      { text: '组成的' },
    ],
    en: 'The "later" you wait for is built from every today',
  },
  {
    id: 15,
    startFrame: 1485,
    endFrame: 1650,
    segments: [
      { text: '4000', gold: true },
      { text: '个星期，每一格，都是' },
      { text: '正片', gold: true },
    ],
    en: '4,000 weeks — every single square is the main feature',
  },
];

export const REFERENCES_TEXT =
  '参考文献：Burkeman《Four Thousand Weeks》(2021)；Killingsworth & Gilbert, Science (2010)';
