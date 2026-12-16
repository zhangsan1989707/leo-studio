// {{ID}}：按 beat 编排画面。结构对应 templates 生成的 44 个 beat，改脚本时同步调整这里的 beat 区间。
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/{{ID}}/script.json";
import timingJson from "../../../episodes/{{ID}}/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { img } from "./common";
import { ModelStage } from "./Model";
import { Ending, Historical, Opening, PaperStage } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background starCount={60}>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="【两字片名】" en="【ENGLISH TITLE】" sub={script.beats[3].lines[0]} bg={img("opening.png")} /></Scene>
    <Scene from="b05" to="b11"><Historical src="history-1.png" year="【年代】" place="【地点 · 人物】" firstBeat="b05" /></Scene>
    <Scene from="b14" to="b24" pushIn={false}><ModelStage /></Scene>
    <Scene from="b26" to="b27" pushIn={false}><ModelStage /></Scene>
    <Scene from="b29"><Historical src="history-2.png" year="【年份】" place="【地点 · 人物】" firstBeat="b29" /></Scene>
    <Scene from="b30" to="b31"><PaperStage firstBeat="b30" /></Scene>
    <Scene from="b33"><PaperStage firstBeat="b33" /></Scene>
    <Scene from="b34" to="b38"><Historical src="history-1.png" year="【年代】" place="【揭晓】" firstBeat="b34" /></Scene>
    <Scene from="b39" to="b42" pushIn={false}><StepList head="b39" items={["b40", "b41", "b42"]} /></Scene>
    <Scene from="b43" to="b44"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b04: { mode: "none" },
        b21: { mode: "subtitle", size: 72 }, // 关键数字出现在图表上方，用字幕而不是金句卡，避免挡住图表
        b39: { mode: "none" },
        b40: { mode: "none" },
        b41: { mode: "none" },
        b42: { mode: "none" },
        b44: { mode: "end" },
        // 金句卡挡住图表时，把该 beat 改成 { mode: "subtitle", size: 72 }
        // 关键词金色：bXX: { highlight: ["词"] }
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  // 画面上额外出现的文字（年份戳、读数标签、文献标题等）都要加进来，否则字体可能缺字
  "【两字片名】【ENGLISH TITLE】【年代】【地点 · 人物】【年份】【揭晓】模拟示意0123456789.%",
];

export const Ep{{NUM}}: React.FC<EpisodeProps> = ({ bgm }) => {
  useFonts(fontTexts);
  return (
    <AbsoluteFill>
      <EpisodeProvider script={script} timing={timing}>
        <Body />
      </EpisodeProvider>
      <Bgm src={bgm} />
    </AbsoluteFill>
  );
};
