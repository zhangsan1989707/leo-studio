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
import { Ep006, timing as timing006 } from "./episodes/006-berkson-paradox/Ep006";
import { Ep006Cover } from "./episodes/006-berkson-paradox/Cover";
import { Ep007, timing as timing007 } from "./episodes/007-100-prisoners/Ep007";
import { Ep007Cover } from "./episodes/007-100-prisoners/Cover";
import { Ep008, timing as timing008 } from "./episodes/008-regression-mean/Ep008";
import { Ep008Cover } from "./episodes/008-regression-mean/Cover";
import { Ep009, timing as timing009 } from "./episodes/009-simpson-paradox/Ep009";
import { Ep009Cover } from "./episodes/009-simpson-paradox/Cover";
import { Ep010, timing as timing010 } from "./episodes/010-kelly-criterion/Ep010";
import { Ep010Cover } from "./episodes/010-kelly-criterion/Cover";
import { Ep011, timing as timing011 } from "./episodes/011-parrondo-paradox/Ep011";
import { Ep011Cover } from "./episodes/011-parrondo-paradox/Cover";
import { Ep012, timing as timing012 } from "./episodes/012-schelling-model/Ep012";
import { Ep012Cover } from "./episodes/012-schelling-model/Cover";
import { Ep013, timing as timing013 } from "./episodes/013-secretary-problem/Ep013";
import { Ep013Cover } from "./episodes/013-secretary-problem/Cover";
import { Ep014, timing as timing014 } from "./episodes/014-six-degrees/Ep014";
import { Ep014Cover } from "./episodes/014-six-degrees/Cover";
import { Ep015, timing as timing015 } from "./episodes/015-benford-law/Ep015";
import { Ep015Cover } from "./episodes/015-benford-law/Cover";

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
      <Composition id="Ep006" component={Ep006} durationInFrames={timing006.totalFrames} {...video} />
      <Still id="Ep006Cover" component={Ep006Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep006CoverLandscape" component={Ep006Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep007" component={Ep007} durationInFrames={timing007.totalFrames} {...video} />
      <Still id="Ep007Cover" component={Ep007Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep007CoverLandscape" component={Ep007Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep008" component={Ep008} durationInFrames={timing008.totalFrames} {...video} />
      <Still id="Ep008Cover" component={Ep008Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep008CoverLandscape" component={Ep008Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep009" component={Ep009} durationInFrames={timing009.totalFrames} {...video} />
      <Still id="Ep009Cover" component={Ep009Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep009CoverLandscape" component={Ep009Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep010" component={Ep010} durationInFrames={timing010.totalFrames} {...video} />
      <Still id="Ep010Cover" component={Ep010Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep010CoverLandscape" component={Ep010Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep011" component={Ep011} durationInFrames={timing011.totalFrames} {...video} />
      <Still id="Ep011Cover" component={Ep011Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep011CoverLandscape" component={Ep011Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep012" component={Ep012} durationInFrames={timing012.totalFrames} {...video} />
      <Still id="Ep012Cover" component={Ep012Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep012CoverLandscape" component={Ep012Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep013" component={Ep013} durationInFrames={timing013.totalFrames} {...video} />
      <Still id="Ep013Cover" component={Ep013Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep013CoverLandscape" component={Ep013Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep014" component={Ep014} durationInFrames={timing014.totalFrames} {...video} />
      <Still id="Ep014Cover" component={Ep014Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep014CoverLandscape" component={Ep014Cover} width={COVER.height} height={COVER.width} />
      <Composition id="Ep015" component={Ep015} durationInFrames={timing015.totalFrames} {...video} />
      <Still id="Ep015Cover" component={Ep015Cover} width={COVER.width} height={COVER.height} />
      <Still id="Ep015CoverLandscape" component={Ep015Cover} width={COVER.height} height={COVER.width} />
      {/* @new-episode */}
    </>
  );
};
