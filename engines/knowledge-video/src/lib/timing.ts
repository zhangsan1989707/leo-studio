// 节奏规则（见 CLAUDE.md）。纯函数，scripts/build-timing.ts 与渲染代码共用。
import { beatCharCount, type Script, type Template } from "./script";

export const FPS = 30;
export const MIN_BEAT_SEC = 2.2;
export const CHARS_PER_SEC = 4;
export const BASE_PAD_SEC = 0.8;
export const EMPHASIS_BONUS_SEC = 1.2;
export const COUNTDOWN_SEC = 1;
export const CROSSFADE_SEC = 0.4;

export const TEMPLATE_RANGE_SEC: Record<Template, [number, number]> = {
  essay: [120, 180],
  puzzle: [60, 90],
};

export type BeatTiming = {
  id: string;
  section: string;
  chars: number;
  emphasis: boolean;
  countdown: boolean;
  durationSec: number;
  startSec: number;
  startFrame: number;
  durationInFrames: number;
  endFrame: number;
};

export type Timing = {
  id: string;
  template: Template;
  fps: number;
  crossfadeSec: number;
  crossfadeFrames: number;
  totalSec: number;
  totalFrames: number;
  beats: BeatTiming[];
};

export const isCountdownBeat = (template: Template, lines: string[]) =>
  template === "puzzle" && lines.length === 1 && /^\d+$/.test(lines[0].trim());

// 每期可在 script.json 里用 pace 单独调语速；不写则用默认节奏规则
export type Pace = { charsPerSec?: number; padSec?: number; minSec?: number; emphasisSec?: number };

export const beatDurationSec = (template: Template, lines: string[], emphasis: boolean, pace: Pace = {}) => {
  if (isCountdownBeat(template, lines)) return COUNTDOWN_SEC;
  const cps = pace.charsPerSec ?? CHARS_PER_SEC;
  const base = Math.max(pace.minSec ?? MIN_BEAT_SEC, beatCharCount(lines) / cps + (pace.padSec ?? BASE_PAD_SEC));
  return base + (emphasis ? (pace.emphasisSec ?? EMPHASIS_BONUS_SEC) : 0);
};

export const buildTiming = (script: Script, fps = FPS): Timing => {
  let cum = 0;
  const beats: BeatTiming[] = script.beats.map((b) => {
    const durationSec = beatDurationSec(script.template, b.lines, b.emphasis, script.pace);
    const startSec = cum;
    cum += durationSec;
    const startFrame = Math.round(startSec * fps);
    const endFrame = Math.round(cum * fps);
    return {
      id: b.id,
      section: b.section,
      chars: beatCharCount(b.lines),
      emphasis: b.emphasis,
      countdown: isCountdownBeat(script.template, b.lines),
      durationSec: Math.round(durationSec * 1000) / 1000,
      startSec: Math.round(startSec * 1000) / 1000,
      startFrame,
      durationInFrames: endFrame - startFrame,
      endFrame,
    };
  });
  return {
    id: script.id,
    template: script.template,
    fps,
    crossfadeSec: CROSSFADE_SEC,
    crossfadeFrames: Math.round(CROSSFADE_SEC * fps),
    totalSec: Math.round(cum * 1000) / 1000,
    totalFrames: beats[beats.length - 1].endFrame,
    beats,
  };
};

export const inTemplateRange = (t: Timing) => {
  const [lo, hi] = TEMPLATE_RANGE_SEC[t.template];
  return t.totalSec >= lo && t.totalSec <= hi;
};

// —— 渲染时用的查询 ——

export const getBeat = (t: Timing, id: string) => {
  const b = t.beats.find((x) => x.id === id);
  if (!b) throw new Error(`timing 中没有 beat ${id}`);
  return b;
};

// 一段连续 beat 的帧范围 [from, to)
export const beatRange = (t: Timing, fromId: string, toId: string = fromId) => {
  const a = getBeat(t, fromId);
  const b = getBeat(t, toId);
  return { from: a.startFrame, to: b.endFrame, duration: b.endFrame - a.startFrame };
};

// 某个 beat 内部的进度：frac 为 beat 时长的比例
export const beatFrame = (t: Timing, id: string, frac = 0) => {
  const b = getBeat(t, id);
  return b.startFrame + Math.round(b.durationInFrames * frac);
};
