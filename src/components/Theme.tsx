import React, { createContext, useContext } from 'react';
import { ThemeId, Tone } from '../types';

export interface ThemeTokens {
  id: ThemeId;
  name: string;
  isLight: boolean;
  bg: string;
  bg2: string;
  card: string;
  cardActive: string;
  cardBorder: string;
  line: string;
  accent: string; // 主强调色 (黑底黄字的黄 / Apple蓝 / Claude陶土橙 / 财经香槟金 / 极客绿)
  accentText: string; // 在主强调色块上的文字颜色
  accentGlow: string;
  red: string; // 警示/反差红
  green: string; // 正向/上涨绿
  cyan: string; // 品牌辅助色
  text: string; // 主标题/正文颜色
  muted: string; // 副标题/次要文字
  captionBg: string; // 字幕底色 (深色模式透明描边，浅色模式用高对比毛玻璃胶囊)
  captionText: string;
  captionEmphasis: string; // 字幕关键词高亮色
  captionRed: string; // 字幕警示高亮色
  captionStroke: string;
  pointText: string; // 卡片要点正文色
  stampBg: string; // 印章半透明底色
  gridColor: string;
  vignette: string;
  cardShadow: string;
  radius: number;
  skewKicker: boolean;
  serifTitle: boolean;
}

