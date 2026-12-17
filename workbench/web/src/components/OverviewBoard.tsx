import React, { useEffect, useMemo, useState } from 'react';
import type { EpisodeSummary, ThemeInfo } from '../types';
import {
  IconArchive,
  IconCheck,
  IconFilm,
  IconFolderSync,
  IconPlay,
  IconPlus,
  IconRotateCcw,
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
  knowledge_docu: '横屏纪录片',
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
  const [pipelineFilter, setPipelineFilter] = useState<'all' | 'remotion' | 'y2d' | 'docu'>('all');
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

  const viewTitle: Record<BoardView, string> = {
    douyin_pending: '抖音待发队列',
    wechat_pending: '视频号待发队列',
    published: '已发布归档',
    archived: '废弃归档',
    all: '全部视频剧集',
  };

  return (
    <div>
      {/* Scheme A 统一顶栏 */}
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">{viewTitle[activeView]}</h1>
            <span className="dash-date-chip">
              抖音今日 {stats.dyToday}/2
              {stats.dyHoursSince != null ? ` (${stats.dyHoursSince}h前)` : ''} · 视频号 {stats.wxToday}/2
              {stats.wxHoursSince != null ? ` (${stats.wxHoursSince}h前)` : ''}
            </span>
          </div>
          <div className="dash-seg" role="tablist">
            <button
              className={`dash-seg-btn ${activeView === 'douyin_pending' ? 'active' : ''}`}
              onClick={() => onViewChange('douyin_pending')}
            >
              抖音待发 ({stats.douyinPending})
            </button>
            <button
              className={`dash-seg-btn ${activeView === 'wechat_pending' ? 'active' : ''}`}
              onClick={() => onViewChange('wechat_pending')}
            >
              视频号待发 ({stats.wechatPending})
            </button>
            <button
              className={`dash-seg-btn ${activeView === 'published' ? 'active' : ''}`}
              onClick={() => onViewChange('published')}
            >
              已发布 ({stats.published})
            </button>
            <button
              className={`dash-seg-btn ${activeView === 'archived' ? 'active' : ''}`}
              onClick={() => onViewChange('archived')}
            >
              废弃 ({stats.archived})
            </button>
            <button
              className={`dash-seg-btn ${activeView === 'all' ? 'active' : ''}`}
              onClick={() => onViewChange('all')}
            >
              全部 ({stats.total})
            </button>
          </div>
        </div>

        <div className="header-actions">
          <button className="btn btn-sm" onClick={onOrganizeOut} title="自动归位 out/ 下的已发布和重复目录">
            <IconFolderSync size={13} />
            整理目录
          </button>
          <button className="btn btn-sm" onClick={onOpenStudio} title="启动 Remotion Studio 实时预览">
            <IconFilm size={13} />
            Studio
          </button>
          <button className="btn btn-sm" onClick={onBatchRender} title="批量增量渲染未完成剧集">
            <IconZap size={13} />
            批量渲染
          </button>
          <button className="btn btn-sm btn-primary" onClick={onNewEpisode}>
            <IconPlus size={13} />
            新建剧集
          </button>
        </div>
      </div>

      {/* 紧凑筛选栏 */}
      <div className="wb-filter-bar">
        <span className="text-xs text-muted">
          成片就绪：抖音 {stats.douyinReady}/{stats.douyinPending} · 视频号 {stats.wechatReady}/{stats.wechatPending}
        </span>

        <div className="flex gap-8 items-center flex-wrap">
          <select
            className="select"
            style={{ width: 138, height: 30, fontSize: 12 }}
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
            style={{ width: 128, height: 30, fontSize: 12 }}
            value={pipelineFilter}
            onChange={(e) => setPipelineFilter(e.target.value as any)}
          >
            <option value="all">全部产线</option>
            <option value="remotion">原创动效</option>
            <option value="docu">横屏纪录片</option>
            <option value="y2d">海外复刻</option>
          </select>
          <select
            className="select"
            style={{ width: 124, height: 30, fontSize: 12 }}
            value={renderFilter}
            onChange={(e) => setRenderFilter(e.target.value as any)}
          >
            <option value="all">全部状态</option>
            <option value="ready">已有成片</option>
            <option value="need_render">未渲染 / 需重渲</option>
          </select>
          <input
            className="input input-compact"
            style={{ width: 200, height: 30 }}
            placeholder="搜索标题 / slug / 标签..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="card text-center p-48 text-muted">当前队列暂无匹配剧集</div>
      ) : (
        <div className="dash-task-list">
          {filtered.map((ep) => {
            const theme = themeMap[ep.theme];
            const bucket = ep.render.outBucket || 'pending';
            const isDouyin = ep.primaryPlatform === 'douyin';
            const dur = ep.render.actualDurationSec ?? ep.estDurationSec;
            const isShort = ep.contentFormat !== 'deep' && ep.contentFormat !== 'tutorial';
            const durOver = isShort && dur > 60;
            const trackLabel = TRACK_LABELS[ep.contentTrack] || ep.contentTrack;
            const rec = ep.meta.recommendation;
            const recPriority = (rec?.priority || 'A').toUpperCase();

            return (
              <div
                className="dash-task-card"
                style={bucket === 'published' ? { opacity: 0.8 } : undefined}
                key={ep.dirSlug}
              >
                <div className="dash-task-main">
                  <div
                    className="wb-thumb-v"
                    style={{ background: theme?.bg || 'var(--surface-2)' }}
                    onClick={() => onOpenEpisode(ep.dirSlug, ep.render.hasFinal ? 'publish' : 'script')}
                    title="打开剧集工作台"
                  >
                    {ep.render.coverUrl ? (
                      <img src={ep.render.coverUrl} alt={ep.title} loading="lazy" />
                    ) : (
                      <span style={{ color: theme?.accent || 'var(--accent)', fontWeight: 600 }}>
                        {ep.sceneCount}镜
                      </span>
                    )}
                    <span className="wb-thumb-dur" style={durOver ? { background: 'var(--red)' } : undefined}>
                      {dur}s
                    </span>
                  </div>

                  <div className="dash-task-body">
                    <div className="dash-task-meta">
                      <span className="dash-task-plat">
                        <span
                          className="dash-color-dot"
                          style={{ background: isDouyin ? 'var(--douyin)' : 'var(--wechat)' }}
                        />
                        {isDouyin ? '抖音' : '视频号'} · {trackLabel}
                      </span>
                      {ep.pipeline === 'docu' && <span className="badge badge-info">16:9 纪录片</span>}
                      {bucket === 'published' && <span className="badge badge-ok">已发布</span>}
                      {bucket === 'archived' && <span className="badge badge-neutral">废弃归档</span>}
                      {bucket === 'pending' && ep.render.status === 'ready' && (
                        <span className="dash-task-ready is-ok">● 成片就绪</span>
                      )}
                      {bucket === 'pending' && ep.render.status === 'stale' && (
                        <span className="dash-task-ready is-warn">● 需重渲</span>
                      )}
                      {bucket === 'pending' && ep.render.status === 'none' && (
                        <span className="badge badge-neutral">未渲染</span>
                      )}
                      {durOver && <span className="badge badge-err">超 60s</span>}
                      {ep.validation.status === 'error' && (
                        <span className="badge badge-err">
                          {ep.validation.errorCount ?? ep.validation.errors.length} 报错
                        </span>
                      )}
                      {ep.validation.status === 'warn' && (
                        <span className="badge badge-warn">
                          {ep.validation.warnCount ?? ep.validation.warnings.length} 告警
                        </span>
                      )}
                      {ep.assets.missingClips > 0 && (
                        <button
                          type="button"
                          className="badge badge-warn cursor-pointer"
                          onClick={() => onOpenEpisode(ep.dirSlug, 'media')}
                        >
                          缺 {ep.assets.missingClips} 镜头
                        </button>
                      )}
                    </div>

                    <div
                      className="dash-task-title cursor-pointer"
                      onClick={() => onOpenEpisode(ep.dirSlug, ep.render.hasFinal ? 'publish' : 'script')}
                    >
                      {ep.title}
                    </div>

                    <div className="dash-task-sub">
                      <span className="font-mono">{ep.slug}</span>
                      {rec && (rec.reason || rec.benefit) && (
                        <>
                          <span>·</span>
                          <span className={`wb-rec-pill ${recPriority === 'A' ? 'is-a' : recPriority === 'B' ? 'is-b' : ''}`}>
                            {recPriority}
                          </span>
                          <span className="truncate">{rec.reason || rec.benefit}</span>
                        </>
                      )}
                    </div>
                  </div>

                  <div className="dash-task-actions">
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
                        <button className="btn btn-sm btn-ghost" onClick={() => setConfirming(null)}>
                          取消
                        </button>
                      </div>
                    ) : (
                      <>
                        {!ep.render.hasFinal ? (
                          <button className="btn btn-sm btn-primary" onClick={() => onRenderEpisode(ep.dirSlug)}>
                            <IconPlay size={12} />
                            渲染成片
                          </button>
                        ) : bucket === 'pending' ? (
                          <button
                            className={`btn btn-sm ${isDouyin ? 'btn-douyin' : 'btn-wechat'}`}
                            onClick={() => setConfirming({ slug: ep.dirSlug, action: 'publish' })}
                            title="标记为已发布并自动移入 out/已发布/"
                          >
                            <IconUploadCheck size={13} />
                            标为已发
                          </button>
                        ) : (
                          <button className="btn btn-sm" onClick={() => onUnpublish(ep.dirSlug)}>
                            <IconRotateCcw size={12} />
                            移回待发
                          </button>
                        )}

                        <div className="dash-task-subactions">
                          <button className="dash-link-act" onClick={() => onOpenEpisode(ep.dirSlug, 'publish')}>
                            发布台
                          </button>
                          <button className="dash-link-act" onClick={() => onOpenEpisode(ep.dirSlug, 'script')}>
                            脚本
                          </button>
                          <button className="dash-link-act" onClick={() => onRenderCover(ep.dirSlug)}>
                            封面
                          </button>
                          <button className="dash-link-act" onClick={() => onOpenFolder(ep.dirSlug)}>
                            目录
                          </button>
                          {bucket === 'pending' && ep.render.hasFinal && (
                            <button
                              className="dash-link-act danger"
                              onClick={() => setConfirming({ slug: ep.dirSlug, action: 'archive' })}
                              title="移入废弃归档"
                            >
                              废弃
                            </button>
                          )}
                        </div>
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
