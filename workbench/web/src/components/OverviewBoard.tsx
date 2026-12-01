import React, { useMemo, useState } from 'react';
import type { EpisodeSummary, ThemeInfo } from '../types';

interface Props {
  episodes: EpisodeSummary[];
  themes: ThemeInfo[];
  onOpenEpisode: (slug: string, initialTab?: 'script' | 'media' | 'publish' | 'metrics') => void;
  onNewEpisode: () => void;
  onBatchRender: () => void;
  onRenderEpisode: (slug: string) => void;
  onOpenStudio: () => void;
}

type FilterKey = 'all' | 'todo_assets' | 'todo_render' | 'ready_publish' | 'published' | 'has_warn';

export const OverviewBoard: React.FC<Props> = ({
  episodes,
  themes,
  onOpenEpisode,
  onNewEpisode,
  onBatchRender,
  onRenderEpisode,
  onOpenStudio,
}) => {
  const [filter, setFilter] = useState<FilterKey>('all');
  const [formatFilter, setFormatFilter] = useState<'all' | 'short' | 'deep'>('all');
  const [search, setSearch] = useState('');

  const themeMap = useMemo(() => {
    const m: Record<string, ThemeInfo> = {};
    themes.forEach((t) => (m[t.id] = t));
    return m;
  }, [themes]);

  const stats = useMemo(() => {
    let missingAssets = 0;
    let needRender = 0;
    let readyToPublish = 0;
    let publishedBoth = 0;
    let publishedAny = 0;
    for (const ep of episodes) {
      if (ep.assets.missingClips > 0) missingAssets++;
      if (ep.render.status !== 'ready') needRender++;
      const dy = ep.meta.platforms.douyin.published;
      const wx = ep.meta.platforms.wechat.published;
      if (dy && wx) publishedBoth++;
      if (dy || wx) publishedAny++;
      if (ep.render.status === 'ready' && (!dy || !wx)) readyToPublish++;
    }
    return {
      total: episodes.length,
      missingAssets,
      needRender,
      readyToPublish,
      publishedBoth,
      publishedAny,
    };
  }, [episodes]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return episodes.filter((ep) => {
      if (formatFilter !== 'all' && ep.contentFormat !== formatFilter) return false;
      const dy = ep.meta.platforms.douyin.published;
      const wx = ep.meta.platforms.wechat.published;
      if (filter === 'todo_assets' && ep.assets.missingClips === 0) return false;
      if (filter === 'todo_render' && ep.render.status === 'ready') return false;
      if (filter === 'ready_publish' && !(ep.render.status === 'ready' && (!dy || !wx))) return false;
      if (filter === 'published' && !(dy || wx)) return false;
      if (filter === 'has_warn' && ep.validation.status === 'ok') return false;
      if (q) {
        const hay = `${ep.title} ${ep.shortTitle} ${ep.slug} ${ep.topic} ${(ep.tags || []).join(' ')}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [episodes, filter, formatFilter, search]);

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">创作总览看板</h1>
          <p className="page-subtitle">
            统一管理全流程：选题脚本 → Veo 素材 → 渲染成片 → 抖音 & 微信视频号双平台发布
          </p>
        </div>
        <div className="header-actions">
          <button className="btn" onClick={onOpenStudio}>
            🎬 启动 Remotion Studio
          </button>
          <button className="btn" onClick={onBatchRender}>
            ⚡ 批量增量渲染
          </button>
          <button className="btn btn-primary" onClick={onNewEpisode}>
            + 新建剧集
          </button>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">全部剧集</div>
          <div className="kpi-value">{stats.total}</div>
          <div className="kpi-hint">episodes/*/script.json</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">待补 Veo/图文素材</div>
          <div className="kpi-value" style={{ color: stats.missingAssets ? 'var(--amber)' : 'var(--green)' }}>
            {stats.missingAssets}
          </div>
          <div className="kpi-hint">存在未就位视频片段</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">待渲染 / 脚本已更新</div>
          <div className="kpi-value" style={{ color: stats.needRender ? 'var(--cyan)' : 'var(--green)' }}>
            {stats.needRender}
          </div>
          <div className="kpi-hint">未出片或脚本新于成片</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">成片就绪 · 待发布</div>
          <div className="kpi-value" style={{ color: 'var(--accent)' }}>
            {stats.readyToPublish}
          </div>
          <div className="kpi-hint">至少有一个平台未发布</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">已发布（双平台全发）</div>
          <div className="kpi-value" style={{ color: 'var(--green)' }}>
            {stats.publishedAny}
            <span style={{ fontSize: 14, color: 'var(--muted)', fontWeight: 500 }}>
              {' '}/ {stats.publishedBoth} 双发
            </span>
          </div>
          <div className="kpi-hint">自动兼容识别 out/*-已发布</div>
        </div>
      </div>

      <div className="toolbar">
        <div className="pill-group">
          {(
            [
              ['all', `全部 (${episodes.length})`],
              ['todo_assets', `缺素材 (${stats.missingAssets})`],
              ['todo_render', `待渲染 (${stats.needRender})`],
              ['ready_publish', `待发布 (${stats.readyToPublish})`],
              ['published', `已发布 (${stats.publishedAny})`],
              ['has_warn', '有预检告警'],
            ] as [FilterKey, string][]
          ).map(([k, label]) => (
            <button
              key={k}
              className={`filter-pill ${filter === k ? 'active' : ''}`}
              onClick={() => setFilter(k)}
            >
              {label}
            </button>
          ))}
        </div>

        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <select
            className="select"
            style={{ width: 120 }}
            value={formatFilter}
            onChange={(e) => setFormatFilter(e.target.value as any)}
          >
            <option value="all">全部形态</option>
            <option value="short">短爆款 (48-60s)</option>
            <option value="deep">深度长片</option>
          </select>
          <input
            className="input"
            style={{ width: 220 }}
            placeholder="搜索标题 / slug / 标签..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="card" style={{ textAlign: 'center', padding: 48, color: 'var(--muted)' }}>
          当前筛选条件下没有匹配的剧集
        </div>
      ) : (
        <div className="episode-grid">
          {filtered.map((ep) => {
            const theme = themeMap[ep.theme];
            const dy = ep.meta.platforms.douyin.published;
            const wx = ep.meta.platforms.wechat.published;
            const dur = ep.render.actualDurationSec ?? ep.estDurationSec;
            const isShort = ep.contentFormat !== 'deep';
            const durColor =
              isShort && dur > 66 ? 'badge-warn' : isShort && dur >= 45 && dur <= 65 ? 'badge-ok' : 'badge-neutral';

            return (
              <div className="ep-card" key={ep.dirSlug}>
                <div className="ep-card-top">
                  <div
                    className="ep-thumb"
                    style={{
                      background: theme?.bg || '#141418',
                      cursor: 'pointer',
                    }}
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
                        未渲染
                      </div>
                    )}
                  </div>

                  <div className="ep-info">
                    <h3
                      className="ep-title"
                      onClick={() => onOpenEpisode(ep.dirSlug, 'script')}
                    >
                      {ep.title}
                    </h3>
                    <div className="ep-slug">
                      {ep.dirSlug} · {isShort ? '短爆款' : '深度长片'}
                    </div>

                    <div className="ep-meta-row" style={{ marginTop: 4 }}>
                      <span className={`badge ${durColor}`}>
                        ⏱ {dur}s · {ep.totalChars}字
                      </span>
                      {ep.validation.status === 'ok' && <span className="badge badge-ok">✅ 预检通过</span>}
                      {ep.validation.status === 'warn' && (
                        <span className="badge badge-warn">⚠️ {ep.validation.warnings.length} 告警</span>
                      )}
                      {ep.validation.status === 'error' && (
                        <span className="badge badge-err">❌ {ep.validation.errors.length} 错误</span>
                      )}
                      {ep.assets.missingClips > 0 && (
                        <span
                          className="badge badge-warn"
                          style={{ cursor: 'pointer' }}
                          onClick={() => onOpenEpisode(ep.dirSlug, 'media')}
                        >
                          🎞 缺 {ep.assets.missingClips} 镜头
                        </span>
                      )}
                    </div>

                    <div className="ep-meta-row" style={{ marginTop: 2 }}>
                      {ep.render.status === 'ready' && <span className="badge badge-ok">🎬 成片就绪</span>}
                      {ep.render.status === 'stale' && <span className="badge badge-warn">🔄 脚本已改待重渲</span>}
                      {ep.render.status === 'none' && <span className="badge badge-neutral">未渲染</span>}
                      <span className={`badge ${dy ? 'badge-ok' : 'badge-neutral'}`}>
                        {dy ? '✓ 抖音' : '○ 抖音'}
                      </span>
                      <span className={`badge ${wx ? 'badge-ok' : 'badge-neutral'}`}>
                        {wx ? '✓ 视频号' : '○ 视频号'}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="ep-card-footer">
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button
                      className="btn btn-sm"
                      onClick={() => onOpenEpisode(ep.dirSlug, 'script')}
                    >
                      ✏️ 脚本
                    </button>
                    <button
                      className="btn btn-sm"
                      onClick={() => onOpenEpisode(ep.dirSlug, 'media')}
                    >
                      🎵 素材/BGM
                    </button>
                    <button
                      className="btn btn-sm"
                      onClick={() => onOpenEpisode(ep.dirSlug, 'publish')}
                    >
                      🚀 发布台
                    </button>
                  </div>
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={() => onRenderEpisode(ep.dirSlug)}
                    title="渲染或重新渲染成片"
                  >
                    渲染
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
