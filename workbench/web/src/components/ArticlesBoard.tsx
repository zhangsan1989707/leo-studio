import React, { useMemo, useState } from 'react';
import type { ArticleSummary, BjtScheduleDay, MpStatus } from '../types';
import { IconPlus } from './Icons';

export type ArticleFilter = 'pending' | 'bigtech_capital' | 'ai_tools_config' | 'draft_pushed' | 'published' | 'archived' | 'all';

interface Props {
  articles: ArticleSummary[];
  scheduleStrip: BjtScheduleDay[];
  mpStatus?: MpStatus;
  onOpenArticle: (slug: string, tab?: 'edit' | 'assets' | 'preview' | 'publish') => void;
  onNewArticle: () => void;
  onBuildArticle: (slug: string) => void;
  onPushArticle: (slug: string) => void;
  onOpenEpisode: (slug: string) => void;
  onArchiveArticle: (slug: string) => void;
  onRestoreArticle: (slug: string) => void;
}

const STATUS_LABEL: Record<string, { text: string; cls: string }> = {
  draft: { text: '草稿中', cls: 'badge-neutral' },
  draft_pushed: { text: '已推草稿箱', cls: 'badge-accent' },
  scheduled: { text: '已定时', cls: 'badge-warn' },
  published: { text: '已发布', cls: 'badge-ok' },
  archived: { text: '已归档', cls: 'badge-neutral' },
};

function getDayHardMax(day: BjtScheduleDay): number {
  return typeof day.hardMax === 'number' && day.hardMax >= 0 ? day.hardMax : 1;
}

