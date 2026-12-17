// 013：《为什么找对象或跳槽，错过前 37% 才是最优解？》（秘书问题，moonlit 月光靛蓝）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/013-secretary-problem/script.json";
import timingJson from "../../../episodes/013-secretary-problem/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { SecretaryCurveModel } from "./Model";
import { Ending, GardnerStory, Opening, RealTolerance } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="37% 最优停止法则" en="THE SECRETARY PROBLEM" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b10"><GardnerStory /></Scene>
    <Scene from="b11" to="b26" pushIn={false}><SecretaryCurveModel /></Scene>
    <Scene from="b27" to="b34" pushIn={false}><RealTolerance /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["37%"] },
        b04: { mode: "none" },
        b20: { mode: "subtitle", size: 64, highlight: ["37.1%"] },
        b21: { mode: "subtitle", size: 64, highlight: ["36.79%"] },
        b26: { mode: "subtitle", size: 64, highlight: ["探索与利用"] },
        b30: { mode: "subtitle", size: 64, highlight: ["25%"] },
        b34: { mode: "subtitle", size: 64, highlight: ["校准尺子"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["标杆"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "最优停止法则马丁加德纳科学美国人人生只能单向前行不能回头时何时该停下单向不可逆决策的残酷规则按顺序面试人当场决定录不录错过永不回头模拟位候选人前观察标杆观察区只记最高标杆分不录用精确计算跳过前人选中第名概率胜率最优停止理论先用校准尺子再用果断出手租房买房允许回头满意即可",
  "0123456789.%→/≈=()",
];

export const Ep013: React.FC<EpisodeProps> = ({ bgm }) => {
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
