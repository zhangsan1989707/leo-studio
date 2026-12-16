// {{ID}}：贯穿全片的模型。默认是光点直方图（同一批个体在“第一次/第二次”之间移动），按本期内容改写。
import React from "react";
import { AbsoluteFill } from "remotion";
import { DataReadout, DotHistogram, Tag, useBeatEase } from "../../components";
import { MODEL, simulate, stats } from "../../lib/{{LIB}}";
import { useTheme } from "../../styles";

const S = simulate();
const T = stats();

export const ModelStage: React.FC = () => {
  const { COLORS } = useTheme();
  const { p } = useBeatEase();
  return (
    <AbsoluteFill>
      <DotHistogram
        states={{ stable: S.stable, s1: S.s1, s2: S.s2 }}
        start="stable"
        moves={[{ beat: "b17", to: "s1", a: 0, b: 0.45 }, { beat: "b20", to: "s2", a: 0.15, b: 0.95 }]}
        groups={[{ ids: T.top, color: COLORS.gold, from: "b17" }]}
        min={30}
        max={100}
        ticks={[40, 50, 60, 70, 80, 90, 100]}
        unit="分"
      />
      <Tag text={`模拟 · ${MODEL.n} 个`} />
      <DataReadout label="【读数标签】" value={(T.topFirst + (T.topSecond - T.topFirst) * p("b21", 0, 0.6)).toFixed(1)} x={140} y={170} opacity={p("b18", 0, 0.3)} />
    </AbsoluteFill>
  );
};
