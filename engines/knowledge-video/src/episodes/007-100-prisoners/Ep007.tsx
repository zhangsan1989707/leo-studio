// 007：《100 个人被关进密室，为什么有 31% 的概率全员生还？》（100 囚徒难题，atlas 知识图谱）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/007-100-prisoners/script.json";
import timingJson from "../../../episodes/007-100-prisoners/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { PrisonersLoopModel } from "./Model";
import { Ending, OriginStory, Opening, SwapMiracle } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="100 囚徒难题" en="100 PRISONERS PROBLEM" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><OriginStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><PrisonersLoopModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><SwapMiracle /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["31%"] },
        b04: { mode: "none" },
        b08: { mode: "subtitle", size: 64, highlight: ["30 个零"] },
        b17: { mode: "subtitle", size: 64, highlight: ["全员生还"] },
        b20: { mode: "subtitle", size: 64, highlight: ["31.18%"] },
        b23: { mode: "subtitle", size: 64, highlight: ["329 局"] },
        b28: { mode: "subtitle", size: 64, highlight: ["30.69%"] },
        b30: { mode: "subtitle", size: 64, highlight: ["100%"] },
        b34: { mode: "subtitle", size: 64, highlight: ["命运绑定"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["闭环"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "囚徒难题安娜加尔彼得米尔特森随机胜率数学奇迹小数点后整整零比中十次头奖还难模拟抽屉置换闭环追踪策略核心顺藤摸瓜打开自己编号按纸条跳最长闭环全员生还蒙特卡洛实战验证随机盲抽策略理论渐近生还概率精确把次独立赌博捆绑成共同命运终极反转只交换两个抽屉致命长环最多条一刀两断生还",
  "0123456789.%→≤>-()/✂¹⁰⁰",
];

export const Ep007: React.FC<EpisodeProps> = ({ bgm }) => {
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
