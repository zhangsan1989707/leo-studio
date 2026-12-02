import React, { useMemo, useState } from 'react';
import type { EpisodeSummary, ThemeInfo } from '../types';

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
};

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
  const [search, setSearch] = useState('');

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
    return {
      total: episodes.length,
      douyinPending,
      douyinReady,
      wechatPending,
      wechatReady,
      published,
      archived,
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

        if (q) {
          const hay = `${ep.title} ${ep.shortTitle} ${ep.slug} ${ep.topic} ${(ep.tags || []).join(' ')}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      })
      .sort((a, b) => {
        // 成片就绪的优先排在前面，再按最近更新时间倒序
        const readyA = a.render.hasFinal ? 1 : 0;
        const readyB = b.render.hasFinal ? 1 : 0;
        if (readyA !== readyB) return readyB - readyA;
        return (b.render.scriptMtime || 0) - (a.render.scriptMtime || 0);
      });
  }, [episodes, activeView, renderFilter, search]);

  const viewMeta: Record<BoardView, { eyebrow: string; title: string; desc: string }> = {
    douyin_pending: {
      eyebrow: 'DOUYIN · OPEN SOURCE TRACK',
      title: '抖音待发队列（开源项目 / AI 前沿）',
      desc: '成片就绪后点「打开目录」拖进抖音创作者中心，发完点「已发归档」自动移入 out/已发布/',
    },
    wechat_pending: {
      eyebrow: 'WECHAT CHANNELS · SCIENCE TRACK',
      title: '微信视频号待发队列（科普 / 历史）',
      desc: '主打 30–50 岁高分享硬核科普与反常识题材，发完一键归档至 out/已发布/',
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
          <button className="btn" onClick={onOrganizeOut}>
            🧹 整理 out/ 目录
          </button>
          <button className="btn" onClick={onOpenStudio}>
            🎬 Studio
          </button>
          <button className="btn" onClick={onBatchRender}>
            ⚡ 批量渲染
          </button>
          <button className="btn btn-primary" onClick={onNewEpisode}>
            + 新建剧集
          </button>
        </div>
      </div>

      {/* 顶部交互式 KPI 切换卡 */}
      <div className="kpi-grid">
        <div
          className={`kpi-card ${activeView === 'douyin_pending' ? 'kpi-active' : ''}`}
          onClick={() => onViewChange('douyin_pending')}
        >
          <div className="kpi-label">📡 抖音待发（开源项目）</div>
          <div className="kpi-value" style={{ color: 'var(--douyin)' }}>
            {stats.douyinPending}
          </div>
          <div className="kpi-hint">其中 {stats.douyinReady} 期成片可直接传</div>
        </div>

        <div
          className={`kpi-card ${activeView === 'wechat_pending' ? 'kpi-active' : ''}`}
          onClick={() => onViewChange('wechat_pending')}
        >
          <div className="kpi-label">💬 视频号待发（科普）</div>
          <div className="kpi-value" style={{ color: 'var(--wechat)' }}>
            {stats.wechatPending}
          </div>
          <div className="kpi-hint">其中 {stats.wechatReady} 期成片可直接传</div>
        </div>

        <div
          className={`kpi-card ${activeView === 'published' ? 'kpi-active' : ''}`}
          onClick={() => onViewChange('published')}
        >
          <div className="kpi-label">📦 已发布归档</div>
          <div className="kpi-value" style={{ color: 'var(--green)' }}>
            {stats.published}
          </div>
          <div className="kpi-hint">统一收口在 out/已发布/</div>
        </div>

        <div
          className={`kpi-card ${activeView === 'archived' ? 'kpi-active' : ''}`}
          onClick={() => onViewChange('archived')}
        >
          <div className="kpi-label">🗄️ 撞题 / 废弃归档</div>
          <div className="kpi-value" style={{ color: 'var(--muted)' }}>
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

        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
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
            style={{ width: 220 }}
            placeholder="搜索标题 / slug / 标签..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="card" style={{ textAlign: 'center', padding: 48, color: 'var(--muted)' }}>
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
                    style={{ background: theme?.bg || '#11151e', cursor: 'pointer' }}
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
                    <span className="ep-thumb-dur" style={durOver ? { background: 'rgba(244,63,94,0.92)' } : undefined}>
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
                        <span className="badge badge-err">❌ {ep.validation.errors.length} 错误</span>
                      )}
                      {ep.validation.status === 'warn' && (
                        <span className="badge badge-warn">⚠️ {ep.validation.warnings.length} 告警</span>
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
                  </div>
                </div>

                <div className="ep-card-footer">
                  <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                    <button
                      className="btn btn-sm"
                      onClick={() => onOpenFolder(ep.dirSlug)}
                      title="在 Finder 打开成片与封面目录"
                    >
                      📂 目录
                    </button>
                    <button
                      className="btn btn-sm"
                      onClick={() => onOpenEpisode(ep.dirSlug, 'publish')}
                      title="打开单平台一键复制文案与视频预览"
                    >
                      🚀 发布台
                    </button>
                    <button
                      className="btn btn-sm"
                      onClick={() => onRenderCover(ep.dirSlug)}
                      title="3 秒极速重渲 3:4 霓虹封面"
                    >
                      🖼️ 封面
                    </button>
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => onOpenEpisode(ep.dirSlug, 'script')}
                    >
                      ✏️ 脚本
                    </button>
                  </div>

                  <div style={{ display: 'flex', gap: 6 }}>
                    {!ep.render.hasFinal ? (
                      <button
                        className="btn btn-sm btn-primary"
                        onClick={() => onRenderEpisode(ep.dirSlug)}
                      >
                        渲染成片
                      </button>
                    ) : bucket === 'pending' ? (
                      <>
                        <button
                          className={`btn btn-sm ${isDouyin ? 'btn-douyin' : 'btn-wechat'}`}
                          onClick={() => onMarkPublished(ep.dirSlug, ep.primaryPlatform)}
                          title="标记已发布，并自动把目录重命名移入 out/已发布/"
                        >
                          ✅ 已发归档
                        </button>
                        <button
                          className="btn btn-sm btn-ghost"
                          onClick={() => onArchive(ep.dirSlug)}
                          title="不发布了，移入 out/归档/"
                        >
                          🗄️
                        </button>
                      </>
                    ) : (
                      <button
                        className="btn btn-sm"
                        onClick={() => onUnpublish(ep.dirSlug)}
                        title="移回 out/<slug> 待发目录"
                      >
                        ↩️ 移回待发
                      </button>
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
