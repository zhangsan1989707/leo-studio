// 002：《为什么多修一条路，反而更堵车？》（布雷斯悖论，noir-gold 暗金档案）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/002-braess-paradox/script.json";
import timingJson from "../../../episodes/002-braess-paradox/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { BraessNetworkModel } from "./Model";
import { BraessHistory, Ending, Opening, SeoulCase } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="布雷斯悖论" en="BRAESS'S PARADOX" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><BraessHistory /></Scene>
    <Scene from="b11" to="b28" pushIn={false}><BraessNetworkModel /></Scene>
    <Scene from="b29" to="b34" pushIn={false}><SeoulCase /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["更慢"] },
        b04: { mode: "none" },
        b10: { mode: "subtitle", size: 64, highlight: ["变快了"] },
        b16: { mode: "subtitle", size: 64, highlight: ["65 分钟"] },
        b20: { mode: "subtitle", size: 64, highlight: ["40 分钟", "立省 25 分钟"] },
        b23: { mode: "subtitle", size: 64, highlight: ["80 分钟"] },
        b28: { mode: "subtitle", size: 64, highlight: ["纳什均衡"] },
        b32: { mode: "subtitle", size: 64, highlight: ["变快了"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["不必挤在同一条道上"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "布雷斯悖论德国运筹学期刊美国纽约第街封闭禁行示意模拟辆车布雷斯路网当前每人通勤耗时首位抄近道司机全城纳什均衡耗时分钟比修路前慢立省新修捷径窄路车数宽高速恒定绕回老路起点终点每人通行时间对比修路前修捷径后纳什均衡陷阱个体最优整体最优韩国首尔清溪川改造车道高架拆除原日均万拆除前高架拥堵瓶颈持续缓行拆除后周边分流公共交通市中心车速反升城市路网电力网络职场赛道多修捷径更堵车增设支线反跳闸全员抢近道成内卷",
  "0123456789.+-≠>→",
];

export const Ep002: React.FC<EpisodeProps> = ({ bgm }) => {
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
