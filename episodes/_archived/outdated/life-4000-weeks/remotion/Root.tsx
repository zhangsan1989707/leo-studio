import React from 'react';
import { Composition, Still } from 'remotion';
import { DURATION_IN_FRAMES, FPS, HEIGHT, WIDTH } from './timeline';
import { Life4000Weeks } from './Life4000Weeks';
import { Life4000WeeksCover } from './Cover';

export const Life4000WeeksRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="Life4000Weeks"
        component={Life4000Weeks}
        durationInFrames={DURATION_IN_FRAMES}
        fps={FPS}
        width={WIDTH}
        height={HEIGHT}
      />
      <Still
        id="Life4000WeeksCover"
        component={Life4000WeeksCover}
        width={WIDTH}
        height={HEIGHT}
      />
    </>
  );
};