export const THEMES: Record<ThemeId, ThemeTokens> = {
  dark_yellow: {
    id: 'dark_yellow',
    name: '经典黑底黄字',
    isLight: false,
    bg: '#0A0A0B',
    bg2: '#141416',
    card: '#17171A',
    cardActive: '#1E1C10',
    cardBorder: 'rgba(255,255,255,0.12)',
    line: 'rgba(255,255,255,0.10)',
    accent: '#FFE600',
    accentText: '#000000',
    accentGlow: 'rgba(255,230,0,0.35)',
    red: '#FF3B30',
    green: '#22E07A',
    cyan: '#00E5C7',
    text: '#FFFFFF',
    muted: '#C9C9CF',
    captionBg: 'transparent',
    captionText: '#FFFFFF',
    captionEmphasis: '#FFE600',
    captionRed: '#FF3B30',
    captionStroke: '#000000',
    pointText: '#E8E8EC',
    stampBg: 'rgba(10,10,11,0.78)',
    gridColor: 'rgba(255,230,0,0.16)',
    vignette: 'radial-gradient(ellipse at center, rgba(0,0,0,0) 45%, rgba(0,0,0,0.75) 100%)',
    cardShadow: '0 16px 40px rgba(0,0,0,0.55)',
    radius: 26,
    skewKicker: true,
    serifTitle: false,
  },
  apple: {
    id: 'apple',
    name: 'Apple 极简发布会风',
    isLight: true,
    bg: '#F5F5F7',
    bg2: '#ECEEF2',
    card: 'rgba(255,255,255,0.88)',
    cardActive: '#FFFFFF',
    cardBorder: 'rgba(0,0,0,0.08)',
    line: 'rgba(0,0,0,0.08)',
    accent: '#0071E3',
    accentText: '#FFFFFF',
    accentGlow: 'rgba(0,113,227,0.22)',
    red: '#E32B2B',
    green: '#16A34A',
    cyan: '#0071E3',
    text: '#1D1D1F',
    muted: '#515154',
    captionBg: 'rgba(29,29,31,0.88)',
    captionText: '#FFFFFF',
    captionEmphasis: '#60A5FA',
    captionRed: '#FF6B6B',
    captionStroke: 'transparent',
    pointText: '#1D1D1F',
    stampBg: 'rgba(255,255,255,0.88)',
    gridColor: 'rgba(0,113,227,0.08)',
    vignette: 'radial-gradient(ellipse at center, rgba(255,255,255,0) 55%, rgba(0,0,0,0.06) 100%)',
    cardShadow: '0 20px 50px rgba(0,0,0,0.07), 0 2px 10px rgba(0,0,0,0.04)',
    radius: 34,
    skewKicker: false,
    serifTitle: false,
  },
  claude: {
    id: 'claude',
    name: 'Claude 暖米人文风',
    isLight: true,
    bg: '#F4EFE6',
    bg2: '#EAE2D3',
    card: '#FDFBF7',
    cardActive: '#FFF8F0',
    cardBorder: '#DFD5C3',
    line: 'rgba(25,25,24,0.12)',
    accent: '#D97757',
    accentText: '#FFFFFF',
    accentGlow: 'rgba(217,119,87,0.28)',
    red: '#C4382B',
    green: '#2A7B5B',
    cyan: '#B86244',
    text: '#191918',
    muted: '#5C574F',
    captionBg: 'rgba(25,25,24,0.92)',
    captionText: '#FAF7F2',
    captionEmphasis: '#F5A684',
    captionRed: '#FF6B6B',
    captionStroke: 'transparent',
    pointText: '#191918',
    stampBg: 'rgba(253,251,247,0.90)',
    gridColor: 'rgba(180,120,85,0.12)',
    vignette: 'radial-gradient(ellipse at center, rgba(244,239,230,0) 55%, rgba(120,90,60,0.10) 100%)',
    cardShadow: '0 14px 36px rgba(92,70,45,0.08)',
    radius: 24,
    skewKicker: false,
    serifTitle: true,
  },
  financial: {
    id: 'financial',
    name: '华尔街黑金财经风',
    isLight: false,
    bg: '#090D16',
    bg2: '#111827',
    card: '#131B2B',
    cardActive: '#1B2438',
    cardBorder: 'rgba(240,185,11,0.28)',
    line: 'rgba(240,185,11,0.16)',
    accent: '#F0B90B',
    accentText: '#090D16',
    accentGlow: 'rgba(240,185,11,0.34)',
    red: '#F6465D',
    green: '#0ECB81',
    cyan: '#38BDF8',
    text: '#F8FAFC',
    muted: '#94A3B8',
    captionBg: 'transparent',
    captionText: '#FFFFFF',
    captionEmphasis: '#F0B90B',
    captionRed: '#F6465D',
    captionStroke: '#05080F',
    pointText: '#E2E8F0',
    stampBg: 'rgba(9,13,22,0.82)',
    gridColor: 'rgba(240,185,11,0.13)',
    vignette: 'radial-gradient(ellipse at center, rgba(9,13,22,0) 45%, rgba(3,5,10,0.82) 100%)',
    cardShadow: '0 20px 50px rgba(0,0,0,0.65)',
    radius: 20,
    skewKicker: true,
    serifTitle: false,
  },
  terminal: {
    id: 'terminal',
    name: '极客矩阵终端风',
    isLight: false,
    bg: '#050B07',
    bg2: '#0A140E',
    card: '#0C1710',
    cardActive: '#102418',
    cardBorder: 'rgba(0,255,136,0.28)',
    line: 'rgba(0,255,136,0.14)',
    accent: '#00FF88',
    accentText: '#04120A',
    accentGlow: 'rgba(0,255,136,0.32)',
    red: '#FF2E54',
    green: '#00FF88',
    cyan: '#00E5FF',
    text: '#ECFFF4',
    muted: '#8AB89E',
    captionBg: 'transparent',
    captionText: '#ECFFF4',
    captionEmphasis: '#00FF88',
    captionRed: '#FF2E54',
    captionStroke: '#020804',
    pointText: '#D4F5E2',
    stampBg: 'rgba(5,11,7,0.84)',
    gridColor: 'rgba(0,255,136,0.16)',
    vignette: 'radial-gradient(ellipse at center, rgba(5,11,7,0) 45%, rgba(0,0,0,0.82) 100%)',
    cardShadow: '0 18px 42px rgba(0,0,0,0.7)',
    radius: 16,
    skewKicker: false,
    serifTitle: false,
  },
  dark_psych: {
    id: 'dark_psych',
    name: '极简暗黑心理风',
    isLight: false,
    bg: '#050507',
    bg2: '#0B0B10',
    card: 'rgba(16,16,22,0.88)',
    cardActive: 'rgba(28,14,16,0.92)',
    cardBorder: 'rgba(255,255,255,0.10)',
    line: 'rgba(255,255,255,0.08)',
    accent: '#FF3B30',
    accentText: '#FFFFFF',
    accentGlow: 'rgba(255,59,48,0.34)',
    red: '#FF3B30',
    green: '#34D399',
    cyan: '#E5E7EB',
    text: '#F5F5F7',
    muted: '#9CA3AF',
    captionBg: 'transparent',
    captionText: '#F5F5F7',
    captionEmphasis: '#FF453A',
    captionRed: '#FFE600',
    captionStroke: '#000000',
    pointText: '#E5E7EB',
    stampBg: 'rgba(5,5,7,0.86)',
    gridColor: 'rgba(255,59,48,0.08)',
    vignette: 'radial-gradient(ellipse at center, rgba(0,0,0,0) 35%, rgba(0,0,0,0.88) 100%)',
    cardShadow: '0 24px 60px rgba(0,0,0,0.75)',
    radius: 20,
    skewKicker: false,
    serifTitle: true,
  },
};

