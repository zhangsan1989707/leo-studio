import React from "react";
import { Composition, Still } from "remotion";
import { Ep000Cover } from "./episodes/000-monty-hall/Cover";
import { Ep000, timing as timing000 } from "./episodes/000-monty-hall/Ep000";
import { GALLERY_STYLES, galleryFrames, StyleGallery } from "./episodes/style-gallery/StyleGallery";
import { COVER, VIDEO } from "./theme";
import { Ep001, timing as timing001 } from "./episodes/001-friendship-paradox/Ep001";
import { Ep001Cover } from "./episodes/001-friendship-paradox/Cover";

const video = { fps: VIDEO.fps, width: VIDEO.width, height: VIDEO.height };

export const RemotionRoot: React.FC = () => {
  return (
    <>
      {/* 时长一律来自 timing.json（由 scripts/build-timing.ts 生成） */}
      {/* 教学样例：三扇门（全部代码画面） */}
      <Composition id="Ep000" component={Ep000} durationInFrames={timing000.totalFrames} {...video} />
      <Still id="Ep000Cover" component={Ep000Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep000CoverLandscape" component={Ep000Cover} width={COVER.height} height={COVER.width} />
      {/* 风格样张：每套风格一条 */}
      {GALLERY_STYLES.map((s) => (
        <Composition key={s} id={`Style-${s}`} component={StyleGallery} defaultProps={{ styleId: s }} durationInFrames={galleryFrames(s).totalFrames} {...video} />
      ))}
      <Composition id="Ep001" component={Ep001} durationInFrames={timing001.totalFrames} {...video} />
      <Still id="Ep001Cover" component={Ep001Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep001CoverLandscape" component={Ep001Cover} width={COVER.height} height={COVER.width} />
      {/* @new-episode */}
    </>
  );
};
