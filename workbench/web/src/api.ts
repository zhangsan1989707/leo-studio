import type {
  EpisodeDetailResponse,
  EpisodeMeta,
  EpisodeSummary,
  OverviewResponse,
  PublishCopy,
  TaskRecord,
  TrendsResponse,
  ValidationResult,
} from './types';

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers || {}),
    },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `请求失败 (${res.status})`);
  }
  return data as T;
}

export const api = {
  getOverview: () => requestJson<OverviewResponse>('/api/overview'),

  getEpisode: (slug: string) =>
    requestJson<EpisodeDetailResponse>(`/api/episodes/${encodeURIComponent(slug)}`),

  createEpisode: (payload: {
    slug: string;
    title: string;
    shortTitle?: string;
    topic?: string;
    contentTrack?: string;
    contentFormat?: string;
  }) =>
    requestJson<{ ok: boolean; slug: string; summary: EpisodeSummary }>('/api/episodes', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  importY2dFromUrl: (payload: { slug: string; url: string; title?: string }) =>
    requestJson<{ ok: boolean; slug: string; task: TaskRecord }>('/api/y2d/import', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  createIdea: (payload: {
    slug: string;
    title: string;
    priority?: string;
    mainType?: string;
    topic?: string;
    numbers?: string;
    logic?: string;
  }) =>
    requestJson<{ ok: boolean }>('/api/ideas', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  saveScript: (slug: string, script: Record<string, any>) =>
    requestJson<{ ok: boolean; summary: EpisodeSummary; script: Record<string, any> }>(
      `/api/episodes/${encodeURIComponent(slug)}/script`,
      {
        method: 'PUT',
        body: JSON.stringify({ script }),
      }
    ),

  validateDraft: (slug: string, script: Record<string, any>) =>
    requestJson<{ validation: ValidationResult; totalChars: number; estDurationSec: number }>(
      `/api/episodes/${encodeURIComponent(slug)}/validate`,
      {
        method: 'POST',
        body: JSON.stringify({ script }),
      }
    ),

  saveMeta: (slug: string, patch: Partial<EpisodeMeta>) =>
    requestJson<{ ok: boolean; meta: EpisodeMeta }>(
      `/api/episodes/${encodeURIComponent(slug)}/meta`,
      {
        method: 'PUT',
        body: JSON.stringify(patch),
      }
    ),

  uploadAsset: async (
    slug: string,
    file: File,
    opts: { sceneId?: string; kind?: 'video' | 'media'; targetRel?: string }
  ) => {
    const params = new URLSearchParams({
      filename: file.name,
      kind: opts.kind || 'video',
    });
    if (opts.sceneId) params.set('sceneId', opts.sceneId);
    if (opts.targetRel) params.set('targetRel', opts.targetRel);
    const res = await fetch(`/api/episodes/${encodeURIComponent(slug)}/upload?${params.toString()}`, {
      method: 'POST',
      body: file,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `上传失败 (${res.status})`);
    return data as {
      ok: boolean;
      relPath: string;
      updatedScript: boolean;
      assets: EpisodeSummary['assets'];
      script: Record<string, any>;
    };
  },

  rebuildPublishInfo: (slug: string) =>
    requestJson<{ ok: boolean; publishInfoText: string; publishCopy?: PublishCopy; outDirName: string }>(
      `/api/episodes/${encodeURIComponent(slug)}/publish-info`,
      { method: 'POST', body: '{}' }
    ),

  organizeOut: () =>
    requestJson<{ ok: boolean; moved: { from: string; to: string }[]; skipped: string[]; movedCount: number }>(
      '/api/workspace/organize',
      { method: 'POST', body: '{}' }
    ),

  openFolder: (slug: string) =>
    requestJson<{ ok: boolean; path: string }>(
      `/api/episodes/${encodeURIComponent(slug)}/open-folder`,
      { method: 'POST', body: '{}' }
    ),

  markPublished: (slug: string, payload?: { platform?: 'douyin' | 'wechat' | 'all'; moveDir?: boolean }) =>
    requestJson<{ ok: boolean; movedTo: string | null; summary: EpisodeSummary }>(
      `/api/episodes/${encodeURIComponent(slug)}/publish`,
      { method: 'POST', body: JSON.stringify(payload || {}) }
    ),

  unpublish: (slug: string) =>
    requestJson<{ ok: boolean; movedTo: string | null; summary: EpisodeSummary }>(
      `/api/episodes/${encodeURIComponent(slug)}/unpublish`,
      { method: 'POST', body: '{}' }
    ),

  archiveEpisode: (slug: string) =>
    requestJson<{ ok: boolean; movedTo: string | null; summary: EpisodeSummary }>(
      `/api/episodes/${encodeURIComponent(slug)}/archive`,
      { method: 'POST', body: '{}' }
    ),

  startCoverRender: (slug: string) =>
    requestJson<{ ok: boolean; task: TaskRecord }>('/api/tasks/cover', {
      method: 'POST',
      body: JSON.stringify({ slug }),
    }),

  startRender: (payload: {
    slug: string;
    forceTts?: boolean;
    bgm?: string;
    theme?: string;
  }) =>
    requestJson<{ ok: boolean; task: TaskRecord }>('/api/tasks/render', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  startSwapBgm: (payload: {
    slug: string;
    bgm: string;
    volume: number;
    syncScript?: boolean;
  }) =>
    requestJson<{ ok: boolean; task: TaskRecord }>('/api/tasks/swap-bgm', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  startBatchRender: (payload?: { slugs?: string[]; force?: boolean; forceTts?: boolean }) =>
    requestJson<{ ok: boolean; task: TaskRecord }>('/api/tasks/batch-render', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),

  startStudio: () =>
    requestJson<{ ok: boolean; task: TaskRecord; url: string }>('/api/tasks/studio', {
      method: 'POST',
      body: '{}',
    }),

  getTask: (id: string, since = 0) =>
    requestJson<TaskRecord>(`/api/tasks/${encodeURIComponent(id)}?since=${since}`),

  cancelTask: (id: string) =>
    requestJson<{ ok: boolean }>(`/api/tasks/${encodeURIComponent(id)}/cancel`, {
      method: 'POST',
      body: '{}',
    }),

  getTrends: () => requestJson<TrendsResponse>('/api/trends'),

  refreshTrends: (payload?: { tier?: string; track?: string; region?: string }) =>
    requestJson<TrendsResponse>('/api/trends/refresh', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),

  fetchGithubAssets: (slug: string, repoUrl: string) =>
    requestJson<{ ok: boolean; task: TaskRecord }>(
      `/api/episodes/${encodeURIComponent(slug)}/fetch-github-assets`,
      {
        method: 'POST',
        body: JSON.stringify({ repoUrl }),
      }
    ),

  batchImportMetrics: (
    platform: 'douyin' | 'wechat',
    rows: Array<{
      slug: string;
      views?: number | null;
      completionRate?: number | null;
      fiveSecRate?: number | null;
      twoSecBounce?: number | null;
      likes?: number | null;
      shares?: number | null;
      comments?: number | null;
    }>
  ) =>
    requestJson<{ ok: boolean; updatedCount: number; updatedSlugs: string[] }>('/api/metrics/batch', {
      method: 'POST',
      body: JSON.stringify({ platform, rows }),
    }),

  startY2dClip: (payload: {
    slug: string;
    start: number;
    end: number;
    line1: string;
    line2: string;
    tag?: string;
    cta?: string;
  }) =>
    requestJson<{ ok: boolean; task: TaskRecord }>('/api/tasks/y2d-clip', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  cleanY2dTemp: (slug: string) =>
    requestJson<{ ok: boolean; task: TaskRecord }>(
      `/api/episodes/${encodeURIComponent(slug)}/clean-temp`,
      { method: 'POST', body: '{}' }
    ),

  getDouyinAuthStatus: () =>
    requestJson<{
      installed: boolean;
      cliPath: string | null;
      ok?: boolean;
      loggedIn: boolean;
      canPublish?: boolean;
      credentialStatus: string;
      openId?: string;
      expiresAt?: string;
      missingScopes?: string[];
      reauthorizationRequired?: boolean;
      error?: string;
    }>('/api/douyin/auth/status'),

  beginDouyinLogin: (force = false) =>
    requestJson<{
      ok: boolean;
      status: string;
      hasQr: boolean;
      qrUrl: string | null;
      expiresAt: string;
      verificationUrl: string;
      retryAfterSeconds: number;
      error?: string;
    }>('/api/douyin/auth/login-begin', {
      method: 'POST',
      body: JSON.stringify({ force }),
    }),

  completeDouyinLogin: () =>
    requestJson<{
      ok: boolean;
      status: string;
      loggedIn: boolean;
      error?: string;
    }>('/api/douyin/auth/login-complete', {
      method: 'POST',
      body: '{}',
    }),

  logoutDouyin: () =>
    requestJson<{ ok: boolean; error?: string }>('/api/douyin/auth/logout', {
      method: 'POST',
      body: '{}',
    }),

  publishDouyinCli: (
    slug: string,
    payload: {
      text: string;
      useCover: boolean;
      privateStatus: 0 | 1 | 2;
      comment?: string;
      autoArchive?: boolean;
      dryRun?: boolean;
    }
  ) =>
    requestJson<{ ok: boolean; task: TaskRecord }>(
      `/api/episodes/${encodeURIComponent(slug)}/douyin-publish`,
      {
        method: 'POST',
        body: JSON.stringify(payload),
      }
    ),
};
