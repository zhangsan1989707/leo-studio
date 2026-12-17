// 005：《为什么 23 个人里，就有一半概率同月同日生？》（生日悖论，lineart 白线极简）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/005-birthday-paradox/script.json";
import timingJson from "../../../episodes/005-birthday-paradox/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { BirthdayCircleModel } from "./Model";
import { CryptoAttack, Ending, Opening, WorldCupProof } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="生日悖论" en="THE BIRTHDAY PARADOX" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><WorldCupProof /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><BirthdayCircleModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><CryptoAttack /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["超过 50%"] },
        b04: { mode: "none" },
        b09: { mode: "subtitle", size: 64, highlight: ["16 支球队"] },
        b16: { mode: "subtitle", size: 64, highlight: ["253 对组合"] },
        b20: { mode: "subtitle", size: 64, highlight: ["50.73%"] },
        b24: { mode: "subtitle", size: 64, highlight: ["97.04%"] },
        b26: { mode: "subtitle", size: 64, highlight: ["平方组合"] },
        b30: { mode: "subtitle", size: 64, highlight: ["√N"] },
        b34: { mode: "subtitle", size: 64, highlight: ["大概率必然"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["刚好点亮"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "生日悖论理查德冯米塞斯生日问题巴西世界杯支国家队实测每队人撞生日球队精确计算人两两配对模型全体两两配对总数仅与你一人比对对全不撞概率撞生日概率精确曲线人数与撞生日概率组合爆炸配对数人数线性增加两两碰撞的机会按平方狂飙密码学应用生日攻击单向暴力破解生日攻击碰撞复杂度安全强度直接开根号减半现代加密被迫将密钥长度翻倍",
  "0123456789.%→√²⁵⁶¹²⁸/#()",
];

export const Ep005: React.FC<EpisodeProps> = ({ bgm }) => {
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
