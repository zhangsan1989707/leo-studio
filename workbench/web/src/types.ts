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
  landscapeSizeMb?: number;
  hasLandscapeFinal?: boolean;
  hasLandscapeCover?: boolean;
  finalMtime: number | null;
  scriptMtime: number | null;
  actualDurationSec: number | null;
  isLegacyPublishedDir: boolean;
  hasDuplicateOutDirs: boolean;
  finalUrl: string | null;
  landscapeFinalUrl?: string | null;
  coverUrl: string | null;
  landscapeCoverUrl?: string | null;
  extraCovers?: { label: string; name: string; url: string }[];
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
  pipeline?: 'remotion' | 'y2d';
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
  kind:
    | 'render'
    | 'swap-bgm'
    | 'batch-render'
    | 'studio'
    | 'cover'
    | 'fetch-assets'
    | 'import'
    | 'y2d-clip'
    | 'clean'
    | 'mp-build'
    | 'mp-cover'
    | 'mp-push'
    | 'mp-derive';
  slug: string;
  label: string;
  status: 'queued' | 'running' | 'done' | 'error' | 'cancelled';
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

export interface ArticleAssetItem {
  name: string;
  relPath: string;
  scope: 'article' | 'shared';
  sizeKb: number;
  url: string;
}

export interface ArticleBuildInfo {
  status: 'none' | 'stale' | 'ready';
  hasHtml: boolean;
  hasCover: boolean;
  hasCover1x1: boolean;
  htmlMtime: number | null;
  coverUrl: string | null;
  cover1x1Url: string | null;
}

export interface ArticleMetrics {
  views48h: number | null;
  recommend48h: number | null;
  shares48h: number | null;
  collects48h: number | null;
  search7d: number | null;
  views7d: number | null;
  revenueYuan: number | null;
  rpm: number | null;
}

export interface ArticleMeta {
  status: 'draft' | 'draft_pushed' | 'published' | 'archived' | string;
  draftMediaId: string;
  pushedAtBjt: string;
  pushedAtPst: string;
  publishedAtBjt: string;
  checklist: {
    originalDeclared: boolean;
    inlineAdEnabled: boolean;
    collectionTagged: boolean;
    sourceUrlChecked: boolean;
    safeZoneChecked: boolean;
  };
  metrics: ArticleMetrics;
  notes: string;
}

export interface ArticleSummary {
  slug: string;
  title: string;
  kind: 'article' | 'sticker_post' | string;
  tier: 'A' | 'B' | 'C' | string;
  track: 'bigtech_capital' | 'ai_tools_config' | string;
  topicId: string;
  linkedEpisode: string;
  author: string;
  digest: string;
  template: string;
  collectionTag: string;
  ctaKeyword: string;
  sourceUrl: string;
  score: number;
  scheduleDateBjt: string;
  scheduleSlotBjt: string;
  hasRealPersonOrEvent: boolean;
  wordCount: number;
  imageCount: number;
  validation: ValidationResult;
  build: ArticleBuildInfo;
  assets: ArticleAssetItem[];
  meta: ArticleMeta;
}

export interface ArticleDetailResponse {
  summary: ArticleSummary;
  article: Record<string, any>;
  markdown: string;
  sources: string;
  formattedHtml: string;
  mpStatus: MpStatus;
}

export interface BjtScheduleDay {
  dateBjt: string;
  labelBjt: string;
  labelPst: string;
  isToday: boolean;
  collision: boolean;
  items: Array<{
    slug: string;
    title: string;
    track: string;
    kind: string;
    status: string;
  }>;
}

export interface MpStatus {
  configured: boolean;
  envSource: string | null;
  mirrorDir: string;
}

export interface OverviewResponse {
  episodes: EpisodeSummary[];
  articles: ArticleSummary[];
  bjtScheduleStrip: BjtScheduleDay[];
  mpStatus: MpStatus;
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

export interface AihotLinks {
  aihot?: string;
  original?: string;
  story?: string;
}

export interface AihotSourceRef {
  id?: string;
  name?: string;
  firstParty?: boolean;
}

export interface AihotHotTopic {
  rank: number;
  id: string;
  storyPublicId?: string;
  title: string;
  source?: AihotSourceRef;
  links?: AihotLinks;
  sourceCount?: number;
  signalCount?: number;
  participantCount?: number;
  sourceNames?: string[];
  latestAt?: string;
}

export interface AihotItem {
  id: string;
  title: string;
  originalTitle?: string;
  summary?: string;
  source?: AihotSourceRef;
  links?: AihotLinks;
  publishedAt?: string;
  discoveredAt?: string;
  category?: string;
  score?: number;
  selected?: boolean;
  reason?: string;
}

export interface AihotDailySection {
  label: string;
  items: AihotItem[];
}

export interface AihotDaily {
  date?: string;
  generatedAt?: string;
  windowStart?: string;
  windowEnd?: string;
  links?: AihotLinks;
  lead?: {
    title: string;
    leadParagraph?: string;
  };
  sections?: AihotDailySection[];
}

export interface AihotStoryReport {
  id?: string;
  title: string;
  summary?: string;
  source?: AihotSourceRef;
  publishedAt?: string;
  links?: AihotLinks;
}

export interface AihotStoryDetail {
  publicId: string;
  title: string;
  status?: string;
  sourceCount?: number;
  reportCount?: number;
  firstReportAt?: string;
  latestAt?: string;
  latest?: string;
  digest?: string;
  digestUpdatedAt?: string;
  links?: AihotLinks;
  reports?: AihotStoryReport[];
}

export interface DouyinHotWord {
  rank: number;
  title: string;
  hotValue: number;
  heat: string;
  url: string;
  label?: string | number;
}

export interface ViewpointAngle {
  id: 'impact' | 'contrast' | 'trend' | string;
  angleName: string;
  platform: 'douyin' | 'wechat' | 'both' | string;
  platformLabel: string;
  track: 'ai_frontier' | 'extreme_science' | string;
  hookTitle: string;
  shortTitle: string;
  coreViewpoint: string;
  openingHook: string;
  pinQuestion: string;
  suggestedSlug: string;
}

export interface EventStatementItem {
  title: string;
  summary: string;
  sourceName: string;
  firstParty: boolean;
  publishedAt: string;
  url: string;
}

export interface EventAnalysis {
  keyFacts: string[];
  firstPartyStatements: EventStatementItem[];
  mediaAndKolTakes: EventStatementItem[];
  angles: ViewpointAngle[];
}

export interface EventHubResponse {
  fetchedAt: string;
  hotTopics: AihotHotTopic[];
  daily: AihotDaily;
  selectedItems: AihotItem[];
  douyinHot: DouyinHotWord[];
  warnings: string[];
}
