import React, { useMemo, useState } from 'react';
import type { ArticleSummary, BjtScheduleDay, MpStatus } from '../types';
import { IconPlus } from './Icons';

export type ArticleFilter = 'pending' | 'bigtech_capital' | 'ai_tools_config' | 'draft_pushed' | 'published' | 'all';

interface Props {
  articles: ArticleSummary[];
  scheduleStrip: BjtScheduleDay[];
  mpStatus?: MpStatus;
  onOpenArticle: (slug: string, tab?: 'edit' | 'assets' | 'preview' | 'publish') => void;
  onNewArticle: () => void;
  onBuildArticle: (slug: string) => void;
  onPushArticle: (slug: string) => void;
  onOpenEpisode: (slug: string) => void;
}

const STATUS_LABEL: Record<string, { text: string; cls: string }> = {
  draft: { text: '草稿中', cls: 'badge-neutral' },
  draft_pushed: { text: '已推草稿箱', cls: 'badge-accent' },
  published: { text: '已发布', cls: 'badge-ok' },
  archived: { text: '已归档', cls: 'badge-neutral' },
};

export const ArticlesBoard: React.FC<Props> = ({
  articles,
  scheduleStrip,
  mpStatus,
  onOpenArticle,
  onNewArticle,
  onBuildArticle,
  onPushArticle,
  onOpenEpisode,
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

  const handleSortChange = (next: ArticleSort) => {
    setSortBy(next);
    try {
      localStorage.setItem(ARTICLE_SORT_KEY, next);
    } catch {}
  };

  const stats = useMemo(() => {
    const total = articles.length;
    const bigtech = articles.filter((a) => a.track === 'bigtech_capital').length;
    const tools = articles.filter((a) => a.track === 'ai_tools_config').length;
    const pending = articles.filter((a) => a.meta.status === 'draft' || a.meta.status === 'draft_pushed').length;
    const collisions = scheduleStrip.filter((d) => d.collision).length;
    const bigtechPct = total > 0 ? Math.round((bigtech / total) * 100) : 0;
    return { total, bigtech, tools, pending, collisions, bigtechPct };
  }, [articles, scheduleStrip]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return articles
      .filter((a) => {
        if (filter === 'pending' && (a.meta.status === 'published' || a.meta.status === 'archived')) return false;
        if (filter === 'bigtech_capital' && a.track !== 'bigtech_capital') return false;
        if (filter === 'ai_tools_config' && a.track !== 'ai_tools_config') return false;
        if (filter === 'draft_pushed' && a.meta.status !== 'draft_pushed') return false;
        if (filter === 'published' && a.meta.status !== 'published') return false;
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
      <div className="page-header">
        <div>
          <div className="page-eyebrow">WECHAT OFFICIAL ACCOUNT · 公众号图文与贴图</div>
          <h1 className="page-title">公众号待发队列</h1>
          <p className="page-subtitle">
            70% 科技商业/算力深度（高 RPM）+ 30% AI 工具实测（搜一搜长尾）· 北京日历严格日更 1 篇防撞车
          </p>
        </div>
        <div className="header-actions">
          <span className={`badge ${mpStatus?.configured ? 'badge-ok' : 'badge-warn'}`}>
            {mpStatus?.configured ? '微信凭证已就绪' : '未配置 config/mp/.env'}
          </span>
          <button className="btn btn-primary" onClick={onNewArticle}>
            <IconPlus size={14} />
            新建公众号文章
          </button>
        </div>
      </div>

      {/* 7 天北京日历防撞车排期条 */}
      <div className="card mb-16">
        <div className="flex items-center justify-between gap-8 mb-10 flex-wrap">
          <div className="flex items-center gap-8">
            <span className="text-sm fw-strong">未来 7 天北京日历排期（防同日多发互搏）</span>
            {stats.collisions > 0 ? (
              <span className="badge badge-err">检测到 {stats.collisions} 天撞车</span>
            ) : (
              <span className="badge badge-ok">零撞车</span>
            )}
          </div>
          <span className="text-xs text-muted">
            当前赛道占比：深度热点 {stats.bigtechPct}%（目标 70%） / 工具实测 {100 - stats.bigtechPct}%（目标 30%）
          </span>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(7, minmax(0, 1fr))',
            gap: 8,
          }}
        >
          {scheduleStrip.map((day) => {
            const borderCol = day.collision
              ? 'var(--red)'
              : day.isToday
                ? 'var(--accent)'
                : 'var(--border)';
            return (
              <div
                key={day.dateBjt}
                style={{
                  background: 'var(--surface-2)',
                  border: `1px solid ${borderCol}`,
                  borderRadius: 6,
                  padding: '8px 10px',
                  minHeight: 86,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                }}
              >
                <div className="flex items-center justify-between gap-4">
                  <span className="text-xs fw-strong" style={{ color: day.isToday ? 'var(--accent)' : 'var(--text)' }}>
                    {day.labelBjt}
                  </span>
                  {day.collision && <span className="text-xs text-red">撞车</span>}
                </div>
                <div className="text-xs text-faint">{day.labelPst}</div>
                {day.items.length === 0 ? (
                  <div className="text-xs text-muted" style={{ marginTop: 'auto' }}>
                    空档（可排 1 篇）
                  </div>
                ) : (
                  <div className="flex-col gap-4" style={{ marginTop: 'auto' }}>
                    {day.items.map((it) => (
                      <button
                        key={it.slug}
                        type="button"
                        className="btn btn-sm text-left"
                        style={{
                          padding: '3px 6px',
                          fontSize: 11,
                          justifyContent: 'flex-start',
                          overflow: 'hidden',
                          textOverflow: 'ellipsis',
                          whiteSpace: 'nowrap',
                          borderLeft: `2px solid ${it.track === 'bigtech_capital' ? 'var(--accent)' : 'var(--wechat)'}`,
                        }}
                        onClick={() => onOpenArticle(it.slug, 'edit')}
                        title={it.title}
                      >
                        {it.title}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>

      {/* 筛选栏 */}
      <div className="toolbar mb-14 flex items-center justify-between gap-10 flex-wrap">
        <div className="pill-group">
          <button
            className={`filter-pill ${filter === 'pending' ? 'active' : ''}`}
            onClick={() => setFilter('pending')}
          >
            待发队列 ({stats.pending})
          </button>
          <button
            className={`filter-pill ${filter === 'bigtech_capital' ? 'active' : ''}`}
            onClick={() => setFilter('bigtech_capital')}
          >
            70% 深度热点 ({stats.bigtech})
          </button>
          <button
            className={`filter-pill ${filter === 'ai_tools_config' ? 'active-wechat' : ''}`}
            onClick={() => setFilter('ai_tools_config')}
          >
            30% 工具实测 ({stats.tools})
          </button>
          <button
            className={`filter-pill ${filter === 'draft_pushed' ? 'active' : ''}`}
            onClick={() => setFilter('draft_pushed')}
          >
            已推草稿箱
          </button>
          <button
            className={`filter-pill ${filter === 'published' ? 'active' : ''}`}
            onClick={() => setFilter('published')}
          >
            已发布
          </button>
          <button
            className={`filter-pill ${filter === 'all' ? 'active' : ''}`}
            onClick={() => setFilter('all')}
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
            onChange={(e) => handleSortChange(e.target.value as ArticleSort)}
          >
            <option value="build_newest">最新构建优先</option>
            <option value="schedule_asc">排期从近到远</option>
            <option value="score_desc">爆款评分优先</option>
            <option value="words_desc">篇幅从长到短</option>
            <option value="title_asc">标题名称 A-Z</option>
          </select>
          <input
            className="input"
            style={{ width: 220 }}
            placeholder="搜索标题或 slug..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="card text-center p-48 text-muted">
          当前筛选下暂无公众号文章。可以从上方「新建公众号文章」，或在「🔥 事件与观点」一键立项。
        </div>
      ) : (
        <div className="flex-col gap-10">
          {filtered.map((art) => {
            const st = STATUS_LABEL[art.meta.status] || STATUS_LABEL.draft;
            const valCls =
              art.validation.status === 'error'
                ? 'badge-err'
                : art.validation.status === 'warn'
                  ? 'badge-warn'
                  : 'badge-ok';
            const valText =
              art.validation.status === 'error'
                ? `${art.validation.errors.length} 处红线报错`
                : art.validation.status === 'warn'
                  ? `${art.validation.warnings.length} 条提醒`
                  : '红线全过';

            return (
              <div
                key={art.slug}
                className="card"
                style={{
                  borderLeft: `2px solid ${art.track === 'bigtech_capital' ? 'var(--accent)' : 'var(--wechat)'}`,
                  display: 'flex',
                  gap: 16,
                  alignItems: 'center',
                }}
              >
                {/* 1:1 安全区封面缩略图 */}
                <div
                  onClick={() => onOpenArticle(art.slug, 'assets')}
                  style={{
                    width: 96,
                    height: 96,
                    borderRadius: 6,
                    overflow: 'hidden',
                    background: 'var(--surface-2)',
                    border: '1px solid var(--border)',
                    flexShrink: 0,
                    cursor: 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                  title="点击查看 2.35:1 与 1:1 安全区封面"
                >
                  {art.build.cover1x1Url || art.build.coverUrl ? (
                    <img
                      src={art.build.cover1x1Url || art.build.coverUrl || ''}
                      alt={art.title}
                      style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                    />
                  ) : (
                    <span className="text-xs text-muted">待出封面</span>
                  )}
                </div>

                {/* 中间信息 */}
                <div className="flex-1 flex-col gap-6" style={{ minWidth: 0 }}>
                  <div className="flex items-center gap-6 flex-wrap">
                    <span className={`badge ${st.cls}`}>{st.text}</span>
                    <span className="badge badge-neutral">
                      {art.tier} 级 · {art.track === 'bigtech_capital' ? '深度热点' : '工具实测'}
                    </span>
                    <span className={`badge ${valCls}`}>{valText}</span>
                    {art.scheduleDateBjt && (
                      <span className="badge badge-accent">排期 {art.scheduleDateBjt} {art.scheduleSlotBjt} BJT</span>
                    )}
                    {art.linkedEpisode && (
                      <button
                        type="button"
                        className="badge badge-douyin"
                        style={{ cursor: 'pointer', border: 'none' }}
                        onClick={() => onOpenEpisode(art.linkedEpisode)}
                      >
                        🎬 同源视频：{art.linkedEpisode}
                      </button>
                    )}
                  </div>

                  <div
                    className="text-md fw-medium truncate"
                    style={{ cursor: 'pointer' }}
                    onClick={() => onOpenArticle(art.slug, 'edit')}
                  >
                    {art.title}
                  </div>

                  <div className="flex items-center gap-12 text-xs text-muted flex-wrap">
                    <span className="font-mono">{art.slug}</span>
                    <span>{art.wordCount} 字</span>
                    <span>{art.imageCount} 张实景图</span>
                    <span>评分 {art.score}</span>
                    {art.meta.metrics.rpm != null && (
                      <span className="text-accent">RPM ¥{art.meta.metrics.rpm}/千读</span>
                    )}
                    {art.meta.pushedAtBjt && <span>推送于 {art.meta.pushedAtBjt}</span>}
                  </div>

                  {art.meta.recommendation && (art.meta.recommendation.reason || art.meta.recommendation.benefit) && (() => {
                    const rec = art.meta.recommendation!;
                    const p = (rec.priority || 'A').toUpperCase();
                    const pCls = p === 'S' ? 'rec-priority-s' : p === 'B' ? 'rec-priority-b' : 'rec-priority-a';
                    const pLabel = p === 'S' ? '🔥 S 级优先发' : p === 'B' ? '📌 B 级备选' : '✨ A 级推荐发';
                    return (
                      <div className={`rec-box ${pCls}`} style={{ marginTop: 4 }}>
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
                </div>

                {/* 右侧快捷操作 */}
                <div className="flex items-center gap-6 nowrap">
                  <button className="btn btn-sm" onClick={() => onOpenArticle(art.slug, 'edit')}>
                    编辑
                  </button>
                  <button className="btn btn-sm" onClick={() => onBuildArticle(art.slug)}>
                    构建 HTML
                  </button>
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={() => onPushArticle(art.slug)}
                  >
                    推草稿箱
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
