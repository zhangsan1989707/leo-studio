import "katex/dist/katex.min.css";
import katex from "katex";
import React, { useEffect, useMemo, useState } from "react";
import { cancelRender, continueRender, delayRender } from "remotion";
import { useTheme } from "../styles";

type Props = {
  tex: string;
  size?: number;
  color?: string;
  style?: React.CSSProperties;
};

// KaTeX 公式（字体随 katex 包本地打包），渲染前等待公式字体加载
export const Formula: React.FC<Props> = ({ tex, size = 36, color, style }) => {
  const { COLORS } = useTheme();
  color = color ?? COLORS.text;
  const html = useMemo(() => katex.renderToString(tex, { throwOnError: true, output: "html" }), [tex]);
  const [handle] = useState(() => delayRender("加载公式字体"));
  useEffect(() => {
    Promise.all(
      ['400 36px "KaTeX_Main"', 'italic 400 36px "KaTeX_Math"'].map((s) => document.fonts.load(s, "p(1−)=0123456789")),
    )
      .then(() => continueRender(handle))
      .catch((e) => cancelRender(e));
  }, [handle]);
  return <span style={{ fontSize: size, color, ...style }} dangerouslySetInnerHTML={{ __html: html }} />;
};
