// 015：《为什么财务造假的账本，逃不过一个「数字 1」的追杀？》（本福德定律，amber 琥珀档案）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/015-benford-law/script.json";
import timingJson from "../../../episodes/015-benford-law/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { BenfordBarModel } from "./Model";
import { AuditCases, BenfordStory, Ending, Opening } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="本福德定律" en="BENFORD'S LAW" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><BenfordStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><BenfordBarModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><AuditCases /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["30.1%"] },
        b04: { mode: "none" },
        b09: { mode: "subtitle", size: 64, highlight: ["4.6%"] },
        b14: { mode: "subtitle", size: 64, highlight: ["30.0%"] },
        b18: { mode: "subtitle", size: 64, highlight: ["100%"] },
        b20: { mode: "subtitle", size: 64, highlight: ["尺度不变性"] },
        b24: { mode: "subtitle", size: 64, highlight: ["11.4%"] },
        b32: { mode: "subtitle", size: 64, highlight: ["乘法"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["数字 1"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "本福德定律弗兰克本福德组真实数据为什么对数表前几页总是被翻得最黑最破跨越河流人口账单与物理常数的组实测数字出现概率是的倍模拟笔自然账本假账首位分布人工假账跌到从翻倍到要涨从跨到只需涨法务审计税务与财报查假尺度不变换算汇率照样准乘法思维开头最慢后面起飞",
  "0123456789.%→+=/()₁₀■",
];

export const Ep015: React.FC<EpisodeProps> = ({ bgm }) => {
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
