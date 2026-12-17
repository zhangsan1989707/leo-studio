// 010：《为什么一个必赢的赌局，梭哈的人反而全都会破产？》（凯利公式，noir-gold 暗黑暖金）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/010-kelly-criterion/script.json";
import timingJson from "../../../episodes/010-kelly-criterion/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { KellyCurveModel } from "./Model";
import { Ending, KellyStory, Opening, RiskLessons } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="凯利公式" en="THE KELLY CRITERION" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><KellyStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><KellyCurveModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><RiskLessons /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["全部破产"] },
        b04: { mode: "none" },
        b06: { mode: "subtitle", size: 64, highlight: ["0.90"] },
        b15: { mode: "subtitle", size: 64, highlight: ["1.71"] },
        b18: { mode: "subtitle", size: 64, highlight: ["遍历性"] },
        b23: { mode: "subtitle", size: 64, highlight: ["25%"] },
        b25: { mode: "subtitle", size: 64, highlight: ["116.15"] },
        b32: { mode: "subtitle", size: 64, highlight: ["半凯利"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["留在牌桌上"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "凯利公式约翰凯利贝尔实验室连乘复利世界里唯一不会破产的最优仓位单次期望看似正收益但你的本金是连乘不是相加正面反面每两轮净亏模拟轮资金曲线对数坐标初始本金算术平均假象满仓梭哈濒临归零最优半凯利更稳乘法世界里不死比暴富更重要投资仓位创业经营现金流人生决策",
  "0123456789.%→+-×÷=*/()",
];

export const Ep010: React.FC<EpisodeProps> = ({ bgm }) => {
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
