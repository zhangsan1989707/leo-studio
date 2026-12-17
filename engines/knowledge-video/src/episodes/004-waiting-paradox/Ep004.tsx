// 004：《为什么你等公交，总是刚走一辆？》（检查悖论，spotlight 剧场聚光）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/004-waiting-paradox/script.json";
import timingJson from "../../../episodes/004-waiting-paradox/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { WaitingRulerModel } from "./Model";
import { BunchingAndLife, Ending, FellerArchive, Opening } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="检查悖论" en="THE INSPECTION PARADOX" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b09"><FellerArchive /></Scene>
    <Scene from="b10" to="b25" pushIn={false}><WaitingRulerModel /></Scene>
    <Scene from="b26" to="b34" pushIn={false}><BunchingAndLife /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["刚错过上一班"] },
        b04: { mode: "none" },
        b09: { mode: "subtitle", size: 64, highlight: ["远超 5 分钟"] },
        b19: { mode: "subtitle", size: 64, highlight: ["90%"] },
        b20: { mode: "subtitle", size: 64, highlight: ["8.2 分钟"] },
        b22: { mode: "subtitle", size: 64, highlight: ["10 分钟"] },
        b25: { mode: "subtitle", size: 64, highlight: ["方差 σ²"] },
        b29: { mode: "subtitle", size: 64, highlight: ["漫长空白"] },
        b34: { mode: "subtitle", size: 64, highlight: ["时间抽样陷阱"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["装下路过的你"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "检查悖论威廉费勒概率论经典教材只要间隔不均长空档就会吃掉你的等待时间模拟分钟交替发车均值仍公交时间轴乘客平均等待时间落入长间隔平均发车间隔严格准点交替完全随机检查悖论恒等式发车越不稳定方差越大你等得越久公交串车正反馈两车串车重叠后方真空西雅图实测大学课堂人数错觉教务处均值人但学生体感大班人多你落进大班的概率天然更高超市排队与堵车体感总觉得隔壁队伍更快红灯特别长长等待窗口天生占据更多时间面积",
  "0123456789.%μσ²/+=m",
];

export const Ep004: React.FC<EpisodeProps> = ({ bgm }) => {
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
