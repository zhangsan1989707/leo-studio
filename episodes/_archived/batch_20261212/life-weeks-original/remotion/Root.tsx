import React from 'react';
import { Composition } from 'remotion';
import { LifeWeeksOriginal } from './LifeWeeksOriginal';

export const LifeWeeksOriginalRoot: React.FC = () => {
  return (
    <Composition
      id="LifeWeeksOriginal"
      component={LifeWeeksOriginal}
      durationInFrames={1650}
      fps={30}
      width={1280}
      height={720}
    />
  );
};
