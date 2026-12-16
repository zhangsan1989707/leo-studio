// 风格样张：同一段 15 秒内容，用不同风格渲染，方便挑选。合成名 Style-<风格 id>。
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Background, BeatTrack, DataReadout, DotHistogram, EpisodeProvider, Scene, Stamp, StepList, Tag, TitleCard, useBeatEase } from "../../components";
import { mulberry32 } from "../../lib/random";
import { buildTiming } from "../../lib/timing";
import { getTheme, useTheme } from "../../styles";
import { makeScript } from "./script";

export { galleryFrames, GALLERY_STYLES } from "./script";
import { useFonts } from "../../theme/fonts";

const useDots = () =>
  useMemo(() => {
    const r = mulberry32(5);
    const g = () => Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(2 * Math.PI * r());
    const base = Array.from({ length: 1000 }, () => 70 + 8 * g());
    const s1 = base.map((b) => b + 7 * g());
    const s2 = base.map((b) => b + 7 * g());
    const top = s1.map((v, i) => [v, i] as const).sort((a, b) => b[0] - a[0]).slice(0, 50).map((x) => x[1]);
    const m = (xs: number[]) => xs.reduce((a, b) => a + b, 0) / xs.length;
    return { base, s1, s2, top, t1: m(top.map((i) => s1[i])), t2: m(top.map((i) => s2[i])) };
  }, []);

const ModelStage: React.FC = () => {
  const D = useDots();
  const { COLORS } = useTheme();
  const { p } = useBeatEase();
  return (
    <AbsoluteFill>
      <DotHistogram states={{ base: D.base, s1: D.s1, s2: D.s2 }} start="base" moves={[{ beat: "b03", to: "s1", a: 0, b: 0.5 }, { beat: "b04", to: "s2", a: 0, b: 0.7 }]} groups={[{ ids: D.top, color: COLORS.gold, from: "b03" }]} min={30} max={100} ticks={[40, 50, 60, 70, 80, 90, 100]} unit="分" />
      <Tag text="模拟 · 1000 个" />
      <DataReadout label="金色 50 个 · 平均" value={(D.t1 + (D.t2 - D.t1) * p("b04", 0, 0.7)).toFixed(1)} x={140} y={170} opacity={p("b03", 0.3, 0.6)} />
    </AbsoluteFill>
  );
};

const StampStage: React.FC = () => {
  const { at } = useBeatEase();
  return <Stamp year="1886" place="伦敦 · 一份旧档案" at={at("b02", 0.1)} />;
};

export const StyleGallery: React.FC<{ styleId: string }> = ({ styleId }) => {
  const t0 = getTheme(styleId);
  const script = useMemo(() => makeScript(styleId, t0.name, t0.desc), [styleId, t0]);
  const timing = useMemo(() => buildTiming(script), [script]);
  const t = getTheme(styleId);
  useFonts([...script.beats.flatMap((b) => [...b.lines, b.en]), "1886伦敦 · 一份旧档案模拟金色个平均分", t.name, t.desc]);
  return (
    <AbsoluteFill>
      <EpisodeProvider script={script} timing={timing}>
        <Background>
          <Scene from="b01"><TitleCard beat="b01" title={t.name} en={t.id.toUpperCase().replace("-", " ")} sub={t.desc.split("，")[0]} /></Scene>
          <Scene from="b02"><StampStage /></Scene>
          <Scene from="b03" to="b04" pushIn={false}><ModelStage /></Scene>
          <Scene from="b06" to="b08" pushIn={false}><StepList head="b06" items={["b07", "b08"]} /></Scene>
          <BeatTrack defaults={{ y: 880 }} layouts={{ b01: { mode: "none" }, b06: { mode: "none" }, b07: { mode: "none" }, b08: { mode: "none" }, b09: { mode: "quote", highlight: ["频道风格"] }, b02: { highlight: ["真实"] }, b04: { highlight: ["一眼"] }, b05: { highlight: ["说话"] } }} />
        </Background>
      </EpisodeProvider>
    </AbsoluteFill>
  );
};

