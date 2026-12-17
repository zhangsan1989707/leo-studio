// 011：《两个必输的烂游戏，为什么交替玩反而能稳赢？》（帕隆多悖论，spotlight 舞台聚光）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/011-parrondo-paradox/script.json";
import timingJson from "../../../episodes/011-parrondo-paradox/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { ParrondoCurveModel } from "./Model";
import { Ending, Opening, ParrondoStory, RatchetApps } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="帕隆多悖论" en="PARRONDO'S PARADOX" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><ParrondoStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><ParrondoCurveModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><RatchetApps /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["帕隆多悖论"] },
        b04: { mode: "none" },
        b13: { mode: "subtitle", size: 64, highlight: ["3 的倍数"] },
        b20: { mode: "subtitle", size: 64, highlight: ["+0.62"] },
        b25: { mode: "subtitle", size: 64, highlight: ["布朗棘轮"] },
        b27: { mode: "subtitle", size: 64, highlight: ["非对称"] },
        b30: { mode: "subtitle", size: 64, highlight: ["再平衡"] },
        b33: { mode: "subtitle", size: 64, highlight: ["结构切换"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["切换"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "帕隆多悖论胡安帕隆多马德里康普顿斯大学两个必输的博弈为何交替切换能凭空生出正收益游戏均匀小亏胜率每抛一次都在缓慢失血的倍数陷阱其余状态模拟轮步收益曲线单玩交替反败为胜布朗棘轮坏游戏打破陷阱锁住收益净赢分子生物细胞马达运输资产配置香农恶魔再平衡个人成长跨界打破平台期",
  "0123456789.%→+-×=/()",
];

export const Ep011: React.FC<EpisodeProps> = ({ bgm }) => {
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
