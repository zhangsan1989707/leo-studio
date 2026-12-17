// 003：《为什么二战战机，要给没弹孔的地方加装甲？》（幸存者偏差，atlas 舆图线框）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/003-survivorship-bias/script.json";
import timingJson from "../../../episodes/003-survivorship-bias/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { BomberModel } from "./Model";
import { Ending, ModernMirrors, Opening, WaldArchive } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="幸存者偏差" en="SURVIVORSHIP BIAS" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b12"><WaldArchive /></Scene>
    <Scene from="b13" to="b24" pushIn={false}><BomberModel /></Scene>
    <Scene from="b25" to="b34" pushIn={false}><ModernMirrors /></Scene>
    <Scene from="b35" to="b38" pushIn={false}><StepList head="b35" items={["b36", "b37", "b38"]} /></Scene>
    <Scene from="b39" to="b40"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["完全相反"] },
        b04: { mode: "none" },
        b10: { mode: "subtitle", size: 64, highlight: ["1.11"] },
        b12: { mode: "subtitle", size: 64, highlight: ["消失的弹孔"] },
        b18: { mode: "subtitle", size: 64, highlight: ["全部抹掉"] },
        b21: { mode: "subtitle", size: 64, highlight: ["全都没回来"] },
        b23: { mode: "subtitle", size: 64, highlight: ["发动机"] },
        b27: { mode: "subtitle", size: 64, highlight: ["99%"] },
        b31: { mode: "subtitle", size: 64, highlight: ["早就塌完"] },
        b33: { mode: "subtitle", size: 64, highlight: ["沉默的分母"] },
        b35: { mode: "none" },
        b36: { mode: "none" },
        b37: { mode: "none" },
        b38: { mode: "none" },
        b40: { mode: "end", highlight: ["没飞回来的飞机"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "幸存者偏差美国哥伦比亚大学返航战机实测弹孔密度每平方英尺弹孔数其余部位机翼等机身油箱系统发动机上消失的弹孔去哪了示意模拟架次轰炸机中弹分布返航样本中引擎中弹占比坠毁样本中当前可见样本仅返航架返航坠毁全样本双发引擎优先加装装甲可见样本全体样本沉默的坠毁数据才是决定生死的分母辍学首富神话聚光灯幸存者沉默退场者明星基金榜单仍在运行的赢家亏到清盘被踢出榜单古建筑更结实屹立百年的精品早已倒塌的劣质旧屋看得见的分子沉默的分母未飞回来的大多数看见藏掉",
  "0123456789.%≠？+",
];

export const Ep003: React.FC<EpisodeProps> = ({ bgm }) => {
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
