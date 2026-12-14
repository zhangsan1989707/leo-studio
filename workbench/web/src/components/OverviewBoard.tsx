import React, { useEffect, useMemo, useState } from 'react';
import type { EpisodeSummary, ThemeInfo } from '../types';
import {
  IconArchive,
  IconCheck,
  IconEdit,
  IconFilm,
  IconFolder,
  IconFolderSync,
  IconImage,
  IconPlay,
  IconPlus,
  IconRotateCcw,
  IconSend,
  IconUploadCheck,
  IconZap,
} from './Icons';

export type BoardView = 'douyin_pending' | 'wechat_pending' | 'published' | 'archived' | 'all';

interface Props {
  episodes: EpisodeSummary[];
  themes: ThemeInfo[];
  activeView: BoardView;
  onViewChange: (view: BoardView) => void;
  onOpenEpisode: (slug: string, initialTab?: 'script' | 'media' | 'publish' | 'metrics') => void;
  onNewEpisode: () => void;
  onBatchRender: () => void;
  onRenderEpisode: (slug: string) => void;
  onRenderCover: (slug: string) => void;
  onOpenStudio: () => void;
  onOpenFolder: (slug: string) => void;
  onMarkPublished: (slug: string, platform: 'douyin' | 'wechat' | 'all') => void;
  onUnpublish: (slug: string) => void;
  onArchive: (slug: string) => void;
  onOrganizeOut: () => void;
}

const TRACK_LABELS: Record<string, string> = {
  ai_tools: '开源项目',
  ai_frontier: 'AI 前沿',
  extreme_science: '硬核科普',
  history_deep: '深度历史',
  overseas_dub: '海外复刻',
};

export type EpisodeSort =
  | 'render_newest'
  | 'priority_first'
  | 'script_newest'
  | 'publish_newest'
  | 'duration_desc'
  | 'duration_asc'
  | 'title_asc';

const EPISODE_SORT_KEY = 'wb.episodes.sort';

