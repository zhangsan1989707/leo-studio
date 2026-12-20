import React, { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from './api';
import { CreateContentModal, type ArticlePrefill, type EpisodePrefill } from './components/CreateContentModal';
import { CLEAN_UNSAVED_GUARD, UnsavedChangesModal, type UnsavedGuardState } from './components/UnsavedChangesModal';
import {
  IconArchive,
  IconBarChart,
  IconCheckCircle,
  IconChevronDown,
  IconChevronRight,
  IconClapperboard,
  IconFileText,
  IconFilm,
  IconFlame,
  IconLayoutDashboard,
  IconLightbulb,
  IconMoon,
  IconMusic,
  IconNewspaper,
  IconPlus,
  IconRefresh,
  IconScanSearch,
  IconScatterChart,
  IconSend,
  IconShieldCheck,
  IconSun,
  IconTrendingUp,
} from './components/Icons';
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
import type { DashboardSubView } from './components/DataDashboard';
import type { BoardView } from './components/OverviewBoard';
import type { StudioTab } from './components/EpisodeStudio';
import type { ArticleStudioTab } from './components/ArticleStudio';

type NavPage = 'dashboard' | 'events' | 'overview' | 'episode' | 'video_tasks' | 'articles' | 'article' | 'toutiao' | 'bgm' | 'analytics' | 'growth' | 'references' | 'inspiration';
type NavGroupKey = 'plan' | 'produce' | 'publish' | 'growth' | 'tools';

const NAV_GROUPS_STORAGE_KEY = 'wb.nav.groups';
const DEFAULT_OPEN_GROUPS: Record<NavGroupKey, boolean> = {
  plan: true,
  produce: false,
  publish: false,
  growth: false,
  tools: false,
};

function readInitialOpenGroups(): Record<NavGroupKey, boolean> {
  if (typeof window === 'undefined') return DEFAULT_OPEN_GROUPS;
  try {
    const raw = window.localStorage.getItem(NAV_GROUPS_STORAGE_KEY);
    if (!raw) return DEFAULT_OPEN_GROUPS;
    const parsed = JSON.parse(raw);
    if (parsed && typeof parsed === 'object') {
      return {
        plan: typeof parsed.plan === 'boolean' ? parsed.plan : DEFAULT_OPEN_GROUPS.plan,
        produce: typeof parsed.produce === 'boolean' ? parsed.produce : DEFAULT_OPEN_GROUPS.produce,
        publish: typeof parsed.publish === 'boolean' ? parsed.publish : DEFAULT_OPEN_GROUPS.publish,
        growth: typeof parsed.growth === 'boolean' ? parsed.growth : DEFAULT_OPEN_GROUPS.growth,
        tools: typeof parsed.tools === 'boolean' ? parsed.tools : DEFAULT_OPEN_GROUPS.tools,
      };
    }
  } catch {
    /* ignore */
  }
  return DEFAULT_OPEN_GROUPS;
}

// 路由级按需懒加载（配合 esbuild splitting，大幅缩减首屏 JS 体积）
const DataDashboard = lazy(() => import('./components/DataDashboard').then((m) => ({ default: m.DataDashboard })));
const OverviewBoard = lazy(() => import('./components/OverviewBoard').then((m) => ({ default: m.OverviewBoard })));
const EpisodeStudio = lazy(() => import('./components/EpisodeStudio').then((m) => ({ default: m.EpisodeStudio })));
const ArticlesBoard = lazy(() => import('./components/ArticlesBoard').then((m) => ({ default: m.ArticlesBoard })));
const ArticleStudio = lazy(() => import('./components/ArticleStudio').then((m) => ({ default: m.ArticleStudio })));
const ToutiaoStudio = lazy(() => import('./components/ToutiaoStudio').then((m) => ({ default: m.ToutiaoStudio })));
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
  const [dashboardSubView, setDashboardSubView] = useState<DashboardSubView>('control');
  const [boardView, setBoardView] = useState<BoardView>('douyin_pending');
  const [activeSlug, setActiveSlug] = useState<string | null>(null);
  const [activeStudioTab, setActiveStudioTab] = useState<StudioTab>('script');
  const [activeArticleSlug, setActiveArticleSlug] = useState<string | null>(null);
  const [activeArticleTab, setActiveArticleTab] = useState<ArticleStudioTab>('edit');
  const [activeToutiaoSlug, setActiveToutiaoSlug] = useState<string | null>(null);
  const [growthInitialTab, setGrowthInitialTab] = useState<'decisions' | 'baselines' | 'signals' | 'tracks' | 'calibration'>('decisions');
  const [growthInitialExpId, setGrowthInitialExpId] = useState<string | null>(null);
  const [openGroups, setOpenGroups] = useState<Record<NavGroupKey, boolean>>(readInitialOpenGroups);

  const [modalMode, setModalMode] = useState<'episode' | 'article' | null>(null);
  const [epPrefill, setEpPrefill] = useState<EpisodePrefill | null>(null);
  const [artPrefill, setArtPrefill] = useState<ArticlePrefill | null>(null);

  // 统一编辑离开保护：覆盖视频编辑器与公众号文章编辑器
  const unsavedGuardRef = useRef<UnsavedGuardState>(CLEAN_UNSAVED_GUARD);
  const [pendingNav, setPendingNav] = useState<{ label: string; run: () => void } | null>(null);
  const [guardSaving, setGuardSaving] = useState(false);

  const handleUnsavedChange = useCallback((state: UnsavedGuardState) => {
    unsavedGuardRef.current = state;
  }, []);

  const guardNavigation = useCallback((action: () => void) => {
    if (unsavedGuardRef.current.dirty) {
      setPendingNav({ label: unsavedGuardRef.current.label, run: action });
      return;
    }
    action();
  }, []);

  const handleGuardSaveAndLeave = useCallback(async () => {
    if (!pendingNav) return;
    setGuardSaving(true);
    try {
      const ok = await unsavedGuardRef.current.save();
      if (ok) {
        unsavedGuardRef.current = CLEAN_UNSAVED_GUARD;
        const nextAction = pendingNav.run;
        setPendingNav(null);
        nextAction();
      }
    } finally {
      setGuardSaving(false);
    }
  }, [pendingNav]);

  const handleGuardDiscardAndLeave = useCallback(() => {
    if (!pendingNav) return;
    unsavedGuardRef.current = CLEAN_UNSAVED_GUARD;
    const nextAction = pendingNav.run;
    setPendingNav(null);
    nextAction();
  }, [pendingNav]);

  const handleGuardCancel = useCallback(() => {
    setPendingNav(null);
  }, []);

  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (!unsavedGuardRef.current.dirty) return;
      e.preventDefault();
      e.returnValue = '';
    };
    window.addEventListener('beforeunload', onBeforeUnload);
    return () => window.removeEventListener('beforeunload', onBeforeUnload);
  }, []);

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
    try { window.localStorage.setItem(NAV_GROUPS_STORAGE_KEY, JSON.stringify(openGroups)); } catch { /* ignore */ }
  }, [openGroups]);

  // 自动展开当前激活路由所属分组，避免激活项被隐藏在折叠分组中
  const activeGroupKey: NavGroupKey | null = useMemo(() => {
    if (page === 'inspiration' || page === 'events') return 'plan';
    if (
      page === 'video_tasks'
      || (page === 'overview' && boardView !== 'published' && boardView !== 'archived')
      || page === 'episode'
      || page === 'articles'
      || page === 'article'
      || page === 'toutiao'
      || page === 'bgm'
    ) return 'produce';
    if (
      (page === 'dashboard' && dashboardSubView === 'works')
      || (page === 'overview' && (boardView === 'published' || boardView === 'archived'))
    ) return 'publish';
    if (
      page === 'analytics'
      || (page === 'growth' && growthInitialTab !== 'calibration')
      || (page === 'dashboard' && dashboardSubView === 'data')
    ) return 'growth';
    if (page === 'references' || (page === 'growth' && growthInitialTab === 'calibration')) return 'tools';
    return null;
  }, [page, dashboardSubView, boardView, growthInitialTab]);

  useEffect(() => {
    if (activeGroupKey && !openGroups[activeGroupKey]) {
      setOpenGroups((prev) => (prev[activeGroupKey] ? prev : { ...prev, [activeGroupKey]: true }));
    }
  }, [activeGroupKey]);

  const toggleGroup = (key: NavGroupKey) => {
    setOpenGroups((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  useEffect(() => {
    loadOverview();
    connectEventStream();
  }, []);

  const navigatePage = (nextPage: NavPage) => {
    if (page === nextPage) return;
    guardNavigation(() => setPage(nextPage));
  };

  const openEpisode = (slug: string, tab: StudioTab = 'script') => {
    if (page === 'episode' && activeSlug === slug) {
      setActiveStudioTab(tab);
      return;
    }
    guardNavigation(() => {
      setActiveSlug(slug);
      setActiveStudioTab(tab);
      setPage('episode');
    });
  };

  const openArticle = (slug: string, tab: ArticleStudioTab = 'edit') => {
    if (page === 'article' && activeArticleSlug === slug) {
      setActiveArticleTab(tab);
      return;
    }
    guardNavigation(() => {
      setActiveArticleSlug(slug);
      setActiveArticleTab(tab);
      setPage('article');
    });
  };

  const openBoard = (view: BoardView) => {
    if (page === 'overview' && boardView === view) return;
    guardNavigation(() => {
      setBoardView(view);
      setPage('overview');
    });
  };

  const openDashboardView = (subView: DashboardSubView) => {
    if (page === 'dashboard' && dashboardSubView === subView) return;
    guardNavigation(() => {
      setDashboardSubView(subView);
      setPage('dashboard');
    });
  };

  const openGrowthTab = (tab: 'decisions' | 'baselines' | 'signals' | 'tracks' | 'calibration') => {
    if (page === 'growth' && growthInitialTab === tab && !growthInitialExpId) return;
    guardNavigation(() => {
      setGrowthInitialTab(tab);
      setGrowthInitialExpId(null);
      setPage('growth');
    });
  };

  const openGrowthExperiments = (experimentId?: string) => {
    guardNavigation(() => {
      setGrowthInitialTab('tracks');
      setGrowthInitialExpId(experimentId || null);
      setPage('growth');
    });
  };

  const runTask = async <T extends { task: any }>(fn: () => Promise<T>, msg?: string) => {
    const res = await runAction(fn, msg);
    if (res?.task) trackTask(res.task);
    return res;
  };

  const handleOrganizeOut = async () => {
    const res = await runAction(() => api.organizeOut());
    if (res) {
      showToast(res.movedCount > 0 ? `📦 已整理 ${res.movedCount} 个目录` : '✅ out/ 目录已经很整洁');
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

  const isVideoQueueActive = page === 'overview' && boardView !== 'published' && boardView !== 'archived';
  const isArchiveActive = page === 'overview' && (boardView === 'published' || boardView === 'archived');
  const isControlActive = page === 'dashboard' && dashboardSubView !== 'works' && dashboardSubView !== 'data';
  const isPublishManageActive = page === 'dashboard' && dashboardSubView === 'works';
  const isScatterTrendActive = page === 'dashboard' && dashboardSubView === 'data';

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">LEO</div>
          <div className="flex-1">
            <div className="brand-title">Leo Studio</div>
            <div
              className="brand-sub"
              title={`Leo Studio v${__WORKBENCH_VERSION__} · commit ${__WORKBENCH_COMMIT__} · 构建于 ${__WORKBENCH_BUILT_AT__}`}
            >
              <span>CONTENT OS</span>
              <span className="brand-version">v{__WORKBENCH_VERSION__}</span>
            </div>
          </div>
          <button
            type="button"
            className="btn btn-sm btn-ghost theme-toggle"
            onClick={() => setUiTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            title={uiTheme === 'dark' ? '切换到日间模式' : '切换到夜间模式'}
            aria-label={uiTheme === 'dark' ? '切换到日间模式' : '切换到夜间模式'}
          >
            {uiTheme === 'dark' ? <IconSun size={15} /> : <IconMoon size={15} />}
          </button>
        </div>

        <nav className="sidebar-nav" aria-label="主导航">
          {/* 工作台 */}
          <div className="nav-group">
            <div className="nav-label">工作台</div>
            <button
              type="button"
              className={`nav-item ${isControlActive ? 'active' : ''}`}
              onClick={() => openDashboardView('control')}
            >
              <span className="nav-item-main">
                <IconLayoutDashboard size={17} className="nav-icon" />
                <span className="nav-item-text">今日总控台</span>
              </span>
            </button>
          </div>

          {/* 01 · 内容策划 */}
          <div className="nav-group">
            <button
              type="button"
              data-nav-group="plan"
              className={`nav-group-toggle ${activeGroupKey === 'plan' ? 'has-active' : ''} ${activeGroupKey === 'plan' && !openGroups.plan ? 'is-collapsed-active' : ''}`}
              onClick={() => toggleGroup('plan')}
              aria-expanded={openGroups.plan}
            >
              <span className="nav-group-title">
                01 · 内容策划
                {activeGroupKey === 'plan' && !openGroups.plan && (
                  <span className="nav-group-active-dot" aria-label="当前所在模块" />
                )}
              </span>
              {openGroups.plan ? <IconChevronDown size={13} className="nav-chevron" /> : <IconChevronRight size={13} className="nav-chevron" />}
            </button>
            {openGroups.plan && (
              <div className="nav-group-items">
                <button
                  type="button"
                  className={`nav-item ${page === 'inspiration' ? 'active' : ''}`}
                  onClick={() => navigatePage('inspiration')}
                >
                  <span className="nav-item-main">
                    <IconLightbulb size={17} className="nav-icon" />
                    <span className="nav-item-text">灵感中心</span>
                  </span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${page === 'events' ? 'active' : ''}`}
                  onClick={() => navigatePage('events')}
                >
                  <span className="nav-item-main">
                    <IconFlame size={17} className="nav-icon" />
                    <span className="nav-item-text">热点与观点</span>
                  </span>
                </button>
              </div>
            )}
          </div>

          {/* 02 · 内容生产 */}
          <div className="nav-group">
            <button
              type="button"
              data-nav-group="produce"
              className={`nav-group-toggle ${activeGroupKey === 'produce' ? 'has-active' : ''} ${activeGroupKey === 'produce' && !openGroups.produce ? 'is-collapsed-active' : ''}`}
              onClick={() => toggleGroup('produce')}
              aria-expanded={openGroups.produce}
            >
              <span className="nav-group-title">
                02 · 内容生产
                {activeGroupKey === 'produce' && !openGroups.produce && (
                  <span className="nav-group-active-dot" aria-label="当前所在模块" />
                )}
              </span>
              {openGroups.produce ? <IconChevronDown size={13} className="nav-chevron" /> : <IconChevronRight size={13} className="nav-chevron" />}
            </button>
            {openGroups.produce && (
              <div className="nav-group-items">
                <button
                  type="button"
                  className={`nav-item ${page === 'video_tasks' ? 'active' : ''}`}
                  onClick={() => navigatePage('video_tasks')}
                >
                  <span className="nav-item-main">
                    <IconClapperboard size={17} className="nav-icon" />
                    <span className="nav-item-text">视频生产任务</span>
                  </span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${isVideoQueueActive ? 'active' : ''}`}
                  onClick={() => openBoard(boardView === 'published' || boardView === 'archived' ? 'douyin_pending' : boardView)}
                  title={`抖音待发 ${navCounts.douyinPending} · 视频号待发 ${navCounts.wechatPending}`}
                >
                  <span className="nav-item-main">
                    <IconFilm size={17} className="nav-icon" />
                    <span className="nav-item-text">视频队列</span>
                  </span>
                  <span className="nav-badge">{navCounts.douyinPending + navCounts.wechatPending}</span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${page === 'articles' ? 'active' : ''}`}
                  onClick={() => navigatePage('articles')}
                >
                  <span className="nav-item-main">
                    <IconFileText size={17} className="nav-icon" />
                    <span className="nav-item-text">公众号图文</span>
                  </span>
                  <span className="nav-badge">{mpPendingCount}</span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${page === 'toutiao' ? 'active' : ''}`}
                  onClick={() => navigatePage('toutiao')}
                >
                  <span className="nav-item-main">
                    <IconNewspaper size={17} className="nav-icon" />
                    <span className="nav-item-text">头条号</span>
                  </span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${page === 'bgm' ? 'active' : ''}`}
                  onClick={() => navigatePage('bgm')}
                >
                  <span className="nav-item-main">
                    <IconMusic size={17} className="nav-icon" />
                    <span className="nav-item-text">音频素材库</span>
                  </span>
                  <span className="nav-badge">{bgmCatalog.length}</span>
                </button>
              </div>
            )}
          </div>

          {/* 03 · 发布运营 */}
          <div className="nav-group">
            <button
              type="button"
              data-nav-group="publish"
              className={`nav-group-toggle ${activeGroupKey === 'publish' ? 'has-active' : ''} ${activeGroupKey === 'publish' && !openGroups.publish ? 'is-collapsed-active' : ''}`}
              onClick={() => toggleGroup('publish')}
              aria-expanded={openGroups.publish}
            >
              <span className="nav-group-title">
                03 · 发布运营
                {activeGroupKey === 'publish' && !openGroups.publish && (
                  <span className="nav-group-active-dot" aria-label="当前所在模块" />
                )}
              </span>
              {openGroups.publish ? <IconChevronDown size={13} className="nav-chevron" /> : <IconChevronRight size={13} className="nav-chevron" />}
            </button>
            {openGroups.publish && (
              <div className="nav-group-items">
                <button
                  type="button"
                  className={`nav-item ${isPublishManageActive ? 'active' : ''}`}
                  onClick={() => openDashboardView('works')}
                >
                  <span className="nav-item-main">
                    <IconSend size={17} className="nav-icon" />
                    <span className="nav-item-text">多平台发布管理</span>
                  </span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${isArchiveActive ? 'active' : ''}`}
                  onClick={() => openBoard('published')}
                  title={`已发布 ${navCounts.published} · 已归档 ${navCounts.archived}（含整理目录）`}
                >
                  <span className="nav-item-main">
                    <IconArchive size={17} className="nav-icon" />
                    <span className="nav-item-text">内容归档</span>
                  </span>
                  <span className="nav-badge">{navCounts.published + navCounts.archived}</span>
                </button>
              </div>
            )}
          </div>

          {/* 04 · 数据与增长 */}
          <div className="nav-group">
            <button
              type="button"
              data-nav-group="growth"
              className={`nav-group-toggle ${activeGroupKey === 'growth' ? 'has-active' : ''} ${activeGroupKey === 'growth' && !openGroups.growth ? 'is-collapsed-active' : ''}`}
              onClick={() => toggleGroup('growth')}
              aria-expanded={openGroups.growth}
            >
              <span className="nav-group-title">
                04 · 数据与增长
                {activeGroupKey === 'growth' && !openGroups.growth && (
                  <span className="nav-group-active-dot" aria-label="当前所在模块" />
                )}
              </span>
              {openGroups.growth ? <IconChevronDown size={13} className="nav-chevron" /> : <IconChevronRight size={13} className="nav-chevron" />}
            </button>
            {openGroups.growth && (
              <div className="nav-group-items">
                <button
                  type="button"
                  className={`nav-item ${page === 'analytics' ? 'active' : ''}`}
                  onClick={() => navigatePage('analytics')}
                >
                  <span className="nav-item-main">
                    <IconBarChart size={17} className="nav-icon" />
                    <span className="nav-item-text">三平台数据复盘</span>
                  </span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${page === 'growth' && growthInitialTab !== 'calibration' ? 'active' : ''}`}
                  onClick={() => openGrowthTab('decisions')}
                >
                  <span className="nav-item-main">
                    <IconTrendingUp size={17} className="nav-icon" />
                    <span className="nav-item-text">增长决策 OS</span>
                  </span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${isScatterTrendActive ? 'active' : ''}`}
                  onClick={() => openDashboardView('data')}
                >
                  <span className="nav-item-main">
                    <IconScatterChart size={17} className="nav-icon" />
                    <span className="nav-item-text">散点趋势</span>
                  </span>
                </button>
              </div>
            )}
          </div>

          {/* 05 · 工具与管理 */}
          <div className="nav-group">
            <button
              type="button"
              data-nav-group="tools"
              className={`nav-group-toggle ${activeGroupKey === 'tools' ? 'has-active' : ''} ${activeGroupKey === 'tools' && !openGroups.tools ? 'is-collapsed-active' : ''}`}
              onClick={() => toggleGroup('tools')}
              aria-expanded={openGroups.tools}
            >
              <span className="nav-group-title">
                05 · 工具与管理
                {activeGroupKey === 'tools' && !openGroups.tools && (
                  <span className="nav-group-active-dot" aria-label="当前所在模块" />
                )}
              </span>
              {openGroups.tools ? <IconChevronDown size={13} className="nav-chevron" /> : <IconChevronRight size={13} className="nav-chevron" />}
            </button>
            {openGroups.tools && (
              <div className="nav-group-items">
                <button
                  type="button"
                  className={`nav-item ${page === 'references' ? 'active' : ''}`}
                  onClick={() => navigatePage('references')}
                >
                  <span className="nav-item-main">
                    <IconScanSearch size={17} className="nav-icon" />
                    <span className="nav-item-text">爆款拆解</span>
                  </span>
                </button>
                <button
                  type="button"
                  className={`nav-item ${page === 'growth' && growthInitialTab === 'calibration' ? 'active' : ''}`}
                  onClick={() => openGrowthTab('calibration')}
                >
                  <span className="nav-item-main">
                    <IconShieldCheck size={17} className="nav-icon" />
                    <span className="nav-item-text">高级审计入口</span>
                  </span>
                </button>
              </div>
            )}
          </div>

          {/* 动态上下文区域：当前编辑/查看的视频或文章 */}
          {(activeSlug || activeArticleSlug) && (
            <div className="nav-group nav-group-context" data-nav-context="active">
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
                  <div className="nav-context-item">
                    <div className="nav-label">{isActivePublished ? '当前查看（已发布）' : '当前编辑'}</div>
                    <button
                      type="button"
                      data-nav-context-item="episode"
                      className={`nav-item ${page === 'episode' ? 'active' : ''}`}
                      onClick={() => navigatePage('episode')}
                      title={activeSlug}
                    >
                      <span className="nav-item-main">
                        {isActivePublished ? <IconCheckCircle size={17} className="nav-icon" /> : <IconFilm size={17} className="nav-icon" />}
                        <span className="nav-item-text truncate">{activeSlug}</span>
                      </span>
                    </button>
                  </div>
                );
              })()}
              {activeArticleSlug && (() => {
                const activeArt = articles.find((a) => a.slug === activeArticleSlug);
                const isArtPublished = Boolean(activeArt && activeArt.meta.status === 'published');
                const artLabel = activeArt?.title?.trim() || activeArticleSlug;
                return (
                  <div className="nav-context-item">
                    <div className="nav-label">{isArtPublished ? '当前查看文章（已发布）' : '当前编辑文章'}</div>
                    <button
                      type="button"
                      data-nav-context-item="article"
                      className={`nav-item ${page === 'article' ? 'active' : ''}`}
                      onClick={() => navigatePage('article')}
                      title={artLabel}
                    >
                      <span className="nav-item-main">
                        {isArtPublished ? <IconCheckCircle size={17} className="nav-icon" /> : <IconFileText size={17} className="nav-icon" />}
                        <span className="nav-item-text truncate">{artLabel}</span>
                      </span>
                    </button>
                  </div>
                );
              })()}
            </div>
          )}
        </nav>

        <div className="sidebar-footer">
          <button
            type="button"
            className="btn btn-primary w-full sidebar-cta"
            onClick={() => { setEpPrefill(null); setArtPrefill(null); setModalMode('episode'); }}
          >
            <IconPlus size={15} /> 新建内容
          </button>
          <button
            type="button"
            className="sidebar-util-btn"
            onClick={loadOverview}
            title="刷新工作区数据"
          >
            <IconRefresh size={13} /> 刷新工作区
          </button>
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
                  subView={dashboardSubView}
                  onSubViewChange={setDashboardSubView}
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
                  onOpenInspirationHub={() => setPage('inspiration')}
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
                  onBack={() => navigatePage('articles')}
                  onToast={showToast}
                  onOverviewDirty={loadOverview}
                  onTaskStarted={trackTask}
                  onOpenEpisode={(s) => openEpisode(s, 'script')}
                  onUnsavedChange={handleUnsavedChange}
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
                  onBack={() => navigatePage('overview')}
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
                  onUnsavedChange={handleUnsavedChange}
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

      <UnsavedChangesModal
        open={Boolean(pendingNav)}
        label={pendingNav?.label || ''}
        saving={guardSaving}
        onSaveAndLeave={handleGuardSaveAndLeave}
        onDiscardAndLeave={handleGuardDiscardAndLeave}
        onCancel={handleGuardCancel}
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
