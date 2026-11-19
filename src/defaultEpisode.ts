import { EpisodeScript } from './types';

export const defaultEpisode: EpisodeScript = {
  slug: 'preview',
  title: '预览',
  coverTitle: ['只花', '1/10', '的钱'],
  topic: 'DeepSeek 架构揭秘',
  accountName: 'AI风向标',
  accountTag: 'AI TRENDS',
  scenes: [
    {
      id: 'hook',
      type: 'hook',
      narration: '你敢信吗？',
      durationInFrames: 150,
      visual: {
        kicker: '你敢信？',
        lines: [
          { text: '只花了', tone: 'white' },
          { text: '1/10 的钱', tone: 'yellow' },
        ],
        stat: { value: 600, suffix: '万美元', label: '训练成本' },
      },
    },
  ],
};
