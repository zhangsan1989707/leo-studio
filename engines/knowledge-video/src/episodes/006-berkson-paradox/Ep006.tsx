// 006：《为什么越优秀的人，反而越容易单身？》（伯克森悖论，spotlight 舞台聚光）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/006-berkson-paradox/script.json";
import timingJson from "../../../episodes/006-berkson-paradox/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { BerksonScatterModel } from "./Model";
import { Ending, HospitalStory, Opening, RealWorldTransfer } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="伯克森悖论" en="BERKSON'S PARADOX" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><HospitalStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><BerksonScatterModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><RealWorldTransfer /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["伯克森悖论"] },
        b04: { mode: "none" },
        b08: { mode: "subtitle", size: 64, highlight: ["0%"] },
        b20: { mode: "subtitle", size: 64, highlight: ["-0.50"] },
        b24: { mode: "subtitle", size: 64, highlight: ["10 人"] },
        b27: { mode: "subtitle", size: 64, highlight: ["筛选门槛"] },
        b31: { mode: "subtitle", size: 64, highlight: ["幸存者"] },
        b34: { mode: "subtitle", size: 64, highlight: ["虚假负相关"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["筛选框"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "伯克森悖论约瑟夫伯克森梅奥诊所统计学家住院样本如何制造出并不存在的疾病关联医院内部样本全社会随机普查相关性模拟人截断散点模型全体人群相关性门槛筛选后相关性入围样本双高颜值能力性格人品总分门槛线碰撞偏倚独立变量共同门槛虚假负相关亲密关系名企招聘影视口碑",
  "0123456789.%→+-=≥/()",
];

export const Ep006: React.FC<EpisodeProps> = ({ bgm }) => {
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
