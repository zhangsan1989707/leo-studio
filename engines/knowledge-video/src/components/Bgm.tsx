import React from "react";
import { Audio, staticFile } from "remotion";

// 仅用于本地预览版：--props='{"bgm":"bgm/<文件名>"}'。上传版不传 bgm 且用 --muted 渲染。
export const Bgm: React.FC<{ src?: string; volume?: number }> = ({ src, volume = 0.6 }) =>
  src ? <Audio src={staticFile(src)} volume={volume} /> : null;

export type EpisodeProps = { bgm?: string };
