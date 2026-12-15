import React, { createContext, useContext } from 'react';
import { Audio, Sequence, staticFile } from 'remotion';
import { SfxKindName } from '../types';

export type SfxKind = SfxKindName;
export const SfxCtx = createContext<Partial<Record<SfxKind, string>>>({});

/** 在 at 帧触发一个音效（缺失新音效时自动平滑回退到同类经典音效） */
export const Sfx: React.FC<{ kind: SfxKind; at: number; volume?: number; durationInFrames?: number }> = ({
  kind,
  at,
  volume = 0.5,
  durationInFrames = 60,
}) => {
  const map = useContext(SfxCtx);
  const fallbackMap: Partial<Record<SfxKind, SfxKind>> = {
    swoosh: 'whoosh',
    subdrop: 'hit',
    tick: 'pop',
    chime: 'ding',
    riser: 'whoosh',
  };
  const file = map[kind] ?? (fallbackMap[kind] ? map[fallbackMap[kind]!] : undefined);
  if (!file) return null;
  return (
    <Sequence from={Math.max(0, Math.round(at))} durationInFrames={durationInFrames} layout="none">
      <Audio src={staticFile(file)} volume={volume} />
    </Sequence>
  );
};
