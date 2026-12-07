import React from 'react';

export type PresetVariant = 'dark' | 'editorial' | 'apple';
export type AccentKey = 'yellow' | 'cyan' | 'purple' | 'green' | 'red';

export const ACCENT_ORDER: AccentKey[] = ['yellow', 'cyan', 'purple', 'green', 'red'];

export const getCardVariant = (themeId?: string): PresetVariant =>
  themeId === 'claude' ? 'editorial' : themeId === 'apple' ? 'apple' : 'dark';

export interface CoverAccentStyle {
  badgeBg: string;
  badgeBorder: string;
  cardBorder?: string;
  cardShadow?: string;
  badgeShadow?: string;
}

export interface CoverPreset {
  canvasBg: string;
  grid?: { stroke: string; opacity: number; size: number; strokeWidth: number };
  glowOrbs: Array<{ style: React.CSSProperties }>;
  outerFrame: React.CSSProperties;
  headlineTop: { baseSize: number; maxLenWithStamp: number; maxLenNoStamp: number; style: React.CSSProperties; stroke?: [number, string] };
  headlineMain: { baseSize: number; style: React.CSSProperties; stroke?: [number, string]; gradientText?: string; showBrushUnderline: boolean };
  stampStyle: React.CSSProperties;
  showRedArrow: boolean;
  mascotBox: React.CSSProperties;
  mascotMixBlend?: React.CSSProperties['mixBlendMode'];
  cardLayouts: { three: { top: number; gap: number; height: number }; four: { top: number; gap: number; height: number }; five: { top: number; gap: number; height: number } };
  cardRight: number;
  cardBase: React.CSSProperties;
  badgeRadius: number;
  badgeBorderWidth: number;
  nameColor: string;
  descColor: string;
  descWeight: number;
  starPillStyle: React.CSSProperties;
  seriesPillStyle: React.CSSProperties;
  accents: Record<AccentKey, CoverAccentStyle>;
}

const LIGHT_LAYOUTS = { three: { top: 690, gap: 30, height: 215 }, four: { top: 635, gap: 22, height: 192 }, five: { top: 585, gap: 14, height: 168 } };
const darkAccent = (hex: string, glow: string, bg: string): CoverAccentStyle => ({
  badgeBg: bg,
  badgeBorder: hex,
  cardBorder: `2.5px solid ${hex}`,
  cardShadow: `0 12px 28px rgba(0,0,0,0.62), 0 0 22px ${glow}, inset 0 1px 0 rgba(255,255,255,0.12)`,
  badgeShadow: `0 0 16px ${glow}`,
});

