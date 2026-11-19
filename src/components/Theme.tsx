import { Tone } from '../types';

/**
 * 「黑底黄字」知识区高对比配色
 * - 背景：近黑 #0A0A0B（沉浸、干货感）
 * - 主强调：柠檬黄 #FFE600（人眼明度最高，信息流里最抢眼）
 * - 警示/反差：警示红 #FF3B30（错误观念、旧方案、痛点）
 * - 正文：纯白
 * - 品牌辅色：AI风向标 青绿 #00E5C7（仅用于 Logo/HUD 少量点缀）
 */
export const C = {
  bg: '#0A0A0B',
  bg2: '#141416',
  card: '#17171A',
  line: 'rgba(255,255,255,0.10)',
  yellow: '#FFE600',
  red: '#FF3B30',
  white: '#FFFFFF',
  gray: '#9A9AA2',
  cyan: '#00E5C7',
  green: '#22E07A',
};

export const toneColor = (t?: Tone): string => {
  switch (t) {
    case 'red':
      return C.red;
    case 'white':
      return C.white;
    case 'cyan':
      return C.cyan;
    case 'green':
      return C.green;
    default:
      return C.yellow;
  }
};

export const FONT =
  '"Noto Sans SC", "PingFang SC", "Hiragino Sans GB", system-ui, sans-serif';
export const MONO = '"SF Mono", "Menlo", "Monaco", monospace';

/** 剪映式粗黑描边 */
export const STROKE = (px = 6, color = '#000') => ({
  WebkitTextStroke: `${px}px ${color}`,
  paintOrder: 'stroke fill' as const,
});
