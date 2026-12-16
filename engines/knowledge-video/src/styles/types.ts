// 风格（主题）的类型定义。每套风格决定：配色、字体、会动的背景、片名装饰、出图提示词后缀。
import type React from "react";

export type Palette = {
  bg: string; // 底色
  text: string; // 主文字
  gold: string; // 主强调色（关键词、读数、金句高亮）
  blue: string; // 次强调色（对比、另一方）
  red: string; // 警示色（划掉、反转）
  muted: string; // 辅助线、次要文字
};

export type Fonts = {
  serifSC: string; // 中文正文与字幕
  title: string; // 中文标题与金句
  serifEN: string; // 英文副标题
  mono: string; // 数字读数
};

export type Theme = {
  id: string;
  name: string; // 中文名
  desc: string; // 一句话描述
  COLORS: Palette;
  FONTS: Fonts;
  titleWeight: number; // 标题字重（书法体只有 400）
  glow: (color?: string, strength?: number) => string;
  starCount: number; // 背景星点数量（0 则不画）
  Backdrop?: React.FC; // 会动的背景层（铺满画面，在内容之下）
  TitleDecor?: React.FC; // 片名卡背后的装饰
  imageSuffix: string; // 出图提示词的统一风格后缀
};