export const OverviewBoard: React.FC<Props> = ({
  episodes,
  themes,
  activeView,
  onViewChange,
  onOpenEpisode,
  onNewEpisode,
  onBatchRender,
  onRenderEpisode,
  onRenderCover,
  onOpenStudio,
  onOpenFolder,
  onMarkPublished,
  onUnpublish,
  onArchive,
  onOrganizeOut,
}) => {
  const [renderFilter, setRenderFilter] = useState<'all' | 'ready' | 'need_render'>('all');
  const [pipelineFilter, setPipelineFilter] = useState<'all' | 'remotion' | 'y2d'>('all');
  const [sortBy, setSortBy] = useState<EpisodeSort>(() => {
    try {
      const saved = localStorage.getItem(EPISODE_SORT_KEY);
      if (
        saved === 'render_newest' ||
        saved === 'priority_first' ||
        saved === 'script_newest' ||
        saved === 'publish_newest' ||
        saved === 'duration_desc' ||
        saved === 'duration_asc' ||
        saved === 'title_asc'
      ) {
        return saved;
      }
    } catch {}
    return 'render_newest';
  });
  const [search, setSearch] = useState('');

  const handleSortChange = (next: EpisodeSort) => {
    setSortBy(next);
    try {
      localStorage.setItem(EPISODE_SORT_KEY, next);
    } catch {}
  };
  const [confirming, setConfirming] = useState<{ slug: string; action: 'publish' | 'archive' } | null>(null);

  useEffect(() => {
    if (!confirming) return;
    const timer = setTimeout(() => setConfirming(null), 5000);
    return () => clearTimeout(timer);
  }, [confirming]);

  const themeMap = useMemo(() => {
    const m: Record<string, ThemeInfo> = {};
    themes.forEach((t) => (m[t.id] = t));
    return m;
  }, [themes]);

  const stats = useMemo(() => {
    let douyinPending = 0;
    let douyinReady = 0;
    let wechatPending = 0;
    let wechatReady = 0;
    let published = 0;
    let archived = 0;

    for (const ep of episodes) {
      const bucket = ep.render.outBucket || 'pending';
      if (bucket === 'published') {
        published++;
      } else if (bucket === 'archived') {
        archived++;
      } else if (ep.primaryPlatform === 'douyin') {
        douyinPending++;
        if (ep.render.hasFinal) douyinReady++;
      } else {
        wechatPending++;
        if (ep.render.hasFinal) wechatReady++;
      }
    }
    const now = new Date();
    const todayPrefix = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`;
    let dyToday = 0;
    let wxToday = 0;
    let dyLastTs = 0;
    let wxLastTs = 0;
    const parseTs = (raw: string): number => {
      if (!raw) return 0;
      const norm = raw.trim().replace(' ', 'T');
      const t = Date.parse(norm.length === 10 ? `${norm}T12:00:00` : norm);
      return Number.isNaN(t) ? 0 : t;
    };
    for (const ep of episodes) {
      const dp = ep.meta.platforms.douyin;
      if (dp.published && dp.publishedAt) {
        if (dp.publishedAt.startsWith(todayPrefix)) dyToday++;
        const ts = parseTs(dp.publishedAt);
        if (ts > dyLastTs) dyLastTs = ts;
      }
      const wp = ep.meta.platforms.wechat;
      if (wp.published && wp.publishedAt) {
        if (wp.publishedAt.startsWith(todayPrefix)) wxToday++;
        const ts = parseTs(wp.publishedAt);
        if (ts > wxLastTs) wxLastTs = ts;
      }
    }
    const hoursSince = (ts: number) => (ts > 0 ? Number(((now.getTime() - ts) / 3600000).toFixed(1)) : null);

    return {
      total: episodes.length,
      douyinPending,
      douyinReady,
      wechatPending,
      wechatReady,
      published,
      archived,
      dyToday,
      wxToday,
      dyHoursSince: hoursSince(dyLastTs),
      wxHoursSince: hoursSince(wxLastTs),
    };
  }, [episodes]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return episodes
      .filter((ep) => {
        const bucket = ep.render.outBucket || 'pending';
        if (activeView === 'douyin_pending') {
          if (bucket !== 'pending' || ep.primaryPlatform !== 'douyin') return false;
        } else if (activeView === 'wechat_pending') {
          if (bucket !== 'pending' || ep.primaryPlatform !== 'wechat') return false;
        } else if (activeView === 'published') {
          if (bucket !== 'published') return false;
        } else if (activeView === 'archived') {
          if (bucket !== 'archived') return false;
        }

        if (renderFilter === 'ready' && !ep.render.hasFinal) return false;
        if (renderFilter === 'need_render' && ep.render.status === 'ready') return false;
        if (pipelineFilter !== 'all' && (ep.pipeline || 'remotion') !== pipelineFilter) return false;

        if (q) {
          const hay = `${ep.title} ${ep.shortTitle} ${ep.slug} ${ep.topic} ${(ep.tags || []).join(' ')}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .sort((a, b) => {
        const durA = a.render.actualDurationSec ?? a.estDurationSec ?? 0;
        const durB = b.render.actualDurationSec ?? b.estDurationSec ?? 0;
        if (sortBy === 'priority_first') {
          const rank = (p?: string) => (p === 'S' ? 0 : p === 'A' ? 1 : p === 'B' ? 2 : 3);
          const diff = rank(a.meta.recommendation?.priority) - rank(b.meta.recommendation?.priority);
          if (diff !== 0) return diff;
          return (b.render.finalMtime || b.render.scriptMtime || 0) - (a.render.finalMtime || a.render.scriptMtime || 0);
        }
        if (sortBy === 'script_newest') {
          return (b.render.scriptMtime || 0) - (a.render.scriptMtime || 0);
        }
        if (sortBy === 'publish_newest') {
          const parsePub = (ep: EpisodeSummary) => {
            const dates = [ep.meta.platforms.douyin.publishedAt, ep.meta.platforms.wechat.publishedAt].filter(Boolean);
            let maxTs = 0;
            for (const raw of dates) {
              const norm = raw.trim().replace(' ', 'T');
              const ts = Date.parse(norm.length === 10 ? `${norm}T12:00:00` : norm);
              if (!Number.isNaN(ts) && ts > maxTs) maxTs = ts;
            }
            return maxTs;
          };
          const pubDiff = parsePub(b) - parsePub(a);
          if (pubDiff !== 0) return pubDiff;
          return (b.render.finalMtime || b.render.scriptMtime || 0) - (a.render.finalMtime || a.render.scriptMtime || 0);
        }
        if (sortBy === 'duration_desc') return durB - durA;
        if (sortBy === 'duration_asc') return durA - durB;
        if (sortBy === 'title_asc') {
          return (a.title || a.slug).localeCompare(b.title || b.slug, 'zh-Hans-CN');
        }
        // 默认 render_newest：已成片优先，且按最新渲染时间（finalMtime）倒序，未渲染按脚本时间倒序
        const readyA = a.render.hasFinal ? 1 : 0;
        const readyB = b.render.hasFinal ? 1 : 0;
        if (readyA !== readyB) return readyB - readyA;
        if (readyA && readyB) {
          const renderDiff = (b.render.finalMtime || 0) - (a.render.finalMtime || 0);
          if (renderDiff !== 0) return renderDiff;
        }
        return (b.render.scriptMtime || 0) - (a.render.scriptMtime || 0);
      });
  }, [episodes, activeView, renderFilter, pipelineFilter, sortBy, search]);

  const viewMeta: Record<BoardView, { eyebrow: string; title: string; desc: string }> = {
    douyin_pending: {
      eyebrow: 'DOUYIN · OPEN SOURCE TRACK',
      title: '抖音待发队列（开源项目 / AI 前沿）',
      desc: '成片就绪后点「目录」拖进抖音创作者中心，发完点「标为已发」自动移入 out/已发布/',
    },
    wechat_pending: {
      eyebrow: 'WECHAT CHANNELS · SCIENCE TRACK',
      title: '微信视频号待发队列（科普 / 历史）',
      desc: '主打 30–50 岁高分享硬核科普与反常识题材，发完点「标为已发」自动移入 out/已发布/',
    },
    published: {
      eyebrow: 'ARCHIVE · PUBLISHED VAULT',
      title: '已发布归档库（out/已发布/）',
      desc: '所有已发布成片、封面与文案统一收纳于此，支持随时回看、重渲封面或移回待发',
    },
    archived: {
      eyebrow: 'COLD STORAGE',
      title: '废弃 / 撞题归档（out/归档/）',
      desc: '已淘汰或撞题的历史剧集，保留脚本与素材记录',
    },
    all: {
      eyebrow: 'ALL EPISODES',
      title: '全量剧集总控台',
      desc: '按平台、渲染状态与目录归属统一查看全部剧集',
    },
  };

  const currentMeta = viewMeta[activeView];

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-eyebrow">{currentMeta.eyebrow}</div>
          <h1 className="page-title">{currentMeta.title}</h1>
          <p className="page-subtitle">{currentMeta.desc}</p>
        </div>
        <div className="header-actions">
          <button className="btn" onClick={onOrganizeOut} title="自动归位 out/ 下的已发布和重复目录">
            <IconFolderSync size={14} />
            整理目录
          </button>
          <button className="btn" onClick={onOpenStudio} title="启动 Remotion Studio 实时预览">
            <IconFilm size={14} />
            Studio
          </button>
          <button className="btn" onClick={onBatchRender} title="批量增量渲染未完成剧集">
            <IconZap size={14} />
            批量渲染
          </button>
          <button className="btn btn-primary" onClick={onNewEpisode}>
            <IconPlus size={14} />
            新建剧集
          </button>
        </div>
      </div>

      {/* 今日发布节奏护栏条（防同日连发摊薄流量） */}
      <div className="card mb-14" style={{ padding: '10px 14px' }}>
        <div className="flex justify-between items-center flex-wrap gap-10 text-sm">
          <div className="flex items-center gap-8 flex-wrap">
            <span className="badge badge-douyin">📡 抖音今日已发 {stats.dyToday}/2</span>
            <span className="text-muted">
              黄金窗 12:30–13:20 / 19:00–21:00
              {stats.dyHoursSince != null && (
                <>
                  {' · '}距上次{' '}
                  <strong style={{ color: stats.dyHoursSince < 6 ? 'var(--amber)' : 'var(--green)' }}>
                    {stats.dyHoursSince}h
                  </strong>
                  {stats.dyHoursSince < 6 ? '（建议间隔 ≥6h）' : '（可发）'}
                </>
              )}
            </span>
          </div>
          <div className="flex items-center gap-8 flex-wrap">
            <span className="badge badge-wechat">💬 视频号今日已发 {stats.wxToday}/2</span>
            <span className="text-muted">
              黄金窗 12:00–12:30 / 21:00–22:00
              {stats.wxHoursSince != null && (
                <>
                  {' · '}距上次{' '}
                  <strong style={{ color: stats.wxHoursSince < 9 ? 'var(--amber)' : 'var(--green)' }}>
                    {stats.wxHoursSince}h
                  </strong>
                  {stats.wxHoursSince < 9 ? '（建议间隔 ≥9h）' : '（可发）'}
                </>
              )}
            </span>
          </div>
        </div>
      </div>

      {/* 顶部交互式 KPI 切换卡 */}
      <div className="kpi-grid">
        <div
          className={`kpi-card ${activeView === 'douyin_pending' ? 'kpi-active' : ''}`}
          onClick={() => onViewChange('douyin_pending')}
        >
          <div className="kpi-label">📡 抖音待发（开源项目）</div>
          <div className="kpi-value">
            {stats.douyinPending}
          </div>
          <div className="kpi-hint">其中 {stats.douyinReady} 期成片可直接传</div>
        </div>

        <div
          className={`kpi-card ${activeView === 'wechat_pending' ? 'kpi-active' : ''}`}
          onClick={() => onViewChange('wechat_pending')}
        >
          <div className="kpi-label">💬 视频号待发（科普）</div>
          <div className="kpi-value">
            {stats.wechatPending}
          </div>
          <div className="kpi-hint">其中 {stats.wechatReady} 期成片可直接传</div>
        </div>

        <div
          className={`kpi-card ${activeView === 'published' ? 'kpi-active' : ''}`}
          onClick={() => onViewChange('published')}
        >
          <div className="kpi-label">📦 已发布归档</div>
          <div className="kpi-value">
            {stats.published}
          </div>
          <div className="kpi-hint">统一收口在 out/已发布/</div>
        </div>

        <div
          className={`kpi-card ${activeView === 'archived' ? 'kpi-active' : ''}`}
          onClick={() => onViewChange('archived')}
        >
          <div className="kpi-label">🗄️ 撞题 / 废弃归档</div>
          <div className="kpi-value">
            {stats.archived}
          </div>
          <div className="kpi-hint">out/归档/</div>
        </div>
      </div>

      {/* 筛选工具栏 */}
      <div className="toolbar">
        <div className="pill-group">
          <button
            className={`filter-pill ${activeView === 'douyin_pending' ? 'active-douyin' : ''}`}
            onClick={() => onViewChange('douyin_pending')}
          >
            抖音待发 ({stats.douyinPending})
          </button>
          <button
            className={`filter-pill ${activeView === 'wechat_pending' ? 'active-wechat' : ''}`}
            onClick={() => onViewChange('wechat_pending')}
          >
            视频号待发 ({stats.wechatPending})
          </button>
          <button
            className={`filter-pill ${activeView === 'published' ? 'active' : ''}`}
            onClick={() => onViewChange('published')}
          >
            已发布 ({stats.published})
          </button>
          <button
            className={`filter-pill ${activeView === 'all' ? 'active' : ''}`}
            onClick={() => onViewChange('all')}
          >
            全部 ({stats.total})
          </button>
        </div>

        <div className="flex gap-8 items-center flex-wrap">
          <select
            className="select"
            style={{ width: 146 }}
            title="排序方式"
            value={sortBy}
            onChange={(e) => handleSortChange(e.target.value as EpisodeSort)}
          >
            <option value="render_newest">最新渲染优先</option>
            <option value="priority_first">推荐优先级 S→B</option>
            <option value="script_newest">最近编辑脚本</option>
            <option value="publish_newest">最近发布优先</option>
            <option value="duration_desc">时长从长到短</option>
            <option value="duration_asc">时长从短到长</option>
            <option value="title_asc">标题名称 A-Z</option>
          </select>
          <select
            className="select"
            style={{ width: 128 }}
            value={pipelineFilter}
            onChange={(e) => setPipelineFilter(e.target.value as any)}
          >
            <option value="all">全部产线</option>
            <option value="remotion">原创动效</option>
            <option value="y2d">海外复刻 (y2d)</option>
          </select>
          <select
            className="select"
            style={{ width: 132 }}
            value={renderFilter}
            onChange={(e) => setRenderFilter(e.target.value as any)}
          >
            <option value="all">全部成片状态</option>
            <option value="ready">仅看已有成片</option>
            <option value="need_render">未渲染 / 需重渲</option>
          </select>
          <input
            className="input"
            style={{ width: 210 }}
            placeholder="搜索标题 / slug / 标签..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="card text-center p-48 text-muted">
          当前队列暂无匹配剧集
        </div>
      ) : (
        <div className="episode-grid">
          {filtered.map((ep) => {
            const theme = themeMap[ep.theme];
            const bucket = ep.render.outBucket || 'pending';
            const isDouyin = ep.primaryPlatform === 'douyin';
            const dur = ep.render.actualDurationSec ?? ep.estDurationSec;
            const isShort = ep.contentFormat !== 'deep' && ep.contentFormat !== 'tutorial';
            const durOver = isShort && dur > 60;
            const trackLabel = TRACK_LABELS[ep.contentTrack] || ep.contentTrack;

            return (
              <div
                className={`ep-card ${isDouyin ? 'ep-card-douyin' : 'ep-card-wechat'} ${
                  bucket === 'published' ? 'ep-card-published' : ''
                }`}
                key={ep.dirSlug}
              >
                <div className="ep-card-top">
                  <div
                    className="ep-thumb"
                    style={{ background: theme?.bg || 'var(--surface-2)', cursor: 'pointer' }}
                    onClick={() => onOpenEpisode(ep.dirSlug, ep.render.hasFinal ? 'publish' : 'script')}
                    title="点击打开剧集工作台"
                  >
                    {ep.render.coverUrl ? (
                      <img src={ep.render.coverUrl} alt={ep.title} loading="lazy" />
                    ) : (
                      <div
                        style={{
                          padding: 6,
                          textAlign: 'center',
                          fontSize: 10,
                          fontWeight: 700,
                          color: theme?.accent || 'var(--accent)',
                        }}
                      >
                        {ep.sceneCount} 镜
                        <br />
                        待渲染
                      </div>
                    )}
                    <span className="ep-thumb-dur" style={durOver ? { background: 'var(--red)' } : undefined}>
                      {dur}s
                    </span>
                  </div>

                  <div className="ep-info">
                    <div className="ep-meta-row">
                      <span className={`badge ${isDouyin ? 'badge-douyin' : 'badge-wechat'}`}>
                        {isDouyin ? '📡 抖音' : '💬 视频号'} · {trackLabel}
                      </span>
                      {bucket === 'published' && <span className="badge badge-ok">✓ 已归档</span>}
                      {bucket === 'archived' && <span className="badge badge-neutral">🗄️ 废弃归档</span>}
                      {bucket === 'pending' && ep.render.status === 'ready' && (
                        <span className="badge badge-ok">🎬 成片就绪</span>
                      )}
                      {bucket === 'pending' && ep.render.status === 'stale' && (
                        <span className="badge badge-warn">🔄 需重渲</span>
                      )}
                      {bucket === 'pending' && ep.render.status === 'none' && (
                        <span className="badge badge-neutral">未渲染</span>
                      )}
                    </div>

                    <h3
                      className="ep-title"
                      onClick={() => onOpenEpisode(ep.dirSlug, ep.render.hasFinal ? 'publish' : 'script')}
                    >
                      {ep.title}
                    </h3>

                    <div className="ep-path-line" title={ep.render.outRelPath || ep.dirSlug}>
                      📁 {ep.render.outRelPath || `out/${ep.dirSlug}`}
                    </div>

                    <div className="ep-meta-row">
                      {durOver && <span className="badge badge-err">⚠️ 超 60s 进 1-3min 池</span>}
                      {ep.validation.status === 'error' && (
                        <span className="badge badge-err">
                          ❌ {ep.validation.errorCount ?? ep.validation.errors.length} 错误
                        </span>
                      )}
                      {ep.validation.status === 'warn' && (
                        <span className="badge badge-warn">
                          ⚠️ {ep.validation.warnCount ?? ep.validation.warnings.length} 告警
                        </span>
                      )}
                      {ep.assets.missingClips > 0 && (
                        <span
                          className="badge badge-warn cursor-pointer"
                          onClick={() => onOpenEpisode(ep.dirSlug, 'media')}
                        >
                          🎞 缺 {ep.assets.missingClips} 镜头
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                {ep.meta.recommendation && (ep.meta.recommendation.reason || ep.meta.recommendation.benefit) && (() => {
                  const rec = ep.meta.recommendation!;
                  const p = (rec.priority || 'A').toUpperCase();
                  const pCls = p === 'S' ? 'rec-priority-s' : p === 'B' ? 'rec-priority-b' : 'rec-priority-a';
                  const pLabel = p === 'S' ? '🔥 S 级优先发' : p === 'B' ? '📌 B 级备选' : '✨ A 级推荐发';
                  return (
                    <div className={`rec-box ${pCls}`}>
                      <div className="rec-box-head">
                        <span className="rec-priority-tag">{pLabel}</span>
                        {rec.timing && <span className="rec-timing">⏰ {rec.timing}</span>}
                      </div>
                      {rec.reason && (
                        <div className="rec-row">
                          <span className="rec-label">为什么发</span>
                          <span>{rec.reason}</span>
                        </div>
                      )}
                      {rec.benefit && (
                        <div className="rec-row">
                          <span className="rec-label rec-label-benefit">带来什么</span>
                          <span>{rec.benefit}</span>
                        </div>
                      )}
                    </div>
                  );
                })()}

                <div className="ep-card-footer">
                  <div className="ep-card-utils">
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => onOpenFolder(ep.dirSlug)}
                      title="在 Finder 打开成片与封面目录"
                    >
                      <IconFolder size={13} />
                      目录
                    </button>
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => onRenderCover(ep.dirSlug)}
                      title="3 秒极速重渲 3:4 霓虹封面"
                    >
                      <IconImage size={13} />
                      封面
                    </button>
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => onOpenEpisode(ep.dirSlug, 'script')}
                      title="编辑分镜脚本与预检"
                    >
                      <IconEdit size={13} />
                      脚本
                    </button>
                  </div>

                  <div className="ep-card-actions">
                    {confirming?.slug === ep.dirSlug ? (
                      <div className="confirm-inline">
                        {confirming.action === 'publish' ? (
                          <button
                            className={`btn btn-sm ${isDouyin ? 'btn-douyin-solid' : 'btn-wechat-solid'}`}
                            onClick={() => {
                              setConfirming(null);
                              onMarkPublished(ep.dirSlug, ep.primaryPlatform);
                            }}
                          >
                            <IconCheck size={13} />
                            确认已发
                          </button>
                        ) : (
                          <button
                            className="btn btn-sm btn-danger-solid"
                            onClick={() => {
                              setConfirming(null);
                              onArchive(ep.dirSlug);
                            }}
                          >
                            <IconArchive size={13} />
                            确认废弃
                          </button>
                        )}
                        <button
                          className="btn btn-sm btn-ghost"
                          onClick={() => setConfirming(null)}
                        >
                          取消
                        </button>
                      </div>
                    ) : (
                      <>
                        <button
                          className="btn btn-sm"
                          onClick={() => onOpenEpisode(ep.dirSlug, 'publish')}
                          title="预览成片并一键复制发布文案"
                        >
                          <IconSend size={13} />
                          发布台
                        </button>

                        {!ep.render.hasFinal ? (
                          <button
                            className="btn btn-sm btn-primary"
                            onClick={() => onRenderEpisode(ep.dirSlug)}
                          >
                            <IconPlay size={13} />
                            渲染成片
                          </button>
                        ) : bucket === 'pending' ? (
                          <>
                            <button
                              className={`btn btn-sm ${isDouyin ? 'btn-douyin' : 'btn-wechat'}`}
                              onClick={() => setConfirming({ slug: ep.dirSlug, action: 'publish' })}
                              title="发完平台后点击，标记为已发布并自动移入 out/已发布/"
                            >
                              <IconUploadCheck size={13} />
                              标为已发
                            </button>
                            <button
                              className="btn btn-sm btn-ghost-danger btn-icon"
                              onClick={() => setConfirming({ slug: ep.dirSlug, action: 'archive' })}
                              title="不发布了，移入废弃归档 (out/归档/)"
                              aria-label="移入废弃归档"
                            >
                              <IconArchive size={13} />
                            </button>
                          </>
                        ) : (
                          <button
                            className="btn btn-sm"
                            onClick={() => onUnpublish(ep.dirSlug)}
                            title="移回 out/<slug> 待发目录"
                          >
                            <IconRotateCcw size={13} />
                            移回待发
                          </button>
                        )}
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
  );
};
