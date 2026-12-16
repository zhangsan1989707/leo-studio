// 中文断行：一行放不下时，优先在行内标点处断，其次在词边界断（避开单字词两侧），最后才从中间断。
// 竖屏字幕与金句共用。纯函数，有测试。
import { plainText } from "./script";

const BREAK_PUNCT = "，、；：";
// 在这些虚词之后断行通常更自然（“遇到 / 同一天”）
const GOOD_AFTER = "的了到在是和与就都也还又着过把被让给对向从";

const len = (s: string) => [...plainText(s)].length;

// 把一行拆成两段的位置（返回前一段最后一个字的下标）
export const splitPoint = (line: string): number => {
  const chars = [...line];
  const mid = chars.length / 2;
  let best = -1;
  chars.forEach((c, i) => {
    if (i < 1 || i >= chars.length - 3) return;
    if (BREAK_PUNCT.includes(c) && (best < 0 || Math.abs(i - mid) < Math.abs(best - mid))) best = i;
  });
  if (best >= 0) return best;
  // 分词器常把“同一天”切成“同一|天”，所以紧挨单字词的边界加罚分
  const segs = [...new Intl.Segmenter("zh", { granularity: "word" }).segment(line)].map((w) => [...w.segment].length);
  let pos = 0;
  let bestScore = Infinity;
  segs.forEach((n, k) => {
    pos += n;
    if (pos <= 1 || pos >= chars.length - 1 || k + 1 >= segs.length) return;
    const score =
      Math.abs(pos - 1 - mid) + (n === 1 || segs[k + 1] === 1 ? 3 : 0) - (GOOD_AFTER.includes(chars[pos - 1]) ? 2.5 : 0);
    if (score < bestScore) {
      bestScore = score;
      best = pos - 1;
    }
  });
  return best >= 0 ? best : Math.floor(mid) - 1;
};

// 把一行断成若干段，每段不超过 maxChars 个字（「」不计）
export const wrapLine = (line: string, maxChars: number): string[] => {
  if (len(line) <= maxChars || len(line) <= 2) return [line];
  const chars = [...line];
  const at = splitPoint(line);
  const a = chars.slice(0, at + 1).join("").trimEnd();
  const b = chars.slice(at + 1).join("").trimStart();
  if (!a || !b) return [line];
  return [...wrapLine(a, maxChars), ...wrapLine(b, maxChars)];
};

export const wrapLines = (lines: string[], maxChars: number) => lines.flatMap((l) => wrapLine(l, maxChars));
