declare global {
  const __WORKBENCH_VERSION__: string;
  const __WORKBENCH_COMMIT__: string;
  const __WORKBENCH_BUILT_AT__: string;
}

export type TopicGrade = 'S' | 'A' | 'B' | 'C' | 'D';

export interface TopicScoreCard {
  total: number;
  grade: TopicGrade;
  label: string;
  dimensions: {
    heat: number;
    fit: number;
    hook: number;
    execution: number;
  };
  reasons: string[];
  manualOverride?: boolean;
}

export interface ValidationResult {
  errors: string[];
  warnings: string[];
  status: 'ok' | 'warn' | 'error';
  errorCount?: number;
  warnCount?: number;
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
  reviewSheets?: { name: string; url: string }[];
}

export interface PlatformPublish {
  published: boolean;
  publishedAt: string;
  scheduled?: boolean;
  scheduledAt?: string;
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

export interface PublishRecommendation {
  priority?: 'S' | 'A' | 'B' | string;
  reason: string;
  benefit: string;
  timing?: string;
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
  recommendation?: PublishRecommendation | null;
  metrics: {
    douyin: PlatformMetrics;
    wechat: PlatformMetrics;
  };
  legacyDetected?: boolean;
}

export interface EpisodeSummary {
  slug: string;
  dirSlug: string;
  pipeline?: 'remotion' | 'y2d' | 'docu';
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
  scoreCard?: TopicScoreCard;
}

export interface BgmTrack {
  id: string;
  file: string;
  label: string;
  bpm: number;
  best_for: string;
  exists: boolean;
  url: string;
  source?: 'bgm' | 'douyin_bgm';
  author?: string;
  duration?: number;
  sizeBytes?: number;
  tempoTier?: string;
  vocalType?: string;
  narrationSafe?: boolean;
  index?: number;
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
    | 'mp-derive'
    | 'ref-download'
    | 'ref-analyze'
    | 'ref-cookie-login'
    | 'wx-login'
    | 'docu-sfx'
    | 'docu-review'
    | 'docu-studio';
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
  followupComment?: string;
  chaptersText?: string;
  bgmTip?: string;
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
  hasToutiaoBundle?: boolean;
  toutiaoCoverUrl?: string | null;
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

export interface ArticleToutiaoMeta {
  enabled: boolean;
  status: 'draft' | 'exported' | 'published' | string;
  contentType: 'article' | 'weitoutiao' | string;
  claimOriginal: boolean;
  claimExclusive: boolean;
  publishedAtBjt: string;
  exclusiveLockUntilBjt: string;
  activityName: string;
  seriesTag: string;
  aiDisclosed: boolean;
  boostPackUsed: number;
  notes: string;
}

export interface ToutiaoLockInfo {
  locked: boolean;
  unlockAtBjt: string;
  remainingHours: number;
}

export interface ToutiaoComplianceReport {
  status: 'ok' | 'warn' | 'error';
  errors: string[];
  warnings: string[];
  eligibleForExclusive: boolean;
}

export interface ToutiaoPublishBundle {
  slug: string;
  exportedAtBjt: string;
  title: string;
  altTitles: string[];
  digest: string;
  wordCount: number;
  imageCount: number;
  images: string[];
  hasCover16x9: boolean;
  cover16x9Path: string;
  cover16x9Url: string | null;
  hasDocx?: boolean;
  docxPath?: string;
  docxUrl?: string | null;
  commentHook: string;
  compliance: ToutiaoComplianceReport;
  articleMarkdown: string;
  articlePlain: string;
  articleHtml?: string;
  weitoutiaoText: string;
  outDir: string;
}

export interface ArticleMeta {
  status: 'draft' | 'draft_pushed' | 'scheduled' | 'published' | 'archived' | string;
  draftMediaId: string;
  pushedAtBjt: string;
  pushedAtPst: string;
  scheduledAtBjt?: string;
  publishedAtBjt: string;
  checklist: {
    originalDeclared: boolean;
    inlineAdEnabled: boolean;
    collectionTagged: boolean;
    sourceUrlChecked: boolean;
    safeZoneChecked: boolean;
  };
  metrics: ArticleMetrics;
  toutiao?: ArticleToutiaoMeta;
  toutiaoLock?: ToutiaoLockInfo;
  notes: string;
  recommendation?: PublishRecommendation | null;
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
  recommendedCount?: number | null;
  hardMax?: number;
  decisionAction?: string;
  decisionStatus?: string;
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

export interface ViralDimensionScore {
  score: number;
  label: string;
  highlights: string[];
  issues: string[];
}

export interface ViralFactAudit {
  claims: Array<{ sceneId: string; kind: string; claim: string; context: string; hasSource: boolean }>;
  mismatches: Array<{ sceneId: string; field: string; visualValue: string; narrationNumbers: string[]; message: string }>;
  sourcesCount: number;
  verifiedCount: number;
  placeholders: Array<{ sceneId: string; token: string }>;
}

export interface ViralSuggestion {
  priority: 'high' | 'medium' | 'low' | string;
  dimension: string;
  text: string;
}

export interface ViralScoreReport {
  overall: number;
  grade: 'S' | 'A' | 'B' | 'C' | string;
  dimensions: {
    hook: ViralDimensionScore;
    tension: ViralDimensionScore;
    resonance: ViralDimensionScore;
    immersion: ViralDimensionScore;
    beatSync: ViralDimensionScore;
    dataAccuracy: ViralDimensionScore;
  };
  factAudit: ViralFactAudit;
  suggestions: ViralSuggestion[];
}

export interface TemplateInfo {
  id: string;
  name: string;
  platform: string;
  contentTrack: string;
  contentFormat: string;
  bgm: string;
  theme: string;
  targetSec: string;
  sceneArc: string;
  desc: string;
}

export interface EpisodeDetailResponse {
  summary: EpisodeSummary;
  script: Record<string, any>;
  publishInfoText: string;
  wechatPublishInfoText?: string;
  docuNotes?: string;
  publishCopy?: PublishCopy;
  sceneTimings: Record<string, number>;
  viralScore?: ViralScoreReport | null;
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
  scoreCard?: TopicScoreCard;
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
  scoreCard?: TopicScoreCard;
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
  scoreCard?: TopicScoreCard;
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
  scoreCard?: TopicScoreCard;
}

export interface WeiboHotWord {
  rank: number;
  title: string;
  hotValue: number;
  heat: string;
  url: string;
  label?: string;
  category?: string;
  scoreCard?: TopicScoreCard;
}

export interface WechatChannelsHotItem {
  rank: number;
  title: string;
  hotValue: number;
  heat: string;
  url: string;
  label?: string;
  summary?: string;
  sourceName?: string;
  scoreCard?: TopicScoreCard;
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
  weiboHot?: WeiboHotWord[];
  wechatChannelsHot?: WechatChannelsHotItem[];
  warnings: string[];
}

export interface DouyinRefCookieStatus {
  configured: boolean;
  formatValid: boolean;
  hasSessionId: boolean;
  hasTtwid: boolean;
  cookieLength: number;
  hasUserAgent: boolean;
  updatedAt: number;
  source: string;
  legacyAvailable: boolean;
  qrLoginReady?: boolean;
  liveValid?: boolean;
  liveMessage?: string;
}

export interface WxDownloaderStatus {
  installed: boolean;
  cliPath: string | null;
  loggedIn: boolean;
  statusText: string;
  rawOutput?: string;
}

export interface ReferenceFrameItem {
  index: number;
  timeSec: number;
  frame: number;
  file: string;
  url: string | null;
}

export interface ReferenceShot {
  id: string;
  startSec: number;
  endSec: number | null;
  frame: number;
  shotType: string;
  visual: string;
  camera: string;
  text: string;
  audio: string;
  note: string;
}

export interface ReferenceBreakdown {
  summary: string;
  hookNote: string;
  pacingNote: string;
  shots: ReferenceShot[];
  updatedAt: number;
}

export interface ReferenceSummary {
  id: string;
  title: string;
  desc: string;
  source: 'douyin' | 'wechat_channels' | 'upload' | string;
  sourceUrl: string;
  awemeId: string;
  authorNickname: string;
  musicTitle: string;
  hashtags: string[];
  stats: {
    diggCount?: number;
    commentCount?: number;
    shareCount?: number;
    collectCount?: number;
  };
  durationSec: number;
  fps: number;
  width: number;
  height: number;
  frameCount: number;
  sizeBytes: number;
  hasVideo: boolean;
  videoUrl: string | null;
  coverUrl: string | null;
  cutsCount: number;
  framesCount: number;
  shotsCount: number;
  sceneThreshold: number;
  sampleFps: number;
  createdAt: number;
  analyzedAt: number;
}

export interface ReferenceDetailResponse {
  summary: ReferenceSummary;
  probe: Record<string, any>;
  cuts: ReferenceFrameItem[];
  frames: ReferenceFrameItem[];
  breakdown: ReferenceBreakdown;
  dirPath: string;
}

export interface DashboardSyncState {
  lastSyncAt: string;
  status: 'idle' | 'ok' | 'limited' | 'auth_required' | 'not_installed' | 'not_configured' | 'network_error' | 'error' | string;
  message: string;
  missingFields: string[];
  fetchedCount?: number;
}

export interface DashboardPlatformCard {
  id: string;
  name: string;
  shortName: string;
  kind: 'video' | 'article' | 'mixed' | string;
  color: string;
  builtin: boolean;
  connector: string;
  description: string;
  sync: DashboardSyncState;
  stats: {
    count: number;
    views: number | null;
    followersGain: number | null;
    likes: number;
    collects: number;
    comments: number;
    shares: number;
    interactions: number;
    revenueYuan: number | null;
    deltaViews: number | null;
    deltaFollowers: number | null;
    deltaInteractions: number | null;
    medianFollowersPer1k: number | null;
    medianCompletionRate: number | null;
    medianRpm: number | null;
    account?: {
      followers?: number | null;
      followersGain?: number | null;
      indexValue?: number | null;
      updatedAt?: string;
      notes?: string;
      source?: string;
      manual?: boolean;
      [key: string]: any;
    };
  };
}

export interface DashboardItemDiagnosis {
  conclusion: string;
  highlight: string;
  issue: string;
  nextStep: string;
}

export interface DashboardItem {
  id: string;
  platform: string;
  title: string;
  slug: string;
  linkType: 'episode' | 'article' | '' | string;
  category: string;
  categoryColor: string;
  publishedAt: string;
  publishedDate: string;
  coverUrl: string | null;
  url: string;
  views: number | null;
  likes: number | null;
  collects: number | null;
  comments: number | null;
  shares: number | null;
  followersGain: number | null;
  completionRate: number | null;
  fiveSecRate: number | null;
  twoSecBounce: number | null;
  avgWatchSec: number | null;
  coverCtr: number | null;
  revenueYuan: number | null;
  rpm: number | null;
  recommend48h: number | null;
  search7d: number | null;
  interactions: number | null;
  weightedScore: number | null;
  followersPer1kViews: number | null;
  engagementRate: number | null;
  trafficSources: Array<{ name: string; pct?: number; count?: number }>;
  retentionCurve: Array<{ sec: number; pct: number; peerPct?: number }>;
  audience: Record<string, any>;
  notes: string;
  source: string;
  ranks?: Record<string, { rank: number; total: number }>;
  diagnosis?: DashboardItemDiagnosis;
}

export interface DashboardCategoryStat {
  name: string;
  color: string;
  count: number;
  views: number | null;
  followersGain: number | null;
  interactions: number;
  followersPer1kViews: number | null;
  avgWeightedScore: number;
  medianCompletionRate: number | null;
}

export interface DashboardDailyPoint {
  date: string;
  views: number | null;
  deltaViews: number | null;
  followersGain: number | null;
  deltaFollowers: number | null;
  interactions: number;
  deltaInteractions: number | null;
}

export interface DashboardPlatformInsight {
  platform: string;
  name: string;
  color: string;
  headline: string;
  metricTag: string;
  finding: string;
  action: string;
}

export interface DashboardTopicSuggestion {
  slug: string;
  title: string;
  category: string;
  categoryColor: string;
  targetPlatform?: string;
  targetPlatformName?: string;
  targetPlatformColor?: string;
  why: string;
  evidence: string;
  priority: string;
  scoreCard?: TopicScoreCard;
}

export interface DashboardAlert {
  level: 'info' | 'warn' | 'err' | string;
  title: string;
  detail: string;
  itemId?: string;
  platform?: string;
}

export interface DashboardTodayPlatformSummary {
  platform: string;
  name: string;
  color: string;
  unit?: string;
  count: number;
  publishedTodayCount?: number;
  draftTodayCount?: number;
  scheduledTodayCount?: number;
  remainingCount?: number;
  overCapCount?: number;
  readyInventoryCount?: number;
  status: 'over_cap' | 'done' | 'draft_pending' | 'partial' | 'pending' | 'hold_zero' | 'global_capped' | string;
  statusTone?: 'danger' | 'done' | 'warn' | 'todo' | 'hold' | string;
  statusLabel: string;
  statusExplanation?: string;
  progressPct?: number;
  quotaFootText?: string;
  recommendedCount?: number;
  rawRecommendedCount?: number;
  globalCapped?: boolean;
  globalCappedDelta?: number;
  hardMax?: number;
  globalDailyMax?: number;
  decisionAction?: string;
  decisionStatus?: string;
  decisionDate?: string;
  rationaleSummary?: string;
  decisionSource?: string;
}

export interface DashboardDecisionPublishProgress {
  achievedSlots?: number;
  plannedSlots?: number;
  totalPublished?: number;
  overPublished?: number;
  published: number;
  recommended: number;
  draftScheduled: number;
  remaining: number;
  pct: number;
  label: string;
}

export interface DashboardDecisionProductionProgress {
  completed: number;
  pending: number;
  total: number;
  pct: number;
  label: string;
}

export interface DashboardReadyToEvaluateExperiment {
  experimentId: string;
  name: string;
  platform: string;
  platformName: string;
  platformColor: string;
  variableName: string;
  primaryMetric: string;
  obsWindow: string;
  minSamplePerArm: number;
  controlValidN: number;
  treatmentValidN: number;
}

export interface DashboardDecisionHero {
  totalRecommendedCount: number;
  rawRecommendedCount: number;
  globalDailyMax: number;
  globalCappedCount: number;
  pendingActionCount: number;
  qualifiedOpportunitiesCount: number;
  topOpportunityTitles: string[];
  opportunitiesDataStatus?: string;
  opportunitiesDataError?: string;
  publishProgress: DashboardDecisionPublishProgress;
  productionProgress: DashboardDecisionProductionProgress;
  recommendPlatformCount: number;
  holdPlatformCount: number;
  overCapPlatformCount: number;
  appliedPlaybookCount?: number;
  readyToEvaluateCount?: number;
  readyToEvaluateExperiments?: DashboardReadyToEvaluateExperiment[];
  systemSummary: string;
}

export interface DashboardTodayItem {
  platform: string;
  platformName: string;
  platformColor: string;
  id: string;
  slug: string;
  linkType: 'episode' | 'article' | '' | string;
  title: string;
  category: string;
  categoryColor: string;
  publishedAt: string;
  status: 'published' | 'draft_pushed' | 'scheduled' | string;
  statusLabel: string;
  coverUrl: string | null;
  views: number | null;
  likes: number | null;
  interactions: number | null;
}

export interface DashboardTodayPublished {
  dateBjt: string;
  dateLabel: string;
  totalCount: number;
  platformSummary: DashboardTodayPlatformSummary[];
  items: DashboardTodayItem[];
  decisionHero?: DashboardDecisionHero;
}

export interface DashboardTomorrowCandidate {
  kind: 'episode' | 'article' | 'idea' | string;
  slug: string;
  title: string;
  category: string;
  categoryColor: string;
  coverUrl: string | null;
  readiness: 'scheduled' | 'ready' | 'needs_render' | 'needs_build' | 'idea' | string;
  readinessLabel: string;
  score: number;
  reasons: string[];
  tip?: string;
  actionType: 'open_episode_publish' | 'open_episode_script' | 'open_article_publish' | 'open_article_edit' | 'create_episode' | string;
  actionLabel: string;
  scheduledAt: string;
  scoreCard?: TopicScoreCard;
}

export interface DashboardTomorrowSlot {
  slotId: string;
  slotLabel: string;
  timeWindow: string;
  done: boolean;
  doneLabel?: string;
  candidate: DashboardTomorrowCandidate | null;
  emptyHint?: string;
}

export interface DashboardAppliedPlaybookRule {
  conclusionId: string;
  experimentId: string;
  experimentName: string;
  variableName: string;
  primaryMetric: string;
  verdict: string;
  confidenceLevel: string;
  recommendedAction: string;
  summary: string;
  obsWindow?: string | null;
  liftRatio?: number | null;
  appliedAt?: string | null;
}

export interface DashboardTomorrowPlatform {
  platform: string;
  name: string;
  fullName: string;
  color: string;
  targetDay?: 'today' | 'tomorrow' | 'hold_zero' | string;
  targetDateBjt?: string;
  targetDateLabel?: string;
  primaryBadge?: string;
  dailyQuota?: number;
  recommendedCount?: number;
  hardMax?: number;
  globalDailyMax?: number;
  decisionAction?: string;
  decisionStatus?: string;
  decisionDate?: string;
  rationaleSummary?: string;
  decisionSource?: string;
  isWeekendTarget?: boolean;
  recommendedWindow: string;
  strategyHint: string;
  primary: DashboardTomorrowCandidate | null;
  slots?: DashboardTomorrowSlot[];
  backups: DashboardTomorrowCandidate[];
  pendingReadyCount: number;
  dismissedCount?: number;
  warning: string;
  appliedPlaybookRules?: DashboardAppliedPlaybookRule[];
}

export interface S15DateDecision {
  platform: string;
  decisionExists: boolean;
  decisionDate: string | null;
  requestedDate: string;
  decisionId: string | null;
  recommendedCount: number | null;
  decisionAction: string;
  decisionStatus: string;
  rationaleSummary: string;
  hardMax: number;
  globalDailyMax: number;
  decisionSource: string;
}

export interface S15LayerPublishItem {
  contentId: string;
  slug: string;
  title: string;
  platform: string;
  platformName: string;
  platformColor: string;
  kind: string;
  source: string;
  coverUrl?: string | null;
  videoPath?: string;
  engineType?: string;
  technicalQcStatus?: string;
  candidateState: 'ready' | 'needs_asset' | 'needs_production' | 'needs_review' | 'stale' | 'unavailable' | string;
  candidateStateLabel: string;
  planSource: 'manual' | 'system' | string;
  overrideAction?: string | null;
  overrideReason?: string;
  confirmedAt?: string | null;
  confirmedBy?: string | null;
  priorityScore?: number;
  decisionDate?: string | null;
  decisionExists?: boolean;
  reason: string;
  actionType: string;
  actionLabel: string;
}

export interface S15HotOpportunityItem {
  id: string;
  title: string;
  summary: string;
  sourceTag: string;
  sourceName: string;
  sourceNames: string[];
  sourceCount: number;
  signalCount: number;
  originalUrl: string;
  publishedAt: string;
  latestAt: string;
  cacheFetchedAt?: string;
  cacheAgeHours?: number | null;
  mergedCount?: number;
  freshnessState: 'fresh' | 'fermenting' | 'fading' | 'expired' | 'unverified' | string;
  freshnessLabel: string;
  highConfidenceBreaking: boolean;
  targetPlatforms: string[];
  matchType: 'expedite_existing' | 'produce_new' | string;
  matchLabel: string;
  candidateState: string;
  candidateStateLabel: string;
  actionHint: string;
  matchedAsset?: {
    contentId?: string;
    slug?: string;
    title?: string;
    platform?: string;
    source?: string;
  } | null;
}

export interface S15ReserveItem {
  contentId: string;
  slug: string;
  title: string;
  platform: string;
  platformName: string;
  platformColor: string;
  kind: string;
  source: string;
  coverUrl?: string | null;
  candidateState: string;
  candidateStateLabel: string;
  reason: string;
  actionType: string;
  actionLabel: string;
}

export interface S15InventoryAuditSummary {
  readyTotal: number;
  readyByPlatform: Record<string, number>;
  videoProductionTasksTotal: number;
  videoProductionTasksReady: number;
  orphanOutTotal: number;
  orphanOutExperimentExcluded: number;
  adoptedTopicsReserve: number;
  staleVideosFlagged: number;
  crossPlatformUnlocked: number;
}

export interface DashboardTomorrowPlan {
  sectionTitle?: string;
  dateBjt: string;
  dateLabel: string;
  platforms: DashboardTomorrowPlatform[];
  todayDateBjt?: string;
  tomorrowDateBjt?: string;
  todayDecisions?: Record<string, S15DateDecision>;
  tomorrowDecisions?: Record<string, S15DateDecision>;
  todayDecisionMissingCount?: number;
  tomorrowDecisionMissingCount?: number;
  tomorrowDecisionStatusLabel?: string;
  layers?: {
    recommendedPublish: S15LayerPublishItem[];
    hotOpportunities: S15HotOpportunityItem[];
    contentReserve: S15ReserveItem[];
  };
  hotCacheHealth?: {
    filesChecked: number;
    staleFiles: Array<{ file: string; ageHours: number }>;
    latestCacheAgeHours: number | null;
  };
  inventoryAuditSummary?: S15InventoryAuditSummary;
}

export interface DashboardGrowthPlatformRow {
  platform: string;
  name: string;
  color: string;
  count14d: number;
  sampleStatus: string;
  totalViews14d: number;
  followersGain14d?: number | null;
  interactions14d?: number;
  medianViews14d: number | null;
  medianViews28d: number | null;
  medianTrendPct?: number | null;
  trendLabel?: string;
  trendTone?: 'done' | 'danger' | 'warn' | 'hold' | string;
  hitThreshold14d: number | null;
  hitCount14d: number;
  hitRatePct14d: number | null;
}

export interface DashboardGrowthCalibrationInsight {
  platform: string;
  name: string;
  spearmanRho: number | null;
  sampleSize: number;
  minSampleSize: number;
  ci95Low?: number | null;
  ci95High?: number | null;
  ciCrossesZero?: boolean | null;
  ciMethod?: string;
  ciLabel?: string;
  causalityNotice?: string;
  strengthLabel: string;
  confidenceLabel: string;
  tone: 'done' | 'warn' | 'danger' | 'hold' | string;
  interpretation: string;
}

export interface DashboardGrowthEvidence {
  summary: string;
  windowType: 'rolling_14d' | 'all_time' | string;
  windowLabel: string;
  sampleSize: number;
  metricSource: string;
  triggerRule: string;
}

export interface DashboardGrowthLinkedTrack {
  trackId: string;
  name: string;
  lifecycleStage: string;
}

export interface DashboardGrowthLinkedExperiment {
  experimentId: string;
  name: string;
  platform: string;
  status: string;
  stageLabel: string;
  treatmentCount: number;
  controlCount: number;
  minSamplePerArm: number;
  experimentSource: 'sqlite' | 'diagnosis_snapshot' | string;
  sourceLabel: string;
  idMissing?: boolean;
}

export interface DashboardGrowthStrategyCta {
  kind: 'filter_works' | 'open_categories' | 'open_today_control' | string;
  label: string;
  platform?: string;
  category?: string;
}

export interface DashboardGrowthStrategyCard {
  id: string;
  actionType: 'increase' | 'reduce' | 'test' | string;
  actionTypeLabel: string;
  title: string;
  status: string;
  statusLabel: string;
  tone: 'done' | 'danger' | 'warn' | 'hold' | string;
  finding: string;
  evidence: DashboardGrowthEvidence;
  recommendation: string;
  expectation: string;
  verification: {
    windowLabel: string;
    statusLabel: string;
    criteria: string;
  };
  linkedTrack: DashboardGrowthLinkedTrack | null;
  linkedOpportunityCount: number;
  linkedExperiment: DashboardGrowthLinkedExperiment | null;
  experimentSource: 'sqlite' | 'diagnosis_snapshot' | 'none' | string;
  platform: string | null;
  platformName: string | null;
  categoryName: string | null;
  ctaActions: DashboardGrowthStrategyCta[];
}

export interface DashboardGrowthIntelligence {
  northStar14d: {
    totalViews: number;
    baselineTotalViews: number;
    target12wViews: number;
    multipleVsBaseline: number | null;
    totalPosts: number;
    hitCount: number;
    hitRatePct: number;
    targetHitRatePct: number;
  };
  platforms: DashboardGrowthPlatformRow[];
  formatLock?: {
    lockedFrom?: string;
    lockedUntil?: string;
    route?: string;
  };
  calibrationGate?: {
    frozenUntilCalibrated?: boolean;
    minSampleSize?: number;
    winRatioVsControl?: number;
  };
  dataHealth?: {
    sqliteStatus: string;
    sqliteError: string;
    missingTables: string[];
  };
  latestAudit?: {
    snapshotDate?: string;
    scorerCalibration?: Record<string, { sampleSize?: number; spearmanRho?: number | null; status?: string; note?: string }>;
    experiments?: Array<{
      id?: string;
      name?: string;
      platform?: string;
      verdict?: string;
      verdictLabel?: string;
    }>;
  };
  businessMetrics?: {
    totalViews: number;
    baselineTotalViews: number;
    target12wViews: number;
    multipleVsBaseline: number | null;
    totalPosts: number;
    hitCount: number;
    hitRatePct: number;
    targetHitRatePct: number;
    totalFollowers14d: number | null;
    totalInteractions14d: number;
    activeExperimentCount: number;
    sqliteExperimentCount?: number;
    snapshotExperimentCount?: number;
  };
  growthDiagnosis?: {
    platformMomentum: Array<{
      platform: string;
      name: string;
      tone: string;
      summary: string;
      windowType?: 'rolling_14d' | 'all_time' | string;
      windowLabel?: string;
      sampleSize?: number;
      metricSource?: string;
      triggerRule?: string;
    }>;
    trackPerformance: Array<{
      track: string;
      tone: string;
      label: string;
      summary: string;
      windowType?: 'rolling_14d' | 'all_time' | string;
      windowLabel?: string;
      sampleSize?: number;
      metricSource?: string;
      triggerRule?: string;
    }>;
    calibrationInsights: DashboardGrowthCalibrationInsight[];
  };
  strategyActions?: {
    increase: string[];
    reduce: string[];
    test: string[];
  };
  strategyCards?: DashboardGrowthStrategyCard[];
  systemDiagnostics?: {
    summaryBadge: string;
    formatLock?: {
      lockedFrom?: string;
      lockedUntil?: string;
      route?: string;
    };
    calibrationGate?: {
      frozenUntilCalibrated?: boolean;
      minSampleSize?: number;
      winRatioVsControl?: number;
    };
    latestSnapshotDate?: string;
  };
}

export interface DashboardResponse {
  generatedAt: string;
  activePlatform: string;
  snapshotDates: string[];
  latestSnapshotDate: string;
  prevSnapshotDate: string;
  platforms: DashboardPlatformCard[];
  todayPublished?: DashboardTodayPublished;
  tomorrowPlan?: DashboardTomorrowPlan;
  platformInsights?: DashboardPlatformInsight[];
  growthIntelligence?: DashboardGrowthIntelligence;
  summaryLines: string[];
  kpis: {
    totalItems: number;
    totalViews: number | null;
    deltaViews: number | null;
    totalFollowers: number | null;
    deltaFollowers: number | null;
    totalInteractions: number;
    deltaInteractions: number | null;
    followersPer1kViews: number | null;
    medianFollowersPer1k: number | null;
    medianCompletionRate: number | null;
    medianRpm: number | null;
    totalRevenueYuan: number | null;
  };
  medians: Record<string, Record<string, number | null>>;
  recentItems: DashboardItem[];
  topicSuggestions: DashboardTopicSuggestion[];
  alerts: DashboardAlert[];
  categories: DashboardCategoryStat[];
  dailyTrend: DashboardDailyPoint[];
  items: DashboardItem[];
}

// ── Growth OS 2.0 (Stage 3 Read-Only Dashboard) ─────────────────────────────

export interface GrowthBackupSummary {
  backup_id: string;
  created_at: string;
  sha256_prefix: string;
  byte_size: number;
  schema_version: string | null;
  integrity_check: string;
}

export interface GrowthDecisionSummary {
  decision_id: string;
  decision_date: string;
  platform: string;
  platform_label?: string;
  recommended_count: number;
  decision_action: string;
  rationale_summary: string;
  status: string;
  created_at: string;
  updated_at?: string;
  all_snapshots_verified?: boolean | null;
  inputs?: Array<{
    input_type: string;
    input_ref_id: string;
    snapshot_sha256: string;
    sha256_prefix: string;
    byte_size: number;
    snapshot_created_at: string;
    verified: boolean | null;
    verify_detail?: string;
  }>;
}

export interface GrowthPlatformOverviewCard {
  platform: string;
  label: string;
  total_publications: number;
  matched_publications: number;
  unmatched_publications: number;
  match_rate: number;
  baseline_buckets: number;
  latest_baseline_date: string | null;
  max_baseline_sample_size: number;
  active_tracks: number;
  running_experiments: number;
  applied_conclusions?: number;
  pending_review_conclusions?: number;
  latest_decision: GrowthDecisionSummary | null;
}

export interface GrowthOverviewResponse {
  db_ready: boolean;
  db_path_name: string;
  schema_version: string | null;
  schema_applied_at?: string | null;
  lifecycle_ready?: boolean;
  playbook_summary?: {
    applied_count: number;
    pending_review_count: number;
    approved_unapplied_count: number;
  };
  counts: Record<string, number>;
  latest_backup: GrowthBackupSummary | null;
  platforms: GrowthPlatformOverviewCard[];
}

export interface GrowthSnapshotDetailResponse {
  snapshot_sha256: string;
  payload_type: string;
  byte_size: number;
  archive_path: string | null;
  created_at: string;
  verification: {
    snapshot_sha256: string;
    db_hash_valid: boolean;
    archive_path: string | null;
    archive_status: string;
    ok: boolean;
    detail: string;
  };
  payload: unknown;
}

export interface GrowthBaselineRow {
  baseline_id: string;
  platform: string;
  platform_label: string;
  asset_type: string;
  length_bucket: string;
  obs_window: string;
  time_window_days: number;
  as_of_date: string;
  sample_size: number;
  is_cold_start: boolean;
  p50_primary_metric: number | null;
  p75_primary_metric: number | null;
  p90_primary_metric: number | null;
  p50_new_followers: number | null;
  mean_completion_rate: number | null;
  computed_at: string;
}

export interface GrowthSignalItem {
  signal_id: string;
  source_type: string;
  source_name: string;
  source_url: string | null;
  platform_hint: string | null;
  title: string;
  summary: string | null;
  signal_strength: number;
  quality_score: number;
  observed_at: string;
  ingestion_batch_id: string;
}

export interface GrowthOpportunityItem {
  opportunity_id: string;
  title: string;
  target_platform: string | null;
  angle_summary: string | null;
  demand_score: number | null;
  competition_score: number | null;
  overall_score: number | null;
  status: string;
  expires_at: string | null;
  created_at: string;
}

export interface GrowthTrackStateItem {
  track_id: string;
  track_name: string;
  lifecycle_stage: string;
  platform: string;
  platform_label: string;
  state: string;
  sample_publications: number;
  win_rate: number | null;
  last_evaluated_at: string;
  notes: string | null;
}

export interface GrowthExperimentItem {
  experiment_id: string;
  name: string;
  hypothesis: string | null;
  platform: string;
  platform_label: string;
  variable_name: string;
  control_desc: string | null;
  treatment_desc: string | null;
  primary_metric: string;
  status: string;
  start_at: string;
  end_at: string;
  actual_started_at?: string | null;
  actual_ended_at?: string | null;
  stop_reason?: string | null;
  secondary_metrics?: string[];
  guardrail_metrics?: string[];
  min_sample_per_arm: number;
  arm_samples: Record<string, number>;
  created_at?: string;
}

export interface GrowthMetricSpec {
  name: string;
  category: string;
  formula: string;
  min_coverage_threshold: number;
  applicable_scope: string;
  null_handling: string;
}

export interface GrowthExperimentMetricPolicy {
  formal_win_ratio: number;
  valid_obs_windows: string[];
  platforms: Record<
    string,
    {
      label: string;
      restricted: boolean;
      metrics: GrowthMetricSpec[];
    }
  >;
}

export interface GrowthExperimentArmCount {
  enrolled_count: number;
  published_count: number;
  valid_observed_count: number;
  metric_valid_count?: number;
}

export interface GrowthExperimentAssignmentItem {
  assignment_id: number;
  experiment_id: string;
  platform: string;
  arm: 'control' | 'treatment' | string;
  content_id: string | null;
  pub_id: string | null;
  assignment_status: 'enrolled' | 'published' | 'observed_valid' | 'excluded' | string;
  obs_snapshot_id: number | null;
  assigned_at: string;
  published_at: string | null;
  observed_at: string | null;
  excluded_at?: string | null;
  exclusion_reason?: string | null;
  notes?: string | null;
  publication_title?: string | null;
  publication_published_at?: string | null;
  platform_item_id?: string | null;
  bound_obs_window?: string | null;
  bound_snapshot_captured_at?: string | null;
  snap_views?: number | null;
  snap_reads?: number | null;
  snap_completion_rate?: number | null;
  snap_new_followers?: number | null;
}

export interface GrowthExperimentEvaluationItem {
  evaluation_id: string;
  experiment_id: string;
  is_interim: boolean;
  obs_window: string;
  control_valid_n: number;
  treatment_valid_n: number;
  primary_metric_name: string;
  control_metric_value: number | null;
  treatment_metric_value: number | null;
  relative_lift: number | null;
  statistical_summary: {
    verdict?: string;
    lift_ratio?: number | null;
    relative_lift?: number | null;
    obs_window?: string;
    win_ratio?: number;
    note?: string;
    sample_counts?: Record<string, GrowthExperimentArmCount>;
    caller_metadata?: Record<string, unknown>;
  };
  decision_snapshot_sha256: string | null;
  evaluated_at: string;
}

export interface GrowthExperimentConclusionItem {
  conclusion_id: string;
  experiment_id: string;
  evaluation_id: string;
  verdict: 'treatment_wins' | 'control_wins' | 'inconclusive' | 'invalid' | string;
  confidence_level: 'low' | 'medium' | 'high' | string;
  summary: string;
  recommended_action: string;
  adoption_status: 'pending_review' | 'approved' | 'rejected' | 'applied' | 'superseded' | string;
  reviewed_by: string | null;
  reviewed_at: string | null;
  applied_by: string | null;
  applied_at: string | null;
  superseded_by: string | null;
  superseded_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface GrowthExperimentEventItem {
  event_id: number;
  experiment_id: string;
  event_type: string;
  actor: string;
  payload: Record<string, unknown>;
  created_at: string;
}

export interface GrowthEligiblePublicationItem {
  pub_id: string;
  content_id: string | null;
  platform: string;
  title: string | null;
  published_at: string | null;
  snapshot_count: number;
  latest_snapshot_id: number | null;
  latest_obs_window: string | null;
}

export interface GrowthExperimentDetailResponse {
  experiment: GrowthExperimentItem;
  lifecycle_ready: boolean;
  metric_policy: GrowthExperimentMetricPolicy;
  sample_counts: Record<string, GrowthExperimentArmCount>;
  assignments: GrowthExperimentAssignmentItem[];
  evaluations: GrowthExperimentEvaluationItem[];
  conclusions: GrowthExperimentConclusionItem[];
  events: GrowthExperimentEventItem[];
  eligible_publications: GrowthEligiblePublicationItem[];
}

export interface GrowthExperimentPlaybookItem extends GrowthExperimentConclusionItem {
  experiment_name: string;
  platform: string;
  platform_label: string;
  variable_name: string;
  primary_metric: string;
  control_desc?: string | null;
  treatment_desc?: string | null;
  experiment_status: string;
  obs_window?: string | null;
  control_valid_n?: number | null;
  treatment_valid_n?: number | null;
  control_metric_value?: number | null;
  treatment_metric_value?: number | null;
  lift_ratio?: number | null;
  evaluated_at?: string | null;
}

export interface GrowthExperimentPlaybookResponse {
  lifecycle_ready: boolean;
  applied_rules: GrowthExperimentPlaybookItem[];
  pending_review: GrowthExperimentPlaybookItem[];
  approved_unapplied: GrowthExperimentPlaybookItem[];
  items: GrowthExperimentPlaybookItem[];
  status_counts: Record<string, number>;
}

export interface GrowthCalibrationPlatformResult {
  platform: string;
  sample_size: number;
  min_sample_size: number;
  spearman_rho: number | null;
  status: string;
  legacy_polluted_rho: number | null;
  legacy_polluted_n: number | null;
  delta_rho: number | null;
  note: string;
}

export interface GrowthCalibrationResponse {
  db_ready: boolean;
  report?: {
    results: Record<string, GrowthCalibrationPlatformResult>;
  };
}

// ── S1.4.1 Video Production MVP ──────────────────────────────────────────────

export type VideoProductionStatus = 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
export type VideoTechQcStatus = 'pending' | 'passed' | 'warning' | 'failed';
export type VideoContentQualityStatus = 'unreviewed' | 'needs_optimization' | 'acceptable' | 'flagship';
export type VideoPublishingStatus = 'unpublished' | 'scheduled' | 'published' | 'archived';

export interface VideoProductionTaskItem {
  task_id: string;
  slug: string;
  title: string;
  engine_type: 'cinematic_v3' | 'remotion' | 'docu' | 'custom_script';
  target_platform: 'wechat_channels' | 'douyin' | 'wechat_mp' | 'all';
  source_type: 'inspiration_asset' | 'article' | 'episode' | 'manual';
  source_ref_id: string | null;
  source_article_slug: string | null;
  topic_id: string | null;
  script_rel_path: string | null;
  config_json: string;
  production_status: VideoProductionStatus;
  technical_qc_status: VideoTechQcStatus;
  content_quality_status: VideoContentQualityStatus;
  publishing_status: VideoPublishingStatus;
  content_quality_notes: string | null;
  latest_run_id: string | null;
  latest_delivery_dir: string | null;
  run_count: number;
  last_error: string | null;
  created_at: string;
  updated_at: string;
}

export interface VideoQcCheckItem {
  name: string;
  status: 'passed' | 'warning' | 'failed';
  detail: string;
}

export interface VideoQcReport {
  schema_version: string;
  slug: string;
  checked_at: string;
  status: VideoTechQcStatus;
  video_probe: {
    ok?: boolean;
    file_name?: string;
    size_mb?: number;
    duration_sec?: number;
    video_codec?: string;
    width?: number;
    height?: number;
    fps?: number;
    has_audio?: boolean;
    audio_codec?: string | null;
    audio_sample_rate?: string | null;
    audio_channels?: number | null;
    error?: string;
  };
  checks: VideoQcCheckItem[];
  errors: string[];
  warnings: string[];
}

export interface VideoDeliveryManifest {
  task_id: string;
  run_id: string;
  attempt_num: number;
  slug: string;
  title: string;
  technical_qc_status: VideoTechQcStatus;
  created_at: string;
  files: Array<{ name: string; size_bytes: number; kind: string }>;
}

export interface VideoProductionRunItem {
  run_id: string;
  task_id: string;
  attempt_num: number;
  trigger_mode: 'render' | 'archive_existing' | 'qc_only';
  production_status: VideoProductionStatus;
  technical_qc_status: VideoTechQcStatus;
  delivery_dir: string;
  exit_code: number | null;
  error_summary: string | null;
  log_tail: string | null;
  started_at: string;
  finished_at: string | null;
  qc_report: VideoQcReport | null;
  manifest: VideoDeliveryManifest | null;
}

export interface VideoTasksListResponse {
  initialized: boolean;
  summary: {
    total: number;
    completed: number;
    qc_passed: number;
    needs_optimization: number;
  };
  items: VideoProductionTaskItem[];
}

export interface VideoTaskDetailResponse {
  task: VideoProductionTaskItem;
  runs: VideoProductionRunItem[];
}

// ── Inspiration Hub (S1.4.4 前端接入) ───────────────────────────────────────

export interface InspirationScanRun {
  scan_run_id: string;
  trigger_source: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  scanned_files: number;
  new_assets: number;
  new_versions: number;
  duplicate_files: number;
  skipped_empty: number;
  skipped_files: number;
  missing_marked: number;
  restored_count: number;
  error_count: number;
  error_summary: string | null;
}

export interface InspirationOverview {
  initialized: boolean;
  total_assets: number;
  present_assets: number;
  missing_assets: number;
  total_aliases: number;
  by_ingest_status: Record<string, number>;
  by_review_status: Record<string, number>;
  by_file_type: Record<string, number>;
  by_category: Record<string, number>;
  latest_scan: InspirationScanRun | null;
}

export interface InspirationAsset {
  asset_id: string;
  rel_path: string;
  file_name: string;
  file_ext: string;
  file_type: string;
  detected_mime: string | null;
  mime_verified: number | null;
  source_type: string;
  file_sha256: string;
  file_size_bytes: number;
  file_mtime_ns: number | null;
  is_empty_content: number;
  empty_reason: string | null;
  is_file_present: number;
  source_alias_rel_path: string | null;
  supersedes_asset_id: string | null;
  version_num: number;
  primary_category: string;
  title: string;
  summary: string | null;
  quality_score: number | null;
  ingest_status: string;
  review_status: string;
  retry_count: number;
  last_error: string | null;
  first_seen_scan_id: string | null;
  last_seen_scan_id: string | null;
  latest_run_id: string | null;
  collected_at: string;
  analyzed_at: string | null;
  reviewed_at: string | null;
  reviewed_by: string | null;
  created_at: string;
  updated_at: string;
  alias_count?: number;
  present_alias_count?: number;
}

export interface InspirationAssetsResponse {
  initialized: boolean;
  total: number;
  limit: number;
  offset: number;
  items: InspirationAsset[];
}

export interface InspirationAssetAlias {
  alias_id: number;
  asset_id: string;
  rel_path: string;
  is_primary: number;
  is_present: number;
  first_seen_at: string;
}

export interface InspirationAssetContent {
  content_id: number;
  asset_id: string;
  extracted_text: string;
  extracted_at: string;
}

export interface InspirationAssetEvent {
  event_id: number;
  asset_id: string;
  event_type: string;
  actor: string;
  payload_json: string;
  created_at: string;
}

export interface InspirationAssetDetail {
  asset: InspirationAsset;
  aliases: InspirationAssetAlias[];
  contents: InspirationAssetContent[];
  events: InspirationAssetEvent[];
  superseded_by: Array<Record<string, unknown>>;
}

export interface InspirationAnalysisRun {
  run_id: string;
  asset_id: string;
  file_sha256: string;
  provider: string;
  model_name: string;
  model_tier: string | null;
  is_mock: number;
  prompt_version: string;
  schema_version: string;
  status: string;
  value_verdict: string | null;
  value_score: number | null;
  action_recommendation: string | null;
  raw_output_json: string | null;
  parsed_json: string | null;
  latency_ms: number | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface InspirationInsight {
  insight_id: string;
  asset_id: string;
  run_id: string | null;
  origin_type: string;
  insight_kind: string;
  target_platform: string | null;
  title: string;
  body: string;
  payload_json: string | null;
  action_priority: string;
  status: string;
  created_at: string;
}

export interface InspirationAnalysis {
  asset: InspirationAsset;
  latest_run: InspirationAnalysisRun | null;
  runs: InspirationAnalysisRun[];
  insights: InspirationInsight[];
}

export interface InspirationPromptPack {
  ok: boolean;
  batch_id: string;
  count: number;
  asset_ids: string[];
  rel_paths: string[];
  markdown: string;
}

export interface InspirationImportReport {
  batch_id: string;
  status: string;
  total_items: number;
  imported_count: number;
  skipped_duplicate_count: number;
  failed_count: number;
  imported: Array<Record<string, unknown>>;
  skipped_duplicates: Array<Record<string, unknown>>;
  failed: Array<Record<string, unknown>>;
}

export interface InspirationImportResult {
  ok: boolean;
  import: InspirationImportReport;
  topics?: {
    created: number;
    skipped_existing: number;
    total_eligible: number;
    needs_migration?: boolean;
  };
}

export interface InspirationScanResult {
  ok: boolean;
  dry_run: boolean;
  scan: {
    scan_run_id: string;
    trigger_source: string;
    status: string;
    scanned_files: number;
    new_assets: number;
    new_versions: number;
    duplicate_files: number;
    skipped_empty: number;
    skipped_files: number;
    missing_marked: number;
    restored_count: number;
    error_count: number;
    skipped_reasons: Array<Record<string, unknown>>;
    errors: string[];
  };
}

// ── S1.4.5 候选选题（灵感 → 选题 → 视频生产闭环）──────────────────────────

export type TopicReviewStatus = 'pending_review' | 'adopted' | 'rejected';

export interface InspirationTopic {
  topic_id: string;
  insight_id: string;
  asset_id: string;
  title: string;
  summary: string | null;
  target_platform: string | null;
  target_audience: string | null;
  angle: string | null;
  expected_value: string | null;
  rationale: string | null;
  evidence: string | null;
  agent_provider: string | null;
  agent_model: string | null;
  review_status: TopicReviewStatus;
  reviewed_by: string | null;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
  asset_file_name?: string | null;
  asset_category?: string | null;
}

export interface InspirationTopicsResponse {
  initialized: boolean;
  needs_migration?: boolean;
  total: number;
  limit: number;
  offset: number;
  items: InspirationTopic[];
}

export interface InspirationTopicVideoTask {
  task_id: string;
  slug: string;
  title: string;
  engine_type: string;
  target_platform: string;
  production_status: string;
  technical_qc_status: string;
  content_quality_status: string;
  publishing_status: string;
  created_at: string;
}

export interface InspirationTopicDetail {
  topic: InspirationTopic;
  asset: InspirationAsset | null;
  insight: InspirationInsight | null;
  video_tasks: InspirationTopicVideoTask[];
}

export interface InspirationTopicGenerateResult {
  ok: boolean;
  needs_migration?: boolean;
  created: number;
  skipped_existing: number;
  total_eligible: number;
}

export interface InspirationTopicReviewResult {
  ok: boolean;
  topic: InspirationTopic;
}

export interface InspirationTopicUpdateResult {
  ok: boolean;
  topic: InspirationTopic;
}

export interface InspirationTopicPromoteResult {
  ok: boolean;
  task: VideoProductionTaskItem;
}

// ── EventHub Topic Evaluations (V2 六维选题评估) ───────────────────────────

export type EvaluationDimKey =
  | 'heat'
  | 'follower_growth'
  | 'monetization'
  | 'differentiation'
  | 'timeliness'
  | 'feasibility';

export type EvaluationDimStatus = 'known' | 'unknown';
export type EvaluationConfidence = 'high' | 'medium' | 'low';
export type EvaluationStatus =
  | 'pending'
  | 'pending_review'
  | 'approved'
  | 'promoted'
  | 'discarded'
  | 'archived';

export interface TopicEvaluationDimension {
  key: EvaluationDimKey;
  label: string;
  max_weight: number;
  status: EvaluationDimStatus;
  score: number | null;
  evidence: string;
  source: string;
  origin: 'rule' | 'ai' | 'human' | string;
  pending_label: string | null;
}

export interface EvaluationOption {
  value: string;
  label: string;
}

export interface EvaluationWeightsConfig {
  version: string;
  total_max_score: number;
  dimensions: Record<EvaluationDimKey, { label: string; weight: number; description: string }>;
  thresholds: {
    high_potential_score: number;
    min_coverage_for_high_confidence: number;
    min_coverage_for_medium_confidence: number;
  };
  account_defaults: {
    account_positioning: string;
    content_track: string;
    target_platform: string;
  };
  account_options?: {
    account_positioning: EvaluationOption[];
    content_track: EvaluationOption[];
    target_platform: EvaluationOption[];
  };
}

export interface TopicEvaluationItem {
  evaluation_id: string;
  source_type: 'event_hub' | 'manual' | 'legacy_ideas_md' | 'inspiration_topic';
  source_id: string;
  topic_id: string | null;
  title: string;
  summary: string | null;
  source_platform: string | null;
  source_url: string | null;
  heat_text: string | null;
  account_positioning: string;
  content_track: string;
  target_platform: string;
  ai_score: number | null;
  final_score: number | null;
  score_breakdown: Partial<Record<EvaluationDimKey, TopicEvaluationDimension>>;
  ai_breakdown: Partial<Record<EvaluationDimKey, TopicEvaluationDimension>>;
  score_evidence: Record<string, string>;
  coverage_ratio: number;
  known_dim_count: number;
  confidence_level: EvaluationConfidence;
  score_version: string;
  evaluation_status: EvaluationStatus;
  recommended_angles: string[];
  reviewer_adjustments: Record<string, unknown>;
  reviewer_note: string | null;
  agent_provider: string | null;
  agent_model: string | null;
  legacy_score_card: TopicScoreCard | null;
  linked_topic_status?: string | null;
  linked_topic_title?: string | null;
  linked_video_task_count?: number;
  created_at: string;
  updated_at: string;
}

export interface TopicEvaluationRevision {
  revision_id: string;
  evaluation_id: string;
  revision_type: string;
  actor: string;
  provider: string | null;
  model_name: string | null;
  score_version: string;
  score_value: number | null;
  coverage_ratio: number | null;
  confidence_level: string | null;
  breakdown?: Record<string, unknown> | null;
  note: string | null;
  created_at: string;
}

export interface TopicEvaluationsSummary {
  pending: number;
  pending_review: number;
  high_potential: number;
  approved: number;
  promoted: number;
  discarded: number;
  archived: number;
  this_week: number;
}

export interface TopicEvaluationsResponse {
  initialized: boolean;
  needs_migration?: boolean;
  items: TopicEvaluationItem[];
  total: number;
  limit: number;
  offset: number;
  summary: TopicEvaluationsSummary;
  weights_config?: EvaluationWeightsConfig;
}

export interface TopicEvaluationDetailResponse {
  evaluation: TopicEvaluationItem;
  revisions: TopicEvaluationRevision[];
  linked_topic: InspirationTopic | null;
  weights_config?: EvaluationWeightsConfig;
}

export interface TopicEvaluationPromptPack {
  ok: boolean;
  prompt_version: string;
  schema_version: string;
  count: number;
  items: Array<Record<string, unknown>>;
  prompt_markdown: string;
}

export interface TopicEvaluationImportResult {
  ok: boolean;
  imported_count: number;
  imported_ids: string[];
  skipped_count: number;
  skipped: Array<Record<string, string>>;
  provider: string;
  model_name: string;
  schema_version: string;
}
