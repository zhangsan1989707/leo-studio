// 风格样张的脚本（纯数据，Node 工具也能引用）
import type { Script } from "../../lib/script";
import { buildTiming } from "../../lib/timing";
import { STYLE_LIST } from "../../styles/ids";

export const makeScript = (styleId: string, name: string, desc: string): Script => {
  const t = { id: styleId, name, desc };
  return {
    id: `style-${styleId}`,
    template: "essay",
    style: styleId,
    title: "风格样张",
    title_options: [],
    cover_text: { main: "", second: "", highlight: "" },
    pace: { charsPerSec: 6.5, padSec: 0.6, minSec: 1.8, emphasisSec: 0.9 },
    beats: [
      { id: "b01", section: "片名", lines: [t.name], emphasis: true, visual: "", en: t.id.toUpperCase() },
      { id: "b02", section: "字幕", lines: ["每一个画面，都在讲一个「真实」的故事。"], emphasis: false, visual: "", en: "EVERY FRAME TELLS A TRUE STORY" },
      { id: "b03", section: "模型", lines: ["1000 个光点，按两次结果重新排队。"], emphasis: false, visual: "", en: "ONE THOUSAND DOTS" },
      { id: "b04", section: "模型", lines: ["变化，一眼就能看见。"], emphasis: false, visual: "", en: "SEE THE CHANGE" },
      { id: "b05", section: "金句", lines: ["数字会说话。"], emphasis: true, visual: "", en: "NUMBERS SPEAK" },
      { id: "b06", section: "清单", lines: ["三种用法——"], emphasis: false, visual: "", en: "" },
      { id: "b07", section: "清单", lines: ["① 片名：开场立住主题"], emphasis: false, visual: "", en: "" },
      { id: "b08", section: "清单", lines: ["② 模型：贯穿全片"], emphasis: false, visual: "", en: "" },
      { id: "b09", section: "结尾", lines: ["选一套，", "就是你的频道风格。"], emphasis: true, visual: "", en: "PICK ONE. MAKE IT YOURS." },
    ],
  };
};

export const galleryFrames = (styleId: string) => {
  const s = STYLE_LIST.find((x) => x.id === styleId)!;
  return buildTiming(makeScript(styleId, s.name, ""));
};
export const GALLERY_STYLES = STYLE_LIST.map((s) => s.id);
