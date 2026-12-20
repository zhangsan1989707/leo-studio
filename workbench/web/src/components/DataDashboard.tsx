import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { useStore } from '../store';
import type {
  DashboardAppliedPlaybookRule,
  DashboardItem,
  DashboardResponse,
  DashboardTodayItem,
  DashboardTomorrowCandidate,
  S15HotOpportunityItem,
  S15LayerPublishItem,
  S15ReserveItem,
} from '../types';
import { CategoryBarChart, DailyTrendChart, PerformanceScatterChart, formatCompact } from './DashboardCharts';
import { DashboardIngestModal } from './DashboardIngestModal';
import { GradeBadge } from './GradeBadge';

export type DashboardSubView = 'control' | 'works' | 'categories' | 'data' | 'detail';
type SubView = DashboardSubView;
type DetailTab = 'overview' | 'traffic' | 'content' | 'audience';
type SortKey = 'followersPer1kViews' | 'views' | 'followersGain' | 'weightedScore' | 'likes' | 'collects' | 'comments' | 'shares' | 'completionRate' | 'publishedAt';

interface Props {
  subView?: DashboardSubView;
  onSubViewChange?: (view: DashboardSubView) => void;
  onOpenEpisode: (slug: string, tab?: 'script' | 'publish' | 'metrics') => void;
  onOpenArticle: (slug: string, tab?: 'edit' | 'publish') => void;
  onOpenToutiao?: (slug?: string) => void;
  onOpenGrowthExperiments?: (experimentId?: string) => void;
  onCreateEpisodeFromTopic: (prefill: { slug?: string; title?: string; topic?: string; contentTrack?: string }) => void;
  onToast: (msg: string) => void;
}

function readinessBadgeClass(readiness: string): string {
  if (readiness === 'scheduled') return 'badge-accent';
  if (readiness === 'ready') return 'badge-ok';
  if (readiness === 'needs_render' || readiness === 'needs_build') return 'badge-warn';
  return 'badge-neutral';
}

function readinessToneClass(readiness: string): string {
  if (readiness === 'scheduled') return 'is-accent';
  if (readiness === 'ready') return 'is-ok';
  if (readiness === 'needs_render' || readiness === 'needs_build') return 'is-warn';
  return '';
}

function extractTimeHHMM(raw?: string): string {
  if (!raw) return '';
  const m = raw.match(/\b(\d{2}:\d{2})\b/);
  if (m) return m[1];
  return raw.slice(11, 16) || raw;
}

function formatRelativeDateLabel(itemDateRaw?: string, todayBjt?: string): string {
  const d = (itemDateRaw || '').trim().slice(0, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(d)) return '最新一条';
  if (todayBjt && /^\d{4}-\d{2}-\d{2}$/.test(todayBjt)) {
    const [ty, tm, td] = todayBjt.split('-').map(Number);
    const [iy, im, id] = d.split('-').map(Number);
    const diffDays = Math.round((Date.UTC(ty, tm - 1, td) - Date.UTC(iy, im - 1, id)) / 86400000);
    if (diffDays === 0) return '今天';
    if (diffDays === 1) return '昨天';
    if (diffDays === 2) return '前天';
  }
  return d.slice(5);
}

function statusToneClass(tone?: string): string {
  if (tone === 'danger') return 'tone-danger';
  if (tone === 'done') return 'tone-done';
  if (tone === 'warn') return 'tone-warn';
  if (tone === 'hold') return 'tone-hold';
  return 'tone-todo';
}

interface ActionTaskItem {
  key: string;
  source: 'today_draft' | 'candidate';
  platformId: string;
  platformName: string;
  platformColor: string;
  slotLabel: string;
  timeWindow: string;
  title: string;
  category: string;
  categoryColor: string;
  coverUrl: string | null;
  readiness: string;
  readinessLabel: string;
  summaryText: string;
  tip?: string;
  candidate?: DashboardTomorrowCandidate;
  todayItem?: DashboardTodayItem;
  backups?: DashboardTomorrowCandidate[];
  dismissedCount?: number;
  warning?: string;
  appliedRules?: DashboardAppliedPlaybookRule[];
}

function fmtDelta(n: number | null | undefined, suffix = ''): string {
  if (n == null) return '';
  const sign = n > 0 ? '+' : '';
  return `${sign}${formatCompact(n)}${suffix}`;
}

function syncStatusBadge(status: string): { text: string; cls: string } {
  switch (status) {
    case 'ok':
      return { text: '已同步', cls: 'badge-ok' };
    case 'local_only':
      return { text: '仅本地数据', cls: 'badge-warn' };
    case 'limited':
      return { text: '部分受限', cls: 'badge-warn' };
    case 'auth_required':
      return { text: '需重新授权', cls: 'badge-err' };
    case 'not_installed':
    case 'not_configured':
      return { text: '未配置', cls: 'badge-neutral' };
    case 'error':
    case 'network_error':
      return { text: '同步异常', cls: 'badge-err' };
    default:
      return { text: '仅本地数据', cls: 'badge-neutral' };
  }
}

