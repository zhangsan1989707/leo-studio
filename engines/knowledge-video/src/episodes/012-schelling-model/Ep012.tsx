// 012：《为什么你只想要一点点同温层，整个城市就彻底分裂了？》（谢林隔离模型，atlas 知识图谱）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/012-schelling-model/script.json";
import timingJson from "../../../episodes/012-schelling-model/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { SchellingGridModel } from "./Model";
import { EchoChambers, Ending, Opening, SchellingStory } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="谢林隔离模型" en="SCHELLING SEGREGATION MODEL" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><SchellingStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><SchellingGridModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><EchoChambers /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["谢林模型"] },
        b04: { mode: "none" },
        b17: { mode: "subtitle", size: 64, highlight: ["连锁反应"] },
        b21: { mode: "subtitle", size: 64, highlight: ["81%"] },
        b23: { mode: "subtitle", size: 64, highlight: ["临界相变"] },
        b26: { mode: "subtitle", size: 64, highlight: ["系统涌现"] },
        b30: { mode: "subtitle", size: 64, highlight: ["信息茧房"] },
        b34: { mode: "subtitle", size: 64, highlight: ["异质连接"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["窗户"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "谢林隔离模型托马斯谢林诺贝尔经济学奖为什么温和的偏好会自发演变成彻底的城市隔离邻居里只要有同类就满意不动模拟城市迁移模型温和门槛同类邻居平均占比迁移回合第轮微观动机与宏观行为微小偏好彻底隔离宏观极端分裂不需要极端分子只需一次次连锁搬家推荐算法信息茧房的形成社区社群温和派退场效应组织团队同质化盲区",
  "0123456789.%→×/()",
];

export const Ep012: React.FC<EpisodeProps> = ({ bgm }) => {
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
