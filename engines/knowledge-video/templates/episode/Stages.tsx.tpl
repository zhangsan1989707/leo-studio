// {{ID}}：照片场景与文献。改成本期内容；组件说明见 src/components/Documentary.tsx
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Photo, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";
import { img } from "./common";

export const Opening: React.FC = () => <Photo src={img("opening.png")} dim={0.1} />;

export const Historical: React.FC<{ src: string; year: string; place: string; firstBeat: string }> = ({ src, year, place, firstBeat }) => {
  const { at } = useBeatEase();
  return (
    <Photo src={img(src)} dim={0.25}>
      <Stamp year={year} place={place} at={at(firstBeat, 0.1)} />
    </Photo>
  );
};

// 文献标题一律由代码排版（不要让出图模型画字），写原文标题 + 中文译名
export const PaperStage: React.FC<{ firstBeat: string }> = ({ firstBeat }) => {
  const { COLORS } = useTheme();
  const { at } = useBeatEase();
  return (
    <AbsoluteFill style={{ background: COLORS.bg }}>
      <PaperDoc
        paper={img("paper.png")}
        enter={at(firstBeat, 0)}
        lines={[
          { text: "【ORIGINAL TITLE LINE 1】", size: 56, gap: 0 },
          { text: "【LINE 2】", size: 44 },
          { text: "【By AUTHOR】", size: 30, gap: 34 },
          { text: "【Journal, Vol., Year】", size: 26, italic: true, gap: 40 },
          { text: "《【中文译名】》", size: 30, sc: true, gap: 30 },
        ]}
      />
      <Stamp year="【年份】" place="【文献】" at={at(firstBeat, 0.2)} />
    </AbsoluteFill>
  );
};

export const Ending: React.FC = () => {
  const { p } = useBeatEase();
  return <Photo src={img("ending.png")} dim={0.1 + p("b44", 0, 0.3) * 0.55} />;
};
