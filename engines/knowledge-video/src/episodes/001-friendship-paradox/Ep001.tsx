// 001：《为什么你总觉得朋友比你受欢迎？》（友谊悖论，moonlit 月夜红线风格，纯代码画面）
import React from "react";
import { AbsoluteFill } from "remotion";
import scriptJson from "../../../episodes/001-friendship-paradox/script.json";
import timingJson from "../../../episodes/001-friendship-paradox/timing.json";
import { Background, BeatTrack, Bgm, EpisodeProvider, type EpisodeProps, Scene, StepList, TitleCard } from "../../components";
import type { Script } from "../../lib/script";
import type { Timing } from "../../lib/timing";
import { useFonts } from "../../theme/fonts";
import { NetworkStage, PartyStage } from "./Model";
import { Ending, FacebookScale, FeldStory, HarvardFlu, Opening } from "./Stages";

export const script = scriptJson as unknown as Script;
export const timing = timingJson as Timing;

const Body: React.FC = () => (
  <Background>
    <Scene from="b01" to="b03"><Opening /></Scene>
    <Scene from="b04"><TitleCard beat="b04" title="友谊悖论" en="THE FRIENDSHIP PARADOX" sub={script.beats[3].lines[0]} /></Scene>
    <Scene from="b05" to="b12"><FeldStory /></Scene>
    <Scene from="b13" to="b20" pushIn={false}><PartyStage /></Scene>
    <Scene from="b21" to="b29" pushIn={false}><NetworkStage /></Scene>
    <Scene from="b30" to="b33" pushIn={false}><FacebookScale /></Scene>
    <Scene from="b34" to="b39" pushIn={false}><HarvardFlu /></Scene>
    <Scene from="b40" to="b43" pushIn={false}><StepList head="b40" items={["b41", "b42", "b43"]} /></Scene>
    <Scene from="b44" to="b45"><Ending /></Scene>

    <BeatTrack
      defaults={{ y: 880 }}
      layouts={{
        b03: { highlight: ["它大概率是真的"] },
        b04: { mode: "none" },
        b07: { highlight: ["更多朋友"] },
        b09: { highlight: ["80 人"] },
        b12: { mode: "subtitle", size: 64, highlight: ["更孤单"] },
        b18: { mode: "subtitle", size: 64, highlight: ["80%", "不如朋友"] },
        b20: { highlight: ["2.5"] },
        b24: { highlight: ["7.86"] },
        b25: { mode: "subtitle", size: 64, highlight: ["67 人", "84%"] },
        b28: { highlight: ["方差等于 0"] },
        b29: { mode: "subtitle", size: 64, highlight: ["自动生效"] },
        b32: { mode: "subtitle", size: 64, highlight: ["92.7%"] },
        b33: { highlight: ["83.6%"] },
        b37: { mode: "subtitle", size: 64, highlight: ["13.9 天"] },
        b40: { mode: "none" },
        b41: { mode: "none" },
        b42: { mode: "none" },
        b43: { mode: "none" },
        b45: { mode: "end", highlight: ["也在羡慕你"] },
      }}
    />
  </Background>
);

export const fontTexts = [
  ...script.beats.flatMap((b) => [...b.lines, b.en]),
  script.cover_text.main,
  script.cover_text.second,
  "友谊悖论美国社会学期刊中学真实互为好友网共人不如自己朋友多比自己朋友多正好持平你朋友互为好友完全对称？",
  "示意模拟人派对按人头平均个朋友按朋友端平均不如自己朋友受欢迎被重复计算次社牛好友",
  "偏好连接社交网均匀网络方差人均朋友数朋友端均值枢纽最高费尔德恒等式只要存在差异必然大于",
  "全网社交图谱亿活跃用户条好友关系朋友数低于自己朋友水平的用户占比实测对比朋友的平均值剔除大改看中位数",
  "哈佛大学名学生示意曲线基于实测用于疫情早期预警的社交网络传感器流感季推进时间累计确诊比例朋友组网络枢纽传感器随机组普通人群提前天",
  "μσ²<>0123456789.%/",
];

export const Ep001: React.FC<EpisodeProps> = ({ bgm }) => {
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
