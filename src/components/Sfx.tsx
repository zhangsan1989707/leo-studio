import React, { createContext, useContext } from 'react';
import { Audio, Sequence, staticFile } from 'remotion';

export type SfxKind = 'whoosh' | 'hit' | 'pop' | 'ding' | 'cannon' | 'explosion' | 'drum' | 'sword';
export const SfxCtx = createContext<Partial<Record<SfxKind, string>>>({});

/** 在 at 帧触发一个音效 */
export const Sfx: React.FC<{ kind: SfxKind; at: number; volume?: number; durationInFrames?: number }> = ({
  kind,
  at,
  volume = 0.5,
  durationInFrames = 60,
}) => {
  const map = useContext(SfxCtx);
  const file = map[kind];
  if (!file) return null;
  return (
    <Sequence from={Math.max(0, Math.round(at))} durationInFrames={durationInFrames} layout="none">
      <Audio src={staticFile(file)} volume={volume} />
    </Sequence>
  );
};
