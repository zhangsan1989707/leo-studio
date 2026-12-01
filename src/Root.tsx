import React from 'react';
import { Composition, Still } from 'remotion';
import { KepuVideo, KepuCover } from './KepuVideo';
import { KepuVideoLandscape, KepuCoverLandscape } from './KepuVideoLandscape';
import { defaultEpisode } from './defaultEpisode';
import { EpisodeScript } from './types';

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="KepuVideo"
        component={KepuVideo}
        durationInFrames={300}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{ episode: defaultEpisode }}
        calculateMetadata={async ({ props }) => {
          const ep: EpisodeScript = props.episode || defaultEpisode;
          const total = ep.totalDurationInFrames || ep.scenes.reduce((a, s) => a + (s.durationInFrames || 150), 0);
          return { durationInFrames: Math.max(30, total), fps: ep.fps || 30, width: 1080, height: 1920 };
        }}
      />
      <Still id="KepuCover" component={KepuCover} width={1080} height={1920} defaultProps={{ episode: defaultEpisode }} />
      <Composition
        id="KepuVideoLandscape"
        component={KepuVideoLandscape}
        durationInFrames={300}
        fps={30}
        width={1920}
        height={1080}
        defaultProps={{ episode: defaultEpisode }}
        calculateMetadata={async ({ props }) => {
          const ep: EpisodeScript = props.episode || defaultEpisode;
          const total = ep.totalDurationInFrames || ep.scenes.reduce((a, s) => a + (s.durationInFrames || 150), 0);
          return { durationInFrames: Math.max(30, total), fps: ep.fps || 30, width: 1920, height: 1080 };
        }}
      />
      <Still
        id="KepuCoverLandscape"
        component={KepuCoverLandscape}
        width={1920}
        height={1080}
        defaultProps={{ episode: defaultEpisode }}
      />
    </>
  );
};
