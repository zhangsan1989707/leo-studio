import { useVideoConfig } from "remotion";

// 当前画幅：v 为 true 表示竖屏。每期画面用 pick(横屏值, 竖屏值) 取坐标。
export const useLayout = () => {
  const { width, height } = useVideoConfig();
  const v = height > width;
  return {
    W: width,
    H: height,
    v,
    cx: width / 2,
    cy: height / 2,
    pick: <T>(landscape: T, portrait: T): T => (v ? portrait : landscape),
  };
};
