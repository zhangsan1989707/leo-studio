import React, { Suspense, lazy, useEffect, useMemo, useState } from 'react';
import { api } from './api';
import { CreateContentModal, type ArticlePrefill, type EpisodePrefill } from './components/CreateContentModal';
import { IconFolderSync, IconPlus, IconRefresh } from './components/Icons';
import { TaskDrawer } from './components/TaskDrawer';
import {
  clearActiveTask,
  connectEventStream,
  loadOverview,
  patchEpisode,
  runAction,
  setBgmCatalog,
  setDrawerExpanded,
  showToast,
  trackTask,
  useStore,
} from './store';
import type { IdeaItem } from './types';
import type { BoardView } from './components/OverviewBoard';
import type { StudioTab } from './components/EpisodeStudio';
import type { ArticleStudioTab } from './components/ArticleStudio';

type NavPage = 'dashboard' | 'events' | 'overview' | 'episode' | 'video_tasks' | 'articles' | 'article' | 'toutiao' | 'ideas' | 'bgm' | 'analytics' | 'growth' | 'references' | 'inspiration';

// 路由级按需懒加载（配合 esbuild splitting，大幅缩减首屏 JS 体积）
const DataDashboard = lazy(() => import('./components/DataDashboard').then((m) => ({ default: m.DataDashboard })));
const OverviewBoard = lazy(() => import('./components/OverviewBoard').then((m) => ({ default: m.OverviewBoard })));
const EpisodeStudio = lazy(() => import('./components/EpisodeStudio').then((m) => ({ default: m.EpisodeStudio })));
const ArticlesBoard = lazy(() => import('./components/ArticlesBoard').then((m) => ({ default: m.ArticlesBoard })));
const ArticleStudio = lazy(() => import('./components/ArticleStudio').then((m) => ({ default: m.ArticleStudio })));
const ToutiaoStudio = lazy(() => import('./components/ToutiaoStudio').then((m) => ({ default: m.ToutiaoStudio })));
const IdeasPool = lazy(() => import('./components/IdeasPool').then((m) => ({ default: m.IdeasPool })));
const EventHub = lazy(() => import('./components/EventHub').then((m) => ({ default: m.EventHub })));
const BgmLibrary = lazy(() => import('./components/BgmLibrary').then((m) => ({ default: m.BgmLibrary })));
const AnalyticsView = lazy(() => import('./components/AnalyticsView').then((m) => ({ default: m.AnalyticsView })));
const GrowthOSView = lazy(() => import('./components/GrowthOSView').then((m) => ({ default: m.GrowthOSView })));
const ReferenceStudio = lazy(() => import('./components/ReferenceStudio').then((m) => ({ default: m.ReferenceStudio })));
const VideoTasksView = lazy(() => import('./components/VideoTasksView').then((m) => ({ default: m.VideoTasksView })));
const InspirationHubView = lazy(() => import('./components/InspirationHubView').then((m) => ({ default: m.InspirationHubView })));

type UiTheme = 'dark' | 'light';

const PageFallback = <div className="card text-center p-48 text-muted">加载模块中...</div>;

