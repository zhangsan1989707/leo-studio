export interface ValidationResult {
  errors: string[];
  warnings: string[];
  status: 'ok' | 'warn' | 'error';
}

export interface ClipAsset {
  sceneId: string;
  sceneIndex: number;
  kind: 'video' | 'media';
  src: string;
  exists: boolean;
  isTodo: boolean;
  sizeMb: number;
  prompt: string;
  badge: string;
  layout: string;
  url: string | null;
}

export interface AssetsSummary {
  totalClips: number;
  missingClips: number;
  clips: ClipAsset[];
}

export interface RenderInfo {
  status: 'none' | 'stale' | 'ready';
  outDirName: string;
  outRelPath?: string;
  outBucket?: 'pending' | 'published' | 'archived';
  hasFinal: boolean;
  hasDry: boolean;
  hasCover: boolean;
  hasPublishInfo: boolean;
  finalSizeMb: number;
  finalMtime: number | null;
  scriptMtime: number | null;
  actualDurationSec: number | null;
  isLegacyPublishedDir: boolean;
  hasDuplicateOutDirs: boolean;
  finalUrl: string | null;
  coverUrl: string | null;
}

export interface PlatformPublish {
  published: boolean;
  publishedAt: string;
  url: string;
}

export interface PlatformMetrics {
  views: number | null;
  completionRate: number | null;
  fiveSecRate: number | null;
  twoSecBounce: number | null;
  likes: number | null;
  shares: number | null;
  comments: number | null;
}

export interface EpisodeMeta {
  platforms: {
    douyin: PlatformPublish;
    wechat: PlatformPublish;
  };
  checklist: {
    titleChecked: boolean;
    shortTitleChecked: boolean;
    tagsClean: boolean;
    aiDeclareChecked: boolean;
    pinCommentReady: boolean;
  };
  notes: string;
  metrics: {
    douyin: PlatformMetrics;
    wechat: PlatformMetrics;
  };
  legacyDetected?: boolean;
}

export interface EpisodeSummary {
  slug: string;
  dirSlug: string;
  title: string;
  shortTitle: string;
  topic: string;
  theme: string;
  bgm: string;
  bgmVolume: number;
  voice: string;
  rate: string;
  contentTrack: string;
  contentFormat: 'short' | 'deep' | 'tutorial' | string;
  primaryPlatform: 'douyin' | 'wechat';
  targetPlatforms: ('douyin' | 'wechat')[];
  tags: string[];
  pinQuestion: string;
  sceneCount: number;
  totalChars: number;
  estDurationSec: number;
  validation: ValidationResult;
  assets: AssetsSummary;
  render: RenderInfo;
  meta: EpisodeMeta;
}

export interface IdeaItem {
  id: string;
  slug: string;
  title: string;
  mainType: string;
  timeliness: string;
  potential: string;
  priority: 'S' | 'C' | string;
  topic: string;
  numbers: string;
  scenesHint: string;
  logic: string;
  coverHint: string;
  hasEpisode: boolean;
  source: 'IDEAS.md' | 'custom';
}

export interface BgmTrack {
  id: string;
  file: string;
  label: string;
  bpm: number;
  best_for: string;
  exists: boolean;
  url: string;
}

export interface ThemeInfo {
  id: string;
  name: string;
  bg: string;
  accent: string;
  text: string;
  isLight: boolean;
}

export interface VoiceInfo {
  id: string;
  name: string;
}

export interface SceneTypeInfo {
  id: string;
  label: string;
  desc: string;
}

export interface TaskRecord {
  id: string;
  kind: 'render' | 'swap-bgm' | 'batch-render' | 'studio' | 'cover';
  slug: string;
  label: string;
  status: 'running' | 'done' | 'error' | 'cancelled';
  startedAt: number;
  finishedAt: number | null;
  exitCode: number | null;
  totalLogs: number;
  logs: string[];
}

export interface PublishCopy {
  primaryPlatform: 'douyin' | 'wechat';
  targetPlatforms: ('douyin' | 'wechat')[];
  douyinTitle: string;
  douyinDesc: string;
  wechatShortTitle: string;
  wechatDesc: string;
  tags: string[];
  tagsLine: string;
  pinQuestion: string;
}

export interface OverviewResponse {
  episodes: EpisodeSummary[];
  ideas: IdeaItem[];
  bgmCatalog: BgmTrack[];
  themes: ThemeInfo[];
  voices: VoiceInfo[];
  sceneTypes: SceneTypeInfo[];
  tasks: TaskRecord[];
  workspaceRoot: string;
}

export interface EpisodeDetailResponse {
  summary: EpisodeSummary;
  script: Record<string, any>;
  publishInfoText: string;
  publishCopy?: PublishCopy;
  sceneTimings: Record<string, number>;
}

export interface TrendItem {
  id: string;
  tier: 'realtime' | 'platform' | string;
  region: 'cn' | 'global' | string;
  sourceId: string;
  sourceName: string;
  title: string;
  summary: string;
  url: string;
  publishedAt: string;
  heat: string;
  track: 'ai_frontier' | 'extreme_science' | 'history_deep' | string;
  format: 'short' | 'deep' | string;
  keywords: string[];
  relevance: number;
  score: number;
  suggestedSlug: string;
  alreadyCovered: boolean;
}

export interface TrendSourceStat {
  id: string;
  name: string;
  tier: string;
  region: string;
  ok: boolean;
  count: number;
  ms: number;
  error: string;
}

export interface TrendsResponse {
  fetchedAt: string;
  fetchedAtLocal: string;
  fetchedAtTs: number;
  fromCache: boolean;
  totalCount: number;
  sources: TrendSourceStat[];
  items: TrendItem[];
}
