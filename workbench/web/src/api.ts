import type {
  AihotStoryDetail,
  ArticleDetailResponse,
  ArticleMeta,
  ArticleSummary,
  DashboardPlatformCard,
  DashboardResponse,
  DouyinRefCookieStatus,
  EpisodeDetailResponse,
  EpisodeMeta,
  EpisodeSummary,
  EventAnalysis,
  EventHubResponse,
  GrowthBaselineRow,
  GrowthCalibrationResponse,
  GrowthDecisionSummary,
  GrowthExperimentAssignmentItem,
  GrowthExperimentConclusionItem,
  GrowthExperimentDetailResponse,
  GrowthExperimentEvaluationItem,
  GrowthExperimentItem,
  GrowthExperimentMetricPolicy,
  GrowthExperimentPlaybookResponse,
  GrowthOpportunityItem,
  GrowthOverviewResponse,
  GrowthSignalItem,
  GrowthSnapshotDetailResponse,
  GrowthTrackStateItem,
  InspirationAnalysis,
  InspirationAssetDetail,
  InspirationAssetsResponse,
  InspirationImportResult,
  InspirationOverview,
  InspirationPromptPack,
  InspirationScanResult,
  InspirationTopicDetail,
  InspirationTopicGenerateResult,
  InspirationTopicPromoteResult,
  InspirationTopicReviewResult,
  InspirationTopicsResponse,
  InspirationTopicUpdateResult,
  OverviewResponse,
  PublishCopy,
  ReferenceBreakdown,
  ReferenceDetailResponse,
  ReferenceSummary,
  TaskRecord,
  ArticleToutiaoMeta,
  TemplateInfo,
  TopicEvaluationDetailResponse,
  TopicEvaluationImportResult,
  TopicEvaluationItem,
  TopicEvaluationPromptPack,
  TopicEvaluationsResponse,
  ToutiaoLockInfo,
  ToutiaoPublishBundle,
  TrendsResponse,
  ValidationResult,
  VideoContentQualityStatus,
  VideoProductionTaskItem,
  VideoPublishingStatus,
  VideoTaskDetailResponse,
  VideoTasksListResponse,
  ViralScoreReport,
  WxDownloaderStatus,
} from './types';

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `请求失败 (${res.status})`);
  return data as T;
}

const get = <T>(url: string) => req<T>(url);
const post = <T>(url: string, body: unknown = {}) => req<T>(url, { method: 'POST', body: JSON.stringify(body) });
const put = <T>(url: string, body: unknown) => req<T>(url, { method: 'PUT', body: JSON.stringify(body) });
const enc = encodeURIComponent;

async function upload<T>(url: string, file: File, errPrefix = '上传失败'): Promise<T> {
  const res = await fetch(url, { method: 'POST', body: file });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `${errPrefix} (${res.status})`);
  return data as T;
}

export interface BootstrapResponse {
  bgmCatalog: OverviewResponse['bgmCatalog'];
  themes: OverviewResponse['themes'];
  voices: OverviewResponse['voices'];
  sceneTypes: OverviewResponse['sceneTypes'];
  workspaceRoot: string;
}