export const App: React.FC = () => {
  const [uiTheme, setUiTheme] = useState<UiTheme>(() =>
    typeof window !== 'undefined' && window.localStorage.getItem('wb-theme') === 'light' ? 'light' : 'dark'
  );
  const [page, setPage] = useState<NavPage>('dashboard');
  const [boardView, setBoardView] = useState<BoardView>('douyin_pending');
  const [activeSlug, setActiveSlug] = useState<string | null>(null);
  const [activeStudioTab, setActiveStudioTab] = useState<StudioTab>('script');
  const [activeArticleSlug, setActiveArticleSlug] = useState<string | null>(null);
  const [activeArticleTab, setActiveArticleTab] = useState<ArticleStudioTab>('edit');
  const [activeToutiaoSlug, setActiveToutiaoSlug] = useState<string | null>(null);
  const [growthInitialTab, setGrowthInitialTab] = useState<'decisions' | 'baselines' | 'signals' | 'tracks' | 'calibration'>('decisions');
  const [growthInitialExpId, setGrowthInitialExpId] = useState<string | null>(null);
  const [moreToolsOpen, setMoreToolsOpen] = useState(false);
  const [organizing, setOrganizing] = useState(false);

  const [modalMode, setModalMode] = useState<'episode' | 'article' | null>(null);
  const [epPrefill, setEpPrefill] = useState<EpisodePrefill | null>(null);
  const [artPrefill, setArtPrefill] = useState<ArticlePrefill | null>(null);

  const data = useStore((s) => s.data);
  const loading = useStore((s) => s.loading);
  const error = useStore((s) => s.error);
  const activeTask = useStore((s) => s.activeTask);
  const drawerExpanded = useStore((s) => s.drawerExpanded);
  const toast = useStore((s) => s.toast);
  const refreshSignal = useStore((s) => s.episodeRefreshSignal);

  useEffect(() => {
    document.documentElement.dataset.theme = uiTheme;
    try { window.localStorage.setItem('wb-theme', uiTheme); } catch { /* ignore */ }
  }, [uiTheme]);

  useEffect(() => {
    loadOverview();
    connectEventStream();
  }, []);

  const openEpisode = (slug: string, tab: StudioTab = 'script') => {
    setActiveSlug(slug);
    setActiveStudioTab(tab);
    setPage('episode');
  };

  const openArticle = (slug: string, tab: ArticleStudioTab = 'edit') => {
    setActiveArticleSlug(slug);
    setActiveArticleTab(tab);
    setPage('article');
  };

  const openBoard = (view: BoardView) => {
    setBoardView(view);
    setPage('overview');
  };

  const openGrowthExperiments = (experimentId?: string) => {
    setGrowthInitialTab('tracks');
    setGrowthInitialExpId(experimentId || null);
    setPage('growth');
  };

  const runTask = async <T extends { task: any }>(fn: () => Promise<T>, msg?: string) => {
    const res = await runAction(fn, msg);
    if (res?.task) trackTask(res.task);
    return res;
  };

  const handleOrganizeOut = async () => {
    setOrganizing(true);
    try {
      const res = await runAction(() => api.organizeOut());
      if (res) {
        showToast(res.movedCount > 0 ? `📦 已整理 ${res.movedCount} 个目录` : '✅ out/ 目录已经很整洁');
      }
    } finally {
      setOrganizing(false);
    }
  };

  const handleMarkPublished = async (slug: string, platform: 'douyin' | 'wechat' | 'all') => {
    const res = await runAction(() => api.markPublished(slug, { platform, moveDir: true }));
    if (res) {
      patchEpisode(res.summary);
      showToast(res.movedTo ? `✅ 已归档到 ${res.movedTo}` : `✅ 已标记 ${slug} 为已发布`);
    }
  };

  const handleUnpublish = async (slug: string) => {
    const res = await runAction(() => api.unpublish(slug), `↩ 已撤回 ${slug} 到待发布队列`);
    if (res) patchEpisode(res.summary);
  };

  const handleArchive = async (slug: string) => {
    const res = await runAction(() => api.archiveEpisode(slug), `📦 已归档 ${slug}`);
    if (res) patchEpisode(res.summary);
  };

  const handleArchiveArticle = async (slug: string) => {
    const res = await runAction(() => api.saveArticleMeta(slug, { status: 'archived' }), `📦 已归档文章 ${slug}`);
    if (res) loadOverview();
  };

  const handleRestoreArticle = async (slug: string) => {
    const res = await runAction(() => api.saveArticleMeta(slug, { status: 'draft' }), `↩️ 已恢复文章 ${slug} 至待发队列`);
    if (res) loadOverview();
  };

  const handleOpenStudio = async (pipeline?: 'remotion' | 'docu') => {
    const port = pipeline === 'docu' ? '3001' : '3000';
    const res = await runTask(() => api.startStudio(pipeline), `🎨 Remotion Studio 启动中（http://localhost:${port}）`);
    if (res?.url) window.setTimeout(() => window.open(res.url, '_blank'), 1500);
  };

  const episodes = data?.episodes || [];
  const articles = data?.articles || [];
  const ideas = data?.ideas || [];
  const bgmCatalog = data?.bgmCatalog || [];

  const navCounts = useMemo(() => {
    let douyinPending = 0, wechatPending = 0, published = 0, archived = 0;
    for (const ep of episodes) {
      const bucket = ep.render.outBucket;
      if (bucket === 'published' || ep.meta.platforms.douyin.published || ep.meta.platforms.wechat.published) published++;
      else if (bucket === 'archived') archived++;
      else if (ep.primaryPlatform === 'douyin') douyinPending++;
      else wechatPending++;
    }
    return { douyinPending, wechatPending, published, archived };
  }, [episodes]);

  const mpPendingCount = useMemo(
    () => articles.filter((a) => !['published', 'archived'].includes(a.meta.status)).length,
    [articles]
  );

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">LEO</div>
          <div className="flex-1">
            <div className="brand-title">Leo自媒体工作台</div>
            <div
              className="brand-sub"
              title={`Leo Studio v${__WORKBENCH_VERSION__} · commit ${__WORKBENCH_COMMIT__} · 构建于 ${__WORKBENCH_BUILT_AT__}`}
            >
              <span>CONTENT SOP</span>
              <span className="brand-version">v{__WORKBENCH_VERSION__}</span>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-sm theme-toggle"
            onClick={() => setUiTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            title={uiTheme === 'dark' ? '切换到日间模式' : '切换到夜间模式'}
            aria-label={uiTheme === 'dark' ? '切换到日间模式' : '切换到夜间模式'}
          >
            {uiTheme === 'dark' ? '☀' : '☾'}
          </button>
        </div>

        <nav className="sidebar-nav">
          <div className="nav-group">
            <button className={`nav-item ${page === 'dashboard' ? 'active' : ''}`} onClick={() => setPage('dashboard')}>
              <span>🏠 今日总控台</span>
            </button>
          </div>

        <div className="nav-group">
          <div className="nav-label sidebar-step-label">选题与灵感</div>
          <button className={`nav-item ${page === 'inspiration' ? 'active' : ''}`} onClick={() => setPage('inspiration')}>
            <span>💡 灵感中心</span>
          </button>
          <button className={`nav-item ${page === 'events' ? 'active' : ''}`} onClick={() => setPage('events')}>
            <span>🔥 热点与观点</span>
          </button>
        </div>

        <div className="nav-group">
          <div className="nav-label sidebar-step-label">成果与发布</div>
          <button
            className={`nav-item ${page === 'overview' ? 'active' : ''}`}
            onClick={() => openBoard(boardView === 'published' ? 'douyin_pending' : boardView)}
            title={`抖音待发 ${navCounts.douyinPending} · 视频号待发 ${navCounts.wechatPending} · 已发布 ${navCounts.published}`}
          >
            <span>🎬 视频队列</span>
            <span className="nav-badge">{navCounts.douyinPending + navCounts.wechatPending}</span>
          </button>
          <button className={`nav-item ${page === 'articles' || page === 'article' ? 'active' : ''}`} onClick={() => setPage('articles')}>
            <span>📝 公众号图文</span>
            <span className="nav-badge">{mpPendingCount}</span>
          </button>
          <button className={`nav-item ${page === 'toutiao' ? 'active' : ''}`} onClick={() => setPage('toutiao')}>
            <span>🗞️ 头条号</span>
          </button>
        </div>

        <div className="nav-group">
          <div className="nav-label sidebar-step-label">经营复盘</div>
          <button className={`nav-item ${page === 'analytics' ? 'active' : ''}`} onClick={() => setPage('analytics')}>
            <span>📊 三平台复盘</span>
          </button>
          <button
            className={`nav-item ${page === 'growth' && growthInitialTab !== 'calibration' ? 'active' : ''}`}
            onClick={() => {
              setGrowthInitialTab('decisions');
              setGrowthInitialExpId(null);
              setPage('growth');
            }}
          >
            <span>🌱 增长决策 OS</span>
          </button>
        </div>

        <div className="nav-group">
          <button
            type="button"
            className={`nav-more-toggle ${['video_tasks', 'references', 'bgm', 'ideas'].includes(page) || (page === 'growth' && growthInitialTab === 'calibration') ? 'has-active' : ''}`}
            onClick={() => setMoreToolsOpen((v) => !v)}
            aria-expanded={moreToolsOpen}
          >
            <span>更多工具</span>
            <span className="nav-more-chevron">{moreToolsOpen ? '▾' : '▸'}</span>
          </button>
          {moreToolsOpen && (
            <div className="nav-more-list">
              <button className={`nav-item ${page === 'video_tasks' ? 'active' : ''}`} onClick={() => setPage('video_tasks')}>
                <span>🎞️ 视频生产任务</span>
              </button>
              <button className={`nav-item ${page === 'references' ? 'active' : ''}`} onClick={() => setPage('references')}>
                <span>🔍 爆款拆解</span>
              </button>
              <button className={`nav-item ${page === 'bgm' ? 'active' : ''}`} onClick={() => setPage('bgm')}>
                <span>🎵 音频素材库</span>
                <span className="nav-badge">{bgmCatalog.length}</span>
              </button>
              <button className={`nav-item ${page === 'ideas' ? 'active' : ''}`} onClick={() => setPage('ideas')}>
                <span>📋 旧版灵感评分库</span>
                <span className="nav-badge">{ideas.filter((i) => !i.hasEpisode).length}</span>
              </button>
              <button
                className={`nav-item ${page === 'growth' && growthInitialTab === 'calibration' ? 'active' : ''}`}
                onClick={() => {
                  setGrowthInitialTab('calibration');
                  setGrowthInitialExpId(null);
                  setPage('growth');
                }}
              >
                <span>🛡️ 高级审计入口</span>
              </button>
            </div>
          )}
        </div>

        {activeSlug && (() => {
          const activeEp = episodes.find((e) => e.slug === activeSlug);
          const isActivePublished = Boolean(
            activeEp && (
              activeEp.render.outBucket === 'published'
              || activeEp.meta.platforms.douyin.published
              || activeEp.meta.platforms.wechat.published
            )
          );
          return (
            <div className="nav-group">
              <div className="nav-label">{isActivePublished ? '当前查看（已发布）' : '当前编辑'}</div>
              <button className={`nav-item ${page === 'episode' ? 'active' : ''}`} onClick={() => setPage('episode')}>
                <span className="truncate">{isActivePublished ? '✅' : '🎬'} {activeSlug}</span>
              </button>
            </div>
          );
        })()}
        </nav>

        <div className="sidebar-footer">
          <button
            className="btn btn-primary btn-sm w-full"
            onClick={() => { setEpPrefill(null); setArtPrefill(null); setModalMode('episode'); }}
          >
            <IconPlus size={13} /> 新建内容
          </button>
          <div className="flex gap-6">
            <button className="btn btn-sm btn-ghost flex-1" onClick={handleOrganizeOut} disabled={organizing} title="整理 out/ 目录">
              <IconFolderSync size={13} /> {organizing ? '整理中' : '整理目录'}
            </button>
            <button className="btn btn-sm btn-ghost flex-1" onClick={loadOverview} title="刷新工作区">
              <IconRefresh size={13} /> 刷新
            </button>
          </div>
        </div>
      </aside>

      <main className="main-area">
        <div className="main-scroll">
          {loading ? (
            <div className="card text-center p-48 text-muted">正在加载工作台...</div>
          ) : error ? (
            <div className="card border-red p-24">
              <h3 className="mt-0 text-red">连接工作台服务失败</h3>
              <p>{error}</p>
              <button className="btn btn-primary" onClick={loadOverview}>重试</button>
            </div>
          ) : (
            <Suspense fallback={PageFallback}>
              {page === 'dashboard' && (
                <DataDashboard
                  onOpenEpisode={(slug, tab) => openEpisode(slug, tab || 'metrics')}
                  onOpenArticle={(slug, tab) => openArticle(slug, tab || 'publish')}
                  onOpenToutiao={(slug) => {
                    if (slug) setActiveToutiaoSlug(slug);
                    setPage('toutiao');
                  }}
                  onCreateEpisodeFromTopic={(p) => {
                    setEpPrefill({ pipeline: 'remotion', ...p });
                    setModalMode('episode');
                  }}
                  onOpenGrowthExperiments={openGrowthExperiments}
                  onToast={showToast}
                />
              )}

              {page === 'events' && (
                <EventHub
                  onCreateFromAngle={(p) => { setEpPrefill({ pipeline: 'remotion', ...p }); setModalMode('episode'); }}
                  onCreateArticleFromAngle={(p) => { setArtPrefill({ slug: p.slug, title: p.title, digest: p.digest, track: p.track }); setModalMode('article'); }}
                  onAddIdea={async (p) => { await runAction(() => api.createIdea(p), `💡 已加入选题库：${p.title}`); }}
                  onToast={showToast}
                />
              )}

              {page === 'overview' && (
                <OverviewBoard
                  episodes={episodes}
                  themes={data?.themes || []}
                  activeView={boardView}
                  onViewChange={setBoardView}
                  onOpenEpisode={openEpisode}
                  onNewEpisode={() => { setEpPrefill(null); setModalMode('episode'); }}
                  onBatchRender={() => runTask(() => api.startBatchRender())}
                  onRenderEpisode={(slug) => runTask(() => api.startRender({ slug }))}
                  onRenderCover={(slug) => runTask(() => api.startCoverRender(slug))}
                  onOpenStudio={() => handleOpenStudio('remotion')}
                  onOpenFolder={(slug) => runAction(() => api.openFolder(slug), `📂 已打开 ${slug} 输出目录`)}
                  onMarkPublished={handleMarkPublished}
                  onUnpublish={handleUnpublish}
                  onArchive={handleArchive}
                  onOrganizeOut={handleOrganizeOut}
                />
              )}

              {page === 'articles' && (
                <ArticlesBoard
                  articles={articles}
                  scheduleStrip={data?.bjtScheduleStrip || []}
                  mpStatus={data?.mpStatus}
                  onOpenArticle={openArticle}
                  onNewArticle={() => { setArtPrefill(null); setModalMode('article'); }}
                  onBuildArticle={(slug) => runTask(() => api.buildArticle(slug, false))}
                  onPushArticle={(slug) => runTask(() => api.pushArticleDraft(slug, { dryRun: false }))}
                  onOpenEpisode={(s) => openEpisode(s, 'script')}
                  onArchiveArticle={handleArchiveArticle}
                  onRestoreArticle={handleRestoreArticle}
                />
              )}

              {page === 'toutiao' && (
                <ToutiaoStudio initialSlug={activeToutiaoSlug} onToast={showToast} />
              )}

              {page === 'video_tasks' && <VideoTasksView />}

              {page === 'inspiration' && <InspirationHubView />}

              {page === 'article' && activeArticleSlug && (
                <ArticleStudio
                  slug={activeArticleSlug}
                  initialTab={activeArticleTab}
                  refreshSignal={refreshSignal}
                  onBack={() => setPage('articles')}
                  onToast={showToast}
                  onOverviewDirty={loadOverview}
                  onTaskStarted={trackTask}
                  onOpenEpisode={(s) => openEpisode(s, 'script')}
                />
              )}

              {page === 'ideas' && (
                <IdeasPool
                  ideas={ideas}
                  onCreateFromIdea={(idea: IdeaItem) => {
                    setEpPrefill({
                      pipeline: 'remotion',
                      slug: idea.slug,
                      title: idea.title,
                      shortTitle: idea.title.slice(0, 14),
                      topic: idea.topic || idea.logic || '',
                      contentTrack: idea.mainType === 'ai_tools' ? 'ai_tools' : 'extreme_science',
                    });
                    setModalMode('episode');
                  }}
                  onOpenEpisode={(s) => openEpisode(s, 'script')}
                  onAddIdea={async (p) => { await runAction(() => api.createIdea(p), `💡 已加入选题库：${p.title}`); }}
                />
              )}

              {page === 'bgm' && (
                <BgmLibrary
                  catalog={bgmCatalog}
                  episodes={episodes}
                  onSwapBgm={(slug, bgm, volume) => runTask(() => api.startSwapBgm({ slug, bgm, volume, syncScript: true }))}
                  onDeleteBgm={async (track) => {
                    const res = await runAction(() => api.deleteBgm(track.id), `🗑️ 已删除音频：${track.label}`);
                    if (res?.bgmCatalog) {
                      setBgmCatalog(res.bgmCatalog);
                      return true;
                    }
                    return false;
                  }}
                />
              )}

              {page === 'analytics' && (
                <AnalyticsView
                  episodes={episodes}
                  articles={articles}
                  onOpenEpisode={(s, t) => openEpisode(s, t)}
                  onOpenArticle={(s, t) => openArticle(s, t || 'publish')}
                  onBatchImported={loadOverview}
                  onToast={showToast}
                />
              )}

              {page === 'growth' && (
                <GrowthOSView
                  initialTab={growthInitialTab}
                  initialExperimentId={growthInitialExpId}
                  onInitialHandled={() => setGrowthInitialExpId(null)}
                />
              )}

              {page === 'references' && (
                <ReferenceStudio
                  onTaskStarted={trackTask}
                  onToast={showToast}
                  onCreateEpisodeFromRef={(p) => {
                    setEpPrefill({ pipeline: 'remotion', ...p });
                    setModalMode('episode');
                  }}
                />
              )}

              {page === 'episode' && activeSlug && (
                <EpisodeStudio
                  slug={activeSlug}
                  initialTab={activeStudioTab}
                  bgmCatalog={bgmCatalog}
                  themes={data?.themes || []}
                  voices={data?.voices || []}
                  sceneTypes={data?.sceneTypes || []}
                  refreshSignal={refreshSignal}
                  onBack={() => setPage('overview')}
                  onToast={showToast}
                  onStartRender={(slug, opts) => runTask(() => api.startRender({ slug, forceTts: opts?.forceTts }))}
                  onStartCoverRender={(slug) => runTask(() => api.startCoverRender(slug))}
                  onStartSwapBgm={(slug, bgm, volume) => runTask(() => api.startSwapBgm({ slug, bgm, volume, syncScript: true }))}
                  onFetchGithubAssets={(slug, repoUrl) => runTask(() => api.fetchGithubAssets(slug, repoUrl))}
                  onStartY2dClip={(p) => runTask(() => api.startY2dClip(p))}
                  onCleanY2dTemp={(slug) => runTask(() => api.cleanY2dTemp(slug))}
                  onOpenStudio={handleOpenStudio}
                  onOverviewDirty={loadOverview}
                  onTaskStarted={trackTask}
                />
              )}
            </Suspense>
          )}
        </div>
      </main>

      <CreateContentModal
        mode={modalMode}
        episodePrefill={epPrefill}
        articlePrefill={artPrefill}
        onSwitchMode={setModalMode}
        onClose={() => setModalMode(null)}
        onCreatedEpisode={(slug) => openEpisode(slug, 'script')}
        onCreatedArticle={(slug) => openArticle(slug, 'edit')}
      />

      <TaskDrawer
        task={activeTask}
        expanded={drawerExpanded}
        onToggle={() => setDrawerExpanded(!drawerExpanded)}
        onClose={clearActiveTask}
        onCancel={(id) => runAction(() => api.cancelTask(id), '🛑 已发送取消指令')}
      />

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
};
