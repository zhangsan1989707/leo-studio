// 000：教学样例《三扇门，你会换吗？》。按模板的 44 个 beat 编排，全部代码画面，风格 noir-gold（见 script.json 的 style）。
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/000-monty-hall/script.json";
import timingJson from "../../../episodes/000-monty-hall/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import { stats } from "../../lib/monty-hall";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { ModelStage } from "./Model";
import { Classroom, Ending, Opening, Selvin, Story, Times } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="换门" en="THE MONTY HALL PROBLEM" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b11"><Story /></Scene>
    <Scene from="b14" to="b24" pushIn={false}><ModelStage /></Scene>
    <Scene from="b26" to="b27" pushIn={false}><ModelStage /></Scene>
    <Scene from="b29" to="b31"><Selvin /></Scene>
    <Scene from="b33"><Times /></Scene>
    <Scene from="b34" to="b37"><Classroom /></Scene>
    <Scene from="b39" to="b42" pushIn={false}><StepList head="b39" items={["b40", "b41", "b42"]} /></Scene>
    <Scene from="b43" to="b44"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["改主意"] },
        b04: { mode: "none" },
        b09: { highlight: ["换", "翻倍"] },
        b10: { highlight: ["玛丽莲·沃斯·莎凡特"] },
        b11: { highlight: ["一万封"] },
        b12: { highlight: ["她错了"] },
        b20: { highlight: ["345 局"] },
        b21: { mode: "subtitle", size: 72, highlight: ["655 局"] },
        b22: { highlight: ["1/3", "2/3"] },
        b25: { highlight: ["1/3"] },
        b27: { highlight: ["各赢一半"] },
        b28: { highlight: ["知道什么"] },
        b30: { highlight: ["1975"] },
        b32: { highlight: ["蒙提·霍尔"] },
        b37: { highlight: ["换门赢得更多"] },
        b38: { highlight: ["数字不会"] },
        b39: { mode: "none" },
        b40: { mode: "none" },
        b41: { mode: "none" },
        b42: { mode: "none" },
        b44: { mode: "end", highlight: ["直觉"] },
      }}
    />
  </Background>
);

const S = stats();
export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  `换门你选的×2？≈10,000封来信（示意）1990美国 · 周末杂志问答专栏1975统计学家 · 塞尔文1991头版报道《一个概率问题》《蒙提·霍尔的门后：谜题、争论与答案？》`,
  `模拟 · 局随手开门，开到羊的已经玩了不换换1/31/22/3%${S.randomGames}${S.randomStayPct}${S.randomSwapPct}0123456789`,
];

export const Ep000: React.FC<EpisodeProps> = ({ bgm }) => {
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
