import React from "react";
import { useLayout } from "../theme/layout";
import { EndCard } from "./EndCard";
import { QuoteCard } from "./QuoteCard";
import { Scene, useEpisode } from "./Scene";
import { Subtitle, type Align } from "./Subtitle";

export type BeatLayout = {
  // subtitle：普通字幕；quote：满屏金句；end：EndCard；none：文字由每期画面自己画
  mode?: "subtitle" | "quote" | "end" | "none";
  x?: number;
  y?: number;
  align?: Align;
  size?: number;
  highlight?: string[];
  showEn?: boolean;
  delay?: number;
  initialOpacity?: number;
  pushIn?: boolean;
  // 金句的显示断行（只改换行位置，拼接后必须与脚本原文一致）
  breaks?: string[];
  // 竖屏时覆盖以上设置
  v?: Omit<BeatLayout, "v">;
};

export const defaultMode = (lines: string[], emphasis: boolean): BeatLayout["mode"] =>
  emphasis && lines.length === 1 ? "quote" : "subtitle";

type Props = {
  layouts?: Record<string, BeatLayout>;
  defaults?: BeatLayout;
};

// 竖屏时，横屏的位置参数（x、y、align、size）不沿用，只用 v 里给的
// 断行只能改换行位置，不能改字
export const applyBreaks = (lines: string[], breaks: string[] | undefined, id: string) => {
  if (!breaks) return lines;
  if (breaks.join("") !== lines.join("")) throw new Error(`${id} 的 breaks 与脚本原文不一致`);
  return breaks;
};

const resolve = (L: BeatLayout, vertical: boolean): BeatLayout => {
  if (!vertical) return L;
  // eslint-disable-next-line @typescript-eslint/no-unused-vars
  const { x, y, align, size, v, ...rest } = L;
  return { ...rest, ...v };
};

// 按 timing.json 逐 beat 显示字幕层，beat 之间 0.4 秒交叉淡化
export const BeatTrack: React.FC<Props> = ({ layouts = {}, defaults = {} }) => {
  const { script, timing } = useEpisode();
  const { v } = useLayout();
  return (
    <>
      {script.beats.map((b) => {
        const t = timing.beats.find((x) => x.id === b.id)!;
        const D = resolve(defaults, v);
        const B = resolve(layouts[b.id] ?? {}, v);
        const L: BeatLayout = { ...D, ...B };
        const mode = L.mode ?? defaultMode(b.lines, b.emphasis);
        if (mode === "none") return null;
        const en = L.showEn === false ? undefined : b.en;
        const first = t.startFrame === 0;
        return (
          <Scene key={b.id} from={b.id} pushIn={L.pushIn ?? true}>
            {mode === "quote" ? (
              <QuoteCard lines={applyBreaks(b.lines, L.breaks, b.id)} highlight={L.highlight} en={en} origin={t.startFrame} />
            ) : mode === "end" ? (
              <EndCard lines={applyBreaks(b.lines, L.breaks, b.id)} highlight={L.highlight} en={en} origin={t.startFrame} channelAt={Math.round(t.durationInFrames * 0.3)} />
            ) : (
              <Subtitle
                lines={b.lines}
                en={en}
                highlight={L.highlight}
                x={L.x}
                y={L.y}
                align={L.align}
                size={L.size}
                delay={L.delay}
                origin={t.startFrame}
                initialOpacity={L.initialOpacity ?? (first ? 0.6 : 0)}
              />
            )}
          </Scene>
        );
      })}
    </>
  );
};