export const DataDashboard: React.FC<Props> = ({
  subView: controlledSubView,
  onSubViewChange,
  onOpenEpisode,
  onOpenArticle,
  onOpenToutiao,
  onOpenGrowthExperiments,
  onCreateEpisodeFromTopic,
  onToast,
}) => {
  const [platform, setPlatform] = useState<string>('all');
  const [internalSubView, setInternalSubView] = useState<SubView>(controlledSubView || 'control');
  const subView = controlledSubView ?? internalSubView;
  const setSubView = useCallback(
    (next: SubView) => {
      setInternalSubView(next);
      onSubViewChange?.(next);
    },
    [onSubViewChange]
  );
  const [controlMode, setControlMode] = useState<'today' | 'review'>('today');
  const [worksMode, setWorksMode] = useState<'grid' | 'table'>('grid');
  const [catFilter, setCatFilter] = useState<string>('all');
  const [search, setSearch] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('followersPer1kViews');
  const [sortAsc, setSortAsc] = useState(false);

  const [dash, setDash] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [autoBinding, setAutoBinding] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const [selectedItemKey, setSelectedItemKey] = useState<string | null>(null);
  const [detailTab, setDetailTab] = useState<DetailTab>('overview');
  const [editOpen, setEditOpen] = useState(false);
  const [editForm, setEditForm] = useState<Record<string, string>>({});
  const [savingEdit, setSavingEdit] = useState(false);

  const [modalTab, setModalTab] = useState<'ingest' | 'add_platform' | 'api_guide' | null>(null);
  const [recBusyKey, setRecBusyKey] = useState<string | null>(null);
  const [confirmArchiveKey, setConfirmArchiveKey] = useState<string | null>(null);
  const [expandedBackups, setExpandedBackups] = useState<Record<string, boolean>>({});
  const [heroExpanded, setHeroExpanded] = useState(false);
  const [reviewDiagExpanded, setReviewDiagExpanded] = useState(false);
  const [latestByPlatform, setLatestByPlatform] = useState<Record<string, DashboardItem>>({});
  const [generatingTomorrow, setGeneratingTomorrow] = useState(false);
  const [planActionBusy, setPlanActionBusy] = useState<string | null>(null);

  const episodeRefreshSignal = useStore((s) => s.episodeRefreshSignal);

  const loadDashboard = useCallback(async (targetPlatform = platform) => {
    try {
      const res = await api.getDashboard(targetPlatform);
      setDash(res);
      if (res.items && res.items.length > 0) {
        setLatestByPlatform((prev) => {
          const next: Record<string, DashboardItem> = targetPlatform === 'all' ? {} : { ...prev };
          for (const it of res.items) {
            const cur = next[it.platform];
            const itKey = it.publishedAt || it.publishedDate || '';
            const curKey = cur ? (cur.publishedAt || cur.publishedDate || '') : '';
            if (!cur || itKey.localeCompare(curKey) > 0) {
              next[it.platform] = it;
            }
          }
          return next;
        });
      }
      setErr(null);
    } catch (e: any) {
      setErr(e?.message || '加载数据看板失败');
    } finally {
      setLoading(false);
    }
  }, [platform]);

  useEffect(() => {
    loadDashboard(platform);
  }, [platform, episodeRefreshSignal, loadDashboard]);

  const handleSync = async (targetPlatforms?: string[]) => {
    setSyncing(true);
    try {
      const res = await api.syncDashboard(targetPlatforms);
      const okCount = Object.values(res.syncResults || {}).filter((x: any) => x?.status === 'ok').length;
      onToast(`✅ 同步完成（快照 ${res.date} · ${okCount} 个通道正常，共 ${res.itemCount} 条作品）`);
      await loadDashboard(platform);
    } catch (e: any) {
      onToast(`❌ 同步失败：${e?.message || '未知错误'}`);
    } finally {
      setSyncing(false);
    }
  };

  const handleAutoBindSnapshots = async () => {
    setAutoBinding(true);
    try {
      const res = await api.autoBindGrowthExperimentSnapshots({
        obs_window: 't_72h',
        platform: platform === 'all' ? undefined : platform,
        actor: 'dashboard',
      });
      const readyCnt = res.ready_to_evaluate?.length || 0;
      onToast(
        `🔄 已回填 ${res.bound_count} 条实验观测快照（${res.obs_window}）${readyCnt > 0 ? ` · ${readyCnt} 项实验已达标可正式评估` : ''}`
      );
      await loadDashboard(platform);
    } catch (e: any) {
      onToast(`❌ 回填实验快照失败：${e?.message || '未知错误'}`);
    } finally {
      setAutoBinding(false);
    }
  };

  const platformMap = useMemo(() => {
    const m: Record<string, { name: string; shortName: string; color: string; kind: string }> = {};
    for (const p of dash?.platforms || []) {
      m[p.id] = { name: p.name, shortName: p.shortName, color: p.color, kind: p.kind };
    }
    return m;
  }, [dash]);

  const allItems = dash?.items || [];

  const selectedItem: DashboardItem | null = useMemo(() => {
    if (!selectedItemKey) return null;
    return allItems.find((x) => `${x.platform}:${x.id}` === selectedItemKey) || null;
  }, [allItems, selectedItemKey]);

  const openDetail = (item: DashboardItem) => {
    setSelectedItemKey(`${item.platform}:${item.id}`);
    setDetailTab('overview');
    setEditOpen(false);
    setEditForm({
      views: item.views != null ? String(item.views) : '',
      followersGain: item.followersGain != null ? String(item.followersGain) : '',
      likes: item.likes != null ? String(item.likes) : '',
      collects: item.collects != null ? String(item.collects) : '',
      comments: item.comments != null ? String(item.comments) : '',
      shares: item.shares != null ? String(item.shares) : '',
      completionRate: item.completionRate != null ? String(item.completionRate) : '',
      fiveSecRate: item.fiveSecRate != null ? String(item.fiveSecRate) : '',
      twoSecBounce: item.twoSecBounce != null ? String(item.twoSecBounce) : '',
      coverCtr: item.coverCtr != null ? String(item.coverCtr) : '',
      revenueYuan: item.revenueYuan != null ? String(item.revenueYuan) : '',
      rpm: item.rpm != null ? String(item.rpm) : '',
      category: item.category || '其他',
      notes: item.notes || '',
    });
    setSubView('detail');
  };

  const handleSaveItemEdit = async () => {
    if (!selectedItem) return;
    setSavingEdit(true);
    try {
      const patch: Record<string, unknown> = {
        title: selectedItem.title,
        category: editForm.category || selectedItem.category,
        notes: editForm.notes ?? '',
      };
      for (const k of ['views', 'followersGain', 'likes', 'collects', 'comments', 'shares', 'completionRate', 'fiveSecRate', 'twoSecBounce', 'coverCtr', 'revenueYuan', 'rpm']) {
        const raw = (editForm[k] || '').trim();
        if (raw !== '' && !Number.isNaN(Number(raw))) {
          patch[k] = Number(raw);
        }
      }
      await api.updateDashboardItem(selectedItem.platform, selectedItem.id, patch);
      onToast('✅ 已更新单条作品数据并刷新今日快照');
      setEditOpen(false);
      await loadDashboard(platform);
    } catch (e: any) {
      onToast(`❌ 更新失败：${e?.message}`);
    } finally {
      setSavingEdit(false);
    }
  };

  const filteredItems = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = allItems.filter((it) => {
      if (catFilter !== 'all' && it.category !== catFilter) return false;
      if (q && !it.title.toLowerCase().includes(q) && !it.slug.toLowerCase().includes(q) && !it.category.toLowerCase().includes(q)) {
        return false;
      }
      return true;
    });
    list.sort((a, b) => {
      const dir = sortAsc ? 1 : -1;
      if (sortKey === 'publishedAt') {
        return dir * String(a.publishedAt || '').localeCompare(String(b.publishedAt || ''));
      }
      const va = (a[sortKey] as number | null) ?? -1e12;
      const vb = (b[sortKey] as number | null) ?? -1e12;
      if (va !== vb) return dir * (va - vb);
      return ((b.weightedScore ?? -1) - (a.weightedScore ?? -1));
    });
    return list;
  }, [allItems, catFilter, search, sortKey, sortAsc]);

  const toggleSort = (k: SortKey) => {
    if (sortKey === k) setSortAsc((v) => !v);
    else {
      setSortKey(k);
      setSortAsc(false);
    }
  };

  const sortedTodayItems = useMemo(() => {
    const items = dash?.todayPublished?.items || [];
    const scoped = platform === 'all' ? items : items.filter((ti) => ti.platform === platform);
    return [...scoped].sort((a, b) => extractTimeHHMM(b.publishedAt).localeCompare(extractTimeHHMM(a.publishedAt)));
  }, [dash?.todayPublished?.items, platform]);

  const platformQuotaCards = useMemo(() => {
    const plats = dash?.platforms || [];
    const summaryMap = new Map((dash?.todayPublished?.platformSummary || []).map((s) => [s.platform, s]));
    const todayBjt = dash?.todayPublished?.dateBjt;
    const todayPubByPlat = new Map<string, DashboardTodayItem>();
    for (const ti of dash?.todayPublished?.items || []) {
      if (ti.status !== 'published') continue;
      const prev = todayPubByPlat.get(ti.platform);
      if (!prev || String(ti.publishedAt || '').localeCompare(String(prev.publishedAt || '')) > 0) {
        todayPubByPlat.set(ti.platform, ti);
      }
    }
    return plats.map((p) => {
      const sum = summaryMap.get(p.id);
      const cachedItem = latestByPlatform[p.id];
      const todayItem = todayPubByPlat.get(p.id);
      const useToday =
        Boolean(todayItem) &&
        (!cachedItem ||
          String(todayItem!.publishedAt || '').localeCompare(String(cachedItem.publishedAt || cachedItem.publishedDate || '')) >= 0);
      const latestTitle = useToday ? todayItem!.title : cachedItem?.title || '';
      const latestDateRaw = useToday
        ? todayItem!.publishedAt || todayBjt || ''
        : cachedItem?.publishedDate || cachedItem?.publishedAt || '';
      const latestViews = useToday ? todayItem!.views : cachedItem?.views ?? null;
      const latestLikes = useToday ? todayItem!.likes : cachedItem?.likes ?? null;
      const latestInteractions = useToday ? todayItem!.interactions : cachedItem?.interactions ?? null;
      const hasLatest = Boolean(latestTitle);
      const latestDateLabel = hasLatest ? formatRelativeDateLabel(latestDateRaw, todayBjt) : '';
      const viewsLabel = p.kind === 'article' ? '阅读' : '播放';
      const viewsText = latestViews != null ? formatCompact(latestViews) : '暂无数据';
      const likesText = latestLikes != null ? formatCompact(latestLikes) : '暂无数据';
      const interactionsText = latestInteractions != null ? formatCompact(latestInteractions) : '暂无数据';
      return {
        id: p.id,
        shortName: p.shortName || p.name,
        name: p.name,
        color: p.color,
        hasLatest,
        latestDateLabel,
        latestTitle,
        viewsLabel,
        viewsText,
        likesText,
        interactionsText,
        status: sum?.status || 'hold_zero',
        statusTone: sum?.statusTone || 'hold',
        statusLabel: sum?.statusLabel || '暂缓发布 · 建议 0',
        statusExplanation: sum?.statusExplanation || sum?.rationaleSummary || '',
        pct: sum?.progressPct ?? 0,
        barColor: sum?.statusTone === 'danger' ? 'var(--red)' : p.color,
        footText: sum?.quotaFootText || p.description || p.sync.message,
      };
    });
  }, [dash?.platforms, dash?.todayPublished?.platformSummary, dash?.todayPublished?.items, dash?.todayPublished?.dateBjt, latestByPlatform]);

  const actionQueues = useMemo(() => {
    const todayTasks: ActionTaskItem[] = [];
    const tomorrowTasks: ActionTaskItem[] = [];
    const holdZeroPlatforms: Array<{
      platformId: string;
      platformName: string;
      platformColor: string;
      recommendedCount: number;
      pendingReadyCount: number;
      hardMax: number;
      decisionAction: string;
      decisionStatus: string;
      rationaleSummary: string;
    }> = [];
    const seenToday = new Set<string>();
    const playbookByPlat = new Map<string, DashboardAppliedPlaybookRule[]>();
    for (const tp of dash?.tomorrowPlan?.platforms || []) {
      if (tp.appliedPlaybookRules && tp.appliedPlaybookRules.length > 0) {
        playbookByPlat.set(tp.platform, tp.appliedPlaybookRules);
      }
    }

    // 1. Surface today's draft_pushed / scheduled items at top of 今日待办发布
    for (const ti of sortedTodayItems) {
      if (ti.status === 'draft_pushed' || ti.status === 'scheduled') {
        const dedupKey = `${ti.platform}:${ti.slug || ti.title}`;
        seenToday.add(dedupKey);
        const hhmm = extractTimeHHMM(ti.publishedAt);
        todayTasks.push({
          key: `draft:${ti.platform}:${ti.id}`,
          source: 'today_draft',
          platformId: ti.platform,
          platformName: ti.platformName,
          platformColor: ti.platformColor,
          slotLabel: ti.status === 'draft_pushed' ? '今日草稿箱·待群发' : '今日定时·待确认',
          timeWindow: hhmm ? `${hhmm} 已推送` : '今日待发布',
          title: ti.title,
          category: ti.category,
          categoryColor: ti.categoryColor,
          coverUrl: ti.coverUrl,
          readiness: 'scheduled',
          readinessLabel: ti.statusLabel || '待群发',
          summaryText: ti.category
            ? `${ti.category} · 今日已推入草稿箱，核对排版后即可直接群发`
            : '今日已推入草稿箱，核对排版后即可直接群发',
          todayItem: ti,
          appliedRules: playbookByPlat.get(ti.platform),
        });
      }
    }

    // 2. Partition tomorrowPlan platforms into 今日待办发布 vs 零发观望(hold_zero/global_capped) vs 明日预排
    const plans = (dash?.tomorrowPlan?.platforms || []).filter(
      (tp) => platform === 'all' || tp.platform === platform
    );
    for (const tp of plans) {
      const recCnt = tp.recommendedCount ?? tp.dailyQuota ?? 0;
      const isHoldZero =
        tp.targetDay === 'hold_zero' ||
        tp.decisionAction === 'hold_zero' ||
        tp.decisionAction === 'global_capped' ||
        recCnt === 0;
      if (isHoldZero) {
        holdZeroPlatforms.push({
          platformId: tp.platform,
          platformName: tp.name,
          platformColor: tp.color,
          recommendedCount: 0,
          pendingReadyCount: tp.pendingReadyCount ?? 0,
          hardMax: tp.hardMax ?? 1,
          decisionAction: tp.decisionAction || 'hold_zero',
          decisionStatus: tp.decisionStatus || 'proposed',
          rationaleSummary: tp.rationaleSummary || tp.strategyHint || '当前无达标内容机会，保持零发观望（hold_zero）。',
        });
        continue;
      }

      const isToday = tp.targetDay === 'today';
      const targetBucket = isToday ? todayTasks : tomorrowTasks;
      let attachedExtras = false;

      if (tp.slots && tp.slots.length > 0) {
        const pendingSlots = tp.slots.filter((s) => !s.done && s.candidate);
        for (const slot of pendingSlots) {
          const c = slot.candidate!;
          const dedupKey = `${tp.platform}:${c.slug || c.title}`;
          if (isToday && seenToday.has(dedupKey)) continue;
          if (isToday) seenToday.add(dedupKey);
          targetBucket.push({
            key: `slot:${tp.platform}:${slot.slotId}:${c.slug || c.title}`,
            source: 'candidate',
            platformId: tp.platform,
            platformName: tp.name,
            platformColor: tp.color,
            slotLabel: slot.slotLabel,
            timeWindow: slot.timeWindow || tp.recommendedWindow,
            title: c.title,
            category: c.category,
            categoryColor: c.categoryColor,
            coverUrl: c.coverUrl,
            readiness: c.readiness,
            readinessLabel: c.readinessLabel,
            summaryText: c.reasons?.[0] || tp.rationaleSummary || tp.strategyHint,
            tip: c.tip,
            candidate: c,
            backups: !attachedExtras ? tp.backups : undefined,
            dismissedCount: !attachedExtras ? tp.dismissedCount : undefined,
            warning: !attachedExtras ? tp.warning : undefined,
            appliedRules: tp.appliedPlaybookRules && tp.appliedPlaybookRules.length > 0 ? tp.appliedPlaybookRules : undefined,
          });
          attachedExtras = true;
        }
      } else if (tp.primary) {
        const c = tp.primary;
        const dedupKey = `${tp.platform}:${c.slug || c.title}`;
        if (!(isToday && seenToday.has(dedupKey))) {
          if (isToday) seenToday.add(dedupKey);
          targetBucket.push({
            key: `primary:${tp.platform}:${c.slug || c.title}`,
            source: 'candidate',
            platformId: tp.platform,
            platformName: tp.name,
            platformColor: tp.color,
            slotLabel: tp.primaryBadge || (isToday ? '今日首推' : '明日预排'),
            timeWindow: tp.recommendedWindow,
            title: c.title,
            category: c.category,
            categoryColor: c.categoryColor,
            coverUrl: c.coverUrl,
            readiness: c.readiness,
            readinessLabel: c.readinessLabel,
            summaryText: c.reasons?.[0] || tp.rationaleSummary || tp.strategyHint,
            tip: c.tip,
            candidate: c,
            backups: tp.backups,
            dismissedCount: tp.dismissedCount,
            warning: tp.warning,
            appliedRules: tp.appliedPlaybookRules && tp.appliedPlaybookRules.length > 0 ? tp.appliedPlaybookRules : undefined,
          });
        }
      }
    }

    return { todayTasks, tomorrowTasks, holdZeroPlatforms };
  }, [dash?.tomorrowPlan?.platforms, sortedTodayItems, platform]);

  if (loading && !dash) {
    return <div className="card p-48 text-center text-muted">正在加载多平台数据看板...</div>;
  }

  if (err && !dash) {
    return (
      <div className="card border-red p-24">
        <h3 className="mt-0 text-red">数据看板加载失败</h3>
        <p>{err}</p>
        <button className="btn btn-primary" onClick={() => loadDashboard(platform)}>重试</button>
      </div>
    );
  }

  if (!dash) return null;

  const kpis = dash.kpis;
  const activePlatObj = dash.platforms.find((p) => p.id === platform);

  const handleCandidateAction = (c: DashboardTomorrowCandidate, platformId: string) => {
    if (c.actionType === 'open_episode_publish' && c.slug) {
      onOpenEpisode(c.slug, 'publish');
    } else if (c.actionType === 'open_episode_script' && c.slug) {
      onOpenEpisode(c.slug, 'script');
    } else if (c.actionType === 'open_article_publish' && c.slug) {
      onOpenArticle(c.slug, 'publish');
    } else if (c.actionType === 'open_article_edit' && c.slug) {
      onOpenArticle(c.slug, 'edit');
    } else if (c.actionType === 'open_toutiao') {
      onOpenToutiao?.(c.slug || undefined);
    } else {
      onCreateEpisodeFromTopic({
        slug: c.slug || undefined,
        title: c.title,
        topic: c.reasons?.[0] || '',
        contentTrack: platformId === 'douyin' ? 'ai_tools' : 'extreme_science',
      });
    }
  };

  const candidateKey = (platformId: string, c: DashboardTomorrowCandidate) => `${platformId}:${c.kind}:${c.slug || c.title}`;

  const handleDismissCandidate = async (c: DashboardTomorrowCandidate, platformId: string) => {
    const key = candidateKey(platformId, c);
    setRecBusyKey(key);
    setConfirmArchiveKey(null);
    try {
      await api.dismissDashboardRecommendation({
        platform: platformId,
        kind: c.kind,
        slug: c.slug || '',
        title: c.title || '',
      });
      onToast(`⏭️ 已跳过「${c.title.slice(0, 18)}」，已自动换下一条`);
      await loadDashboard(platform);
    } catch (e: any) {
      onToast(`❌ 跳过失败：${e?.message || '未知错误'}`);
    } finally {
      setRecBusyKey(null);
    }
  };

  const handleArchiveCandidate = async (c: DashboardTomorrowCandidate, platformId: string) => {
    if (!c.slug) return;
    const key = candidateKey(platformId, c);
    setRecBusyKey(key);
    setConfirmArchiveKey(null);
    try {
      if (c.kind === 'article') {
        await api.saveArticleMeta(c.slug, { status: 'archived' });
        onToast(`📦 已归档文章「${c.title.slice(0, 18)}」`);
      } else {
        await api.archiveEpisode(c.slug);
        onToast(`📦 已归档视频「${c.title.slice(0, 18)}」至 out/归档/`);
      }
      await loadDashboard(platform);
    } catch (e: any) {
      onToast(`❌ 归档失败：${e?.message || '未知错误'}`);
    } finally {
      setRecBusyKey(null);
    }
  };

  const handleRestoreDismissed = async (platformId: string) => {
    setRecBusyKey(`restore:${platformId}`);
    try {
      const res = await api.restoreDashboardRecommendations(platformId);
      onToast(`↩️ 已恢复 ${res.restoredCount} 条跳过的推荐`);
      await loadDashboard(platform);
    } catch (e: any) {
      onToast(`❌ 恢复失败：${e?.message || '未知错误'}`);
    } finally {
      setRecBusyKey(null);
    }
  };

  const handleGenerateTomorrowDecisions = async () => {
    const targetDate = dash.tomorrowPlan?.tomorrowDateBjt || dash.tomorrowPlan?.dateBjt;
    if (!targetDate) return;
    setGeneratingTomorrow(true);
    try {
      const res = await api.generateGrowthDecisions({ decision_date: targetDate });
      onToast(`✅ 已为 ${res.decision_date} 生成 ${res.generated_count} 个平台的明日决策`);
      await loadDashboard(platform);
    } catch (e: any) {
      onToast(`❌ 生成明日决策失败：${e?.message || '未知错误'}`);
    } finally {
      setGeneratingTomorrow(false);
    }
  };

  const handleTomorrowPlanAction = async (
    item: { platform: string; contentId: string; title: string; slug?: string; kind?: string },
    action: 'adopt' | 'defer' | 'expedite' | 'replace' | 'unconfirm',
    reason?: string
  ) => {
    const plannedDate = dash.tomorrowPlan?.tomorrowDateBjt || dash.tomorrowPlan?.dateBjt;
    const key = `${item.platform}:${item.contentId}:${action}`;
    setPlanActionBusy(key);
    try {
      const assetType = item.kind === 'article' || item.kind === 'toutiao' ? 'article' : 'video';
      await api.postTomorrowPlanAction({
        platform: item.platform,
        contentId: item.contentId,
        action,
        plannedDate,
        title: item.title,
        slug: item.slug || '',
        assetType,
        reason,
        actor: 'user',
      });
      const labelMap: Record<string, string> = {
        adopt: '已人工确认明日发布',
        expedite: '已插队至明日发布计划',
        defer: '已暂缓明日发布',
        replace: '已替换为明日发布',
        unconfirm: '已取消人工确认',
      };
      onToast(`✅ ${labelMap[action] || '操作成功'}：${item.title.slice(0, 18)}`);
      await loadDashboard(platform);
    } catch (e: any) {
      onToast(`❌ 明日计划操作失败：${e?.message || '未知错误'}`);
    } finally {
      setPlanActionBusy(null);
    }
  };

  const handleOpenS15Item = (item: S15LayerPublishItem | S15ReserveItem) => {
    if (item.actionType === 'open_episode_publish' && item.slug) onOpenEpisode(item.slug, 'publish');
    else if (item.actionType === 'open_episode_script' && item.slug) onOpenEpisode(item.slug, 'script');
    else if (item.actionType === 'open_article_publish' && item.slug) onOpenArticle(item.slug, 'publish');
    else if (item.actionType === 'open_article_edit' && item.slug) onOpenArticle(item.slug, 'edit');
    else if (item.actionType === 'open_toutiao') onOpenToutiao?.(item.slug || undefined);
    else if (item.actionType === 'create_episode') {
      onCreateEpisodeFromTopic({ slug: item.slug || undefined, title: item.title, topic: item.reason });
    } else if (item.slug) {
      onToast(`📁 本地交付路径：${(item as S15LayerPublishItem).videoPath || `out/${item.slug}`}`);
    }
  };

  const s15StateBadgeClass = (st: string) => {
    if (st === 'ready') return 'badge-ok';
    if (st === 'needs_production') return 'badge-accent';
    if (st === 'stale' || st === 'needs_asset' || st === 'needs_review') return 'badge-warn';
    return 'badge-neutral';
  };

  const s15FreshnessBadgeClass = (st: string) => {
    if (st === 'fresh') return 'badge-ok';
    if (st === 'fermenting') return 'badge-accent';
    if (st === 'fading') return 'badge-warn';
    return 'badge-neutral';
  };

  const renderCandidateControls = (c: DashboardTomorrowCandidate, platformId: string, compact = false) => {
    const key = candidateKey(platformId, c);
    const busy = recBusyKey === key;
    const canArchive = (c.kind === 'episode' || c.kind === 'article') && Boolean(c.slug);
    if (confirmArchiveKey === key) {
      return (
        <div className="confirm-inline">
          <button
            className="btn btn-sm btn-danger-solid"
            disabled={busy}
            onClick={() => handleArchiveCandidate(c, platformId)}
          >
            确认归档
          </button>
          <button
            className="btn btn-sm btn-ghost"
            disabled={busy}
            onClick={() => setConfirmArchiveKey(null)}
          >
            取消
          </button>
        </div>
      );
    }
    return (
      <div className="flex items-center gap-4 nowrap">
        <button
          className={`btn btn-sm ${compact ? 'btn-ghost' : 'btn-primary'}`}
          disabled={busy}
          onClick={() => handleCandidateAction(c, platformId)}
        >
          {compact ? `${c.actionLabel} →` : c.actionLabel}
        </button>
        <button
          className="btn btn-sm btn-ghost"
          disabled={busy}
          onClick={() => handleDismissCandidate(c, platformId)}
          title="不想发这条？跳过并自动换下一条推荐"
        >
          {busy ? '...' : '换一条'}
        </button>
        {canArchive && (
          <details className="dash-more-menu">
            <summary className="dash-more-summary">更多</summary>
            <div className="dash-more-popover">
              <button
                type="button"
                className="dash-more-item danger"
                disabled={busy}
                onClick={() => setConfirmArchiveKey(key)}
              >
                归档此条
              </button>
            </div>
          </details>
        )}
      </div>
    );
  };

  const handleOpenTodayItem = (ti: DashboardTodayItem) => {
    const found = allItems.find(
      (x) => x.platform === ti.platform && (x.id === ti.id || (ti.slug && x.slug === ti.slug))
    );
    if (found) openDetail(found);
    else if (ti.linkType === 'episode' && ti.slug) onOpenEpisode(ti.slug, 'publish');
    else if (ti.linkType === 'article' && ti.slug) onOpenArticle(ti.slug, 'publish');
    else if (ti.linkType === 'toutiao') onOpenToutiao?.(ti.slug || undefined);
  };

  const handleOpenTodayDraftPublish = (ti: DashboardTodayItem) => {
    if (ti.linkType === 'article' && ti.slug) onOpenArticle(ti.slug, 'publish');
    else if (ti.linkType === 'episode' && ti.slug) onOpenEpisode(ti.slug, 'publish');
    else if (ti.linkType === 'toutiao') onOpenToutiao?.(ti.slug || undefined);
    else handleOpenTodayItem(ti);
  };

  return (
    <div className="dash-root">
      {/* Consolidated Single Top Bar (Scheme A: Linear Minimalist) */}
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">今日总控台</h1>
            <span className="dash-date-chip">
              {dash.todayPublished?.dateLabel ||
                (dash.latestSnapshotDate ? `最新快照 ${dash.latestSnapshotDate}` : '尚未生成快照')}
            </span>
          </div>

          <div className="dash-seg" role="tablist">
            <button
              type="button"
              className={`dash-seg-btn ${subView === 'control' && controlMode === 'today' ? 'active' : ''}`}
              onClick={() => {
                setSubView('control');
                setControlMode('today');
              }}
            >
              今日决策
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${subView === 'control' && controlMode === 'review' ? 'active' : ''}`}
              onClick={() => {
                setSubView('control');
                setControlMode('review');
              }}
            >
              数据复盘
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${subView === 'works' ? 'active' : ''}`}
              onClick={() => setSubView('works')}
            >
              作品 ({allItems.length})
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${subView === 'categories' ? 'active' : ''}`}
              onClick={() => setSubView('categories')}
            >
              分类 ({dash.categories.length})
            </button>
            <button
              type="button"
              className={`dash-seg-btn ${subView === 'data' ? 'active' : ''}`}
              onClick={() => setSubView('data')}
            >
              散点趋势
            </button>
            {selectedItem && (
              <button
                type="button"
                className={`dash-seg-btn ${subView === 'detail' ? 'active' : ''}`}
                onClick={() => setSubView('detail')}
              >
                详情 · {selectedItem.title.slice(0, 8)}
              </button>
            )}
          </div>
        </div>

        <div className="header-actions">
          {platform !== 'all' && (
            <button
              type="button"
              className="btn btn-sm btn-ghost"
              onClick={() => {
                setPlatform('all');
                setCatFilter('all');
              }}
            >
              ✕ 清除平台筛选
            </button>
          )}
          <button className="btn btn-sm btn-primary" disabled={syncing} onClick={() => handleSync()}>
            {syncing ? '⏳ 同步中...' : '🔄 一键同步'}
          </button>
          <button className="btn btn-sm" onClick={() => setModalTab('ingest')}>
            📥 导入快照
          </button>
          <button className="btn btn-sm btn-ghost" onClick={() => setModalTab('add_platform')}>
            + 平台
          </button>
        </div>
      </div>

      {/* 4-Platform Core Data + Quota Cards (first-screen overview, zero fabricated metrics) */}
      {subView !== 'detail' && platformQuotaCards.length > 0 && (
        <div className="dash-quota-grid">
          {platformQuotaCards.map((pq) => {
            const isActive = platform === pq.id;
            return (
              <button
                key={pq.id}
                type="button"
                className={`dash-quota-card ${isActive ? 'active' : ''}`}
                onClick={() => {
                  setPlatform(isActive ? 'all' : pq.id);
                  setCatFilter('all');
                }}
                title={
                  pq.statusExplanation
                    ? `${pq.statusExplanation}（点击${isActive ? '取消筛选' : `仅查看 ${pq.name}`}）`
                    : isActive
                    ? '点击取消筛选，查看全部平台'
                    : `仅查看 ${pq.name}`
                }
              >
                <div className="dash-quota-head">
                  <span className="dash-quota-name">
                    <span className="dash-color-dot" style={{ background: pq.color }} />
                    <span>{pq.shortName}</span>
                  </span>
                  <span className={`dash-quota-pill ${statusToneClass(pq.statusTone)}`}>
                    {pq.statusLabel}
                  </span>
                </div>
                <div className="dash-quota-latest" title={pq.latestTitle || '暂无已发布作品'}>
                  {pq.hasLatest ? (
                    <>
                      <span className="dash-quota-date-tag">{pq.latestDateLabel}</span>
                      <span className="dash-quota-latest-title">{pq.latestTitle}</span>
                    </>
                  ) : (
                    <span className="dash-quota-latest-title">暂无已发布作品</span>
                  )}
                </div>
                <div className="dash-quota-metrics">
                  <span>单条{pq.viewsLabel} <strong className="font-mono">{pq.viewsText}</strong></span>
                  <span>赞 <strong className="font-mono">{pq.likesText}</strong></span>
                  <span>互动 <strong className="font-mono">{pq.interactionsText}</strong></span>
                </div>
                <div className="dash-quota-bar">
                  <div
                    className="dash-quota-bar-fill"
                    style={{ width: `${pq.pct}%`, background: pq.barColor }}
                  />
                </div>
              </button>
            );
          })}
        </div>
      )}

      {/* Compact Today Growth Bar (default collapsed to keep first screen focused on today/tomorrow publish) */}
      {subView === 'control' && controlMode === 'today' && dash.todayPublished?.decisionHero && (() => {
        const hero = dash.todayPublished.decisionHero!;
        const pp = hero.publishProgress;
        const plannedSlots = pp.plannedSlots ?? pp.recommended;
        const achievedSlots = pp.achievedSlots ?? Math.min(pp.published, plannedSlots);
        const totalPublished = pp.totalPublished ?? pp.published;
        const overPublished = pp.overPublished ?? Math.max(0, totalPublished - achievedSlots);
        const draftNote = pp.draftScheduled > 0 ? ` · 草稿/定时待发 ${pp.draftScheduled}（不计入实发）` : '';
        let subText: string;
        if (overPublished > 0) {
          subText = `今日总实发 ${totalPublished} 条，其中超额发布 ${overPublished} 条${draftNote}`;
        } else if (plannedSlots === 0) {
          subText = pp.draftScheduled > 0
            ? `今日无计划槽位 · 草稿/定时待发 ${pp.draftScheduled}（不计入实发）`
            : `今日无计划槽位 · 总实发 ${totalPublished} 条`;
        } else if (pp.remaining > 0) {
          subText = `今日总实发 ${totalPublished} 条 · 剩余待实发 ${pp.remaining} 条${draftNote}`;
        } else {
          subText = `今日总实发 ${totalPublished} 条 · 计划槽位已达标${draftNote}`;
        }

        return (
          <section className="dash-hero-compact" aria-label="今日增长行动">
            <div className="dash-hero-compact-bar">
              <div className="flex items-center gap-8 flex-wrap min-w-0">
                <span className="badge badge-accent">Growth OS</span>
                <span className="text-sm fw-medium">
                  今日建议 <span className="font-mono">{hero.totalRecommendedCount}</span> 条
                </span>
                <span className="text-xs text-muted font-mono">
                  达标槽位 {achievedSlots}/{plannedSlots} · 生产就绪 {hero.productionProgress.completed}/{hero.productionProgress.total}
                </span>
                {(hero.readyToEvaluateCount || 0) > 0 && (
                  <span className="dash-quota-pill tone-warn">
                    🧪 待评估实验 {hero.readyToEvaluateCount} 项
                  </span>
                )}
                {(hero.appliedPlaybookCount || 0) > 0 && (
                  <span className="dash-quota-pill tone-done">
                    📚 生效规则 {hero.appliedPlaybookCount}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-6 nowrap">
                {(hero.readyToEvaluateExperiments?.length || 0) > 0 && (
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    onClick={() => onOpenGrowthExperiments?.(hero.readyToEvaluateExperiments![0].experimentId)}
                  >
                    去评估实验 →
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={() => setHeroExpanded((v) => !v)}
                >
                  {heroExpanded ? '收起决策详情 ▴' : '展开决策详情 ▾'}
                </button>
              </div>
            </div>

            {heroExpanded && (
              <div className="dash-hero-expanded">
                <div className="dash-hero-head">
                  <div className="dash-hero-badges">
                    <span className="dash-quota-pill tone-todo">{hero.recommendPlatformCount} 平台建议发布</span>
                    <span className="dash-quota-pill tone-hold">{hero.holdPlatformCount} 平台暂缓</span>
                    {hero.globalCappedCount > 0 && (
                      <span className="dash-quota-pill tone-warn">全局上限缩减 {hero.globalCappedCount} 条</span>
                    )}
                    {hero.overCapPlatformCount > 0 && (
                      <span className="dash-quota-pill tone-danger">⚠️ {hero.overCapPlatformCount} 平台超日上限</span>
                    )}
                    <button
                      type="button"
                      className="btn btn-sm btn-ghost"
                      disabled={autoBinding}
                      onClick={handleAutoBindSnapshots}
                      title="自动为运行中受控实验回填 t_72h 观测快照"
                    >
                      {autoBinding ? '回填中...' : '🔄 一键回填快照'}
                    </button>
                  </div>
                </div>

                <div className="dash-hero-grid">
                  <div className="dash-hero-metric">
                    <span className="dash-hero-metric-label">今日可执行建议</span>
                    <span className="dash-hero-metric-val font-mono">{hero.totalRecommendedCount} 条</span>
                    <span className="dash-hero-metric-sub">
                      {hero.globalCappedCount > 0
                        ? `全局上限 ${hero.globalDailyMax} 条（原建议 ${hero.rawRecommendedCount}）`
                        : `全局上限 ${hero.globalDailyMax} 条`}
                    </span>
                  </div>

                  <div className="dash-hero-metric">
                    <span className="dash-hero-metric-label">发布完成进度（达标槽位）</span>
                    <span className="dash-hero-metric-val font-mono">达标槽位 {achievedSlots} / {plannedSlots}</span>
                    <div className="dash-quota-bar">
                      <div className="dash-quota-bar-fill" style={{ width: `${pp.pct}%`, background: 'var(--green)' }} />
                    </div>
                    <span className="dash-hero-metric-sub" title={pp.label}>{subText}</span>
                  </div>

                  <div className="dash-hero-metric">
                    <span className="dash-hero-metric-label">生产任务进度（槽位就绪）</span>
                    <span className="dash-hero-metric-val font-mono">
                      {hero.productionProgress.completed} / {hero.productionProgress.total}
                    </span>
                    <div className="dash-quota-bar">
                      <div className="dash-quota-bar-fill" style={{ width: `${hero.productionProgress.pct}%`, background: 'var(--accent)' }} />
                    </div>
                    <span className="dash-hero-metric-sub" title={hero.productionProgress.label}>
                      {hero.productionProgress.total === 0
                        ? '今日无生产任务'
                        : hero.productionProgress.pending > 0
                        ? `待渲染/待排版 ${hero.productionProgress.pending} 条`
                        : '今日槽位内容已全部就绪'}
                    </span>
                  </div>

                  <div className="dash-hero-metric">
                    <span className="dash-hero-metric-label">达标增长机会</span>
                    {hero.opportunitiesDataStatus && hero.opportunitiesDataStatus !== 'ok' ? (
                      <>
                        <span className="dash-hero-metric-val font-mono text-red">数据源异常</span>
                        <span className="dash-hero-metric-sub text-red">
                          ⚠️ {hero.opportunitiesDataError || '无法读取增长机会表'}
                        </span>
                      </>
                    ) : (
                      <>
                        <span className="dash-hero-metric-val font-mono">{hero.qualifiedOpportunitiesCount} 个</span>
                        <span className="dash-hero-metric-sub" title={hero.topOpportunityTitles[0] || '当前暂无达标机会'}>
                          {hero.topOpportunityTitles[0] || '暂无达标机会（0 条）'}
                        </span>
                      </>
                    )}
                  </div>
                </div>

                <div className="dash-hero-rationale">{hero.systemSummary}</div>

                {(hero.readyToEvaluateExperiments?.length || 0) > 0 && (
                  <div className="flex-col gap-6 mt-10">
                    {hero.readyToEvaluateExperiments!.map((exp) => (
                      <div
                        key={exp.experimentId}
                        className="card-subtle px-10 py-8 flex items-center justify-between gap-8 flex-wrap"
                      >
                        <div className="flex items-center gap-8 flex-wrap min-w-0">
                          <span className="dash-quota-pill tone-warn">🧪 待评估实验</span>
                          <span className="dash-task-plat">
                            <span className="dash-color-dot" style={{ background: exp.platformColor }} />
                            {exp.platformName}
                          </span>
                          <span className="fw-medium text-sm">{exp.name}</span>
                          <span className="text-xs text-muted">{exp.variableName}</span>
                          <span className="text-xs font-mono text-soft">
                            对照 {exp.controlValidN} / 实验 {exp.treatmentValidN}（达标 ≥{exp.minSamplePerArm}）
                          </span>
                        </div>
                        <button
                          type="button"
                          className="btn btn-sm btn-primary"
                          onClick={() => onOpenGrowthExperiments?.(exp.experimentId)}
                        >
                          去评估 →
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}
          </section>
        );
      })()}

      {/* ==================== 1. 总控首页 ==================== */}
      {subView === 'control' && (
        <div className="flex-col gap-20">
          {/* Scheme A: 7:3 Asymmetric Workspace (Left: Today Tasks + Tomorrow Plan | Right: Chronological Timeline) */}
          {controlMode === 'today' && (dash.todayPublished || dash.tomorrowPlan) && (
            <div className="dash-linear-grid">
              {/* Left Primary Column */}
              <div className="flex-col gap-20 min-w-0">
                {/* 1. 今日待办发布 */}
                <div>
                  <div className="dash-section-head">
                    <div className="dash-section-title-row">
                      <h2 className="dash-section-title">今日待办发布</h2>
                      <span className="dash-count-pill">
                        {actionQueues.todayTasks.length} 条待执行
                      </span>
                      {dash.todayPublished?.decisionHero && (
                        <span className="dash-progress-mini">
                          {(() => {
                            const pp = dash.todayPublished.decisionHero.publishProgress;
                            const planned = pp.plannedSlots ?? pp.recommended;
                            const achieved = pp.achievedSlots ?? Math.min(pp.published, planned);
                            const over = pp.overPublished ?? Math.max(0, (pp.totalPublished ?? pp.published) - achieved);
                            return (
                              <span className="dash-count-pill dash-count-pill-muted" title={pp.label}>
                                达标槽位 {achieved}/{planned}
                                {over > 0 ? ` · 超额 +${over}` : ''}
                              </span>
                            );
                          })()}
                          <span className="dash-count-pill dash-count-pill-muted">
                            生产就绪 {dash.todayPublished.decisionHero.productionProgress.completed}/
                            {dash.todayPublished.decisionHero.productionProgress.total}
                          </span>
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-muted">
                      决策来源：Growth OS · 仅显示今日可执行发布与草稿箱待群发
                    </span>
                  </div>

                  {actionQueues.todayTasks.length === 0 ? (
                    <div className="card text-sm text-muted">
                      {actionQueues.holdZeroPlatforms.length > 0 && actionQueues.tomorrowTasks.length === 0
                        ? `⏸️ ${activePlatObj ? `${activePlatObj.shortName} ` : ''}今日 Growth OS 决策为零发观望（建议 0 条），不强行凑更；下方可查看各平台不发布原因。`
                        : `🎉 ${activePlatObj ? `${activePlatObj.shortName} ` : ''}今日建议发布任务已全部完成，可核对下方预排或前往「热点与观点」储备新选题。`}
                    </div>
                  ) : (
                    <div className="dash-task-list">
                      {actionQueues.todayTasks.map((item) => {
                        const cand = item.candidate;
                        const cKey = cand ? candidateKey(item.platformId, cand) : item.key;
                        const busy = recBusyKey === cKey;
                        const canArchive =
                          cand && (cand.kind === 'episode' || cand.kind === 'article') && Boolean(cand.slug);
                        const backupsOpen = Boolean(expandedBackups[item.key]);

                        return (
                          <div key={item.key} className="dash-task-card">
                            <div className="dash-task-main">
                              <div className="dash-task-thumb">
                                {item.coverUrl ? (
                                  <img src={item.coverUrl} alt={item.title} />
                                ) : (
                                  item.platformName
                                )}
                              </div>

                              <div className="dash-task-body">
                                <div className="dash-task-meta">
                                  <span className="dash-task-plat">
                                    <span
                                      className="dash-color-dot"
                                      style={{ background: item.platformColor }}
                                    />
                                    {item.platformName}
                                  </span>
                                  <span className="badge badge-accent">{item.slotLabel}</span>
                                  {item.timeWindow && (
                                    <span className="dash-task-window">{item.timeWindow}</span>
                                  )}
                                  {cand?.scoreCard && <GradeBadge scoreCard={cand.scoreCard} compact />}
                                  {item.category && (
                                    <span className="text-xs text-muted">{item.category}</span>
                                  )}
                                </div>

                                <div className="dash-task-title" title={item.title}>
                                  {item.title}
                                </div>

                                <div className="dash-task-sub">
                                  <span className={`dash-task-ready ${readinessToneClass(item.readiness)}`}>
                                    ● {item.readinessLabel}
                                  </span>
                                  <span className="truncate" title={item.summaryText}>
                                    {item.summaryText}
                                  </span>
                                </div>
                              </div>

                              <div className="dash-task-actions">
                                {item.source === 'today_draft' && item.todayItem ? (
                                  <button
                                    type="button"
                                    className="btn btn-sm btn-primary"
                                    onClick={() => handleOpenTodayDraftPublish(item.todayItem!)}
                                  >
                                    去推送/群发
                                  </button>
                                ) : cand ? (
                                  confirmArchiveKey === cKey ? (
                                    <div className="confirm-inline">
                                      <button
                                        type="button"
                                        className="btn btn-sm btn-danger-solid"
                                        disabled={busy}
                                        onClick={() => handleArchiveCandidate(cand, item.platformId)}
                                      >
                                        确认归档
                                      </button>
                                      <button
                                        type="button"
                                        className="btn btn-sm btn-ghost"
                                        disabled={busy}
                                        onClick={() => setConfirmArchiveKey(null)}
                                      >
                                        取消
                                      </button>
                                    </div>
                                  ) : (
                                    <div className="flex items-center gap-6 nowrap">
                                      <button
                                        type="button"
                                        className="btn btn-sm btn-primary"
                                        disabled={busy}
                                        onClick={() => handleCandidateAction(cand, item.platformId)}
                                      >
                                        {cand.actionLabel}
                                      </button>
                                      <button
                                        type="button"
                                        className="btn btn-sm btn-ghost"
                                        disabled={busy}
                                        onClick={() => handleDismissCandidate(cand, item.platformId)}
                                        title="不想发这条？跳过并自动换下一条推荐"
                                      >
                                        {busy ? '...' : '换一条'}
                                      </button>
                                      {(canArchive || (item.backups && item.backups.length > 0) || (item.dismissedCount || 0) > 0) && (
                                        <details className="dash-more-menu">
                                          <summary className="dash-more-summary">更多</summary>
                                          <div className="dash-more-popover">
                                            {item.backups && item.backups.length > 0 && (
                                              <button
                                                type="button"
                                                className="dash-more-item"
                                                onClick={() =>
                                                  setExpandedBackups((prev) => ({
                                                    ...prev,
                                                    [item.key]: !prev[item.key],
                                                  }))
                                                }
                                              >
                                                {backupsOpen ? '收起备选' : `查看备选 (${item.backups.length})`}
                                              </button>
                                            )}
                                            {(item.dismissedCount || 0) > 0 && (
                                              <button
                                                type="button"
                                                className="dash-more-item"
                                                disabled={recBusyKey === `restore:${item.platformId}`}
                                                onClick={() => handleRestoreDismissed(item.platformId)}
                                              >
                                                恢复跳过 ({item.dismissedCount})
                                              </button>
                                            )}
                                            {canArchive && (
                                              <button
                                                type="button"
                                                className="dash-more-item danger"
                                                disabled={busy}
                                                onClick={() => setConfirmArchiveKey(cKey)}
                                              >
                                                归档此条
                                              </button>
                                            )}
                                          </div>
                                        </details>
                                      )}
                                    </div>
                                  )
                                ) : null}
                              </div>
                            </div>

                            {item.appliedRules && item.appliedRules.length > 0 && (
                              <div className="card-subtle px-10 py-6 flex flex-wrap items-center gap-6 text-xs">
                                <span className="badge badge-ok">📚 实验规则</span>
                                {item.appliedRules.slice(0, 2).map((rule) => (
                                  <span
                                    key={rule.conclusionId}
                                    className="truncate"
                                    title={`${rule.experimentName}：${rule.recommendedAction || rule.summary}`}
                                  >
                                    <strong>{rule.variableName}</strong>
                                    {rule.recommendedAction ? ` · ${rule.recommendedAction}` : rule.summary ? ` · ${rule.summary}` : ''}
                                    {typeof rule.liftRatio === 'number' && (
                                      <span className="font-mono text-muted"> ({rule.liftRatio.toFixed(2)}×)</span>
                                    )}
                                  </span>
                                ))}
                              </div>
                            )}

                            {item.warning && (
                              <div className="alert-item alert-warn">{item.warning}</div>
                            )}

                            {backupsOpen && item.backups && item.backups.length > 0 && (
                              <div className="dash-rec-backup-list">
                                {item.backups.map((bk, idx) => (
                                  <div key={`${bk.slug}-${idx}`} className="dash-rec-backup-row">
                                    <div className="flex items-center gap-6 flex-1 min-w-0">
                                      <GradeBadge scoreCard={bk.scoreCard} compact />
                                      <span className={`badge ${readinessBadgeClass(bk.readiness)}`}>
                                        {bk.readinessLabel}
                                      </span>
                                      <span className="truncate" title={bk.title}>
                                        {bk.title}
                                      </span>
                                    </div>
                                    {renderCandidateControls(bk, item.platformId, true)}
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>

                {/* 1b. 今日零发观望平台（hold_zero 真实展示为 0，并解释原因与当前产能） */}
                {actionQueues.holdZeroPlatforms.length > 0 && (
                  <div>
                    <div className="dash-section-head">
                      <div className="dash-section-title-row">
                        <h2 className="dash-section-title">今日零发观望</h2>
                        <span className="dash-count-pill dash-count-pill-muted">
                          {actionQueues.holdZeroPlatforms.length} 个平台 · 建议 0 条
                        </span>
                      </div>
                      <span className="text-xs text-muted">
                        Growth OS 动态评估无达标机会或受产能约束，不强制催更
                      </span>
                    </div>
                    <div className="dash-tomorrow-compact-grid">
                      {actionQueues.holdZeroPlatforms.map((hz) => (
                        <div key={`hz:${hz.platformId}`} className="dash-tomorrow-compact-card">
                          <div className="flex-col gap-6">
                            <div className="dash-task-meta">
                              <span className="dash-task-plat">
                                <span
                                  className="dash-color-dot"
                                  style={{ background: hz.platformColor }}
                                />
                                {hz.platformName}
                              </span>
                              <span className="dash-quota-pill tone-hold">
                                {hz.decisionAction === 'global_capped' ? '全局受限 · 暂缓' : '暂缓发布 · 建议 0'}
                              </span>
                              <span className="text-xs text-muted ml-auto">
                                可发库存 {hz.pendingReadyCount} · 日上限 {hz.hardMax}
                              </span>
                            </div>
                            <div className="text-xs text-muted lh-normal" title={hz.rationaleSummary}>
                              {hz.rationaleSummary}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* 2. S1.5 明日预排（三层结构：明天建议发布 / 热点机会 / 内容储备） */}
                {dash.tomorrowPlan && (() => {
                  const tp = dash.tomorrowPlan!;
                  const layers = tp.layers;
                  const audit = tp.inventoryAuditSummary;
                  const recList = (layers?.recommendedPublish || []).filter(
                    (x) => platform === 'all' || x.platform === platform
                  );
                  const hotList = (layers?.hotOpportunities || []).filter(
                    (x) => platform === 'all' || (x.targetPlatforms || []).includes(platform)
                  );
                  const reserveList = (layers?.contentReserve || []).filter(
                    (x) => platform === 'all' || x.platform === platform
                  );
                  const missingCount = tp.tomorrowDecisionMissingCount ?? 0;

                  return (
                    <div className="flex-col gap-16">
                      <div className="dash-section-head">
                        <div className="dash-section-title-row flex-wrap">
                          <h2 className="dash-section-title">明日预排</h2>
                          <span className="dash-count-pill dash-count-pill-muted">
                            {tp.tomorrowDateBjt || tp.dateBjt}
                          </span>
                          <span
                            className={`badge ${missingCount > 0 ? 'badge-warn' : 'badge-ok'}`}
                            title="明日与今日决策严格按日期隔离，绝不静默沿用昨日决策"
                          >
                            {tp.tomorrowDecisionStatusLabel || (missingCount > 0 ? '尚未生成明日决策' : '已生成明日决策')}
                          </span>
                          {audit && (
                            <span className="text-xs text-muted">
                              可发库存 {audit.readyTotal} · 生产成片 {audit.videoProductionTasksReady}
                              {audit.crossPlatformUnlocked > 0 ? ` · 跨平台可复用 ${audit.crossPlatformUnlocked}` : ''}
                              {audit.orphanOutExperimentExcluded > 0 ? ` · 已屏蔽实验产物 ${audit.orphanOutExperimentExcluded}` : ''}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-8">
                          {missingCount > 0 && (
                            <button
                              type="button"
                              className="btn btn-sm btn-primary"
                              disabled={generatingTomorrow}
                              onClick={handleGenerateTomorrowDecisions}
                            >
                              {generatingTomorrow ? '生成中...' : '✨ 生成明日决策'}
                            </button>
                          )}
                          <span className="text-xs text-muted">{tp.dateLabel}</span>
                        </div>
                      </div>

                      {/* 第一层：明天建议发布 */}
                      <div className="flex-col gap-8">
                        <div className="flex items-center justify-between gap-8">
                          <span className="text-sm fw-strong">01 · 明天建议发布（可直接执行）</span>
                          <span className="text-xs text-muted">
                            共 {recList.length} 条 · 人工确认项不受自动推荐覆盖
                          </span>
                        </div>
                        {recList.length === 0 ? (
                          <div className="card text-sm text-muted">
                            当前筛选下暂无可直接发布的明日建议内容，可查看下方「热点机会」或「内容储备」。
                          </div>
                        ) : (
                          <div className="dash-tomorrow-compact-grid">
                            {recList.map((item) => {
                              const isManual = item.planSource === 'manual';
                              const busyPrefix = `${item.platform}:${item.contentId}:`;
                              const isBusy = Boolean(planActionBusy && planActionBusy.startsWith(busyPrefix));
                              return (
                                <div key={`s15-pub-${item.platform}-${item.contentId}`} className="dash-tomorrow-compact-card">
                                  <div className="flex-col gap-6">
                                    <div className="dash-task-meta">
                                      <span className="dash-task-plat">
                                        <span className="dash-color-dot" style={{ background: item.platformColor }} />
                                        {item.platformName}
                                      </span>
                                      <span className={`badge ${isManual ? 'badge-ok' : 'badge-accent'}`}>
                                        {isManual ? '人工确认' : '系统建议'}
                                      </span>
                                      <span className={`badge ${s15StateBadgeClass(item.candidateState)}`}>
                                        {item.candidateStateLabel}
                                      </span>
                                      {item.source === 'video_production_task' && (
                                        <span className="badge badge-neutral">生产成片</span>
                                      )}
                                    </div>
                                    <div className="dash-task-title" title={item.title}>
                                      {item.title}
                                    </div>
                                    <div className="text-xs text-muted truncate" title={item.reason}>
                                      {item.reason}
                                    </div>
                                  </div>
                                  <div className="dash-tomorrow-compact-foot">
                                    <button
                                      type="button"
                                      className="btn btn-sm btn-primary"
                                      onClick={() => handleOpenS15Item(item)}
                                    >
                                      {item.actionLabel}
                                    </button>
                                    <div className="flex items-center gap-4 nowrap">
                                      {isManual ? (
                                        <button
                                          type="button"
                                          className="btn btn-sm btn-ghost"
                                          disabled={isBusy}
                                          onClick={() => handleTomorrowPlanAction(item, 'unconfirm')}
                                        >
                                          取消确认
                                        </button>
                                      ) : (
                                        <>
                                          <button
                                            type="button"
                                            className="btn btn-sm btn-ghost"
                                            disabled={isBusy}
                                            onClick={() => handleTomorrowPlanAction(item, 'adopt')}
                                            title="人工确认纳入明日发布计划"
                                          >
                                            采纳
                                          </button>
                                          <button
                                            type="button"
                                            className="btn btn-sm btn-ghost"
                                            disabled={isBusy}
                                            onClick={() => handleTomorrowPlanAction(item, 'expedite')}
                                            title="高优插队到明日计划首位"
                                          >
                                            插队
                                          </button>
                                          <button
                                            type="button"
                                            className="btn btn-sm btn-ghost"
                                            disabled={isBusy}
                                            onClick={() => handleTomorrowPlanAction(item, 'defer')}
                                            title="明日暂缓发布此条"
                                          >
                                            延后
                                          </button>
                                        </>
                                      )}
                                    </div>
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>

                      {/* 第二层：热点机会 */}
                      {hotList.length > 0 && (
                        <div className="flex-col gap-8">
                          <div className="flex items-center justify-between gap-8 flex-wrap">
                            <span className="text-sm fw-strong">02 · 热点机会（来源 · 时效 · 本地匹配）</span>
                            <span className="text-xs text-muted">
                              共 {hotList.length} 条
                              {tp.hotCacheHealth?.latestCacheAgeHours != null
                                ? ` · 缓存距今 ${tp.hotCacheHealth.latestCacheAgeHours}h`
                                : ''}
                            </span>
                          </div>
                          <div className="dash-tomorrow-compact-grid">
                            {hotList.slice(0, 6).map((h: S15HotOpportunityItem) => {
                              const matched = h.matchedAsset;
                              const canExpedite = Boolean(matched?.contentId && matched?.platform);
                              return (
                                <div key={`s15-hot-${h.id}`} className="dash-tomorrow-compact-card">
                                  <div className="flex-col gap-6">
                                    <div className="dash-task-meta flex-wrap">
                                      <span className={`badge ${s15FreshnessBadgeClass(h.freshnessState)}`}>
                                        {h.freshnessLabel}
                                      </span>
                                      <span className={`badge ${h.matchType === 'expedite_existing' ? 'badge-ok' : 'badge-neutral'}`}>
                                        {h.matchLabel}
                                      </span>
                                      {h.sourceName && (
                                        <span className="text-xs text-muted">
                                          {h.sourceName}{h.sourceCount > 1 ? ` 等${h.sourceCount}源` : ''}
                                        </span>
                                      )}
                                    </div>
                                    <div className="dash-task-title" title={h.title}>
                                      {h.originalUrl ? (
                                        <a
                                          href={h.originalUrl}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          style={{ color: 'inherit', textDecoration: 'none' }}
                                        >
                                          {h.title} ↗
                                        </a>
                                      ) : (
                                        h.title
                                      )}
                                    </div>
                                    <div className="text-xs text-muted truncate" title={h.actionHint}>
                                      {h.actionHint}
                                    </div>
                                    {(h.publishedAt || h.latestAt) && (
                                      <div className="text-xs text-faint font-mono">
                                        首发 {(h.publishedAt || '--').slice(0, 16).replace('T', ' ')} · 最新 {(h.latestAt || '--').slice(0, 16).replace('T', ' ')}
                                      </div>
                                    )}
                                  </div>
                                  <div className="dash-tomorrow-compact-foot">
                                    <span className="text-xs text-muted">
                                      适配：{(h.targetPlatforms || []).map((p) => platformMap[p]?.shortName || p).join(' / ')}
                                    </span>
                                    {canExpedite ? (
                                      <button
                                        type="button"
                                        className="btn btn-sm btn-primary"
                                        onClick={() =>
                                          handleTomorrowPlanAction(
                                            {
                                              platform: matched!.platform!,
                                              contentId: matched!.contentId!,
                                              title: matched!.title || h.title,
                                              slug: matched!.slug,
                                            },
                                            'expedite',
                                            `热点插队：${h.title.slice(0, 32)}`
                                          )
                                        }
                                      >
                                        插队到明日
                                      </button>
                                    ) : (
                                      <button
                                        type="button"
                                        className="btn btn-sm btn-ghost"
                                        onClick={() =>
                                          onCreateEpisodeFromTopic({
                                            title: h.title,
                                            topic: h.summary || h.actionHint,
                                          })
                                        }
                                      >
                                        去制作 →
                                      </button>
                                    )}
                                  </div>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      {/* 第三层：内容储备（默认折叠，严禁伪装为可直接发布） */}
                      {reserveList.length > 0 && (
                        <details className="dash-collapse-section">
                          <summary className="dash-collapse-summary">
                            <span>
                              03 · 内容储备与待检查（{reserveList.length} 条 · 含待制作 / 待更新 / 待审核）
                            </span>
                            <span className="text-xs text-muted">展开查看（非直接可发池）</span>
                          </summary>
                          <div className="dash-tomorrow-compact-grid mt-10">
                            {reserveList.slice(0, 12).map((rv) => (
                              <div key={`s15-res-${rv.platform}-${rv.contentId}`} className="dash-tomorrow-compact-card">
                                <div className="flex-col gap-6">
                                  <div className="dash-task-meta">
                                    <span className="dash-task-plat">
                                      <span className="dash-color-dot" style={{ background: rv.platformColor }} />
                                      {rv.platformName}
                                    </span>
                                    <span className={`badge ${s15StateBadgeClass(rv.candidateState)}`}>
                                      {rv.candidateStateLabel}
                                    </span>
                                  </div>
                                  <div className="dash-task-title" title={rv.title}>
                                    {rv.title}
                                  </div>
                                  <div className="text-xs text-muted truncate" title={rv.reason}>
                                    {rv.reason}
                                  </div>
                                </div>
                                <div className="dash-tomorrow-compact-foot">
                                  <span className="text-xs text-faint">{rv.source}</span>
                                  <button
                                    type="button"
                                    className="btn btn-sm btn-ghost"
                                    onClick={() => handleOpenS15Item(rv)}
                                  >
                                    {rv.actionLabel} →
                                  </button>
                                </div>
                              </div>
                            ))}
                          </div>
                        </details>
                      )}
                    </div>
                  );
                })()}
              </div>

              {/* Right Secondary Column: Descending Chronological Today Timeline */}
              <aside className="dash-timeline-card">
                <div className="dash-section-head">
                  <div className="dash-section-title-row">
                    <h2 className="dash-section-title">今日发布动态</h2>
                    <span className="dash-count-pill dash-count-pill-muted">
                      共 {sortedTodayItems.length} 条
                    </span>
                  </div>
                  <span className="text-xs text-muted">按时间倒序</span>
                </div>

                {sortedTodayItems.length === 0 ? (
                  <div className="text-sm text-muted lh-normal">
                    今天（{dash.todayPublished?.dateBjt || '北京时间'}）暂未检测到已发布或已推送草稿内容；刚在手机/网页端发布可点右上角「一键同步」。
                  </div>
                ) : (
                  <div className="dash-timeline-list">
                    {sortedTodayItems.map((ti) => (
                      <div
                        key={`${ti.platform}:${ti.id}`}
                        className="dash-timeline-item"
                        onClick={() => handleOpenTodayItem(ti)}
                      >
                        <span
                          className="dash-timeline-dot"
                          style={{ background: ti.platformColor }}
                        />
                        <div className="flex items-center gap-6">
                          <span className="text-xs fw-strong" style={{ color: ti.platformColor }}>
                            {ti.platformName}
                          </span>
                          <span
                            className={`badge ${ti.status === 'published' ? 'badge-ok' : 'badge-accent'}`}
                          >
                            {ti.statusLabel}
                          </span>
                          <span className="text-xs text-muted font-mono ml-auto nowrap">
                            {extractTimeHHMM(ti.publishedAt)}
                          </span>
                        </div>
                        <div className="dash-timeline-title" title={ti.title}>
                          {ti.title}
                        </div>
                        <div className="flex items-center gap-10 text-xs text-muted">
                          <span>{ti.category}</span>
                          {ti.views != null && <span>播/读 {formatCompact(ti.views)}</span>}
                          {ti.likes != null && <span>赞 {formatCompact(ti.likes)}</span>}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </aside>
            </div>
          )}

          {/* 分平台增长杠杆洞察 + 今日总结 + 核心 KPI + 平台卡片（数据复盘视图） */}
          {controlMode === 'review' && (<>
          {dash.growthIntelligence && (() => {
            const gi = dash.growthIntelligence!;
            const bm = gi.businessMetrics;
            const gd = gi.growthDiagnosis;
            const sa = gi.strategyActions;
            const sd = gi.systemDiagnostics;
            return (
              <div className="card flex-col gap-16">
                <div className="flex justify-between items-center flex-wrap gap-8">
                  <div className="flex items-center gap-8 flex-wrap">
                    <span className="fw-strong text-md">🧭 Growth Intelligence · 经营指标 / 增长诊断 / 策略调整</span>
                  </div>
                  <span className="text-xs text-muted">
                    {gi.latestAudit?.snapshotDate ? `最新审计 ${gi.latestAudit.snapshotDate}` : '近 14 天动态聚合'}
                  </span>
                </div>

                {gi.dataHealth && gi.dataHealth.sqliteStatus !== 'ok' && (
                  <div className="alert-item alert-warn" role="alert">
                    ⚠️ Growth OS 数据库状态异常（{gi.dataHealth.sqliteStatus}）：
                    {gi.dataHealth.sqliteError || '部分赛道/机会/正式实验数据未能加载，请检查本地数据库。'}
                  </div>
                )}

                {/* 第一层：经营指标（看结果） */}
                <div className="gi-layer">
                  <div className="gi-layer-head">
                    <span className="gi-layer-title">01 · 经营指标</span>
                    <span className="text-xs text-muted">看结果：14 天播放/阅读、爆款率与账号增长</span>
                  </div>
                  <div className="kpi-grid mb-0">
                    <div className="kpi-card cursor-default">
                      <div className="kpi-label">14 天总播/读（北极星）</div>
                      <div className="kpi-value">{formatCompact(gi.northStar14d.totalViews)}</div>
                      <div className="kpi-hint">
                        较基线 {formatCompact(gi.northStar14d.baselineTotalViews)} 为{' '}
                        <span className="fw-medium">{gi.northStar14d.multipleVsBaseline ?? '--'}×</span>
                        （12周目标 {formatCompact(gi.northStar14d.target12wViews)}）
                      </div>
                    </div>
                    <div className="kpi-card cursor-default">
                      <div className="kpi-label">14 天爆款率（≥5× 平台中位）</div>
                      <div className="kpi-value">{gi.northStar14d.hitRatePct}%</div>
                      <div className="kpi-hint">
                        {gi.northStar14d.hitCount} / {gi.northStar14d.totalPosts} 条 · 目标 ≥{gi.northStar14d.targetHitRatePct}%
                      </div>
                    </div>
                    <div className="kpi-card cursor-default">
                      <div className="kpi-label">14 天账号增长 / 总互动</div>
                      <div className="kpi-value">
                        {bm?.totalFollowers14d != null
                          ? `+${formatCompact(bm.totalFollowers14d)}`
                          : formatCompact(bm?.totalInteractions14d ?? 0)}
                      </div>
                      <div className="kpi-hint">
                        {bm?.totalFollowers14d != null
                          ? `14 天新增涨粉 · 互动 ${formatCompact(bm.totalInteractions14d)}`
                          : '14 天总互动（赞/藏/评/转）'}
                      </div>
                    </div>
                    <div className="kpi-card cursor-default">
                      <div className="kpi-label">进行中周批次实验</div>
                      <div className="kpi-value">{bm?.activeExperimentCount ?? (gi.latestAudit?.experiments || []).length} 组</div>
                      <div className="kpi-hint">
                        SQLite 正式 {bm?.sqliteExperimentCount ?? 0} · 快照兼容 {bm?.snapshotExperimentCount ?? 0}
                      </div>
                    </div>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>平台</th>
                          <th>14天样本</th>
                          <th>14天总播/读</th>
                          <th>14天中位</th>
                          <th>28天中位</th>
                          <th>14d vs 28d 走势</th>
                          <th>爆款线 (5×)</th>
                          <th>爆款数 / 爆款率</th>
                        </tr>
                      </thead>
                      <tbody>
                        {gi.platforms.map((gp) => (
                          <tr key={gp.platform} className="cursor-pointer" onClick={() => setPlatform(gp.platform)}>
                            <td>
                              <span className="flex items-center gap-6 fw-medium">
                                <span className="dash-color-dot" style={{ background: gp.color }} />
                                {gp.name}
                              </span>
                            </td>
                            <td>
                              <span className="font-mono">{gp.count14d}</span>{' '}
                              <span className={`badge ${gp.sampleStatus === 'ok' ? 'badge-ok' : 'badge-warn'}`}>
                                {gp.sampleStatus}
                              </span>
                            </td>
                            <td className="font-mono">{formatCompact(gp.totalViews14d)}</td>
                            <td className="font-mono">{gp.medianViews14d != null ? formatCompact(gp.medianViews14d) : '--'}</td>
                            <td className="font-mono">{gp.medianViews28d != null ? formatCompact(gp.medianViews28d) : '--'}</td>
                            <td>
                              <span className={`dash-quota-pill ${statusToneClass(gp.trendTone)}`}>
                                {gp.trendLabel || '持平'}
                              </span>
                            </td>
                            <td className="font-mono">{gp.hitThreshold14d != null ? formatCompact(gp.hitThreshold14d) : '--'}</td>
                            <td className="font-mono">
                              {gp.hitCount14d} ({gp.hitRatePct14d != null ? `${gp.hitRatePct14d}%` : '--'})
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>

                <div className="flex items-center justify-between pt-4">
                  <span className="text-xs text-muted">
                    深度诊断（Spearman 相关性、增长杠杆策略卡、系统门控）默认收起以减少信息干扰
                  </span>
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={() => setReviewDiagExpanded((v) => !v)}
                  >
                    {reviewDiagExpanded ? '收起增长诊断与策略卡 ▴' : '展开增长诊断与策略卡 ▾'}
                  </button>
                </div>

                {/* 第二层：增长诊断（找问题：带显式时间窗口与 Fisher-z 95% CI） */}
                {reviewDiagExpanded && gd && (
                  <div className="gi-layer">
                    <div className="gi-layer-head">
                      <span className="gi-layer-title">02 · 增长诊断</span>
                      <span className="text-xs text-muted">找问题：显式区分近14天 / 全量历史窗口与 Fisher-z 近似 95% 置信区间</span>
                    </div>
                    <div className="gi-diag-grid">
                      <div className="gi-diag-box">
                        <div className="gi-diag-subhead">平台走势 & 赛道效率</div>
                        <div className="flex-col gap-8">
                          {gd.platformMomentum.map((pm, idx) => (
                            <div key={`pm-${pm.platform}-${idx}`} className="gi-diag-row">
                              <span className={`dash-quota-pill ${statusToneClass(pm.tone)}`}>{pm.name}</span>
                              <div className="flex-col gap-4 flex-1 min-w-0">
                                <span className="text-sm text-soft lh-normal">{pm.summary}</span>
                                {pm.windowLabel && (
                                  <div className="gi-meta-line">
                                    <span className="gi-win-pill">{pm.windowLabel}</span>
                                    {pm.sampleSize != null && <span>n={pm.sampleSize}</span>}
                                    {pm.triggerRule && <span className="truncate" title={pm.triggerRule}>规则：{pm.triggerRule}</span>}
                                  </div>
                                )}
                              </div>
                            </div>
                          ))}
                          {gd.trackPerformance.map((tp, idx) => (
                            <div key={`tp-${tp.track}-${idx}`} className="gi-diag-row">
                              <span className={`dash-quota-pill ${statusToneClass(tp.tone)}`}>{tp.label}</span>
                              <div className="flex-col gap-4 flex-1 min-w-0">
                                <span className="text-sm text-soft lh-normal">{tp.summary}</span>
                                {tp.windowLabel && (
                                  <div className="gi-meta-line">
                                    <span className="gi-win-pill is-alltime">{tp.windowLabel}</span>
                                    {tp.sampleSize != null && <span>n={tp.sampleSize}</span>}
                                    {tp.triggerRule && <span className="truncate" title={tp.triggerRule}>规则：{tp.triggerRule}</span>}
                                  </div>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>

                      <div className="gi-diag-box">
                        <div className="gi-diag-subhead">发前评分相关性解读（Spearman ρ · Fisher-z 近似 95% CI）</div>
                        <div className="flex-col gap-8">
                          {gd.calibrationInsights.map((ci) => (
                            <div key={`cal-${ci.platform}`} className="gi-calib-item">
                              <div className="flex items-center gap-6 flex-wrap">
                                <span className="fw-strong text-sm">{ci.name}</span>
                                <span className="font-mono text-xs text-muted">
                                  ρ = {ci.spearmanRho != null ? ci.spearmanRho.toFixed(4) : '--'}
                                </span>
                                {ci.ciLabel && (
                                  <span className="gi-win-pill font-mono">{ci.ciLabel}</span>
                                )}
                                <span className={`dash-quota-pill ${statusToneClass(ci.tone)}`}>
                                  {ci.strengthLabel}
                                </span>
                                <span className="text-xs text-muted ml-auto">{ci.confidenceLabel}</span>
                              </div>
                              <div className="text-xs text-soft lh-normal">{ci.interpretation}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                {/* 第三层：策略调整（P1.2 五段式可追溯增长杠杆策略卡） */}
                {reviewDiagExpanded && ((gi.strategyCards && gi.strategyCards.length > 0) ? (
                  <div className="gi-layer">
                    <div className="gi-layer-head">
                      <span className="gi-layer-title">03 · 增长杠杆策略卡</span>
                      <span className="text-xs text-muted">
                        发现 → 证据（窗口/样本/规则） → 建议 → 预期 → 验证 · 关联真实赛道、有效机会与实验
                      </span>
                    </div>
                    <div className="gi-strat-grid">
                      {gi.strategyCards.map((sc) => (
                        <div key={sc.id} className={`gi-strat-card is-${sc.actionType}`}>
                          <div className="gi-strat-head">
                            <div className="flex items-center gap-6 flex-wrap">
                              <span className={`dash-quota-pill ${statusToneClass(sc.tone)}`}>
                                {sc.actionTypeLabel}
                              </span>
                              <span className="gi-strat-title">{sc.title}</span>
                            </div>
                            <span className="badge badge-neutral">{sc.statusLabel}</span>
                          </div>

                          <div className="gi-strat-steps">
                            <div className="gi-strat-step">
                              <span className="gi-strat-step-tag">01 发现</span>
                              <span className="gi-strat-step-text">{sc.finding}</span>
                            </div>
                            <div className="gi-strat-step">
                              <span className="gi-strat-step-tag">02 证据</span>
                              <div className="gi-strat-step-text flex-col gap-4">
                                <span>{sc.evidence.summary}</span>
                                <div className="gi-meta-line">
                                  <span className={`gi-win-pill ${sc.evidence.windowType === 'all_time' ? 'is-alltime' : ''}`}>
                                    {sc.evidence.windowLabel}
                                  </span>
                                  <span className="font-mono">n={sc.evidence.sampleSize}</span>
                                  <span title={sc.evidence.metricSource}>来源：{sc.evidence.metricSource}</span>
                                </div>
                                <div className="text-xs text-muted">触发规则：{sc.evidence.triggerRule}</div>
                              </div>
                            </div>
                            <div className="gi-strat-step">
                              <span className="gi-strat-step-tag">03 建议</span>
                              <span className="gi-strat-step-text">{sc.recommendation}</span>
                            </div>
                            <div className="gi-strat-step">
                              <span className="gi-strat-step-tag">04 预期</span>
                              <span className="gi-strat-step-text">{sc.expectation}</span>
                            </div>
                            <div className="gi-strat-step">
                              <span className="gi-strat-step-tag">05 验证</span>
                              <span className="gi-strat-step-text">
                                {sc.verification.windowLabel} · {sc.verification.statusLabel}（{sc.verification.criteria}）
                              </span>
                            </div>
                          </div>

                          <div className="gi-strat-entities">
                            <span className="gi-entity-chip">
                              赛道：{sc.linkedTrack ? `${sc.linkedTrack.name} (${sc.linkedTrack.lifecycleStage})` : '暂无关联'}
                            </span>
                            <span className="gi-entity-chip font-mono">
                              有效机会：{sc.linkedOpportunityCount} 条
                            </span>
                            <span className="gi-entity-chip">
                              实验：{sc.linkedExperiment
                                ? `${sc.linkedExperiment.name} [${sc.experimentSource === 'sqlite' ? 'SQLite' : '诊断快照'}]`
                                : '暂无关联'}
                            </span>
                          </div>

                          {sc.ctaActions && sc.ctaActions.length > 0 && (
                            <div className="gi-strat-actions">
                              {sc.ctaActions.map((act, idx) => (
                                <button
                                  key={`${sc.id}-cta-${idx}`}
                                  type="button"
                                  className="btn btn-sm btn-ghost"
                                  onClick={() => {
                                    if (act.kind === 'filter_works') {
                                      if (act.platform) setPlatform(act.platform);
                                      if (act.category) setCatFilter(act.category);
                                      else setCatFilter('all');
                                      setSubView('works');
                                    } else if (act.kind === 'open_categories') {
                                      setSubView('categories');
                                    } else if (act.kind === 'open_today_control') {
                                      if (act.platform) setPlatform(act.platform);
                                      setControlMode('today');
                                      setSubView('control');
                                    }
                                  }}
                                >
                                  {act.label} →
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                ) : sa ? (
                  <div className="gi-layer">
                    <div className="gi-layer-head">
                      <span className="gi-layer-title">03 · 策略调整</span>
                      <span className="text-xs text-muted">指导行动：接下来增加什么、减少什么、测试什么</span>
                    </div>
                    <div className="gi-action-grid">
                      <div className="gi-action-col is-increase">
                        <div className="gi-action-title">▲ 增加（放量）</div>
                        <ul className="gi-action-list">
                          {sa.increase.map((line, i) => (
                            <li key={`inc-${i}`}>{line}</li>
                          ))}
                        </ul>
                      </div>
                      <div className="gi-action-col is-reduce">
                        <div className="gi-action-title">▼ 减少（止损）</div>
                        <ul className="gi-action-list">
                          {sa.reduce.map((line, i) => (
                            <li key={`red-${i}`}>{line}</li>
                          ))}
                        </ul>
                      </div>
                      <div className="gi-action-col is-test">
                        <div className="gi-action-title">◎ 测试（周批次实验）</div>
                        <ul className="gi-action-list">
                          {sa.test.map((line, i) => (
                            <li key={`tst-${i}`}>{line}</li>
                          ))}
                        </ul>
                      </div>
                    </div>
                  </div>
                ) : null)}

                {/* 折叠区：模型与系统诊断详情（格式冻结 / 权重标定锁） */}
                <details className="gi-diag-details">
                  <summary className="gi-diag-summary">
                    <span>模型与系统诊断详情</span>
                    <span className="text-xs text-muted font-mono">
                      {sd?.summaryBadge || '展开查看格式锁、权重标定门控与路线配置'}
                    </span>
                  </summary>
                  <div className="gi-diag-details-body">
                    <div className="gi-sys-item">
                      <span className="text-xs text-muted">账号定位路线</span>
                      <span className="text-sm fw-medium">
                        {gi.formatLock?.route || '方案A（个人主理人极客路线）'}
                      </span>
                    </div>
                    <div className="gi-sys-item">
                      <span className="text-xs text-muted">格式冻结窗口</span>
                      <span className="text-sm font-mono">
                        {gi.formatLock?.lockedUntil
                          ? `${gi.formatLock.lockedFrom || '--'} ~ ${gi.formatLock.lockedUntil}`
                          : '未启用'}
                      </span>
                    </div>
                    <div className="gi-sys-item">
                      <span className="text-xs text-muted">权重标定门控</span>
                      <span className="text-sm font-mono">
                        {gi.calibrationGate?.frozenUntilCalibrated
                          ? `已开启（需 n≥${gi.calibrationGate.minSampleSize ?? 5} 且 ≥${gi.calibrationGate.winRatioVsControl ?? 1.3}×）`
                          : '未开启'}
                      </span>
                    </div>
                  </div>
                </details>
              </div>
            );
          })()}

          {reviewDiagExpanded && dash.platformInsights && dash.platformInsights.length > 0 && (
            <div className="flex-col gap-10">
              <div className="flex justify-between items-center flex-wrap gap-8">
                <span className="fw-strong text-md">📊 各平台实测增长杠杆（动态计算）</span>
                <span className="text-xs text-muted">基于账号真实历史数据自动提炼，直接驱动上方推荐权重与单条诊断</span>
              </div>
              <div className="dash-insights-grid">
                {dash.platformInsights.map((ins) => (
                  <div
                    key={ins.platform}
                    className="dash-insight-card"
                    style={{ borderTopColor: ins.color }}
                  >
                    <div className="flex justify-between items-center gap-8">
                      <div className="flex items-center gap-6">
                        <span className="dash-color-dot" style={{ background: ins.color }} />
                        <span className="fw-strong text-base">{ins.name}</span>
                      </div>
                      <span
                        className="badge font-mono"
                        style={{ borderColor: ins.color, color: ins.color }}
                      >
                        {ins.metricTag}
                      </span>
                    </div>
                    <div className="dash-insight-headline">{ins.headline}</div>
                    <div className="dash-insight-finding">{ins.finding}</div>
                    <div className="dash-insight-action">→ {ins.action}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 今日总结 (<= 3 句) */}
          <div className="card dash-summary-card">
            <div className="flex justify-between items-center mb-10 flex-wrap gap-8">
              <div className="fw-strong text-md">今日总结</div>
              <span className="text-xs text-muted">
                更新于 {dash.generatedAt}
                {dash.prevSnapshotDate ? ` · 对比基准 ${dash.prevSnapshotDate}` : ''}
              </span>
            </div>
            <div className="flex-col gap-6 dash-summary-body">
              {dash.summaryLines.map((line, i) => (
                <div key={i} className="dash-summary-line">{line}</div>
              ))}
            </div>
          </div>

          {/* 核心 KPI 数字 */}
          <div className="kpi-grid mb-0">
            <div className="kpi-card cursor-default">
              <div className="kpi-label">累计播放 / 阅读</div>
              <div className="kpi-value">{formatCompact(kpis.totalViews)}</div>
              <div className="kpi-hint">
                {kpis.deltaViews != null ? (
                  <span className={kpis.deltaViews >= 0 ? 'text-green' : 'text-red'}>
                    昨日 {fmtDelta(kpis.deltaViews)}
                  </span>
                ) : (
                  '需连续 2 天快照或补录播放量'
                )}
              </div>
            </div>
            <div className="kpi-card cursor-default">
              <div className="kpi-label">累计涨粉</div>
              <div className="kpi-value">{formatCompact(kpis.totalFollowers)}</div>
              <div className="kpi-hint">
                {kpis.deltaFollowers != null ? (
                  <span className={kpis.deltaFollowers >= 0 ? 'text-green' : 'text-red'}>
                    昨日涨粉 {fmtDelta(kpis.deltaFollowers)}
                  </span>
                ) : (
                  '支持从创作者后台粘贴导入'
                )}
              </div>
            </div>
            <div className="kpi-card cursor-default">
              <div className="kpi-label">每千播放涨粉（第一指标）</div>
              <div className="kpi-value">
                {kpis.followersPer1kViews != null ? kpis.followersPer1kViews : '--'}
              </div>
              <div className="kpi-hint">
                {kpis.medianFollowersPer1k != null
                  ? `全账号中位数 ${kpis.medianFollowersPer1k}`
                  : kpis.medianCompletionRate != null
                  ? `中位完播率 ${kpis.medianCompletionRate}%`
                  : '涨粉 ÷ 播放 × 1000'}
              </div>
            </div>
            <div className="kpi-card cursor-default">
              <div className="kpi-label">
                {platform === 'wechat_mp' ? '流量主累计收入 / RPM' : platform === 'toutiao' ? '头条累计收益 / RPM' : '累计总互动（赞/藏/评/转）'}
              </div>
              <div className="kpi-value">
                {(platform === 'wechat_mp' || platform === 'toutiao') && kpis.totalRevenueYuan != null
                  ? `¥${kpis.totalRevenueYuan}`
                  : formatCompact(kpis.totalInteractions)}
              </div>
              <div className="kpi-hint">
                {(platform === 'wechat_mp' || platform === 'toutiao') && kpis.medianRpm != null
                  ? `中位 RPM ¥${kpis.medianRpm}/千读`
                  : kpis.deltaInteractions != null
                  ? `昨日互动 ${fmtDelta(kpis.deltaInteractions)}`
                  : `共追踪 ${kpis.totalItems} 条作品`}
              </div>
            </div>
          </div>

          {/* 各平台接入状态与对比卡片 */}
          {platform === 'all' ? (
            <div className="dash-plat-cards">
              {dash.platforms.map((p) => {
                const st = syncStatusBadge(p.sync.status);
                return (
                  <div
                    key={p.id}
                    className="card dash-plat-card cursor-pointer"
                    style={{ borderTopColor: p.color, borderTopWidth: 2 }}
                    onClick={() => setPlatform(p.id)}
                  >
                    <div className="flex justify-between items-center gap-8 mb-10">
                      <div className="flex items-center gap-6">
                        <span className="dash-color-dot" style={{ background: p.color }} />
                        <span className="fw-strong text-md">{p.name}</span>
                      </div>
                      <span className={`badge ${st.cls}`}>{st.text}</span>
                    </div>
                    <div className="dash-plat-metrics">
                      <div>
                        <div className="text-xs text-muted">作品数</div>
                        <div className="text-lg fw-medium">{p.stats.count}</div>
                      </div>
                      <div>
                        <div className="text-xs text-muted">{p.kind === 'article' ? '累计阅读' : '累计播放'}</div>
                        <div className="text-lg fw-medium">{formatCompact(p.stats.views)}</div>
                      </div>
                      <div>
                        <div className="text-xs text-muted">总互动</div>
                        <div className="text-lg fw-medium">{formatCompact(p.stats.interactions)}</div>
                      </div>
                      {p.stats.account?.followers != null && (
                        <div>
                          <div className="text-xs text-muted">总粉丝</div>
                          <div className="text-lg fw-medium">
                            {formatCompact(p.stats.account.followers)}
                            {p.stats.account.followersGain != null && (
                              <span className="text-xs text-muted"> ({fmtDelta(p.stats.account.followersGain)})</span>
                            )}
                          </div>
                        </div>
                      )}
                      {p.stats.account?.indexValue != null && (
                        <div>
                          <div className="text-xs text-muted">粉丝指数</div>
                          <div className="text-lg fw-medium">{formatCompact(p.stats.account.indexValue)}</div>
                        </div>
                      )}
                      {p.stats.account?.yesterdayViews != null && (
                        <div>
                          <div className="text-xs text-muted">昨日阅读</div>
                          <div className="text-lg fw-medium">{formatCompact(p.stats.account.yesterdayViews)}</div>
                        </div>
                      )}
                      {p.stats.account?.totalFavorited != null && (
                        <div>
                          <div className="text-xs text-muted">账号获赞</div>
                          <div className="text-lg fw-medium">{formatCompact(p.stats.account.totalFavorited)}</div>
                        </div>
                      )}
                    </div>
                    {p.stats.account?.updatedAt && (
                      <div className="text-xs text-muted mt-10" title={p.stats.account.notes || ''}>
                        {p.stats.account.manual ? '账号数据手动补录' : '创作者后台实时同步'} · {p.stats.account.updatedAt}
                      </div>
                    )}
                    <div className="text-xs text-muted mt-10 truncate" title={p.sync.message}>
                      {p.sync.message}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            activePlatObj && (
              <div className="card p-16 flex justify-between items-center flex-wrap gap-12">
                <div className="flex-col gap-4">
                  <div className="flex items-center gap-8">
                    <span className="dash-color-dot" style={{ background: activePlatObj.color }} />
                    <span className="fw-strong">{activePlatObj.name}</span>
                    <span className={`badge ${syncStatusBadge(activePlatObj.sync.status).cls}`}>
                      {syncStatusBadge(activePlatObj.sync.status).text}
                    </span>
                    {activePlatObj.sync.lastSyncAt && (
                      <span className="text-xs text-muted">最近同步：{activePlatObj.sync.lastSyncAt}</span>
                    )}
                  </div>
                  <div className="text-sm text-soft">{activePlatObj.sync.message}</div>
                  {activePlatObj.sync.missingFields?.length > 0 && (
                    <div className="text-xs text-muted">
                      未读到字段（保持留空，不估算）：{activePlatObj.sync.missingFields.join('、')}
                    </div>
                  )}
                </div>
                <div className="flex gap-8">
                  <button className="btn btn-sm" disabled={syncing} onClick={() => handleSync([activePlatObj.id])}>
                    🔄 仅同步此平台
                  </button>
                  <button className="btn btn-sm" onClick={() => setModalTab('ingest')}>
                    📥 粘贴补录数据
                  </button>
                </div>
              </div>
            )
          )}

          </>)}

          {/* 今日选题 + 值得留意的提醒（默认折叠，首屏聚焦今明发布） */}
          {controlMode === 'today' && (
          <details className="dash-collapse-section">
            <summary className="dash-collapse-summary">
              <span>🎯 今日选题建议（{dash.topicSuggestions.length}）与 🔔 系统提醒（{dash.alerts.length}）</span>
              <span className="text-xs text-muted">点击展开查看</span>
            </summary>
          <div className="split-2 mt-12">
            <div className="card">
              <div className="card-title">
                <span>🎯 今日选题建议（3–4 条）</span>
                <span className="text-xs text-muted">按平台分发路由 + 实测增长杠杆</span>
              </div>
              <div className="flex-col gap-10">
                {dash.topicSuggestions.map((t, i) => (
                  <div key={`${t.slug}-${i}`} className="card-subtle flex-col gap-6">
                    <div className="flex justify-between items-center gap-8">
                      <div className="flex items-center gap-6 flex-wrap">
                        <GradeBadge scoreCard={t.scoreCard} compact />
                        {t.targetPlatformName && (
                          <span
                            className="badge"
                            style={{
                              borderColor: t.targetPlatformColor || 'var(--border-strong)',
                              color: t.targetPlatformColor || 'var(--text)',
                            }}
                          >
                            发{t.targetPlatformName}
                          </span>
                        )}
                        <span className="dash-color-dot" style={{ background: t.categoryColor }} />
                        <span className="badge badge-neutral">{t.category}</span>
                        <span className="fw-medium">{t.title}</span>
                      </div>
                      <button
                        className="btn btn-sm"
                        onClick={() =>
                          onCreateEpisodeFromTopic({
                            slug: t.slug || undefined,
                            title: t.title,
                            topic: t.why,
                            contentTrack: t.targetPlatform === 'douyin' ? 'ai_tools' : 'extreme_science',
                          })
                        }
                      >
                        新建制作
                      </button>
                    </div>
                    <div className="text-sm text-soft">{t.why}</div>
                    <div className="text-xs text-muted">数据依据：{t.evidence}</div>
                  </div>
                ))}
              </div>
            </div>

            <div className="card">
              <div className="card-title">
                <span>🔔 值得留意的提醒（最多 3 条）</span>
              </div>
              <div className="alert-list">
                {dash.alerts.length === 0 ? (
                  <div className="alert-item alert-ok">当前所有平台运行正常，暂无待处理异常提醒。</div>
                ) : (
                  dash.alerts.slice(0, 3).map((al, i) => (
                    <div
                      key={i}
                      className={`alert-item ${al.level === 'err' ? 'alert-err' : al.level === 'warn' ? 'alert-warn' : ''}`}
                    >
                      <div className="flex justify-between items-center gap-8">
                        <strong className="text-base">{al.title}</strong>
                        {al.itemId && al.platform && (
                          <button
                            className="btn btn-sm btn-ghost"
                            onClick={() => {
                              const found = allItems.find((x) => x.platform === al.platform && x.id === al.itemId);
                              if (found) openDetail(found);
                            }}
                          >
                            查看作品 →
                          </button>
                        )}
                      </div>
                      <div className="text-sm text-soft mt-2">{al.detail}</div>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
          </details>
          )}

          {/* 最近发布的 4 条作品 */}
          {controlMode === 'review' && (
          <div className="card">
            <div className="card-title">
              <span>🕒 最近发布的 4 条作品</span>
              <button className="btn btn-sm btn-ghost" onClick={() => setSubView('works')}>
                查看全部 {allItems.length} 条 →
              </button>
            </div>
            {dash.recentItems.length === 0 ? (
              <div className="text-center text-muted p-24">暂无已发布作品记录，请点击「一键同步数据」或「导入快照」。</div>
            ) : (
              <div className="dash-recent-grid">
                {dash.recentItems.map((it) => {
                  const pm = platformMap[it.platform];
                  return (
                    <div key={`${it.platform}:${it.id}`} className="dash-work-card cursor-pointer" onClick={() => openDetail(it)}>
                      <div className="dash-work-cover">
                        {it.coverUrl ? (
                          <img src={it.coverUrl} alt={it.title} loading="lazy" />
                        ) : (
                          <div className="dash-cover-placeholder">{pm?.shortName || it.platform}</div>
                        )}
                        <span className="dash-work-plat-tag" style={{ background: pm?.color || '#5ac8fa' }}>
                          {pm?.shortName || it.platform}
                        </span>
                      </div>
                      <div className="dash-work-body">
                        <div className="flex items-center gap-6 mb-4">
                          <span className="dash-color-dot" style={{ background: it.categoryColor }} />
                          <span className="text-xs text-muted">{it.category}</span>
                          <span className="text-xs text-faint ml-auto">{it.publishedDate || '--'}</span>
                        </div>
                        <div className="dash-work-title">{it.title}</div>
                        <div className="text-xs text-soft mt-4 dash-line-2">
                          {it.diagnosis?.conclusion || '点击查看详细指标与诊断'}
                        </div>
                        <div className="dash-work-nums mt-auto pt-8">
                          <span>播 {formatCompact(it.views)}</span>
                          <span>赞 {formatCompact(it.likes)}</span>
                          <span>藏 {formatCompact(it.collects)}</span>
                          <span>千粉 {it.followersPer1kViews != null ? it.followersPer1kViews : '--'}</span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
          )}
        </div>
      )}

      {/* ==================== 2. 作品（封面墙 + 表格） ==================== */}
      {subView === 'works' && (
        <div className="flex-col gap-16">
          <div className="toolbar mb-0">
            <div className="pill-group">
              <button className={`filter-pill ${catFilter === 'all' ? 'active' : ''}`} onClick={() => setCatFilter('all')}>
                全部分类 ({allItems.length})
              </button>
              {dash.categories.map((c) => (
                <button
                  key={c.name}
                  className={`filter-pill ${catFilter === c.name ? 'active' : ''}`}
                  onClick={() => setCatFilter(c.name)}
                >
                  <span className="dash-color-dot" style={{ background: c.color, marginRight: 5 }} />
                  {c.name} ({c.count})
                </button>
              ))}
            </div>
            <div className="flex items-center gap-8 flex-wrap">
              <input
                className="input"
                style={{ width: 200 }}
                placeholder="搜索标题 / slug / 分类..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <select
                className="select"
                value={sortKey}
                onChange={(e) => setSortKey(e.target.value as SortKey)}
              >
                <option value="followersPer1kViews">排序：每千播放涨粉</option>
                <option value="views">排序：播放 / 阅读量</option>
                <option value="followersGain">排序：涨粉数</option>
                <option value="weightedScore">排序：综合互动分</option>
                <option value="likes">排序：点赞</option>
                <option value="collects">排序：收藏</option>
                <option value="comments">排序：评论</option>
                <option value="completionRate">排序：完播率</option>
                <option value="publishedAt">排序：发布时间</option>
              </select>
              <button className="btn btn-sm" onClick={() => setSortAsc((v) => !v)}>
                {sortAsc ? '↑ 升序' : '↓ 降序'}
              </button>
              <div className="pill-group">
                <button className={`filter-pill ${worksMode === 'grid' ? 'active' : ''}`} onClick={() => setWorksMode('grid')}>
                  封面墙
                </button>
                <button className={`filter-pill ${worksMode === 'table' ? 'active' : ''}`} onClick={() => setWorksMode('table')}>
                  表格
                </button>
              </div>
            </div>
          </div>

          {worksMode === 'grid' ? (
            <div className="dash-recent-grid">
              {filteredItems.map((it) => {
                const pm = platformMap[it.platform];
                return (
                  <div key={`${it.platform}:${it.id}`} className="dash-work-card cursor-pointer" onClick={() => openDetail(it)}>
                    <div className="dash-work-cover">
                      {it.coverUrl ? (
                        <img src={it.coverUrl} alt={it.title} loading="lazy" />
                      ) : (
                        <div className="dash-cover-placeholder">{pm?.shortName || it.platform}</div>
                      )}
                      <span className="dash-work-plat-tag" style={{ background: pm?.color || '#5ac8fa' }}>
                        {pm?.shortName || it.platform}
                      </span>
                    </div>
                    <div className="dash-work-body">
                      <div className="flex items-center gap-6 mb-4">
                        <span className="dash-color-dot" style={{ background: it.categoryColor }} />
                        <span className="text-xs text-muted">{it.category}</span>
                        <span className="text-xs text-faint ml-auto">{it.publishedDate || '--'}</span>
                      </div>
                      <div className="dash-work-title">{it.title}</div>
                      <div className="dash-work-nums mt-auto pt-8">
                        <span>播 {formatCompact(it.views)}</span>
                        <span>涨粉 {formatCompact(it.followersGain)}</span>
                        <span>千粉 {it.followersPer1kViews ?? '--'}</span>
                        <span>互动 {formatCompact(it.interactions)}</span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="card p-0 overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>作品</th>
                    <th>平台</th>
                    <th>分类</th>
                    <th className="cursor-pointer" onClick={() => toggleSort('publishedAt')}>发布时间</th>
                    <th className="cursor-pointer" onClick={() => toggleSort('views')}>播放/阅读</th>
                    <th className="cursor-pointer" onClick={() => toggleSort('followersGain')}>涨粉</th>
                    <th className="cursor-pointer" onClick={() => toggleSort('followersPer1kViews')}>每千播放涨粉</th>
                    <th className="cursor-pointer" onClick={() => toggleSort('likes')}>赞 / 藏 / 评 / 转</th>
                    <th className="cursor-pointer" onClick={() => toggleSort('completionRate')}>完播率</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredItems.map((it) => {
                    const pm = platformMap[it.platform];
                    return (
                      <tr key={`${it.platform}:${it.id}`} className="cursor-pointer" onClick={() => openDetail(it)}>
                        <td style={{ maxWidth: 280 }}>
                          <div className="fw-medium truncate" title={it.title}>{it.title}</div>
                          <div className="text-xs text-muted truncate">{it.diagnosis?.conclusion}</div>
                        </td>
                        <td>
                          <span className="badge" style={{ borderColor: pm?.color, color: pm?.color }}>
                            {pm?.shortName || it.platform}
                          </span>
                        </td>
                        <td>
                          <span className="flex items-center gap-6 nowrap">
                            <span className="dash-color-dot" style={{ background: it.categoryColor }} />
                            {it.category}
                          </span>
                        </td>
                        <td className="text-xs text-muted nowrap">{it.publishedDate || '--'}</td>
                        <td className="font-mono">{formatCompact(it.views)}</td>
                        <td className="font-mono">{formatCompact(it.followersGain)}</td>
                        <td className="font-mono fw-strong text-accent">
                          {it.followersPer1kViews != null ? it.followersPer1kViews : '--'}
                        </td>
                        <td className="font-mono text-xs nowrap">
                          {formatCompact(it.likes)} / {formatCompact(it.collects)} / {formatCompact(it.comments)} / {formatCompact(it.shares)}
                        </td>
                        <td className="font-mono">{it.completionRate != null ? `${it.completionRate}%` : '--'}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ==================== 3. 分类对比 ==================== */}
      {subView === 'categories' && (
        <div className="flex-col gap-20">
          <div className="card">
            <CategoryBarChart categories={dash.categories} />
          </div>

          <div className="card p-0 overflow-x-auto">
            <table className="data-table">
              <thead>
                <tr>
                  <th>分类</th>
                  <th>作品数</th>
                  <th>总播放 / 阅读</th>
                  <th>总涨粉</th>
                  <th>每千播放涨粉</th>
                  <th>总互动量</th>
                  <th>平均综合互动分</th>
                  <th>中位完播率</th>
                </tr>
              </thead>
              <tbody>
                {dash.categories.map((c) => (
                  <tr
                    key={c.name}
                    className="cursor-pointer"
                    onClick={() => {
                      setCatFilter(c.name);
                      setSubView('works');
                    }}
                  >
                    <td>
                      <span className="flex items-center gap-8 fw-medium">
                        <span className="dash-color-dot" style={{ background: c.color }} />
                        {c.name}
                      </span>
                    </td>
                    <td className="font-mono">{c.count}</td>
                    <td className="font-mono">{formatCompact(c.views)}</td>
                    <td className="font-mono">{formatCompact(c.followersGain)}</td>
                    <td className="font-mono fw-strong text-accent">
                      {c.followersPer1kViews != null ? c.followersPer1kViews : '--'}
                    </td>
                    <td className="font-mono">{formatCompact(c.interactions)}</td>
                    <td className="font-mono">{c.avgWeightedScore}</td>
                    <td className="font-mono">{c.medianCompletionRate != null ? `${c.medianCompletionRate}%` : '--'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* ==================== 4. 数据与散点图 ==================== */}
      {subView === 'data' && (
        <div className="flex-col gap-20">
          <DailyTrendChart points={dash.dailyTrend} />
          <PerformanceScatterChart items={allItems} onSelectItem={openDetail} />
        </div>
      )}

      {/* ==================== 5. 单条作品详情 ==================== */}
      {subView === 'detail' && selectedItem && (
        <div className="flex-col gap-20">
          <div className="card">
            <div className="flex justify-between items-start gap-16 flex-wrap">
              <div className="flex gap-16 items-start flex-1 min-w-0">
                <div className="dash-detail-cover">
                  {selectedItem.coverUrl ? (
                    <img src={selectedItem.coverUrl} alt={selectedItem.title} />
                  ) : (
                    <div className="dash-cover-placeholder">
                      {platformMap[selectedItem.platform]?.shortName || selectedItem.platform}
                    </div>
                  )}
                </div>
                <div className="flex-col gap-8 flex-1 min-w-0">
                  <div className="flex items-center gap-8 flex-wrap">
                    <span
                      className="badge"
                      style={{
                        borderColor: platformMap[selectedItem.platform]?.color,
                        color: platformMap[selectedItem.platform]?.color,
                      }}
                    >
                      {platformMap[selectedItem.platform]?.name || selectedItem.platform}
                    </span>
                    <span className="flex items-center gap-4 text-xs text-muted">
                      <span className="dash-color-dot" style={{ background: selectedItem.categoryColor }} />
                      {selectedItem.category}
                    </span>
                    <span className="text-xs text-muted">{selectedItem.publishedAt || '发布时间未知'}</span>
                  </div>
                  <h2 className="m-0 text-lg">{selectedItem.title}</h2>
                  <div className="dash-conclusion-banner">
                    {selectedItem.diagnosis?.conclusion}
                  </div>
                </div>
              </div>
              <div className="flex gap-8 flex-wrap">
                <button className="btn btn-sm" onClick={() => setEditOpen((v) => !v)}>
                  {editOpen ? '收起补录' : '✏️ 补录指标'}
                </button>
                {selectedItem.slug && selectedItem.linkType === 'episode' && (
                  <button className="btn btn-sm btn-primary" onClick={() => onOpenEpisode(selectedItem.slug, 'metrics')}>
                    🎬 打开剧集工作台
                  </button>
                )}
                {selectedItem.slug && selectedItem.linkType === 'article' && (
                  <button className="btn btn-sm btn-primary" onClick={() => onOpenArticle(selectedItem.slug, 'publish')}>
                    📝 打开文章工作台
                  </button>
                )}
                {selectedItem.linkType === 'toutiao' && onOpenToutiao && (
                  <button className="btn btn-sm btn-primary" onClick={() => onOpenToutiao(selectedItem.slug || undefined)}>
                    🗞️ 打开头条工作台
                  </button>
                )}
                <button className="btn btn-sm btn-ghost" onClick={() => setSubView('works')}>
                  ← 返回作品列表
                </button>
              </div>
            </div>

            {/* 4 个关键数字及全账号排名 */}
            <div className="kpi-grid mt-16 mb-0">
              <div className="kpi-card cursor-default">
                <div className="kpi-label">播放 / 阅读量</div>
                <div className="kpi-value">{formatCompact(selectedItem.views)}</div>
                <div className="kpi-hint">
                  {selectedItem.ranks?.views
                    ? `平台排名 #${selectedItem.ranks.views.rank} / ${selectedItem.ranks.views.total}`
                    : '暂无播放排名'}
                </div>
              </div>
              <div className="kpi-card cursor-default">
                <div className="kpi-label">每千播放涨粉</div>
                <div className="kpi-value">
                  {selectedItem.followersPer1kViews != null ? selectedItem.followersPer1kViews : '--'}
                </div>
                <div className="kpi-hint">
                  {selectedItem.ranks?.followersPer1kViews
                    ? `平台排名 #${selectedItem.ranks.followersPer1kViews.rank} / ${selectedItem.ranks.followersPer1kViews.total}`
                    : '需同时有播放与涨粉数据'}
                </div>
              </div>
              <div className="kpi-card cursor-default">
                <div className="kpi-label">综合互动分</div>
                <div className="kpi-value">
                  {selectedItem.weightedScore != null ? selectedItem.weightedScore : '--'}
                </div>
                <div className="kpi-hint">
                  {selectedItem.ranks?.weightedScore
                    ? `平台排名 #${selectedItem.ranks.weightedScore.rank} / ${selectedItem.ranks.weightedScore.total}`
                    : '暂无互动排名'}
                </div>
              </div>
              <div className="kpi-card cursor-default">
                <div className="kpi-label">
                  {selectedItem.platform === 'wechat_mp' ? '流量主 RPM' : selectedItem.platform === 'toutiao' ? '点击率 / 收益' : '完播率'}
                </div>
                <div className="kpi-value">
                  {selectedItem.platform === 'wechat_mp'
                    ? selectedItem.rpm != null
                      ? `¥${selectedItem.rpm}`
                      : '--'
                    : selectedItem.platform === 'toutiao'
                    ? selectedItem.coverCtr != null
                      ? `${selectedItem.coverCtr}%`
                      : selectedItem.revenueYuan != null
                      ? `¥${selectedItem.revenueYuan}`
                      : '--'
                    : selectedItem.completionRate != null
                    ? `${selectedItem.completionRate}%`
                    : '--'}
                </div>
                <div className="kpi-hint">
                  {selectedItem.platform === 'wechat_mp'
                    ? selectedItem.ranks?.rpm
                      ? `排名 #${selectedItem.ranks.rpm.rank} / ${selectedItem.ranks.rpm.total}`
                      : '暂无 RPM 排名'
                    : selectedItem.platform === 'toutiao'
                    ? selectedItem.revenueYuan != null
                      ? `收益 ¥${selectedItem.revenueYuan}${selectedItem.rpm != null ? ` · RPM ¥${selectedItem.rpm}` : ''}`
                      : '可在补录指标填入点击率与收益'
                    : selectedItem.ranks?.completionRate
                    ? `排名 #${selectedItem.ranks.completionRate.rank} / ${selectedItem.ranks.completionRate.total}`
                    : '暂无完播排名'}
                </div>
              </div>
            </div>

            {editOpen && (
              <div className="card-subtle mt-16 flex-col gap-12">
                <div className="fw-medium">快速补录实测指标（更新后自动写入今日快照并重算排名）</div>
                <div className="form-grid-3">
                  {[
                    ['views', '播放 / 阅读量'],
                    ['followersGain', '涨粉数'],
                    ['likes', '点赞'],
                    ['collects', '收藏'],
                    ['comments', '评论'],
                    ['shares', '转发 / 分享'],
                    ...(selectedItem.platform === 'toutiao' || selectedItem.platform === 'wechat_mp'
                      ? [
                          ['coverCtr', '点击率 CTR (%)'],
                          ['revenueYuan', '收益 (¥)'],
                          ['rpm', '千次阅读单价 RPM (¥)'],
                        ]
                      : [
                          ['completionRate', '完播率 (%)'],
                          ['fiveSecRate', '5秒完播率 (%)'],
                          ['twoSecBounce', '2秒跳出率 (%)'],
                        ]),
                  ].map(([k, label]) => (
                    <div className="field" key={k}>
                      <label className="field-label">{label}</label>
                      <input
                        className="input"
                        type="number"
                        step="any"
                        value={editForm[k] || ''}
                        onChange={(e) => setEditForm((f) => ({ ...f, [k]: e.target.value }))}
                      />
                    </div>
                  ))}
                </div>
                <div className="flex justify-end gap-8">
                  <button className="btn btn-sm" onClick={() => setEditOpen(false)}>取消</button>
                  <button className="btn btn-sm btn-primary" disabled={savingEdit} onClick={handleSaveItemEdit}>
                    {savingEdit ? '保存中...' : '保存并刷新诊断'}
                  </button>
                </div>
              </div>
            )}
          </div>

          {/* 4 个详情标签页：概览 / 流量 / 内容 / 观众 */}
          <div className="card">
            <div className="tabs mb-16">
              <button className={`tab-btn ${detailTab === 'overview' ? 'active' : ''}`} onClick={() => setDetailTab('overview')}>
                概览与诊断
              </button>
              <button className={`tab-btn ${detailTab === 'traffic' ? 'active' : ''}`} onClick={() => setDetailTab('traffic')}>
                流量与来源
              </button>
              <button className={`tab-btn ${detailTab === 'content' ? 'active' : ''}`} onClick={() => setDetailTab('content')}>
                内容表现（留存）
              </button>
              <button className={`tab-btn ${detailTab === 'audience' ? 'active' : ''}`} onClick={() => setDetailTab('audience')}>
                观众与互动
              </button>
            </div>

            {detailTab === 'overview' && (
              <div className="form-grid-2">
                <div className="card-subtle">
                  <div className="text-xs text-muted mb-4">一条亮点</div>
                  <div className="text-base lh-normal">{selectedItem.diagnosis?.highlight}</div>
                </div>
                <div className="card-subtle">
                  <div className="text-xs text-muted mb-4">一条问题</div>
                  <div className="text-base lh-normal">{selectedItem.diagnosis?.issue}</div>
                </div>
                <div className="card-subtle" style={{ gridColumn: '1 / -1' }}>
                  <div className="text-xs text-muted mb-4">一条下一步建议</div>
                  <div className="text-base lh-normal fw-medium text-accent">{selectedItem.diagnosis?.nextStep}</div>
                </div>
              </div>
            )}

            {detailTab === 'traffic' && (
              <div className="flex-col gap-12">
                {selectedItem.trafficSources && selectedItem.trafficSources.length > 0 ? (
                  selectedItem.trafficSources.map((ts, i) => (
                    <div key={i} className="flex justify-between items-center card-subtle">
                      <span>{ts.name}</span>
                      <span className="font-mono">{ts.pct != null ? `${ts.pct}%` : formatCompact(ts.count)}</span>
                    </div>
                  ))
                ) : (
                  <div className="text-muted text-sm">
                    当前平台接口未返回流量来源与搜索词明细（保持留空，不估算）。可通过 <code className="inline-code">POST /api/dashboard/ingest</code> 传入 <code className="inline-code">trafficSources</code> 字段补充。
                    {selectedItem.recommend48h != null && (
                      <div className="mt-8 text-soft">
                        公众号已记录：48h 推荐 {selectedItem.recommend48h} · 7d 搜一搜 {selectedItem.search7d ?? '--'}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}

            {detailTab === 'content' && (
              <div className="flex-col gap-12">
                <div className="form-grid-3">
                  <div className="card-subtle">
                    <div className="text-xs text-muted">完播率</div>
                    <div className="text-lg font-mono mt-4">{selectedItem.completionRate != null ? `${selectedItem.completionRate}%` : '--'}</div>
                  </div>
                  <div className="card-subtle">
                    <div className="text-xs text-muted">5 秒完播率</div>
                    <div className="text-lg font-mono mt-4">{selectedItem.fiveSecRate != null ? `${selectedItem.fiveSecRate}%` : '--'}</div>
                  </div>
                  <div className="card-subtle">
                    <div className="text-xs text-muted">2 秒跳出率</div>
                    <div className="text-lg font-mono mt-4">{selectedItem.twoSecBounce != null ? `${selectedItem.twoSecBounce}%` : '--'}</div>
                  </div>
                </div>
                {(!selectedItem.retentionCurve || selectedItem.retentionCurve.length === 0) && (
                  <div className="text-xs text-muted">
                    留存曲线与同类作者对比线未从官方开放接口读到，支持通过快照导入接口写入 <code className="inline-code">retentionCurve</code>。
                  </div>
                )}
              </div>
            )}

            {detailTab === 'audience' && (
              <div className="flex-col gap-12">
                <div className="form-grid-2">
                  <div className="card-subtle">
                    <div className="text-xs text-muted">互动明细</div>
                    <div className="text-base font-mono mt-4">
                      赞 {formatCompact(selectedItem.likes)} · 藏 {formatCompact(selectedItem.collects)} · 评{' '}
                      {formatCompact(selectedItem.comments)} · 转 {formatCompact(selectedItem.shares)}
                    </div>
                  </div>
                  <div className="card-subtle">
                    <div className="text-xs text-muted">涨粉与互动率</div>
                    <div className="text-base font-mono mt-4">
                      涨粉 {formatCompact(selectedItem.followersGain)} · 互动率{' '}
                      {selectedItem.engagementRate != null ? `${selectedItem.engagementRate}%` : '--'}
                    </div>
                  </div>
                </div>
                {(!selectedItem.audience || Object.keys(selectedItem.audience).length === 0) && (
                  <div className="text-xs text-muted">
                    观众性别、年龄、城市、兴趣画像未从开放接口返回（保持留空，不编造）。
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {modalTab && (
        <DashboardIngestModal
          platforms={dash.platforms}
          initialTab={modalTab}
          defaultPlatform={platform}
          onClose={() => setModalTab(null)}
          onSuccess={(msg) => {
            onToast(msg);
            loadDashboard(platform);
          }}
        />
      )}
    </div>
  );
};
