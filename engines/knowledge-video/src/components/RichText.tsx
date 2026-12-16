import React from "react";
import { useTheme } from "../styles";

// 把一行文字拆成普通段和金色强调段：「」包住的词，或 highlight 列表里的词
export const splitHighlight = (line: string, highlight: string[] = []) => {
  const parts: { text: string; hot: boolean }[] = [];
  const re = /「([^」]*)」/g;
  let last = 0;
  let m: RegExpExecArray | null;
  const pushPlain = (s: string) => {
    if (!s) return;
    const words = highlight.filter((w) => w && s.includes(w)).sort((a, b) => b.length - a.length);
    if (words.length === 0) {
      parts.push({ text: s, hot: false });
      return;
    }
    const w = words[0];
    const idx = s.indexOf(w);
    pushPlain(s.slice(0, idx));
    parts.push({ text: w, hot: true });
    pushPlain(s.slice(idx + w.length));
  };
  while ((m = re.exec(line))) {
    pushPlain(line.slice(last, m.index));
    parts.push({ text: m[1], hot: true });
    last = m.index + m[0].length;
  }
  pushPlain(line.slice(last));
  return parts;
};

export const RichLine: React.FC<{ line: string; highlight?: string[]; hotColor?: string }> = ({
  line,
  highlight,
  hotColor,
}) => {
  const { COLORS, glow } = useTheme();
  hotColor = hotColor ?? COLORS.gold;
  return (
  <>
    {splitHighlight(line, highlight).map((p, i) =>
      p.hot ? (
        <span key={i} style={{ color: hotColor, filter: glow(hotColor, 0.6) }}>
          {p.text}
        </span>
      ) : (
        <span key={i}>{p.text}</span>
      ),
    )}
  </>
  );
};