export const COVER_PRESETS: Record<PresetVariant, CoverPreset> = {
  dark: {
    canvasBg: '#06080E',
    grid: { stroke: '#38BDF8', opacity: 0.1, size: 56, strokeWidth: 1 },
    glowOrbs: [
      { style: { top: 120, left: -140, width: 760, height: 760, background: 'radial-gradient(circle, rgba(56, 189, 248, 0.24) 0%, rgba(56, 189, 248, 0.06) 45%, transparent 72%)', filter: 'blur(26px)' } },
      { style: { top: 560, right: -120, width: 780, height: 780, background: 'radial-gradient(circle, rgba(255, 230, 0, 0.20) 0%, rgba(245, 158, 11, 0.05) 45%, transparent 72%)', filter: 'blur(30px)' } },
      { style: { bottom: 140, left: -80, width: 620, height: 620, background: 'radial-gradient(circle, rgba(56, 189, 248, 0.16) 0%, transparent 70%)', filter: 'blur(28px)' } },
    ],
    outerFrame: { borderRadius: 24, border: '4px solid #FFE600', boxShadow: '0 0 34px rgba(255, 230, 0, 0.28), inset 0 0 24px rgba(255, 230, 0, 0.12)' },
    headlineTop: { baseSize: 88, maxLenWithStamp: 6.5, maxLenNoStamp: 8, style: { fontWeight: 900, lineHeight: 1.08, color: '#FFFFFF', transform: 'rotate(-2deg)', transformOrigin: 'left center', letterSpacing: 1.5, textShadow: '0 10px 26px rgba(0, 0, 0, 0.95)' }, stroke: [14, '#05070D'] },
    headlineMain: { baseSize: 116, style: { fontWeight: 900, lineHeight: 1.06, color: '#FFE600', letterSpacing: 2, textShadow: '0 14px 32px rgba(0, 0, 0, 0.96), 0 0 34px rgba(255, 230, 0, 0.35)' }, stroke: [18, '#05070D'], showBrushUnderline: true },
    stampStyle: { padding: '8px 20px', borderRadius: 10, border: '4px solid #F25C2A', background: 'rgba(18, 12, 16, 0.9)', color: '#F25C2A', fontSize: 30, letterSpacing: 1.5, transform: 'rotate(-6deg)', boxShadow: '0 8px 24px rgba(0, 0, 0, 0.6), 0 0 22px rgba(242, 92, 42, 0.35)' },
    showRedArrow: true,
    mascotBox: { left: 24, top: 820, width: 425, height: 780 },
    mascotMixBlend: 'lighten',
    cardLayouts: { three: { top: 720, gap: 32, height: 220 }, four: { top: 660, gap: 24, height: 195 }, five: { top: 630, gap: 14, height: 172 } },
    cardRight: 44,
    cardBase: { borderRadius: 20, padding: '18px 22px', background: 'rgba(12, 16, 28, 0.92)' },
    badgeRadius: 18,
    badgeBorderWidth: 2,
    nameColor: '#FFFFFF',
    descColor: '#E2E8F0',
    descWeight: 700,
    starPillStyle: { color: '#FFE600', fontSize: 26, fontWeight: 900, textShadow: '0 0 12px rgba(255, 230, 0, 0.45)' },
    seriesPillStyle: { background: 'rgba(12, 16, 28, 0.94)', border: '2px solid rgba(255, 230, 0, 0.72)', color: '#FFE600', fontWeight: 900, letterSpacing: 1.5, boxShadow: '0 8px 24px rgba(0, 0, 0, 0.55), 0 0 18px rgba(255, 230, 0, 0.24)' },
    accents: {
      yellow: darkAccent('#FFE600', 'rgba(255, 230, 0, 0.34)', 'rgba(255, 230, 0, 0.16)'),
      cyan: darkAccent('#38BDF8', 'rgba(56, 189, 248, 0.34)', 'rgba(56, 189, 248, 0.16)'),
      purple: darkAccent('#A855F7', 'rgba(168, 85, 247, 0.34)', 'rgba(168, 85, 247, 0.16)'),
      green: darkAccent('#34D399', 'rgba(52, 211, 153, 0.34)', 'rgba(52, 211, 153, 0.16)'),
      red: darkAccent('#FB7185', 'rgba(251, 113, 133, 0.34)', 'rgba(251, 113, 133, 0.16)'),
    },
  },
  editorial: {
    canvasBg: '#FAF3E7',
    grid: { stroke: 'rgba(30,34,41,0.05)', opacity: 1, size: 48, strokeWidth: 1.5 },
    glowOrbs: [],
    outerFrame: { borderRadius: 24, border: '6px solid #1E2229', boxShadow: 'inset 0 0 0 2px rgba(242, 92, 42, 0.14)' },
    headlineTop: { baseSize: 84, maxLenWithStamp: 6.5, maxLenNoStamp: 8.5, style: { fontWeight: 900, lineHeight: 1.08, color: '#1E2229', letterSpacing: 1.5 } },
    headlineMain: { baseSize: 112, style: { fontWeight: 900, lineHeight: 1.06, color: '#F25C2A', letterSpacing: 2, textShadow: '4px 4px 0 #1E2229' }, showBrushUnderline: false },
    stampStyle: { padding: '8px 20px', borderRadius: 10, border: '4px solid #E54826', background: '#FFFDF9', color: '#E54826', fontSize: 30, letterSpacing: 1.5, transform: 'rotate(-6deg)', boxShadow: '4px 4px 0 rgba(229, 72, 38, 0.22)' },
    showRedArrow: false,
    mascotBox: { left: 24, bottom: 295, width: 420, height: 560 },
    mascotMixBlend: 'multiply',
    cardLayouts: LIGHT_LAYOUTS,
    cardRight: 42,
    cardBase: { borderRadius: 20, padding: '16px 22px', background: '#FFFDF9', border: '3.5px solid #1E2229', boxShadow: '6px 6px 0 #1E2229' },
    badgeRadius: 18,
    badgeBorderWidth: 3,
    nameColor: '#1E2229',
    descColor: '#374151',
    descWeight: 700,
    starPillStyle: { background: '#F25C2A', color: '#FFFDF9', fontSize: 24, fontWeight: 900, padding: '4px 14px', borderRadius: 999, border: '2px solid #1E2229' },
    seriesPillStyle: { background: '#1E2229', color: '#FAF3E7', fontWeight: 900, letterSpacing: 1.5, boxShadow: '0 6px 18px rgba(30, 34, 41, 0.25)' },
    accents: {
      yellow: { badgeBg: '#FEF08A', badgeBorder: '#1E2229' },
      cyan: { badgeBg: '#BAE6FD', badgeBorder: '#1E2229' },
      purple: { badgeBg: '#DDD6FE', badgeBorder: '#1E2229' },
      green: { badgeBg: '#BBF7D0', badgeBorder: '#1E2229' },
      red: { badgeBg: '#FECDD3', badgeBorder: '#1E2229' },
    },
  },
  apple: {
    canvasBg: '#F4F6FA',
    glowOrbs: [
      { style: { top: 140, left: -120, width: 720, height: 720, background: 'radial-gradient(circle, rgba(56, 189, 248, 0.18) 0%, rgba(0, 113, 227, 0.06) 46%, transparent 72%)', filter: 'blur(34px)' } },
      { style: { top: 540, right: -120, width: 760, height: 760, background: 'radial-gradient(circle, rgba(139, 92, 246, 0.14) 0%, rgba(59, 130, 246, 0.06) 46%, transparent 72%)', filter: 'blur(38px)' } },
      { style: { bottom: 180, left: 160, width: 640, height: 640, background: 'radial-gradient(circle, rgba(0, 113, 227, 0.12) 0%, transparent 70%)', filter: 'blur(36px)' } },
    ],
    outerFrame: { borderRadius: 28, border: '2px solid rgba(15, 23, 42, 0.08)', boxShadow: 'inset 0 1px 0 rgba(255, 255, 255, 0.85)' },
    headlineTop: { baseSize: 80, maxLenWithStamp: 6.5, maxLenNoStamp: 8.5, style: { fontWeight: 800, lineHeight: 1.1, color: '#111827', letterSpacing: 0.5 } },
    headlineMain: { baseSize: 108, style: { fontWeight: 900, lineHeight: 1.08, letterSpacing: 1.5 }, gradientText: 'linear-gradient(90deg, #0071E3 0%, #2563EB 100%)', showBrushUnderline: false },
    stampStyle: { padding: '10px 24px', borderRadius: 999, border: '1.5px solid rgba(220, 38, 38, 0.28)', background: 'rgba(254, 242, 242, 0.92)', color: '#DC2626', fontSize: 28, letterSpacing: 1, boxShadow: '0 8px 22px rgba(220, 38, 38, 0.12)' },
    showRedArrow: false,
    mascotBox: { left: 24, bottom: 295, width: 420, height: 540 },
    cardLayouts: LIGHT_LAYOUTS,
    cardRight: 42,
    cardBase: { borderRadius: 22, padding: '16px 22px', background: 'rgba(255, 255, 255, 0.94)', border: '1.5px solid rgba(15, 23, 42, 0.08)', boxShadow: '0 14px 34px rgba(15, 23, 42, 0.08)' },
    badgeRadius: 22,
    badgeBorderWidth: 1.5,
    nameColor: '#111827',
    descColor: '#4B5563',
    descWeight: 600,
    starPillStyle: { background: '#EFF6FF', color: '#0071E3', fontSize: 24, fontWeight: 800, padding: '5px 14px', borderRadius: 999 },
    seriesPillStyle: { background: '#111827', color: '#FFFFFF', fontWeight: 800, letterSpacing: 1.2, boxShadow: '0 10px 24px rgba(15, 23, 42, 0.16)' },
    accents: {
      yellow: { badgeBg: 'linear-gradient(135deg, #FEF3C7 0%, #FDE68A 100%)', badgeBorder: 'rgba(245, 158, 11, 0.28)' },
      cyan: { badgeBg: 'linear-gradient(135deg, #E0F2FE 0%, #BAE6FD 100%)', badgeBorder: 'rgba(14, 165, 233, 0.28)' },
      purple: { badgeBg: 'linear-gradient(135deg, #F3E8FF 0%, #E9D5FF 100%)', badgeBorder: 'rgba(168, 85, 247, 0.28)' },
      green: { badgeBg: 'linear-gradient(135deg, #DCFCE7 0%, #BBF7D0 100%)', badgeBorder: 'rgba(34, 197, 94, 0.28)' },
      red: { badgeBg: 'linear-gradient(135deg, #FFE4E6 0%, #FECDD3 100%)', badgeBorder: 'rgba(244, 63, 94, 0.28)' },
    },
  },
};

