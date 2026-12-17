// 009：《为什么两项指标都输的方案，合并起来反而赢了？》（辛普森悖论，noir-gold 暗黑暖金）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/009-simpson-paradox/script.json";
import timingJson from "../../../episodes/009-simpson-paradox/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { SimpsonBarModel } from "./Model";
import { BmjStory, DataTraps, Ending, Opening } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="辛普森悖论" en="SIMPSON'S PARADOX" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><BmjStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><SimpsonBarModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><DataTraps /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["辛普森悖论"] },
        b04: { mode: "none" },
        b11: { mode: "subtitle", size: 64, highlight: ["93.1%"] },
        b14: { mode: "subtitle", size: 64, highlight: ["73.0%"] },
        b19: { mode: "subtitle", size: 64, highlight: ["75%"] },
        b24: { mode: "subtitle", size: 64, highlight: ["混淆变量"] },
        b30: { mode: "subtitle", size: 64, highlight: ["拆分维度"] },
        b34: { mode: "subtitle", size: 64, highlight: ["加权平均"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["分母"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "辛普森悖论英国医学杂志例临床统计肾结石临床数据总账赢家为何两项全输医院合并总账单各人真实临床对照小结石组胜出大结石组再真相揭晓极难治在两组里的占比严重失衡接了重症只总均值组内胜率样本权重合并数据抹掉了难度权重让弱方案靠挑软柿子反超伯克利招生性别歧视乌龙电商运营转化率越改越低职场考核",
  "0123456789.%→×=/()",
];

export const Ep009: React.FC<EpisodeProps> = ({ bgm }) => {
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
