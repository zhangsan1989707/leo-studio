// 风格系统入口：<ThemeProvider styleId="moonlit"> 包住画面，组件里用 useTheme() 取配色与字体。
// script.json 的 "style" 字段决定每期用哪套风格（EpisodeProvider 会自动套上）。
import React, { createContext, useContext } from "react";
import { classic, STYLES } from "./themes";
import type { Theme } from "./types";

export type { Theme } from "./types";
export { STYLES } from "./themes";

export const STYLE_IDS = Object.keys(STYLES);
const ThemeContext = createContext<Theme>(classic);

export const getTheme = (id?: string): Theme => {
  if (!id) return classic;
  const t = STYLES[id];
  if (!t) throw new Error(`未知风格「${id}」，可选：${STYLE_IDS.join("、")}`);
  return t;
};

export const ThemeProvider: React.FC<{ styleId?: string; children: React.ReactNode }> = ({ styleId, children }) => (
  <ThemeContext.Provider value={getTheme(styleId)}>{children}</ThemeContext.Provider>
);

export const useTheme = () => useContext(ThemeContext);