export const api = {
  getBootstrap: () => get<BootstrapResponse>('/api/bootstrap'),
  getOverview: (lite = false) => get<OverviewResponse>(lite ? '/api/overview?lite=1' : '/api/overview'),
  deleteBgm: (id: string) =>
    post<{ ok: boolean; deletedId: string; deletedFile: string; bgmCatalog: OverviewResponse['bgmCatalog'] }>('/api/bgm/delete', { id }),

  // Episodes & Templates
  getTemplates: () => get<{ templates: TemplateInfo[] }>('/api/templates'),
  getEpisode: (slug: string) => get<EpisodeDetailResponse>(`/api/episodes/${enc(slug)}`),
  createEpisode: (payload: { slug: string; title: string; shortTitle?: string; topic?: string; contentTrack?: string; contentFormat?: string; templateId?: string }) =>
    post<{ ok: boolean; slug: string; summary: EpisodeSummary }>('/api/episodes', payload),
  importY2dFromUrl: (payload: { slug: string; url: string; title?: string }) =>
    post<{ ok: boolean; slug: string; task: TaskRecord }>('/api/y2d/import', payload),
  createIdea: (payload: { slug: string; title: string; priority?: string; mainType?: string; topic?: string; numbers?: string; logic?: string }) =>
    post<{ ok: boolean }>('/api/ideas', payload),
  saveScript: (slug: string, script: Record<string, unknown>) =>
    put<{ ok: boolean; summary: EpisodeSummary; script: Record<string, unknown> }>(`/api/episodes/${enc(slug)}/script`, { script }),
  validateDraft: (slug: string, script: Record<string, unknown>) =>
    post<{ validation: ValidationResult; totalChars: number; estDurationSec: number; viralScore?: ViralScoreReport | null }>(`/api/episodes/${enc(slug)}/validate`, { script }),
  autoOptimizeDraft: (slug: string, script: Record<string, unknown>, save = false) =>
    post<{ ok: boolean; script: Record<string, any>; changes: string[]; viralScore: ViralScoreReport; validation: ValidationResult; totalChars: number; estDurationSec: number }>(`/api/episodes/${enc(slug)}/auto-optimize`, { script, save }),
  saveMeta: (slug: string, patch: Partial<EpisodeMeta>) =>
    put<{ ok: boolean; meta: EpisodeMeta }>(`/api/episodes/${enc(slug)}/meta`, patch),
  uploadAsset: (slug: string, file: File, opts: { sceneId?: string; kind?: 'video' | 'media'; targetRel?: string }) => {
    const p = new URLSearchParams({ filename: file.name, kind: opts.kind || 'video' });
    if (opts.sceneId) p.set('sceneId', opts.sceneId);
    if (opts.targetRel) p.set('targetRel', opts.targetRel);
    return upload<{ ok: boolean; relPath: string; updatedScript: boolean; assets: EpisodeSummary['assets']; script: Record<string, unknown> }>(
      `/api/episodes/${enc(slug)}/upload?${p}`, file
    );
  },
  rebuildPublishInfo: (slug: string) =>
    post<{ ok: boolean; publishInfoText: string; wechatPublishInfoText?: string; publishCopy?: PublishCopy; outDirName: string }>(`/api/episodes/${enc(slug)}/publish-info`),
  organizeOut: () =>
    post<{ ok: boolean; moved: { from: string; to: string }[]; skipped: string[]; movedCount: number }>('/api/workspace/organize'),
  openFolder: (slug: string) => post<{ ok: boolean; path: string }>(`/api/episodes/${enc(slug)}/open-folder`),
  markPublished: (slug: string, payload?: { platform?: 'douyin' | 'wechat' | 'all'; moveDir?: boolean }) =>
    post<{ ok: boolean; movedTo: string | null; summary: EpisodeSummary }>(`/api/episodes/${enc(slug)}/publish`, payload),
  unpublish: (slug: string) => post<{ ok: boolean; movedTo: string | null; summary: EpisodeSummary }>(`/api/episodes/${enc(slug)}/unpublish`),
  archiveEpisode: (slug: string) => post<{ ok: boolean; movedTo: string | null; summary: EpisodeSummary }>(`/api/episodes/${enc(slug)}/archive`),
  fetchGithubAssets: (slug: string, repoUrl: string) =>
    post<{ ok: boolean; task: TaskRecord }>(`/api/episodes/${enc(slug)}/fetch-github-assets`, { repoUrl }),
  cleanY2dTemp: (slug: string) => post<{ ok: boolean; task: TaskRecord }>(`/api/episodes/${enc(slug)}/clean-temp`),
  batchImportMetrics: (platform: 'douyin' | 'wechat', rows: Array<Record<string, unknown>>) =>
    post<{ ok: boolean; updatedCount: number; updatedSlugs: string[] }>('/api/metrics/batch', { platform, rows }),

  // Tasks
  startCoverRender: (slug: string) => post<{ ok: boolean; task: TaskRecord }>('/api/tasks/cover', { slug }),
  startRender: (payload: { slug: string; forceTts?: boolean; bgm?: string; theme?: string }) =>
    post<{ ok: boolean; task: TaskRecord }>('/api/tasks/render', payload),
  startSwapBgm: (payload: { slug: string; bgm: string; volume: number; syncScript?: boolean }) =>
    post<{ ok: boolean; task: TaskRecord }>('/api/tasks/swap-bgm', payload),
  startBatchRender: (payload?: { slugs?: string[]; force?: boolean; forceTts?: boolean }) =>
    post<{ ok: boolean; task: TaskRecord }>('/api/tasks/batch-render', payload),
  startStudio: (pipeline?: 'remotion' | 'docu') => post<{ ok: boolean; task: TaskRecord; url: string }>('/api/tasks/studio', pipeline ? { pipeline } : {}),
  startY2dClip: (payload: { slug: string; start: number; end: number; line1: string; line2: string; tag?: string; cta?: string }) =>
    post<{ ok: boolean; task: TaskRecord }>('/api/tasks/y2d-clip', payload),
  startDocuSfx: (slug: string) => post<{ ok: boolean; task: TaskRecord }>('/api/tasks/docu-sfx', { slug }),
  startDocuReview: (slug: string) => post<{ ok: boolean; task: TaskRecord }>('/api/tasks/docu-review', { slug }),
  getTask: (id: string, since = 0) => get<TaskRecord>(`/api/tasks/${enc(id)}?since=${since}`),
  cancelTask: (id: string) => post<{ ok: boolean }>(`/api/tasks/${enc(id)}/cancel`),

  // Trends & Events
  getTrends: () => get<TrendsResponse>('/api/trends'),
  refreshTrends: (payload?: { tier?: string; track?: string; region?: string }) => post<TrendsResponse>('/api/trends/refresh', payload),
  getEventHub: (refresh = false) => get<EventHubResponse>(refresh ? '/api/events/hub?refresh=1' : '/api/events/hub'),
  getEventStory: (publicId: string, refresh = false) =>
    get<{ story: AihotStoryDetail; analysis: EventAnalysis; warning?: string }>(`/api/events/story/${enc(publicId)}${refresh ? '?refresh=1' : ''}`),
  analyzeEvent: (payload: Record<string, unknown>) => post<{ analysis: EventAnalysis }>('/api/events/analyze', payload),

  // Douyin CLI
  getDouyinAuthStatus: () =>
    get<{ installed: boolean; cliPath: string | null; ok?: boolean; loggedIn: boolean; canPublish?: boolean; credentialStatus: string; openId?: string; expiresAt?: string; missingScopes?: string[]; reauthorizationRequired?: boolean; error?: string }>('/api/douyin/auth/status'),
  beginDouyinLogin: (force = false) =>
    post<{ ok: boolean; status: string; hasQr: boolean; qrUrl: string | null; expiresAt: string; verificationUrl: string; retryAfterSeconds: number; error?: string }>('/api/douyin/auth/login-begin', { force }),
  completeDouyinLogin: () => post<{ ok: boolean; status: string; loggedIn: boolean; error?: string }>('/api/douyin/auth/login-complete'),
  logoutDouyin: () => post<{ ok: boolean; error?: string }>('/api/douyin/auth/logout'),
  uploadDouyinCover: (slug: string, file: File) =>
    upload<{ ok: boolean; coverName: string; coverUrl: string }>(`/api/episodes/${enc(slug)}/douyin-cover?${new URLSearchParams({ filename: file.name })}`, file, '上传封面失败'),
  publishDouyinCli: (slug: string, payload: Record<string, unknown>) =>
    post<{ ok: boolean; task: TaskRecord }>(`/api/episodes/${enc(slug)}/douyin-publish`, payload),
  listDouyinSchedules: (slug?: string) =>
    get<{
      schedules: Array<{
        id: string;
        slug: string;
        scheduledAt: string;
        scheduledTs: number;
        status: 'scheduled' | 'triggering' | 'triggered' | 'failed' | 'cancelled';
        createdAt: string;
        taskId?: string;
        error?: string;
        payload: {
          text: string;
          useCover: boolean;
          coverName?: string;
          coverTsp?: number | null;
          privateStatus: 0 | 1 | 2;
          comment?: string;
          autoArchive?: boolean;
        };
      }>;
    }>(slug ? `/api/douyin/schedules?slug=${enc(slug)}` : '/api/douyin/schedules'),
  scheduleDouyinCli: (slug: string, payload: Record<string, unknown>) =>
    post<{ ok: boolean; schedule: Record<string, unknown> }>(`/api/episodes/${enc(slug)}/douyin-schedule`, payload),
  cancelDouyinSchedule: (jobId: string) => post<{ ok: boolean }>(`/api/douyin/schedules/${enc(jobId)}/cancel`),

  // WeChat MP Articles
  getArticle: (slug: string) => get<ArticleDetailResponse>(`/api/articles/${enc(slug)}`),
  createArticle: (payload: Record<string, unknown>) => post<{ ok: boolean; slug: string; summary: ArticleSummary }>('/api/articles', payload),
  saveArticle: (slug: string, payload: { article?: Record<string, unknown>; markdown?: string; sources?: string }) =>
    put<{ ok: boolean; summary: ArticleSummary; article: Record<string, unknown>; formattedHtml: string }>(`/api/articles/${enc(slug)}`, payload),
  validateArticleDraft: (slug: string, payload: { article?: Record<string, unknown>; markdown?: string }) =>
    post<{ validation: ValidationResult; stats?: Record<string, unknown> }>(`/api/articles/${enc(slug)}/validate`, payload),
  saveArticleMeta: (slug: string, patch: Partial<ArticleMeta>) =>
    put<{ ok: boolean; meta: ArticleMeta }>(`/api/articles/${enc(slug)}/meta`, patch),
  uploadArticleImage: (slug: string, file: File) =>
    upload<{ ok: boolean; relPath: string; summary: ArticleSummary; url?: string; name?: string; markdownSnippet?: string }>(
      `/api/articles/${enc(slug)}/upload?${new URLSearchParams({ filename: file.name })}`, file, '上传图片失败'
    ),
  buildArticle: (slug: string, alsoCover = false) => post<{ ok: boolean; task: TaskRecord }>(`/api/articles/${enc(slug)}/build`, { alsoCover }),
  renderArticleCover: (slug: string) => post<{ ok: boolean; task: TaskRecord }>(`/api/articles/${enc(slug)}/cover`),
  pushArticleDraft: (slug: string, opts?: { dryRun?: boolean; force?: boolean }) =>
    post<{ ok: boolean; task: TaskRecord }>(`/api/articles/${enc(slug)}/push`, opts),
  getToutiaoBundle: (slug: string) =>
    get<{ bundle: ToutiaoPublishBundle | null; toutiao: ArticleToutiaoMeta; toutiaoLock: ToutiaoLockInfo }>(`/api/articles/${enc(slug)}/toutiao`),
  exportToutiaoBundle: (slug: string) =>
    post<{ ok: boolean; bundle: ToutiaoPublishBundle; meta: ArticleMeta; summary?: ArticleSummary | null }>(`/api/articles/${enc(slug)}/toutiao/export`),
  openToutiaoFolder: (slug: string) => post<{ ok: boolean; path: string }>(`/api/articles/${enc(slug)}/toutiao/open-folder`),
  // Standalone Toutiao Platform (toutiao_articles/ -> out/toutiao/)
  listToutiao: () => get<{ items: any[] }>('/api/toutiao'),
  getToutiaoArticle: (slug: string) =>
    get<{ summary: any; article: Record<string, any>; markdown: string; sources: string; bundle: ToutiaoPublishBundle | null }>(`/api/toutiao/${enc(slug)}`),
  createToutiaoArticle: (payload: { slug: string; title: string; digest?: string; track?: string; tier?: string }) =>
    post<{ ok: boolean; slug: string; summary: any }>('/api/toutiao', payload),
  saveToutiaoArticle: (slug: string, payload: { article?: Record<string, unknown>; markdown?: string; sources?: string }) =>
    put<{ ok: boolean; summary: any }>(`/api/toutiao/${enc(slug)}`, payload),
  saveToutiaoMeta: (slug: string, patch: Record<string, unknown>) =>
    put<{ ok: boolean; meta: any; summary?: any }>(`/api/toutiao/${enc(slug)}/meta`, patch),
  exportToutiaoStandalone: (slug: string) =>
    post<{ ok: boolean; bundle: ToutiaoPublishBundle; meta: any; summary?: any }>(`/api/toutiao/${enc(slug)}/export`),
  uploadToutiaoImage: (slug: string, file: File) =>
    upload<{ ok: boolean; name: string; relPath: string; summary: any }>(
      `/api/toutiao/${enc(slug)}/upload?${new URLSearchParams({ filename: file.name })}`, file, '上传图片失败'
    ),
  openToutiaoStandaloneFolder: (slug: string) =>
    post<{ ok: boolean; path: string }>(`/api/toutiao/${enc(slug)}/open-folder`),
  getToutiaoBrowserStatus: () =>
    get<{ hasProfile: boolean; profileDir: string }>('/api/toutiao/browser-status'),
  fillToutiaoDraft: (
    slug: string,
    opts?: { claimExclusive?: boolean; loginOnly?: boolean }
  ) =>
    post<{ ok: boolean; pid: number; logPath: string; message: string }>(
      `/api/toutiao/${enc(slug)}/fill-draft`,
      opts || {}
    ),
  openArticleFolder: (slug: string) => post<{ ok: boolean; path: string }>(`/api/articles/${enc(slug)}/open-folder`),
  deriveEpisodeFromArticle: (slug: string, targetSlug?: string) =>
    post<{ ok: boolean; task: TaskRecord }>(`/api/articles/${enc(slug)}/derive-episode`, { targetSlug: targetSlug || '' }),
  deriveArticleFromEpisode: (slug: string, targetSlug?: string) =>
    post<{ ok: boolean; task: TaskRecord }>(`/api/episodes/${enc(slug)}/derive-article`, { targetSlug: targetSlug || '' }),

  // Reference Videos (Douyin & WeChat Channels Download + Frame-by-Frame Breakdown)
  listReferences: () => get<{ references: ReferenceSummary[]; cookie: DouyinRefCookieStatus; wxStatus?: WxDownloaderStatus }>('/api/references'),
  getWxDownloaderStatus: () => get<WxDownloaderStatus>('/api/references/wx/status'),
  startWxDownloaderLogin: () => post<{ ok: boolean; task: TaskRecord }>('/api/references/wx/login'),
  getReference: (refId: string) => get<ReferenceDetailResponse>(`/api/references/${enc(refId)}`),
  downloadDouyinReference: (payload: { input: string; sceneThreshold?: number; sampleFps?: number }) =>
    post<{ ok: boolean; task: TaskRecord }>('/api/references/download', payload),
  uploadLocalReference: (file: File, opts?: { sceneThreshold?: number; sampleFps?: number }) => {
    const p = new URLSearchParams({ filename: file.name });
    if (opts?.sceneThreshold) p.set('sceneThreshold', String(opts.sceneThreshold));
    if (opts?.sampleFps) p.set('sampleFps', String(opts.sampleFps));
    return upload<{ ok: boolean; id: string; task: TaskRecord }>(`/api/references/upload?${p}`, file, '上传视频失败');
  },
  reanalyzeReference: (refId: string, payload?: { sceneThreshold?: number; sampleFps?: number }) =>
    post<{ ok: boolean; task: TaskRecord }>(`/api/references/${enc(refId)}/analyze`, payload),
  saveReferenceBreakdown: (refId: string, payload: Partial<ReferenceBreakdown>) =>
    put<{ ok: boolean; breakdown: ReferenceBreakdown }>(`/api/references/${enc(refId)}/breakdown`, payload),
  openReferenceFolder: (refId: string) => post<{ ok: boolean; path: string }>(`/api/references/${enc(refId)}/open-folder`),
  deleteReference: (refId: string) => req<{ ok: boolean }>(`/api/references/${enc(refId)}`, { method: 'DELETE' }),
  getRefCookieStatus: (verify = false) =>
    get<DouyinRefCookieStatus>(verify ? '/api/references/cookie/status?verify=1' : '/api/references/cookie/status'),
  saveRefCookie: (payload: { cookie: string; userAgent?: string }) =>
    put<{ ok: boolean; cookie: DouyinRefCookieStatus }>('/api/references/cookie', payload),
  importLegacyRefCookie: () => post<{ ok: boolean; cookie: DouyinRefCookieStatus }>('/api/references/cookie/import-legacy'),
  startRefCookieLogin: (timeoutSec = 180) =>
    post<{ ok: boolean; task: TaskRecord }>('/api/references/cookie/login', { timeoutSec }),

  // Multi-Platform Data Dashboard
  getDashboard: (platform = 'all') => get<DashboardResponse>(`/api/dashboard?platform=${enc(platform)}`),
  syncDashboard: (platforms?: string[]) =>
    post<{ ok: boolean; date: string; updatedAt: string; syncResults: Record<string, any>; itemCount: number }>(
      '/api/dashboard/sync',
      platforms ? { platforms } : {}
    ),
  ingestDashboard: (platform: string, items: Array<Record<string, unknown>>, date?: string) =>
    post<{ ok: boolean; platform: string; ingestedCount: number; snapshotDate: string }>(
      '/api/dashboard/ingest',
      { platform, items, date }
    ),
  registerDashboardPlatform: (payload: { id: string; name: string; shortName?: string; kind?: string; color?: string; description?: string }) =>
    post<{ ok: boolean; platform: DashboardPlatformCard }>('/api/dashboard/platforms', payload),
  deleteDashboardPlatform: (platformId: string) =>
    req<{ ok: boolean }>(`/api/dashboard/platforms/${enc(platformId)}`, { method: 'DELETE' }),
  updateDashboardItem: (platformId: string, itemId: string, patch: Record<string, unknown>) =>
    put<{ ok: boolean; platform: string; ingestedCount: number; snapshotDate: string }>(
      `/api/dashboard/items/${enc(platformId)}/${enc(itemId)}`,
      patch
    ),
  dismissDashboardRecommendation: (payload: { platform: string; kind?: string; slug?: string; title?: string }) =>
    post<{ ok: boolean; dismissedTotal: number }>('/api/dashboard/recommendations/dismiss', payload),
  restoreDashboardRecommendations: (platform?: string) =>
    post<{ ok: boolean; restoredCount: number }>('/api/dashboard/recommendations/restore', platform ? { platform } : {}),
  postTomorrowPlanAction: (payload: {
    platform: string;
    contentId: string;
    action: 'adopt' | 'defer' | 'expedite' | 'replace' | 'unconfirm';
    plannedDate?: string;
    title?: string;
    slug?: string;
    assetType?: string;
    reason?: string;
    actor?: string;
  }) =>
    post<{ ok: boolean; result: Record<string, unknown> }>('/api/dashboard/tomorrow-plan/action', payload),

  // Growth OS 2.0 (Stage 3 Read-Only API)
  getGrowthOverview: (platform = 'all') =>
    get<GrowthOverviewResponse>(`/api/growth/overview?platform=${enc(platform)}`),
  getGrowthDecisions: (platform = 'all', limit = 20, verify = true) =>
    get<{ decisions: GrowthDecisionSummary[]; total: number }>(
      `/api/growth/decisions?platform=${enc(platform)}&limit=${limit}&verify=${verify ? '1' : '0'}`
    ),
  getGrowthSnapshot: (sha256: string) =>
    get<GrowthSnapshotDetailResponse>(`/api/growth/snapshots/${enc(sha256)}`),
  getGrowthBaselines: (platform = 'all', limit = 100) =>
    get<{ baselines: GrowthBaselineRow[]; total: number }>(
      `/api/growth/baselines?platform=${enc(platform)}&limit=${limit}`
    ),
  getGrowthSignals: (platform = 'all', limit = 50) =>
    get<{ signals: GrowthSignalItem[]; opportunities: GrowthOpportunityItem[]; signal_total: number; opportunity_total: number }>(
      `/api/growth/signals?platform=${enc(platform)}&limit=${limit}`
    ),
  getGrowthTracksExperiments: (platform = 'all') =>
    get<{
      tracks: GrowthTrackStateItem[];
      experiments: GrowthExperimentItem[];
      lifecycle_ready?: boolean;
      metric_policy?: GrowthExperimentMetricPolicy;
    }>(`/api/growth/tracks-experiments?platform=${enc(platform)}`),
  getGrowthCalibration: () =>
    get<GrowthCalibrationResponse>('/api/growth/calibration'),

  // Growth OS 2.0 Controlled Write Actions (Stage 4)
  syncGrowthState: (asOfDate?: string) =>
    post<{ ok: boolean; as_of_date: string; migration: Record<string, number>; baselines: Record<string, number>; x_scan: any[] }>(
      '/api/growth/actions/sync',
      asOfDate ? { as_of_date: asOfDate } : {}
    ),
  generateGrowthDecisions: (payload?: { decision_date?: string; platforms?: string[] }) =>
    post<{ ok: boolean; decision_date: string; generated_count: number; decisions: any[] }>(
      '/api/growth/actions/generate-decisions',
      payload || {}
    ),
  updateGrowthDecisionStatus: (decisionId: string, status: 'proposed' | 'approved' | 'rejected' | 'executed') =>
    put<{ ok: boolean; decision: GrowthDecisionSummary }>(
      `/api/growth/decisions/${enc(decisionId)}/status`,
      { status }
    ),
  promoteGrowthOpportunity: (payload: {
    signal_ids: string[];
    title: string;
    target_platform?: string | null;
    angle_summary?: string;
    demand_score?: number;
    competition_score?: number;
  }) =>
    post<{ ok: boolean; opportunity: GrowthOpportunityItem }>(
      '/api/growth/opportunities/promote',
      payload
    ),
  updateGrowthOpportunityStatus: (opportunityId: string, status: 'candidate' | 'approved' | 'rejected' | 'expired') =>
    put<{ ok: boolean; opportunity: GrowthOpportunityItem }>(
      `/api/growth/opportunities/${enc(opportunityId)}/status`,
      { status }
    ),
  createGrowthExperiment: (payload: {
    name: string;
    platform: string;
    variable_name: string;
    primary_metric?: string;
    hypothesis?: string;
    control_desc?: string;
    treatment_desc?: string;
    min_sample_per_arm?: number;
    status?: 'draft' | 'running';
    actor?: string;
  }) =>
    post<{ ok: boolean; experiment: GrowthExperimentItem }>(
      '/api/growth/experiments',
      payload
    ),

  // S1.3.2 / S1.3.3 Experiment Lifecycle & Playbook API
  getGrowthExperimentMetricPolicy: () =>
    get<GrowthExperimentMetricPolicy>('/api/growth/experiments/metric-policy'),
  getGrowthExperimentPlaybook: (platform = 'all', adoptionStatus?: string) =>
    get<GrowthExperimentPlaybookResponse>(
      `/api/growth/experiments/playbook?platform=${enc(platform)}${adoptionStatus ? `&adoption_status=${enc(adoptionStatus)}` : ''}`
    ),
  autoBindGrowthExperimentSnapshots: (payload?: {
    obs_window?: 't_24h' | 't_72h' | 't_7d';
    platform?: string;
    actor?: string;
  }) =>
    post<{
      ok: boolean;
      lifecycle_ready: boolean;
      obs_window: string;
      bound_count: number;
      skipped_count: number;
      bound_items: Array<{
        experiment_id: string;
        platform: string;
        assignment_id: number;
        pub_id: string;
        arm: string;
        obs_snapshot_id: number;
        obs_window: string;
      }>;
      ready_to_evaluate: Array<{
        experiment_id: string;
        name: string;
        platform: string;
        variable_name: string;
        primary_metric: string;
        obs_window: string;
        control_valid_n: number;
        treatment_valid_n: number;
        min_sample_per_arm: number;
      }>;
    }>('/api/growth/experiments/auto-bind', payload || {}),
  getGrowthExperimentDetail: (experimentId: string) =>
    get<GrowthExperimentDetailResponse>(`/api/growth/experiments/${enc(experimentId)}`),
  transitionGrowthExperiment: (
    experimentId: string,
    payload: {
      action: 'start' | 'complete' | 'stop' | 'invalidate';
      actor?: string;
      stop_reason?: string;
    }
  ) =>
    post<{ ok: boolean; experiment: GrowthExperimentItem }>(
      `/api/growth/experiments/${enc(experimentId)}/transition`,
      payload
    ),
  assignGrowthExperimentSample: (
    experimentId: string,
    payload: {
      arm: 'control' | 'treatment';
      pub_id?: string;
      content_id?: string;
      platform?: string;
      obs_snapshot_id?: number | null;
      expected_obs_window?: string;
      assignment_status?: string;
      notes?: string;
      actor?: string;
    }
  ) =>
    post<{ ok: boolean; assignment: GrowthExperimentAssignmentItem }>(
      `/api/growth/experiments/${enc(experimentId)}/samples`,
      payload
    ),
  excludeGrowthExperimentSample: (
    experimentId: string,
    assignmentId: number,
    payload: { exclusion_reason: string; actor?: string }
  ) =>
    post<{ ok: boolean; assignment: GrowthExperimentAssignmentItem }>(
      `/api/growth/experiments/${enc(experimentId)}/samples/${assignmentId}/exclude`,
      payload
    ),
  evaluateGrowthExperiment: (
    experimentId: string,
    payload: {
      obs_window: string;
      is_interim?: boolean;
      win_ratio?: number;
      actor?: string;
      caller_metadata?: Record<string, unknown>;
    }
  ) =>
    post<{ ok: boolean; evaluation: GrowthExperimentEvaluationItem }>(
      `/api/growth/experiments/${enc(experimentId)}/evaluate`,
      payload
    ),
  createGrowthExperimentConclusion: (
    experimentId: string,
    payload: {
      evaluation_id: string;
      verdict: 'treatment_wins' | 'control_wins' | 'inconclusive' | 'invalid';
      confidence_level: 'low' | 'medium' | 'high';
      summary: string;
      recommended_action: string;
      actor?: string;
    }
  ) =>
    post<{ ok: boolean; conclusion: GrowthExperimentConclusionItem }>(
      `/api/growth/experiments/${enc(experimentId)}/conclusions`,
      payload
    ),
  updateGrowthConclusionAdoption: (
    conclusionId: string,
    payload: {
      action: 'review' | 'apply' | 'supersede';
      decision?: 'approved' | 'rejected';
      actor: string;
    }
  ) =>
    post<{ ok: boolean; conclusion: GrowthExperimentConclusionItem }>(
      `/api/growth/conclusions/${enc(conclusionId)}/adoption`,
      payload
    ),

  // S1.4.1 Video Production MVP
  getVideoTasks: () => get<VideoTasksListResponse>('/api/video-tasks'),
  createVideoTask: (payload: {
    slug: string;
    title: string;
    engine_type?: string;
    target_platform?: string;
    source_type?: string;
    source_ref_id?: string;
    source_article_slug?: string;
  }) => post<{ ok: boolean; task: VideoProductionTaskItem }>('/api/video-tasks', payload),
  getVideoTaskDetail: (taskId: string) => get<VideoTaskDetailResponse>(`/api/video-tasks/${enc(taskId)}`),
  runVideoTask: (taskId: string, sync = false) =>
    post<{ ok: boolean; accepted?: boolean; task_id: string }>(`/api/video-tasks/${enc(taskId)}/run`, { sync }),
  qcVideoTask: (taskId: string) => post<{ ok: boolean; run_id: string; delivery_dir: string }>(`/api/video-tasks/${enc(taskId)}/qc`),
  updateVideoTaskQuality: (taskId: string, payload: { status: VideoContentQualityStatus; notes?: string }) =>
    put<{ ok: boolean; task: VideoProductionTaskItem }>(`/api/video-tasks/${enc(taskId)}/quality`, payload),
  updateVideoTaskPublishing: (taskId: string, payload: { status: VideoPublishingStatus }) =>
    put<{ ok: boolean; task: VideoProductionTaskItem }>(`/api/video-tasks/${enc(taskId)}/publishing`, payload),

  // Inspiration Hub (S1.4.4 前端接入)
  getInspirationOverview: () => get<InspirationOverview>('/api/inspiration/overview'),
  getInspirationAssets: (params?: {
    ingest_status?: string;
    review_status?: string;
    file_type?: string;
    primary_category?: string;
    present?: boolean;
    q?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.ingest_status) qs.set('ingest_status', params.ingest_status);
    if (params?.review_status) qs.set('review_status', params.review_status);
    if (params?.file_type) qs.set('file_type', params.file_type);
    if (params?.primary_category) qs.set('primary_category', params.primary_category);
    if (params?.present !== undefined) qs.set('present', params.present ? '1' : '0');
    if (params?.q) qs.set('q', params.q);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const q = qs.toString();
    return get<InspirationAssetsResponse>(`/api/inspiration/assets${q ? `?${q}` : ''}`);
  },
  getInspirationAssetDetail: (assetId: string) =>
    get<InspirationAssetDetail>(`/api/inspiration/assets/${enc(assetId)}`),
  getInspirationAssetAnalysis: (assetId: string) =>
    get<InspirationAnalysis>(`/api/inspiration/assets/${enc(assetId)}/analysis`),
  getInspirationPromptPack: (params?: { limit?: number; includeAnalyzed?: boolean }) => {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.includeAnalyzed) qs.set('include_analyzed', '1');
    const q = qs.toString();
    return get<InspirationPromptPack>(`/api/inspiration/prompt-pack${q ? `?${q}` : ''}`);
  },
  importInspirationAnalyses: (payload: unknown) =>
    post<InspirationImportResult>('/api/inspiration/analysis/import', payload),
  getInspirationScanRuns: (limit = 20) =>
    get<{ initialized: boolean; items: Array<Record<string, unknown>> }>(`/api/inspiration/scan-runs?limit=${limit}`),
  scanInspirationInbox: (opts?: { dryRun?: boolean; debounceSec?: number }) =>
    post<InspirationScanResult>('/api/inspiration/scan', opts || {}),
  analyzeInspirationAsset: (assetId: string, opts?: { provider?: string; forceRerun?: boolean }) =>
    post<{ ok: boolean; result: Record<string, unknown> }>(
      `/api/inspiration/assets/${enc(assetId)}/analyze`,
      opts || {}
    ),
  inspirationAssetRawUrl: (assetId: string) => `/api/inspiration/assets/${enc(assetId)}/raw`,

  // Inspiration Hub (S1.4.5 候选选题管理)
  getInspirationTopics: (params?: { review_status?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params?.review_status) qs.set('review_status', params.review_status);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const q = qs.toString();
    return get<InspirationTopicsResponse>(`/api/inspiration/topics${q ? `?${q}` : ''}`);
  },
  generateInspirationTopics: () => post<InspirationTopicGenerateResult>('/api/inspiration/topics/generate'),
  getInspirationTopic: (topicId: string) => get<InspirationTopicDetail>(`/api/inspiration/topics/${enc(topicId)}`),
  updateInspirationTopic: (topicId: string, patch: Record<string, unknown>) =>
    put<InspirationTopicUpdateResult>(`/api/inspiration/topics/${enc(topicId)}`, patch),
  reviewInspirationTopic: (topicId: string, status: 'pending_review' | 'adopted' | 'rejected', reviewer?: string) =>
    post<InspirationTopicReviewResult>(`/api/inspiration/topics/${enc(topicId)}/review`, { status, reviewer }),
  promoteTopicToVideoTask: (topicId: string, engineType = 'cinematic_v3') =>
    post<InspirationTopicPromoteResult>(`/api/inspiration/topics/${enc(topicId)}/create-video-task`, { engine_type: engineType }),

  // EventHub Topic Evaluations (V2 六维选题评估)
  getEvaluations: (params?: {
    status?: string;
    source_type?: string;
    target_platform?: string;
    account_positioning?: string;
    q?: string;
    sort_by?: string;
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set('status', params.status);
    if (params?.source_type) qs.set('source_type', params.source_type);
    if (params?.target_platform) qs.set('target_platform', params.target_platform);
    if (params?.account_positioning) qs.set('account_positioning', params.account_positioning);
    if (params?.q) qs.set('q', params.q);
    if (params?.sort_by) qs.set('sort_by', params.sort_by);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    if (params?.offset !== undefined) qs.set('offset', String(params.offset));
    const q = qs.toString();
    return get<TopicEvaluationsResponse>(`/api/evaluations${q ? `?${q}` : ''}`);
  },
  createEvaluation: (payload: {
    title: string;
    source_type?: 'event_hub' | 'manual' | 'legacy_ideas_md' | 'inspiration_topic';
    source_id?: string;
    summary?: string;
    source_platform?: string;
    source_url?: string;
    heat_text?: string;
    account_positioning?: string;
    content_track?: string;
    target_platform?: string;
    recommended_angles?: string[];
  }) => post<{ ok: boolean; created: boolean; evaluation: TopicEvaluationItem }>('/api/evaluations', payload),
  getEvaluationDetail: (evaluationId: string) =>
    get<TopicEvaluationDetailResponse>(`/api/evaluations/${enc(evaluationId)}`),
  reevaluateTopic: (evaluationId: string, payload?: {
    account_positioning?: string;
    content_track?: string;
    target_platform?: string;
    reset_human?: boolean;
  }) => post<{ ok: boolean; evaluation: TopicEvaluationItem }>(`/api/evaluations/${enc(evaluationId)}/reevaluate`, payload || {}),
  adjustEvaluation: (evaluationId: string, payload: {
    dimensions?: Record<string, { status: 'known' | 'unknown'; score: number | null; evidence?: string }>;
    reviewer_note?: string;
    account_positioning?: string;
    content_track?: string;
    target_platform?: string;
    recommended_angles?: string[];
  }) => post<{ ok: boolean; evaluation: TopicEvaluationItem }>(`/api/evaluations/${enc(evaluationId)}/adjust`, payload),
  updateEvaluationStatus: (evaluationId: string, status: string, note?: string) =>
    post<{ ok: boolean; evaluation: TopicEvaluationItem }>(`/api/evaluations/${enc(evaluationId)}/status`, { status, note }),
  promoteEvaluationToTopic: (evaluationId: string) =>
    post<{ ok: boolean; created: boolean; evaluation: TopicEvaluationItem; topic: Record<string, unknown> }>(`/api/evaluations/${enc(evaluationId)}/promote`, {}),
  getEvaluationPromptPack: (params?: { ids?: string[]; status?: string; limit?: number }) => {
    const qs = new URLSearchParams();
    if (params?.ids?.length) qs.set('ids', params.ids.join(','));
    if (params?.status) qs.set('status', params.status);
    if (params?.limit !== undefined) qs.set('limit', String(params.limit));
    const q = qs.toString();
    return get<TopicEvaluationPromptPack>(`/api/evaluations/prompt-pack${q ? `?${q}` : ''}`);
  },
  importEvaluationAnalyses: (payload: unknown) =>
    post<TopicEvaluationImportResult>('/api/evaluations/import', payload),
};
