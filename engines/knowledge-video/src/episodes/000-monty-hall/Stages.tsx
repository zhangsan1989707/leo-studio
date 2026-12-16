// 000：三扇门的各个场景与文献（全部代码绘制，不用图片）
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";
import { Doors } from "./Doors";

// 开头：三扇门，中间一扇微微发光（犹豫）
export const Opening: React.FC = () => {
  const { p, frame } = useBeatEase();
  const pulse = 0.5 + 0.5 * Math.sin(frame / 10);
  return <Doors doors={[{}, { glow: pulse * p("b01", 0, 0.5) }, {}]} />;
};

// 故事：读者的题目，一步步演示
export const Story: React.FC = () => {
  const { p, at } = useBeatEase();
  const pick = p("b07", 0, 0.3);
  const open3 = p("b07", 0.4, 0.8);
  const ask = p("b08", 0, 0.4);
  const two = p("b09", 0.1, 0.5);
  const dimAll = p("b11", 0, 0.4);
  return (
    <AbsoluteFill>
      <Stamp year="1990" place="美国 · 周末杂志问答专栏" at={at("b05", 0.1)} />
      <Doors
        opacity={p("b06", 0, 0.3) * (1 - dimAll * 0.8)}
        doors={[
          { glow: pick * (1 - two), label: pick > 0.5 ? "你选的" : undefined },
          { glow: two, label: ask > 0.5 ? (two > 0.5 ? "×2" : "？") : undefined },
          { open: open3, reveal: "goat" },
        ]}
      />
      <Letters />
    </AbsoluteFill>
  );
};

// 一万封来信：信封越堆越多（示意）
const Letters: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { lin, p } = useBeatEase();
  const n = Math.round(60 * lin("b11", 0.1, 1));
  const o = p("b11", 0, 0.3);
  return (
    <AbsoluteFill style={{ opacity: o }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        {Array.from({ length: n }, (_, i) => {
          const x = 380 + ((i * 197) % 1160);
          const y = 300 + ((i * 89) % 420);
          const r = ((i * 37) % 30) - 15;
          return (
            <g key={i} transform={`translate(${x} ${y}) rotate(${r})`} opacity={0.85}>
              <rect x={-46} y={-30} width={92} height={60} rx={3} fill="#efe3c6" />
              <path d="M-46 -30 L 0 6 L 46 -30" fill="none" stroke="#b69a66" strokeWidth={2} />
            </g>
          );
        })}
      </svg>
      <div style={{ position: "absolute", right: 140, top: 160, textAlign: "right", fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold }}>
        ≈ 10,000<div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted }}>封来信（示意）</div>
      </div>
    </AbsoluteFill>
  );
};

// 文献：1975 年塞尔文的信、1991 年《纽约时报》
export const Selvin: React.FC = () => {
  const { at } = useBeatEase();
  return (
    <AbsoluteFill>
      <PaperDoc
        enter={at("b29", 0.1)}
        lines={[
          { text: "LETTERS TO THE EDITOR", size: 28, gap: 0 },
          { text: "A Problem in Probability", size: 64, italic: true, gap: 26 },
          { text: "STEVE SELVIN", size: 30, gap: 34 },
          { text: "The American Statistician, Vol. 29, No. 1, February 1975", size: 24, italic: true, gap: 34 },
          { text: "《一个概率问题》", size: 30, sc: true, gap: 26 },
        ]}
      />
      <Stamp year="1975" place="统计学家 · 塞尔文" at={at("b29", 0.2)} />
    </AbsoluteFill>
  );
};

export const Times: React.FC = () => {
  const { at } = useBeatEase();
  return (
    <AbsoluteFill>
      <PaperDoc
        enter={at("b33", 0)}
        tilt={1.5}
        lines={[
          { text: "THE NEW YORK TIMES · JULY 21, 1991", size: 26, gap: 0 },
          { text: "Behind Monty Hall's Doors:", size: 54, gap: 26 },
          { text: "Puzzle, Debate and Answer?", size: 54, gap: 6 },
          { text: "《蒙提·霍尔的门后：谜题、争论与答案？》", size: 28, sc: true, gap: 36 },
        ]}
      />
      <Stamp year="1991" place="头版报道" at={at("b33", 0.15)} />
    </AbsoluteFill>
  );
};

// 揭晓：课堂实验，三扇门反复换（示意）
export const Classroom: React.FC = () => {
  const { frame, p } = useBeatEase();
  const cycle = Math.floor(frame / 20) % 3;
  const on = p("b35", 0, 0.3);
  return (
    <AbsoluteFill>
      <Doors doors={[0, 1, 2].map((i) => ({ glow: on * (i === cycle ? 1 : 0), open: p("b36", 0.2, 0.6) * (i === 1 ? 1 : 0), reveal: i === 1 ? ("car" as const) : undefined }))} />
    </AbsoluteFill>
  );
};

// 结尾：那扇犹豫过的门打开，是车
export const Ending: React.FC = () => {
  const { p } = useBeatEase();
  return <Doors opacity={1 - 0.75 * p("b44", 0, 0.3)} doors={[{ dim: 1 }, { glow: 1, open: p("b43", 0.2, 0.8), reveal: "car" }, { dim: 1 }]} />;
};