export interface CardPreset {
  isLight: boolean;
  titleColor: string;
  titleShadow: string;
  mutedColor: string;
  arrowColor: string;
  greenColor: string;
  dangerColor: string;
  dangerLineColor: string;
  indexPill: React.CSSProperties;
  dotActiveBg: string;
  dotActiveShadow: string;
  dotDoneBg: string;
  dotPendingBg: string;
  replacePill: React.CSSProperties;
  replaceTextColor: string;
  starPill: React.CSSProperties;
  badgePill: React.CSSProperties;
  heroFrameShowcase: React.CSSProperties;
  heroFrameBeforeAfter: React.CSSProperties;
  chromeBarBg: string;
  chromeBarBorder: string;
  chromeTitleColor: string;
  danmakuPill: React.CSSProperties;
  danmakuTextColor: string;
  chipBase: React.CSSProperties;
  chipTextColor: string;
  proCard: React.CSSProperties;
  conCard: React.CSSProperties;
  conTitleColor: string;
  afterPill: React.CSSProperties;
  afterChip: React.CSSProperties;
  afterChipColor: string;
  beforePill: React.CSSProperties;
  beforeEmptyBg: string;
  beforeGridStroke: string;
  beforeGridDiagStroke: string;
  beforeLockCard: React.CSSProperties;
  beforePointLight: React.CSSProperties;
  beforePointLightColor: string;
  handleColor: string;
  handleBorder: string;
  handleText: string;
  handleLineShadow: string;
  handleKnobShadow: string;
  statStrip: React.CSSProperties;
  afterStatColor: string;
}