export const CINEMATIC_TECH_DOCU_THEME: ThemeTokens = {
  id: 'financial',
  name: '科技纪录片（暗调克制金）',
  isLight: false,
  bg: '#070B14',
  bg2: '#0D1424',
  card: 'rgba(13, 20, 36, 0.88)',
  cardActive: 'rgba(18, 27, 48, 0.94)',
  cardBorder: 'rgba(212, 175, 55, 0.24)',
  line: 'rgba(255, 255, 255, 0.08)',
  accent: '#D4AF37',
  accentText: '#070B14',
  accentGlow: 'rgba(212, 175, 55, 0.20)',
  red: '#E5484D',
  green: '#34D399',
  cyan: '#94A3B8',
  text: '#F8FAFC',
  muted: '#94A3B8',
  captionBg: 'rgba(7, 11, 20, 0.74)',
  captionText: '#F8FAFC',
  captionEmphasis: '#E8C96D',
  captionRed: '#F87171',
  captionStroke: 'transparent',
  pointText: '#E2E8F0',
  stampBg: 'rgba(7, 11, 20, 0.84)',
  gridColor: 'rgba(212, 175, 55, 0.05)',
  vignette: 'radial-gradient(ellipse 84% 76% at 50% 48%, rgba(7,11,20,0) 42%, rgba(3,5,10,0.86) 100%)',
  cardShadow: '0 24px 64px rgba(0,0,0,0.68)',
  radius: 18,
  skewKicker: false,
  serifTitle: false,
};

export const getTheme = (id?: string): ThemeTokens => {
  if (id && id in THEMES) return THEMES[id as ThemeId];
  return THEMES.dark_yellow;
};

export const ThemeCtx = createContext<ThemeTokens>(THEMES.dark_yellow);
export const useTheme = () => useContext(ThemeCtx);

export const CinematicCtx = createContext<'tech_docu' | undefined>(undefined);
export const useCinematicPreset = () => useContext(CinematicCtx);

export const toneColor = (t?: Tone, theme: ThemeTokens = THEMES.dark_yellow): string => {
  switch (t) {
    case 'red':
      return theme.red;
    case 'white':
      return theme.text;
    case 'cyan':
      return theme.cyan;
    case 'green':
      return theme.green;
    default:
      return theme.accent;
  }
};

export const FONT =
  '"Noto Sans SC", "PingFang SC", "Hiragino Sans GB", system-ui, sans-serif';
export const SERIF_FONT =
  '"Songti SC", "Noto Serif SC", "STSong", "PingFang SC", Georgia, serif';
export const MONO = '"SF Mono", "Menlo", "Monaco", monospace';

export const STROKE = (px = 6, color = '#000') =>
  color === 'transparent'
    ? {}
    : {
        WebkitTextStroke: `${px}px ${color}`,
        paintOrder: 'stroke fill' as const,
      };
