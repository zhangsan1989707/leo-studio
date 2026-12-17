import React from "react";
import { Composition, Still } from "remotion";
import { Ep000Cover } from "./episodes/000-monty-hall/Cover";
import { Ep000, timing as timing000 } from "./episodes/000-monty-hall/Ep000";
import { GALLERY_STYLES, galleryFrames, StyleGallery } from "./episodes/style-gallery/StyleGallery";
import { COVER, VIDEO } from "./theme";
import { Ep001, timing as timing001 } from "./episodes/001-friendship-paradox/Ep001";
import { Ep001Cover } from "./episodes/001-friendship-paradox/Cover";
import { Ep002, timing as timing002 } from "./episodes/002-braess-paradox/Ep002";
import { Ep002Cover } from "./episodes/002-braess-paradox/Cover";
import { Ep003, timing as timing003 } from "./episodes/003-survivorship-bias/Ep003";
import { Ep003Cover } from "./episodes/003-survivorship-bias/Cover";
import { Ep004, timing as timing004 } from "./episodes/004-waiting-paradox/Ep004";
import { Ep004Cover } from "./episodes/004-waiting-paradox/Cover";
import { Ep005, timing as timing005 } from "./episodes/005-birthday-paradox/Ep005";
import { Ep005Cover } from "./episodes/005-birthday-paradox/Cover";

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
      <Composition id="Ep002" component={Ep002} durationInFrames={timing002.totalFrames} {...video} />
      <Still id="Ep002Cover" component={Ep002Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep002CoverLandscape" component={Ep002Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep003" component={Ep003} durationInFrames={timing003.totalFrames} {...video} />
      <Still id="Ep003Cover" component={Ep003Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep003CoverLandscape" component={Ep003Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep004" component={Ep004} durationInFrames={timing004.totalFrames} {...video} />
      <Still id="Ep004Cover" component={Ep004Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep004CoverLandscape" component={Ep004Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep005" component={Ep005} durationInFrames={timing005.totalFrames} {...video} />
      <Still id="Ep005Cover" component={Ep005Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep005CoverLandscape" component={Ep005Cover} width={COVER.height} height={COVER.width} />
      {/* @new-episode */}
    </>
  );
};