export const ArticlesBoard: React.FC<Props> = ({
  articles,
  scheduleStrip,
  mpStatus,
  onOpenArticle,
  onNewArticle,
  onBuildArticle,
  onPushArticle,
  onOpenEpisode,
  onArchiveArticle,
  onRestoreArticle,
}) => {
  type ArticleSort = 'build_newest' | 'schedule_asc' | 'score_desc' | 'words_desc' | 'title_asc';
  const ARTICLE_SORT_KEY = 'wb.articles.sort';
  const [filter, setFilter] = useState<ArticleFilter>('pending');
  const [sortBy, setSortBy] = useState<ArticleSort>(() => {
    try {
      const saved = localStorage.getItem(ARTICLE_SORT_KEY);
      if (
        saved === 'build_newest' ||
        saved === 'schedule_asc' ||
        saved === 'score_desc' ||
        saved === 'words_desc' ||
        saved === 'title_asc'
      ) {
        return saved;
      }
    } catch {}
    return 'build_newest';
  });
  const [query, setQuery] = useState('');
  const [confirmArchiveSlug, setConfirmArchiveSlug] = useState<string | null>(null);

  const handleSortChange = (next: ArticleSort) => {
    setSortBy(next);
    try {
      localStorage.setItem(ARTICLE_SORT_KEY, next);
    } catch {}
  };

  const threeDayStrip = useMemo(() => scheduleStrip.slice(0, 3), [scheduleStrip]);

  const stats = useMemo(() => {
    const total = articles.length;
    const bigtech = articles.filter((a) => a.track === 'bigtech_capital').length;
    const tools = articles.filter((a) => a.track === 'ai_tools_config').length;
    const pending = articles.filter((a) => a.meta.status === 'draft' || a.meta.status === 'draft_pushed' || a.meta.status === 'scheduled').length;
    const pushed = articles.filter((a) => a.meta.status === 'draft_pushed').length;
    const published = articles.filter((a) => a.meta.status === 'published').length;
    const archived = articles.filter((a) => a.meta.status === 'archived').length;
    const collisions3d = threeDayStrip.filter((d) => d.items.length > getDayHardMax(d)).length;
    const maxCap = threeDayStrip.reduce((acc, d) => Math.max(acc, getDayHardMax(d)), 1);
    const bigtechPct = total > 0 ? Math.round((bigtech / total) * 100) : 0;
    return { total, bigtech, tools, pending, pushed, published, archived, collisions3d, maxCap, bigtechPct };
  }, [articles, threeDayStrip]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return articles
      .filter((a) => {
        if (filter === 'pending' && (a.meta.status === 'published' || a.meta.status === 'archived')) return false;
        if (filter === 'bigtech_capital' && a.track !== 'bigtech_capital') return false;
        if (filter === 'ai_tools_config' && a.track !== 'ai_tools_config') return false;
        if (filter === 'draft_pushed' && a.meta.status !== 'draft_pushed') return false;
        if (filter === 'published' && a.meta.status !== 'published') return false;
        if (filter === 'archived' && a.meta.status !== 'archived') return false;
        if (q && !a.title.toLowerCase().includes(q) && !a.slug.toLowerCase().includes(q)) return false;
        return true;
      })
      .sort((a, b) => {
        if (sortBy === 'schedule_asc') {
          const da = a.scheduleDateBjt || '9999-12-31';
          const db = b.scheduleDateBjt || '9999-12-31';
          if (da !== db) return da.localeCompare(db);
          return (b.build.htmlMtime || 0) - (a.build.htmlMtime || 0);
        }
        if (sortBy === 'score_desc') {
          const diff = (b.score || 0) - (a.score || 0);
          return diff !== 0 ? diff : (b.build.htmlMtime || 0) - (a.build.htmlMtime || 0);
        }
        if (sortBy === 'words_desc') return (b.wordCount || 0) - (a.wordCount || 0);
        if (sortBy === 'title_asc') return (a.title || a.slug).localeCompare(b.title || b.slug, 'zh-Hans-CN');
        const buildDiff = (b.build.htmlMtime || 0) - (a.build.htmlMtime || 0);
        if (buildDiff !== 0) return buildDiff;
        return (b.score || 0) - (a.score || 0);
      });
  }, [articles, filter, sortBy, query]);

  return (
    <div>
      {/* Scheme A 统一顶栏 */}
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">公众号图文</h1>
            <span className="dash-date-chip">
              深度热点 {stats.bigtechPct}% · 工具实测 {100 - stats.bigtechPct}%
            </span>
          </div>
          <div className="dash-seg" role="tablist">
            <button
              className={`dash-seg-btn ${filter === 'pending' ? 'active' : ''}`}
              onClick={() => setFilter('pending')}
            >
              待发 ({stats.pending})
            </button>
            <button
              className={`dash-seg-btn ${filter === 'draft_pushed' ? 'active' : ''}`}
              onClick={() => setFilter('draft_pushed')}
            >
              已推草稿 ({stats.pushed})
            </button>
            <button
              className={`dash-seg-btn ${filter === 'published' ? 'active' : ''}`}
              onClick={() => setFilter('published')}
            >
              已发布 ({stats.published})
            </button>
            <button
              className={`dash-seg-btn ${filter === 'archived' ? 'active' : ''}`}
              onClick={() => setFilter('archived')}
            >
              归档 ({stats.archived})
            </button>
            <button
              className={`dash-seg-btn ${filter === 'all' ? 'active' : ''}`}
              onClick={() => setFilter('all')}
            >
              全部 ({stats.total})
            </button>
          </div>
        </div>
        <div className="header-actions">
          <span className={`badge ${mpStatus?.configured ? 'badge-ok' : 'badge-warn'}`}>
            {mpStatus?.configured ? '微信凭证就绪' : '未配置凭证'}
          </span>
          <button className="btn btn-sm btn-primary" onClick={onNewArticle}>
            <IconPlus size={13} />
            新建文章
          </button>
        </div>
      </div>

      {/* 近 3 天北京日历排期（由增长决策 OS 动态评估，不硬编码固定日更次数） */}
      <div className="wb-sched3-card">
        <div className="wb-sched3-head">
          <div className="dash-section-title-row">
            <span className="dash-section-title">近 3 天排期</span>
            <span className="text-xs text-muted">
              增长决策 OS 动态评估（允许零发不凑数 · 单日上限 {stats.maxCap} 篇）
            </span>
            {stats.collisions3d > 0 ? (
              <span className="badge badge-err">{stats.collisions3d} 天超上限</span>
            ) : (
              <span className="badge badge-ok">节奏正常</span>
            )}
          </div>
          <span className="text-xs text-muted">
            以当日增长决策建议为准，质量优先
          </span>
        </div>

        <div className="wb-sched3-grid">
          {threeDayStrip.map((day) => {
            const hardMax = getDayHardMax(day);
            const rec = day.recommendedCount;
            const hasDecision = typeof rec === 'number';
            const count = day.items.length;
            const isOver = count > hardMax;

            let statusText: string;
            let statusCls: string;
            if (isOver) {
              statusText = `超上限 ${count}/${hardMax}`;
              statusCls = 'badge-err';
            } else if (hasDecision) {
              if (rec === 0) {
                statusText = count === 0 ? '建议零发 0/0' : `已排 ${count}（建议零发）`;
                statusCls = count === 0 ? 'badge-neutral' : 'badge-warn';
              } else if (count >= rec) {
                statusText = `达标 ${count}/${rec}`;
                statusCls = 'badge-ok';
              } else {
                statusText = `待补 ${count}/${rec}`;
                statusCls = 'badge-accent';
              }
            } else {
              statusText = count > 0 ? `已排 ${count} 篇 · 待评估` : '待当日评估';
              statusCls = 'badge-neutral';
            }

            const emptyHint = hasDecision
              ? rec === 0
                ? '今日动态评估建议零发布（避免低质凑数）'
                : `暂无排期（今日建议 ${rec} 篇）`
              : `暂无排期（按当日增长决策评估，上限 ${hardMax} 篇）`;

            return (
              <div
                key={day.dateBjt}
                className={`wb-sched3-day ${day.isToday ? 'is-today' : ''} ${isOver ? 'is-over' : ''}`}
                title={day.labelPst}
              >
                <div className="wb-sched3-day-head">
                  <span className="wb-sched3-date">
                    {day.labelBjt}
                    {day.isToday ? ' · 今天' : ''}
                  </span>
                  <span className={`badge ${statusCls}`}>{statusText}</span>
                </div>

                {count === 0 ? (
                  <div className="wb-sched3-empty">{emptyHint}</div>
                ) : (
                  <div className="wb-sched3-items">
                    {day.items.map((it) => (
                      <button
                        key={it.slug}
                        type="button"
                        className="wb-sched3-item"
                        onClick={() => onOpenArticle(it.slug, 'edit')}
                        title={`${it.title} (${it.status})`}
                      >
                        <span
                          className="dash-color-dot"
                          style={{
                            background: it.track === 'bigtech_capital' ? 'var(--accent)' : 'var(--wechat)',
                          }}
                        />
                        <span className="wb-sched3-item-title">{it.title}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* 紧凑筛选与排序栏 */}
      <div className="wb-filter-bar">
        <div className="pill-group">
          <button
            className={`filter-pill ${filter === 'bigtech_capital' ? 'active' : ''}`}
            onClick={() => setFilter(filter === 'bigtech_capital' ? 'pending' : 'bigtech_capital')}
          >
            深度热点 ({stats.bigtech})
          </button>
          <button
            className={`filter-pill ${filter === 'ai_tools_config' ? 'active-wechat' : ''}`}
            onClick={() => setFilter(filter === 'ai_tools_config' ? 'pending' : 'ai_tools_config')}
          >
            工具实测 ({stats.tools})
          </button>
        </div>

        <div className="flex gap-8 items-center flex-wrap">
          <select
            className="select"
            style={{ width: 140, height: 30, fontSize: 12 }}
            title="排序方式"
            value={sortBy}
            onChange={(e) => handleSortChange(e.target.value as ArticleSort)}
          >
            <option value="build_newest">最新构建优先</option>
            <option value="schedule_asc">排期从近到远</option>
            <option value="score_desc">爆款评分优先</option>
            <option value="words_desc">篇幅从长到短</option>
            <option value="title_asc">标题名称 A-Z</option>
          </select>
          <input
            className="input input-compact"
            style={{ width: 210, height: 30 }}
            placeholder="搜索标题或 slug..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="card text-center p-48 text-muted">
          当前筛选下暂无公众号文章。可点击右上角「新建文章」，或在「热点与观点」一键立项。
        </div>
      ) : (
        <div className="dash-task-list">
          {filtered.map((art) => {
            const st = STATUS_LABEL[art.meta.status] || STATUS_LABEL.draft;
            const isBigtech = art.track === 'bigtech_capital';
            const valCls =
              art.validation.status === 'error'
                ? 'badge-err'
                : art.validation.status === 'warn'
                  ? 'badge-warn'
                  : 'badge-ok';
            const valText =
              art.validation.status === 'error'
                ? `${art.validation.errors.length} 处红线`
                : art.validation.status === 'warn'
                  ? `${art.validation.warnings.length} 提醒`
                  : '红线全过';
            const rec = art.meta.recommendation;
            const recPriority = (rec?.priority || 'A').toUpperCase();

            return (
              <div key={art.slug} className="dash-task-card">
                <div className="dash-task-main">
                  <div
                    className="wb-thumb-sq"
                    onClick={() => onOpenArticle(art.slug, 'assets')}
                    title="查看 2.35:1 与 1:1 封面"
                  >
                    {art.build.cover1x1Url || art.build.coverUrl ? (
                      <img src={art.build.cover1x1Url || art.build.coverUrl || ''} alt={art.title} loading="lazy" />
                    ) : (
                      <span>待封面</span>
                    )}
                  </div>

                  <div className="dash-task-body">
                    <div className="dash-task-meta">
                      <span className="dash-task-plat">
                        <span
                          className="dash-color-dot"
                          style={{ background: isBigtech ? 'var(--accent)' : 'var(--wechat)' }}
                        />
                        {isBigtech ? '深度热点' : '工具实测'} · {art.tier}级
                      </span>
                      <span className={`badge ${st.cls}`}>
                        {st.text}
                        {art.meta.status === 'scheduled' && art.meta.scheduledAtBjt ? ` · ${art.meta.scheduledAtBjt}` : ''}
                      </span>
                      <span className={`badge ${valCls}`}>{valText}</span>
                      {art.scheduleDateBjt && (
                        <span className="dash-task-window">
                          {art.scheduleDateBjt} {art.scheduleSlotBjt}
                        </span>
                      )}
                      {art.linkedEpisode && (
                        <button
                          type="button"
                          className="dash-link-act"
                          style={{ color: 'var(--douyin)' }}
                          onClick={() => onOpenEpisode(art.linkedEpisode)}
                        >
                          同源视频 ↗
                        </button>
                      )}
                    </div>

                    <div
                      className="dash-task-title cursor-pointer"
                      onClick={() => onOpenArticle(art.slug, 'edit')}
                    >
                      {art.title}
                    </div>

                    <div className="dash-task-sub">
                      <span>{art.wordCount} 字</span>
                      <span>·</span>
                      <span>{art.imageCount} 图</span>
                      <span>·</span>
                      <span>评分 {art.score}</span>
                      {art.meta.metrics.rpm != null && (
                        <>
                          <span>·</span>
                          <span className="text-accent">RPM ¥{art.meta.metrics.rpm}</span>
                        </>
                      )}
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
                    {art.meta.status === 'archived' ? (
                      <button className="btn btn-sm" onClick={() => onRestoreArticle(art.slug)}>
                        恢复草稿
                      </button>
                    ) : confirmArchiveSlug === art.slug ? (
                      <div className="confirm-inline">
                        <button
                          className="btn btn-sm btn-danger-solid"
                          onClick={() => {
                            setConfirmArchiveSlug(null);
                            onArchiveArticle(art.slug);
                          }}
                        >
                          确认归档
                        </button>
                        <button
                          className="btn btn-sm btn-ghost"
                          onClick={() => setConfirmArchiveSlug(null)}
                        >
                          取消
                        </button>
                      </div>
                    ) : (
                      <>
                        <button className="btn btn-sm btn-primary" onClick={() => onPushArticle(art.slug)}>
                          推草稿箱
                        </button>
                        <div className="dash-task-subactions">
                          <button className="dash-link-act" onClick={() => onOpenArticle(art.slug, 'edit')}>
                            编辑
                          </button>
                          <button className="dash-link-act" onClick={() => onBuildArticle(art.slug)}>
                            构建
                          </button>
                          <button
                            className="dash-link-act danger"
                            onClick={() => setConfirmArchiveSlug(art.slug)}
                            title="归档移出待发队列并释放排期"
                          >
                            归档
                          </button>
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
