// 008：《为什么你夸他一句他就考砸，骂他一顿反而进步？》（回归均值，amber 琥珀档案）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/008-regression-mean/script.json";
import timingJson from "../../../episodes/008-regression-mean/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { RegressionFlightModel } from "./Model";
import { Ending, EverydayTraps, KahnemanStory, Opening } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="回归均值" en="REGRESSION TO THE MEAN" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><KahnemanStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><RegressionFlightModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><EverydayTraps /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["回归均值"] },
        b04: { mode: "none" },
        b08: { mode: "subtitle", size: 64, highlight: ["骂比夸管用"] },
        b17: { mode: "subtitle", size: 64, highlight: ["92%"] },
        b18: { mode: "subtitle", size: 64, highlight: ["86%"] },
        b24: { mode: "subtitle", size: 64, highlight: ["随机运气"] },
        b28: { mode: "subtitle", size: 64, highlight: ["冠军基金"] },
        b34: { mode: "subtitle", size: 64, highlight: ["长期均值"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["回归"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "回归均值丹尼尔卡尼曼以色列空军教官为什么教官深信骂比夸更管用完美降落教官表扬下一次往往变差糟糕降落教官痛骂好模拟名飞行员两次成绩超常被夸组退步失常挨骂组进步均值第次飞行表现真实实力随机运气极端发挥后大概率回落和夸骂本身毫无因果体育杂志封面魔咒基金投资冠军基金魔咒亲子教育打击式教育错觉",
  "0123456789.%→+-=≥≤()",
];

export const Ep008: React.FC<EpisodeProps> = ({ bgm }) => {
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
