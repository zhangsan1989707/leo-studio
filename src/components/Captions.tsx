import React, { useMemo } from 'react';
import { interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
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

const toPhrases = (words: ReturnType<typeof tagWords>): Phrase[] => {
  const out: Phrase[] = [];
  let cur: Phrase | null = null;
  let chars = 0;
  words.forEach((w, i) => {
    const prev = words[i - 1];
    const gap = prev ? w.startMs - prev.endMs : 0;
    const len = strip(w.text).length;
    if (!cur || gap > 140 || chars + len > 12) {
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

/** 剪映式逐字弹出字幕：深色主题粗描边，浅色主题(Apple/Claude)配高对比胶囊底 */
export const KaraokeCaptions: React.FC<{
  words: WordTiming[];
  emphasis?: string[];
  redWords?: string[];
}> = ({ words, emphasis = [], redWords = [] }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const th = useTheme();
  const ms = (frame / fps) * 1000;

  const phrases = useMemo(() => toPhrases(tagWords(words, emphasis, redWords)), [words, emphasis, redWords]);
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

  return (
    <div
      style={{
        position: 'absolute',
        left: 40,
        right: 120,
        top: 1260,
        height: 200,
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