const edBox = (shadow = '4px 4px 0 #1E2229'): React.CSSProperties => ({ background: '#FFFDF9', border: '2.5px solid #1E2229', boxShadow: shadow });
const apBox = (shadow = '0 8px 20px rgba(15, 23, 42, 0.06)'): React.CSSProperties => ({ background: '#FFFFFF', border: '1.5px solid rgba(15, 23, 42, 0.10)', boxShadow: shadow });

export const CARD_PRESETS: Record<PresetVariant, CardPreset> = {
  dark: {
    isLight: false, titleColor: '#FFFFFF', titleShadow: '0 8px 26px rgba(0, 0, 0, 0.72)', mutedColor: '#94A3B8', arrowColor: '#64748B', greenColor: '#4ADE80', dangerColor: '#FB7185', dangerLineColor: '#FF3B30',
    indexPill: { background: 'rgba(255, 230, 0, 0.16)', border: '2px solid rgba(255, 230, 0, 0.78)', color: '#FFE600', boxShadow: '0 0 20px rgba(255, 230, 0, 0.24)' },
    dotActiveBg: '#FFE600', dotActiveShadow: '0 0 14px rgba(255, 230, 0, 0.75)', dotDoneBg: 'rgba(56, 189, 248, 0.85)', dotPendingBg: 'rgba(255, 255, 255, 0.22)',
    replacePill: { background: 'rgba(13, 19, 34, 0.86)', border: '2px solid rgba(56, 189, 248, 0.55)', boxShadow: '0 8px 24px rgba(0, 0, 0, 0.4)' }, replaceTextColor: '#E2E8F0',
    starPill: { background: 'linear-gradient(135deg, rgba(255, 230, 0, 0.24) 0%, rgba(245, 158, 11, 0.16) 100%)', border: '2.5px solid rgba(255, 230, 0, 0.85)', color: '#FFE600', boxShadow: '0 0 26px rgba(255, 230, 0, 0.34), inset 0 1px 0 rgba(255, 255, 255, 0.25)' },
    badgePill: { background: 'linear-gradient(135deg, rgba(242, 92, 42, 0.24) 0%, rgba(229, 72, 38, 0.16) 100%)', border: '2px solid #F25C2A', color: '#FF8A65', boxShadow: '0 0 22px rgba(242, 92, 42, 0.34)' },
    heroFrameShowcase: { background: '#090D16', border: '2px solid rgba(255, 255, 255, 0.16)', boxShadow: '0 24px 60px rgba(0, 0, 0, 0.65), 0 0 36px rgba(56, 189, 248, 0.16)' },
    heroFrameBeforeAfter: { background: '#090D16', border: '2.5px solid rgba(255, 230, 0, 0.45)', boxShadow: '0 24px 64px rgba(0, 0, 0, 0.68), 0 0 38px rgba(56, 189, 248, 0.18)' },
    chromeBarBg: 'linear-gradient(180deg, #1E2534 0%, #141925 100%)', chromeBarBorder: '1px solid rgba(255, 255, 255, 0.12)', chromeTitleColor: '#CBD5E1',
    danmakuPill: { background: 'rgba(9, 13, 24, 0.92)', border: '2.5px solid #FFE600', boxShadow: '0 12px 30px rgba(0, 0, 0, 0.65), 0 0 24px rgba(255, 230, 0, 0.38)' }, danmakuTextColor: '#FFE600',
    chipBase: {}, chipTextColor: '#F8FAFC',
    proCard: { background: 'linear-gradient(145deg, rgba(12, 38, 28, 0.92) 0%, rgba(10, 16, 22, 0.96) 100%)', border: '2.5px solid rgba(74, 222, 128, 0.76)', boxShadow: '0 14px 34px rgba(0, 0, 0, 0.52), 0 0 26px rgba(34, 197, 94, 0.24)' },
    conCard: { background: 'linear-gradient(145deg, rgba(44, 20, 18, 0.92) 0%, rgba(16, 12, 16, 0.96) 100%)', border: '2.5px solid rgba(251, 146, 60, 0.82)', boxShadow: '0 14px 34px rgba(0, 0, 0, 0.52), 0 0 26px rgba(245, 158, 11, 0.24)' },
    conTitleColor: '#FBBF24',
    afterPill: { background: 'rgba(10, 28, 22, 0.92)', border: '2.5px solid #4ADE80', color: '#4ADE80', boxShadow: '0 8px 26px rgba(0, 0, 0, 0.55), 0 0 22px rgba(74, 222, 128, 0.36)' },
    afterChip: { background: 'rgba(10, 32, 24, 0.92)', border: '2px solid rgba(74, 222, 128, 0.85)', boxShadow: '0 8px 20px rgba(0, 0, 0, 0.5), 0 0 16px rgba(34, 197, 94, 0.28)' }, afterChipColor: '#ECFDF5',
    beforePill: { background: 'rgba(38, 12, 16, 0.94)', border: '2.5px solid #FF3B30', color: '#FF8A80', boxShadow: '0 8px 26px rgba(0, 0, 0, 0.55), 0 0 22px rgba(255, 59, 48, 0.36)' },
    beforeEmptyBg: 'linear-gradient(145deg, #220D12 0%, #1A0D10 55%, #12090B 100%)', beforeGridStroke: '#FB7185', beforeGridDiagStroke: 'rgba(251, 113, 133, 0.45)',
    beforeLockCard: { background: 'rgba(255, 59, 48, 0.18)', border: '2.5px solid rgba(255, 59, 48, 0.8)', boxShadow: '0 0 24px rgba(255, 59, 48, 0.35)' },
    beforePointLight: {}, beforePointLightColor: '#FFE4E6',
    handleColor: '#FFE600', handleBorder: '4px solid #FFFFFF', handleText: '#090D16', handleLineShadow: '0 0 24px rgba(255, 230, 0, 0.95), 0 0 10px #FFFFFF', handleKnobShadow: '0 10px 28px rgba(0, 0, 0, 0.65), 0 0 26px rgba(255, 230, 0, 0.85)',
    statStrip: { background: 'rgba(11, 16, 28, 0.92)', border: '2px solid rgba(255, 255, 255, 0.16)', boxShadow: '0 14px 34px rgba(0, 0, 0, 0.56)' }, afterStatColor: '#FFE600',
  },
  editorial: {
    isLight: true, titleColor: '#1E2229', titleShadow: 'none', mutedColor: '#5A534A', arrowColor: '#5A534A', greenColor: '#15803D', dangerColor: '#D9381E', dangerLineColor: '#D9381E',
    indexPill: { background: '#F25C2A', border: '2.5px solid #1E2229', color: '#FFFDF9', boxShadow: '4px 4px 0 #1E2229' },
    dotActiveBg: '#F25C2A', dotActiveShadow: '2px 2px 0 #1E2229', dotDoneBg: '#1E2229', dotPendingBg: 'rgba(15, 23, 42, 0.15)',
    replacePill: edBox(), replaceTextColor: '#1E2229',
    starPill: { background: '#F25C2A', border: '2.5px solid #1E2229', color: '#FFFDF9', boxShadow: '4px 4px 0 #1E2229' },
    badgePill: { ...edBox('4px 4px 0 #F25C2A'), color: '#F25C2A' },
    heroFrameShowcase: { background: '#FFFDF9', border: '3px solid #1E2229', boxShadow: '8px 8px 0 #1E2229' },
    heroFrameBeforeAfter: { background: '#FFFDF9', border: '3px solid #1E2229', boxShadow: '8px 8px 0 #1E2229' },
    chromeBarBg: '#F4EFE6', chromeBarBorder: '2px solid #1E2229', chromeTitleColor: '#1E2229',
    danmakuPill: { background: '#FFFDF9', border: '3px solid #1E2229', boxShadow: '5px 5px 0 #F25C2A' }, danmakuTextColor: '#1E2229',
    chipBase: edBox(), chipTextColor: '#1E2229',
    proCard: { background: '#FFFDF9', border: '3px solid #1E2229', boxShadow: '6px 6px 0 #1E2229' },
    conCard: { background: '#FFFDF9', border: '3px solid #1E2229', boxShadow: '6px 6px 0 #1E2229' },
    conTitleColor: '#D9381E',
    afterPill: { background: '#ECFDF5', border: '2.5px solid #1E2229', color: '#15803D', boxShadow: '4px 4px 0 #1E2229' },
    afterChip: edBox(), afterChipColor: '#15803D',
    beforePill: { ...edBox(), border: '2.5px solid #D9381E', color: '#D9381E' },
    beforeEmptyBg: '#FFF0EC', beforeGridStroke: '#D9381E', beforeGridDiagStroke: 'rgba(217, 56, 30, 0.45)',
    beforeLockCard: { background: '#FFFDF9', border: '2.5px solid #D9381E', boxShadow: '4px 4px 0 rgba(217, 56, 30, 0.22)' },
    beforePointLight: { background: '#FFFDF9', border: '2.5px solid #D9381E', boxShadow: '4px 4px 0 rgba(217, 56, 30, 0.28)' }, beforePointLightColor: '#1E2229',
    handleColor: '#F25C2A', handleBorder: '4px solid #1E2229', handleText: '#FFFDF9', handleLineShadow: '2px 0 0 #1E2229', handleKnobShadow: '4px 4px 0 #1E2229',
    statStrip: { background: '#FFFDF9', border: '3px solid #1E2229', boxShadow: '6px 6px 0 #1E2229' }, afterStatColor: '#15803D',
  },
  apple: {
    isLight: true, titleColor: '#111827', titleShadow: '0 2px 12px rgba(15, 23, 42, 0.08)', mutedColor: '#6B7280', arrowColor: '#9CA3AF', greenColor: '#15803D', dangerColor: '#DC2626', dangerLineColor: '#DC2626',
    indexPill: { background: '#EFF6FF', border: '1.5px solid rgba(0, 113, 227, 0.28)', color: '#0071E3', boxShadow: '0 6px 18px rgba(0, 113, 227, 0.12)' },
    dotActiveBg: '#0071E3', dotActiveShadow: '0 2px 10px rgba(0, 113, 227, 0.35)', dotDoneBg: 'rgba(0, 113, 227, 0.45)', dotPendingBg: 'rgba(15, 23, 42, 0.15)',
    replacePill: apBox('0 8px 24px rgba(15, 23, 42, 0.06)'), replaceTextColor: '#111827',
    starPill: { background: '#EFF6FF', border: '1.5px solid rgba(0, 113, 227, 0.28)', color: '#0071E3', boxShadow: '0 8px 22px rgba(0, 113, 227, 0.12)' },
    badgePill: { background: '#EFF6FF', border: '1.5px solid rgba(0, 113, 227, 0.28)', color: '#0071E3', boxShadow: '0 6px 18px rgba(0, 113, 227, 0.12)' },
    heroFrameShowcase: apBox('0 20px 50px rgba(15, 23, 42, 0.10)'),
    heroFrameBeforeAfter: apBox('0 20px 50px rgba(15, 23, 42, 0.10)'),
    chromeBarBg: '#F1F5F9', chromeBarBorder: '1px solid rgba(15, 23, 42, 0.10)', chromeTitleColor: '#475569',
    danmakuPill: { background: 'rgba(255, 255, 255, 0.96)', border: '1.5px solid rgba(0, 113, 227, 0.35)', boxShadow: '0 12px 28px rgba(15, 23, 42, 0.16)' }, danmakuTextColor: '#0071E3',
    chipBase: apBox(), chipTextColor: '#111827',
    proCard: apBox('0 16px 40px rgba(15, 23, 42, 0.08)'),
    conCard: apBox('0 16px 40px rgba(15, 23, 42, 0.08)'),
    conTitleColor: '#EA580C',
    afterPill: { background: 'rgba(255, 255, 255, 0.94)', border: '1.5px solid rgba(22, 163, 74, 0.4)', color: '#15803D', boxShadow: '0 8px 22px rgba(15, 23, 42, 0.14)' },
    afterChip: { background: 'rgba(255, 255, 255, 0.95)', border: '1.5px solid rgba(22, 163, 74, 0.35)', boxShadow: '0 8px 20px rgba(15, 23, 42, 0.12)' }, afterChipColor: '#111827',
    beforePill: { background: 'rgba(255, 255, 255, 0.94)', border: '1.5px solid rgba(220, 38, 38, 0.45)', color: '#DC2626', boxShadow: '0 8px 22px rgba(15, 23, 42, 0.14)' },
    beforeEmptyBg: '#FEF2F2', beforeGridStroke: '#DC2626', beforeGridDiagStroke: 'rgba(220, 38, 38, 0.35)',
    beforeLockCard: { background: '#FFFFFF', border: '1.5px solid rgba(220, 38, 38, 0.35)', boxShadow: '0 8px 20px rgba(220, 38, 38, 0.10)' },
    beforePointLight: { background: '#FFFFFF', border: '1.5px solid rgba(220, 38, 38, 0.35)', boxShadow: '0 10px 24px rgba(15, 23, 42, 0.06)' }, beforePointLightColor: '#111827',
    handleColor: '#0071E3', handleBorder: '4px solid #FFFFFF', handleText: '#FFFFFF', handleLineShadow: '0 0 18px rgba(0, 113, 227, 0.55)', handleKnobShadow: '0 10px 26px rgba(0, 113, 227, 0.36)',
    statStrip: apBox('0 16px 40px rgba(15, 23, 42, 0.08)'), afterStatColor: '#0071E3',
  },
};

export const HIGHLIGHT_TONES = {
  yellow: { color: '#FFE600', bg: 'rgba(255, 230, 0, 0.14)', border: 'rgba(255, 230, 0, 0.68)', glow: 'rgba(255, 230, 0, 0.28)', editorialDot: '#F25C2A', appleDot: '#0071E3' },
  cyan: { color: '#38BDF8', bg: 'rgba(56, 189, 248, 0.14)', border: 'rgba(56, 189, 248, 0.68)', glow: 'rgba(56, 189, 248, 0.28)', editorialDot: '#0284C7', appleDot: '#2563EB' },
  green: { color: '#4ADE80', bg: 'rgba(74, 222, 128, 0.14)', border: 'rgba(74, 222, 128, 0.68)', glow: 'rgba(74, 222, 128, 0.28)', editorialDot: '#15803D', appleDot: '#16A34A' },
  red: { color: '#FB7185', bg: 'rgba(251, 113, 133, 0.14)', border: 'rgba(251, 113, 133, 0.68)', glow: 'rgba(251, 113, 133, 0.28)', editorialDot: '#D9381E', appleDot: '#DC2626' },
} as const;
