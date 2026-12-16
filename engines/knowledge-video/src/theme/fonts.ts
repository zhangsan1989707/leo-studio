// 字体全部来自 npm 的 @fontsource（OFL），不在线加载 Google Fonts。
import "@fontsource/noto-serif-sc/500.css";
import "@fontsource/noto-serif-sc/700.css";
import "@fontsource/noto-serif-sc/900.css";
import "@fontsource/cormorant-garamond/500.css";
import "@fontsource/cormorant-garamond/600.css";
import "@fontsource/jetbrains-mono/400.css";
import "@fontsource/jetbrains-mono/500.css";
import "@fontsource/jetbrains-mono/700.css";
import "@fontsource/noto-sans-sc/400.css";
import "@fontsource/noto-sans-sc/700.css";
import "@fontsource/ma-shan-zheng/400.css";
import "@fontsource/zcool-xiaowei/400.css";
import "@fontsource/cinzel/500.css";
import "@fontsource/cinzel/700.css";
import { useEffect, useState } from "react";
import { cancelRender, continueRender, delayRender } from "remotion";
import { CHANNEL_NAME } from "./index";

const SPECS = [
  '500 56px "Noto Serif SC"',
  '700 56px "Noto Serif SC"',
  '900 56px "Noto Serif SC"',
  '500 22px "Cormorant Garamond"',
  '600 22px "Cormorant Garamond"',
  '400 22px "JetBrains Mono"',
  '500 22px "JetBrains Mono"',
  '700 22px "JetBrains Mono"',
  '400 56px "Noto Sans SC"',
  '700 56px "Noto Sans SC"',
  '400 56px "Ma Shan Zheng"',
  '400 56px "ZCOOL XiaoWei"',
  '500 22px "Cinzel"',
  '700 22px "Cinzel"',
];

const BASE_TEXT = "0123456789.,%+-−×÷=()/:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz ";

// 中文字体按 unicode-range 分片加载：把这一期会出现的所有文字传进来，渲染前全部加载完。
export const useFonts = (texts: string[]) => {
  // 频道名出现在每期片尾，统一在这里加载
  const all = BASE_TEXT + CHANNEL_NAME + texts.join("");
  const [handle] = useState(() => delayRender("加载字体"));
  useEffect(() => {
    Promise.all(SPECS.map((s) => document.fonts.load(s, all)))
      .then(() => document.fonts.ready)
      .then(() => continueRender(handle))
      .catch((e) => cancelRender(e));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
};
