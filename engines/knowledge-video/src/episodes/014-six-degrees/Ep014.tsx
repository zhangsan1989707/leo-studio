// 014：《为什么你和世界上任何一个陌生人，最多只隔 6 个人？》（六度分隔，lineart 白线极简）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/014-six-degrees/script.json";
import timingJson from "../../../episodes/014-six-degrees/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { SmallWorldModel } from "./Model";
import { Ending, MilgramStory, Opening, WeakTiesApps } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="六度分隔与小世界" en="SIX DEGREES & SMALL WORLD" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><MilgramStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><SmallWorldModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><WeakTiesApps /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["6 个人"] },
        b04: { mode: "none" },
        b08: { mode: "subtitle", size: 64, highlight: ["6 次"] },
        b20: { mode: "subtitle", size: 64, highlight: ["36%"] },
        b24: { mode: "subtitle", size: 64, highlight: ["弱连接"] },
        b28: { mode: "subtitle", size: 64, highlight: ["破圈"] },
        b34: { mode: "subtitle", size: 64, highlight: ["虫洞"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["捷径"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "六度分隔与小世界斯坦利米尔格拉姆哈佛寄信实验内布拉斯加到波士顿中位数只需次转手跨越半个美国的陌生人链条中位数恰好步就此诞生模拟节点瓦茨斯托加茨小世界网络纯熟人近邻环网加入条弱连接后平均距离暴跌高聚类熟人圈极少数跨界弱连接只需条随机虫洞整个世界立刻折叠成步之内职场机会弱连接的威力内容传播跨圈层引爆点神经科学人脑也是小世界",
  "0123456789.%→-+/()",
];

export const Ep014: React.FC<EpisodeProps> = ({ bgm }) => {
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
