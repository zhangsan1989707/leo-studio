import React, { useMemo } from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import { WordTiming } from '../types';
import { FONT, STROKE, useTheme } from './Theme';

interface Phrase {
  words: (WordTiming & { tone: 'y' | 'r' | 'w' })[];
  startMs: number;
  endMs: number;
}

const strip = (s: string) => s.replace(/[\s，。！？、；：,.!?;:“”"'‘’（）()《》【】\-—…·]/g, '').toLowerCase();

const tagWords = (words: WordTiming[], yellow: string[], red: string[]) => {
  let joined = '';
  const spans: [number, number][] = [];
  words.forEach((w) => {
    const t = strip(w.text);
    spans.push([joined.length, joined.length + t.length]);
    joined += t;
  });
  const mark = (keys: string[]) => {
    const hit = new Array(words.length).fill(false);
    keys.forEach((k) => {
      const key = strip(k);
      if (!key) return;
      let from = 0;
      while (true) {
        const idx = joined.indexOf(key, from);
        if (idx < 0) break;
        const end = idx + key.length;
        spans.forEach(([s, e], i) => {
          if (s < end && e > idx) hit[i] = true;
        });
        from = end;
      }
    });
    return hit;
  };
  const y = mark(yellow);
  const r = mark(red);
  return words.map((w, i) => ({ ...w, tone: (r[i] ? 'r' : y[i] ? 'y' : 'w') as 'y' | 'r' | 'w' }));
};

const toPhrases = (words: ReturnType<typeof tagWords>, maxChars = 12, pauseGapMs = 140): Phrase[] => {
  const out: Phrase[] = [];
  let cur: Phrase | null = null;
  let chars = 0;
  words.forEach((w, i) => {
    const prev = words[i - 1];
    const gap = prev ? w.startMs - prev.endMs : 0;
    const len = strip(w.text).length;
    const prevEndedClause = prev ? /[，。！？；：,.!?;:]/.test(prev.text) : false;
    if (!cur || gap > pauseGapMs || prevEndedClause || chars + len > maxChars) {
      cur = { words: [], startMs: w.startMs, endMs: w.endMs };
      out.push(cur);
      chars = 0;
    }
    cur.words.push(w);
    cur.endMs = w.endMs;
    chars += len;
  });
  return out;
};

/** 剪映式逐字弹出字幕：支持默认粗描边 / 浅色胶囊 / 风格 C 带头像圆角白色对话胶囊 */
export const KaraokeCaptions: React.FC<{
  words: WordTiming[];
  emphasis?: string[];
  redWords?: string[];
  styleVariant?: 'default' | 'capsule' | 'cinematic';
  avatar?: string;
  maxChars?: number;
}> = ({ words, emphasis = [], redWords = [], styleVariant = 'default', avatar = 'brand/logo.jpg', maxChars }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const isLandscape = width > height;
  const th = useTheme();
  const ms = (frame / fps) * 1000;

  const isCapsule = styleVariant === 'capsule';
  const isCinematic = styleVariant === 'cinematic';
  const effectiveMaxChars = maxChars ?? (isCapsule ? 10 : isCinematic ? 13 : 12);
  const pauseGapMs = isCapsule ? 115 : 140;

  const phrases = useMemo(
    () => toPhrases(tagWords(words, emphasis, redWords), effectiveMaxChars, pauseGapMs),
    [words, emphasis, redWords, effectiveMaxChars, pauseGapMs]
  );
  if (phrases.length === 0) return null;

  let active = phrases.findIndex(
    (p, i) => ms >= p.startMs - 60 && (i === phrases.length - 1 || ms < phrases[i + 1].startMs - 60)
  );
  if (active < 0) active = ms < phrases[0].startMs ? -1 : phrases.length - 1;
  if (active < 0) return null;
  const phrase = phrases[active];
  if (ms > phrase.endMs + 600) return null;

  const visibleWords = phrase.words.filter((w) => frame >= (w.startMs / 1000) * fps - 2);
  if (visibleWords.length === 0) return null;

  if (isCinematic) {
    const phraseStartF = (phrase.startMs / 1000) * fps - 2;
    const fadeIn = interpolate(frame - phraseStartF, [0, 7], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
    const slideY = interpolate(fadeIn, [0, 1], [8, 0]);
    const phraseLen = phrase.words.reduce((sum, w) => sum + strip(w.text).length, 0);
    const fontSize = isLandscape ? 36 : phraseLen >= 13 ? 42 : 46;

    return (
      <div
        style={{
          position: 'absolute',
          left: isLandscape ? 120 : 56,
          right: isLandscape ? 120 : 56,
          top: isLandscape ? 920 : 1420,
          height: isLandscape ? 105 : 126,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 62,
          fontFamily: FONT,
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            flexWrap: 'wrap',
            maxWidth: '100%',
            background: 'rgba(7, 11, 20, 0.78)',
            border: '1px solid rgba(255, 255, 255, 0.09)',
            borderRadius: 14,
            padding: isLandscape ? '10px 24px' : '12px 28px',
            boxShadow: '0 14px 36px rgba(0, 0, 0, 0.52)',
            backdropFilter: 'blur(12px)',
            opacity: fadeIn,
            transform: `translateY(${slideY}px)`,
          }}
        >
          {phrase.words.map((w, i) => {
            const startF = (w.startMs / 1000) * fps - 2;
            const isSpoken = frame >= startF;
            const wordFade = interpolate(frame - startF, [0, 4], [0.45, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
            const color =
              w.tone === 'y'
                ? '#E8C96D'
                : w.tone === 'r'
                  ? '#F87171'
                  : '#F8FAFC';
            return (
              <span
                key={i}
                style={{
                  display: 'inline-block',
                  color,
                  fontSize,
                  fontWeight: w.tone === 'w' ? 700 : 900,
                  lineHeight: 1.28,
                  letterSpacing: 0.6,
                  margin: '0 1px',
                  opacity: isSpoken ? wordFade : 0.28,
                }}
              >
                {w.text}
              </span>
            );
          })}
        </div>
      </div>
    );
  }

  if (isCapsule) {
    const phraseVisualLen = phrase.words.reduce((sum, w) => sum + strip(w.text).length, 0);
    const baseFontSize = phraseVisualLen <= 8 ? 46 : phraseVisualLen <= 10 ? 42 : 38;
    const phraseStartF = (phrase.startMs / 1000) * fps - 2;
    const capsulePop = spring({
      frame: Math.max(0, frame - phraseStartF),
      fps,
      config: { damping: 14, stiffness: 260, mass: 0.55 },
    });

    return (
      <div
        style={{
          position: 'absolute',
          left: isLandscape ? 120 : 40,
          right: isLandscape ? 120 : 116,
          top: isLandscape ? 920 : 1310,
          height: isLandscape ? 110 : 140,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          zIndex: 62,
          fontFamily: FONT,
          pointerEvents: 'none',
        }}
      >
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 16,
            maxWidth: '100%',
            background: '#FFFFFF',
            border: th.isLight ? `2.5px solid ${th.accent}` : '3.5px solid #FFE600',
            borderRadius: 999,
            padding: '12px 30px 12px 14px',
            boxShadow: th.isLight
              ? `0 14px 36px rgba(15, 23, 42, 0.16), 0 0 18px ${th.accentGlow}`
              : '0 14px 36px rgba(0, 0, 0, 0.58), 0 0 24px rgba(255, 230, 0, 0.25)',
            transform: `scale(${interpolate(capsulePop, [0, 1], [0.92, 1])}) translateY(${interpolate(capsulePop, [0, 1], [14, 0])}px)`,
            opacity: Math.min(1, capsulePop * 1.5),
          }}
        >
          <div
            style={{
              width: 68,
              height: 68,
              borderRadius: '50%',
              overflow: 'hidden',
              border: '3px solid #0B0F19',
              background: '#0B0F19',
              flexShrink: 0,
            }}
          >
            <Img src={staticFile(avatar)} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
          </div>
          <div
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              flexWrap: 'nowrap',
              overflow: 'hidden',
              minWidth: 0,
            }}
          >
            {phrase.words.map((w, i) => {
              const startF = (w.startMs / 1000) * fps - 2;
              if (frame < startF) return null;
              const s = spring({ frame: frame - startF, fps, config: { damping: 12, stiffness: 280, mass: 0.45 } });
              const scale = interpolate(s, [0, 1], [1.2, 1]);
              const isRed = w.tone === 'r';
              const isYellow = w.tone === 'y';
              return (
                <span
                  key={i}
                  style={{
                    display: 'inline-block',
                    transform: `scale(${scale})`,
                    color: isRed ? '#E11D48' : isYellow ? '#B45309' : '#111827',
                    background: isYellow ? 'rgba(255, 230, 0, 0.34)' : 'transparent',
                    borderRadius: isYellow ? 8 : 0,
                    padding: isYellow ? '0 3px' : 0,
                    fontSize: baseFontSize,
                    fontWeight: 900,
                    lineHeight: 1.2,
                    whiteSpace: 'nowrap',
                    letterSpacing: 0.5,
                  }}
                >
                  {w.text}
                </span>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div
      style={{
        position: 'absolute',
        left: isLandscape ? 120 : 40,
        right: 120,
        top: isLandscape ? 910 : 1260,
        height: isLandscape ? 130 : 200,
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 60,
        fontFamily: FONT,
      }}
    >
      <div
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          flexWrap: 'wrap',
          background: th.captionBg,
          padding: th.isLight ? '14px 28px' : 0,
          borderRadius: th.isLight ? 24 : 0,
          boxShadow: th.isLight ? '0 14px 36px rgba(0,0,0,0.18)' : 'none',
        }}
      >
        {phrase.words.map((w, i) => {
          const startF = (w.startMs / 1000) * fps - 2;
          if (frame < startF) return null;
          const s = spring({ frame: frame - startF, fps, config: { damping: 10, stiffness: 260, mass: 0.5 } });
          const big = w.tone !== 'w';
          const scale = interpolate(s, [0, 1], [big ? 1.65 : 1.28, 1]);
          const color = w.tone === 'y' ? th.captionEmphasis : w.tone === 'r' ? th.captionRed : th.captionText;
          return (
            <span
              key={i}
              style={{
                display: 'inline-block',
                transform: `scale(${scale}) translateY(${interpolate(s, [0, 1], [16, 0])}px)`,
                color,
                fontSize: th.isLight ? (big ? 62 : 54) : big ? 84 : 72,
                fontWeight: 900,
                lineHeight: 1.25,
                margin: '0 2px',
                ...(th.isLight ? {} : STROKE(big ? 10 : 9, th.captionStroke)),
                textShadow: th.isLight ? 'none' : '0 8px 18px rgba(0,0,0,0.8)',
              }}
            >
              {w.text}
            </span>
          );
        })}
      </div>
    </div>
  );
};
