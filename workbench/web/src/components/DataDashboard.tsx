import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { useStore } from '../store';
import type { DashboardItem, DashboardResponse, DashboardTomorrowCandidate } from '../types';
import { CategoryBarChart, DailyTrendChart, PerformanceScatterChart, formatCompact } from './DashboardCharts';
import { DashboardIngestModal } from './DashboardIngestModal';
import { GradeBadge } from './GradeBadge';

type SubView = 'control' | 'works' | 'categories' | 'data' | 'detail';
type DetailTab = 'overview' | 'traffic' | 'content' | 'audience';
type SortKey = 'followersPer1kViews' | 'views' | 'followersGain' | 'weightedScore' | 'likes' | 'collects' | 'comments' | 'shares' | 'completionRate' | 'publishedAt';

interface Props {
  onOpenEpisode: (slug: string, tab?: 'script' | 'publish' | 'metrics') => void;
  onOpenArticle: (slug: string, tab?: 'edit' | 'publish') => void;
  onCreateEpisodeFromTopic: (prefill: { slug?: string; title?: string; topic?: string; contentTrack?: string }) => void;
  onToast: (msg: string) => void;
}

function readinessBadgeClass(readiness: string): string {
  if (readiness === 'scheduled') return 'badge-accent';
  if (readiness === 'ready') return 'badge-ok';
  if (readiness === 'needs_render' || readiness === 'needs_build') return 'badge-warn';
  return 'badge-neutral';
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
  onOpenEpisode,
  onOpenArticle,
  onCreateEpisodeFromTopic,
  onToast,
}) => {
  const [platform, setPlatform] = useState<string>('all');
  const [subView, setSubView] = useState<SubView>('control');
  const [controlMode, setControlMode] = useState<'today' | 'review'>('today');
  const [worksMode, setWorksMode] = useState<'grid' | 'table'>('grid');
  const [catFilter, setCatFilter] = useState<string>('all');
  const [search, setSearch] = useState('');
  const [sortKey, setSortKey] = useState<SortKey>('followersPer1kViews');
  const [sortAsc, setSortAsc] = useState(false);

  const [dash, setDash] = useState<DashboardResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const [selectedItemKey, setSelectedItemKey] = useState<string | null>(null);
  const [detailTab, setDetailTab] = useState<DetailTab>('overview');
  const [editOpen, setEditOpen] = useState(false);
  const [editForm, setEditForm] = useState<Record<string, string>>({});
  const [savingEdit, setSavingEdit] = useState(false);

  const [modalTab, setModalTab] = useState<'ingest' | 'add_platform' | 'api_guide' | null>(null);
  const [recBusyKey, setRecBusyKey] = useState<string | null>(null);
  const [confirmArchiveKey, setConfirmArchiveKey] = useState<string | null>(null);

  const episodeRefreshSignal = useStore((s) => s.episodeRefreshSignal);

  const loadDashboard = useCallback(async (targetPlatform = platform) => {
    try {
      const res = await api.getDashboard(targetPlatform);
      setDash(res);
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
      for (const k of ['views', 'followersGain', 'likes', 'collects', 'comments', 'shares', 'completionRate', 'fiveSecRate', 'twoSecBounce']) {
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
          <button
            className="btn btn-sm btn-ghost-danger"
            disabled={busy}
            onClick={() => setConfirmArchiveKey(key)}
            title="彻底不发了，直接归档"
          >
            归档
          </button>
        )}
      </div>
    );
  };

  return (
    <div className="dash-root">
      {/* Header */}
      <div className="page-header mb-16">
        <div>
          <div className="page-eyebrow">
            {dash.latestSnapshotDate ? `最新快照 ${dash.latestSnapshotDate}` : '尚未生成快照'}
          </div>
          <h1 className="page-title">今日总控台</h1>
        </div>
        <div className="header-actions">
          <button className="btn btn-primary" disabled={syncing} onClick={() => handleSync()}>
            {syncing ? '⏳ 同步中...' : '🔄 一键同步数据'}
          </button>
          <button className="btn" onClick={() => setModalTab('ingest')}>
            📥 导入/录入快照
          </button>
          <button className="btn btn-ghost" onClick={() => setModalTab('add_platform')}>
            ➕ 接入新平台
          </button>
        </div>
      </div>

      {/* Platform Switcher Bar */}
      <div className="dash-platform-bar mb-16">
        <button
          className={`dash-plat-pill ${platform === 'all' ? 'active' : ''}`}
          onClick={() => { setPlatform('all'); setCatFilter('all'); }}
        >
          <span>🌐 全部平台</span>
          <span className="dash-plat-count">{dash.platforms.reduce((s, p) => s + p.stats.count, 0)}</span>
        </button>
        {dash.platforms.map((p) => (
          <button
            key={p.id}
            className={`dash-plat-pill ${platform === p.id ? 'active' : ''}`}
            onClick={() => { setPlatform(p.id); setCatFilter('all'); }}
          >
            <span className="dash-color-dot" style={{ background: p.color }} />
            <span>{p.name}</span>
            <span className="dash-plat-count">{p.stats.count}</span>
          </button>
        ))}
        <button className="dash-plat-pill dash-plat-add" onClick={() => setModalTab('add_platform')}>
          + 扩展平台
        </button>
      </div>

      {/* Sub-Navigation Tabs (5 Views matching reference) */}
      <div className="tabs mb-16">
        <button className={`tab-btn ${subView === 'control' ? 'active' : ''}`} onClick={() => setSubView('control')}>
          🧭 总控首页
        </button>
        <button className={`tab-btn ${subView === 'works' ? 'active' : ''}`} onClick={() => setSubView('works')}>
          🎬 作品 ({allItems.length})
        </button>
        <button className={`tab-btn ${subView === 'categories' ? 'active' : ''}`} onClick={() => setSubView('categories')}>
          🏷️ 分类 ({dash.categories.length})
        </button>
        <button className={`tab-btn ${subView === 'data' ? 'active' : ''}`} onClick={() => setSubView('data')}>
          📈 数据与散点图
        </button>
        {selectedItem && (
          <button className={`tab-btn ${subView === 'detail' ? 'active' : ''}`} onClick={() => setSubView('detail')}>
            🔍 单条详情 · {selectedItem.title.slice(0, 12)}
          </button>
        )}
      </div>

      {/* ==================== 1. 总控首页 ==================== */}
      {subView === 'control' && (
        <div className="flex-col gap-20">
          <div className="control-mode-bar">
            <button
              type="button"
              className={`filter-pill ${controlMode === 'today' ? 'active' : ''}`}
              onClick={() => setControlMode('today')}
            >
              🎯 今日决策
            </button>
            <button
              type="button"
              className={`filter-pill ${controlMode === 'review' ? 'active' : ''}`}
              onClick={() => setControlMode('review')}
            >
              📊 数据复盘
            </button>
          </div>

          {/* 今日已发 & 明日发什么（首屏一目了然） */}
          {controlMode === 'today' && (dash.todayPublished || dash.tomorrowPlan) && (
            <div className="dash-brief-section">
              {/* 今天发了什么 */}
              {dash.todayPublished && (
                <div className="card dash-today-card">
                  <div className="flex justify-between items-center flex-wrap gap-10 mb-10">
                    <div className="flex items-center gap-8 flex-wrap">
                      <span className="fw-strong text-md">📅 今天发了什么</span>
                      <span className="text-xs text-muted">{dash.todayPublished.dateLabel}</span>
                      <span className={`badge ${dash.todayPublished.totalCount > 0 ? 'badge-ok' : 'badge-warn'}`}>
                        今日共 {dash.todayPublished.totalCount} 条
                      </span>
                    </div>
                    <div className="dash-today-pills">
                      {dash.todayPublished.platformSummary.map((ps) => (
                        <span key={ps.platform} className={`dash-today-pill status-${ps.status}`}>
                          <span className="dash-color-dot" style={{ background: ps.color }} />
                          <span>{ps.name}</span>
                          <span className="fw-medium">{ps.statusLabel}</span>
                        </span>
                      ))}
                    </div>
                  </div>
                  {dash.todayPublished.items.length === 0 ? (
                    <div className="text-sm text-muted">
                      今天（北京时间 {dash.todayPublished.dateBjt}）暂未检测到已发布或已推送草稿的内容；如果你刚在手机/网页端发布，可点击右上角「一键同步数据」或在对应剧集/文章标记已发布。
                    </div>
                  ) : (
                    <div className="dash-today-list">
                      {dash.todayPublished.items.map((ti) => (
                        <div
                          key={`${ti.platform}:${ti.id}`}
                          className="dash-today-row cursor-pointer"
                          onClick={() => {
                            const found = allItems.find((x) => x.platform === ti.platform && (x.id === ti.id || (ti.slug && x.slug === ti.slug)));
                            if (found) openDetail(found);
                            else if (ti.linkType === 'episode' && ti.slug) onOpenEpisode(ti.slug, 'publish');
                            else if (ti.linkType === 'article' && ti.slug) onOpenArticle(ti.slug, 'publish');
                          }}
                        >
                          <div className="dash-today-thumb">
                            {ti.coverUrl ? <img src={ti.coverUrl} alt={ti.title} /> : ti.platformName}
                          </div>
                          <div className="flex-1 min-w-0 flex-col gap-4">
                            <div className="flex items-center gap-6">
                              <span className="badge" style={{ borderColor: ti.platformColor, color: ti.platformColor }}>
                                {ti.platformName}
                              </span>
                              <span className={`badge ${ti.status === 'published' ? 'badge-ok' : 'badge-accent'}`}>
                                {ti.statusLabel}
                              </span>
                              <span className="text-xs text-muted ml-auto nowrap">
                                {ti.publishedAt ? ti.publishedAt.slice(11, 16) || ti.publishedAt : ''}
                              </span>
                            </div>
                            <div className="fw-medium text-base truncate" title={ti.title}>{ti.title}</div>
                            <div className="text-xs text-muted flex gap-10">
                              <span>{ti.category}</span>
                              {ti.views != null && <span>播/读 {formatCompact(ti.views)}</span>}
                              {ti.likes != null && <span>赞 {formatCompact(ti.likes)}</span>}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* 下一步发什么（今日未发优先 / 已发切明日） */}
              {dash.tomorrowPlan && dash.tomorrowPlan.platforms.length > 0 && (
                <div className="flex-col gap-10">
                  <div className="flex justify-between items-center flex-wrap gap-8">
                    <div className="flex items-center gap-8 flex-wrap">
                      <span className="fw-strong text-md">{dash.tomorrowPlan.sectionTitle || '🚀 明天发什么（按平台推荐）'}</span>
                      <span className="text-xs text-muted">{dash.tomorrowPlan.dateLabel}</span>
                    </div>
                    <span className="text-xs text-muted">综合排期、成片/排版就绪度、新鲜度、爆款权重与历史类目效率自动排序</span>
                  </div>
                  <div className="dash-tomorrow-grid">
                    {dash.tomorrowPlan.platforms.map((tp) => (
                      <div
                        key={tp.platform}
                        className="dash-tomorrow-card"
                        style={{ borderTopColor: tp.color }}
                      >
                        <div className="flex justify-between items-center gap-8">
                          <div className="flex items-center gap-6 flex-wrap">
                            <span className="dash-color-dot" style={{ background: tp.color }} />
                            <span className="fw-strong text-md">{tp.name}</span>
                            {tp.targetDateLabel && (
                              <span className={`badge ${tp.targetDay === 'today' ? 'badge-ok' : 'badge-neutral'}`}>
                                {tp.targetDateLabel}
                              </span>
                            )}
                            <span className="text-xs text-muted">就绪 {tp.pendingReadyCount}</span>
                            {(tp.dismissedCount || 0) > 0 && (
                              <button
                                className="btn btn-sm btn-ghost"
                                style={{ height: 22, padding: '0 6px', fontSize: 11 }}
                                disabled={recBusyKey === `restore:${tp.platform}`}
                                onClick={() => handleRestoreDismissed(tp.platform)}
                                title="恢复该平台被跳过的推荐"
                              >
                                ↩️ 恢复已跳过 ({tp.dismissedCount})
                              </button>
                            )}
                          </div>
                          <span className="text-xs text-muted font-mono">{tp.recommendedWindow}</span>
                        </div>

                        <div className="text-xs text-muted">{tp.strategyHint}</div>

                        {tp.warning && (
                          <div className="alert-item alert-warn">{tp.warning}</div>
                        )}

                        {tp.slots && tp.slots.length > 0 ? (
                          <div className="flex-col gap-10">
                            {tp.slots.map((slot) => (
                              <div key={slot.slotId} className="dash-rec-hero">
                                <div className="flex justify-between items-center gap-6 flex-wrap">
                                  <div className="flex items-center gap-6 flex-wrap">
                                    <span className={`badge ${slot.done ? 'badge-ok' : 'badge-accent'}`}>
                                      {slot.slotLabel}
                                    </span>
                                    <span className="text-xs text-muted font-mono">{slot.timeWindow}</span>
                                    {slot.candidate && (
                                      <>
                                        <GradeBadge scoreCard={slot.candidate.scoreCard} compact />
                                        <span className={`badge ${readinessBadgeClass(slot.candidate.readiness)}`}>
                                          {slot.candidate.readinessLabel}
                                        </span>
                                      </>
                                    )}
                                  </div>
                                  {slot.candidate && !slot.done && renderCandidateControls(slot.candidate, tp.platform)}
                                </div>
                                {slot.done ? (
                                  <div className="dash-slot-done">✅ {slot.doneLabel || '本槽位今日已完成'}</div>
                                ) : slot.candidate ? (
                                  <>
                                    <div className="dash-rec-hero-top">
                                      <div className="dash-rec-thumb">
                                        {slot.candidate.coverUrl ? (
                                          <img src={slot.candidate.coverUrl} alt={slot.candidate.title} />
                                        ) : (
                                          tp.name
                                        )}
                                      </div>
                                      <div className="flex-1 min-w-0 flex-col gap-4">
                                        <div className="dash-rec-title" title={slot.candidate.title}>{slot.candidate.title}</div>
                                        <div className="dash-rec-reasons">
                                          {slot.candidate.reasons.map((r, idx) => (
                                            <div key={idx}>• {r}</div>
                                          ))}
                                        </div>
                                      </div>
                                    </div>
                                    {slot.candidate.tip && (
                                      <div className="dash-rec-tip">💡 {slot.candidate.tip}</div>
                                    )}
                                  </>
                                ) : (
                                  <div className="text-xs text-muted">
                                    {slot.emptyHint || '暂无待发候选，建议前往「事件与观点」新建内容。'}
                                  </div>
                                )}
                              </div>
                            ))}
                          </div>
                        ) : tp.primary ? (
                          <div className="dash-rec-hero">
                            <div className="flex justify-between items-center gap-6">
                              <div className="flex items-center gap-6 flex-wrap">
                                <span className={`badge ${tp.targetDay === 'today' ? 'badge-ok' : 'badge-accent'}`}>
                                  {tp.primaryBadge || '明日首推'}
                                </span>
                                <GradeBadge scoreCard={tp.primary.scoreCard} compact />
                                <span className={`badge ${readinessBadgeClass(tp.primary.readiness)}`}>
                                  {tp.primary.readinessLabel}
                                </span>
                                <span className="flex items-center gap-4 text-xs text-muted">
                                  <span className="dash-color-dot" style={{ background: tp.primary.categoryColor }} />
                                  {tp.primary.category}
                                </span>
                              </div>
                              {renderCandidateControls(tp.primary, tp.platform)}
                            </div>
                            <div className="dash-rec-hero-top">
                              <div className="dash-rec-thumb">
                                {tp.primary.coverUrl ? (
                                  <img src={tp.primary.coverUrl} alt={tp.primary.title} />
                                ) : (
                                  tp.name
                                )}
                              </div>
                              <div className="flex-1 min-w-0 flex-col gap-4">
                                <div className="dash-rec-title" title={tp.primary.title}>{tp.primary.title}</div>
                                <div className="dash-rec-reasons">
                                  {tp.primary.reasons.map((r, idx) => (
                                    <div key={idx}>• {r}</div>
                                  ))}
                                </div>
                              </div>
                            </div>
                            {tp.primary.tip && (
                              <div className="dash-rec-tip">💡 {tp.primary.tip}</div>
                            )}
                          </div>
                        ) : (
                          <div className="card-subtle text-sm text-muted">
                            暂无待发候选，建议前往「事件与观点」或「爆款选题库」新建内容。
                          </div>
                        )}

                        {tp.backups.length > 0 && (
                          <div className="dash-rec-backup-list">
                            <div className="text-xs text-muted">备选推荐（{tp.backups.length}）</div>
                            {tp.backups.map((bk, idx) => (
                              <div key={`${bk.slug}-${idx}`} className="dash-rec-backup-row">
                                <div className="flex items-center gap-6 flex-1 min-w-0">
                                  <GradeBadge scoreCard={bk.scoreCard} compact />
                                  <span className={`badge ${readinessBadgeClass(bk.readiness)}`}>
                                    {bk.readinessLabel}
                                  </span>
                                  <span className="truncate" title={bk.title}>{bk.title}</span>
                                </div>
                                {renderCandidateControls(bk, tp.platform, true)}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {/* 分平台增长杠杆洞察 + 今日总结 + 核心 KPI + 平台卡片（数据复盘视图） */}
          {controlMode === 'review' && (<>
          {dash.platformInsights && dash.platformInsights.length > 0 && (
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
                {platform === 'wechat_mp' ? '流量主累计收入 / RPM' : '累计总互动（赞/藏/评/转）'}
              </div>
              <div className="kpi-value">
                {platform === 'wechat_mp' && kpis.totalRevenueYuan != null
                  ? `¥${kpis.totalRevenueYuan}`
                  : formatCompact(kpis.totalInteractions)}
              </div>
              <div className="kpi-hint">
                {platform === 'wechat_mp' && kpis.medianRpm != null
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

          {/* 今日选题 + 值得留意的提醒 */}
          {controlMode === 'today' && (
          <div className="split-2">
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
                <div className="kpi-label">{selectedItem.platform === 'wechat_mp' ? '流量主 RPM' : '完播率'}</div>
                <div className="kpi-value">
                  {selectedItem.platform === 'wechat_mp'
                    ? selectedItem.rpm != null
                      ? `¥${selectedItem.rpm}`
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
                    ['completionRate', '完播率 (%)'],
                    ['fiveSecRate', '5秒完播率 (%)'],
                    ['twoSecBounce', '2秒跳出率 (%)'],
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
