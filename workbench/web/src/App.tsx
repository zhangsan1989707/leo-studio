import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from './api';
import { AnalyticsView } from './components/AnalyticsView';
import { ArticlesBoard } from './components/ArticlesBoard';
import { ArticleStudio, type ArticleStudioTab } from './components/ArticleStudio';
import { BgmLibrary } from './components/BgmLibrary';
import { EpisodeStudio, type StudioTab } from './components/EpisodeStudio';
import { EventHub } from './components/EventHub';
import { IconFolderSync, IconPlus, IconRefresh } from './components/Icons';
import { IdeasPool } from './components/IdeasPool';
import { OverviewBoard, type BoardView } from './components/OverviewBoard';
import { TaskDrawer } from './components/TaskDrawer';
import type { IdeaItem, OverviewResponse, TaskRecord } from './types';

type NavPage = 'events' | 'overview' | 'articles' | 'article' | 'ideas' | 'bgm' | 'analytics' | 'episode';
type UiTheme = 'dark' | 'light';

export const App: React.FC = () => {
  const [uiTheme, setUiTheme] = useState<UiTheme>(() =>
    typeof window !== 'undefined' && localStorage.getItem('workbench_theme') === 'light'
      ? 'light'
      : 'dark',
  );
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState<NavPage>('overview');
  const [boardView, setBoardView] = useState<BoardView>('douyin_pending');
  const [activeSlug, setActiveSlug] = useState<string | null>(null);
  const [activeStudioTab, setActiveStudioTab] = useState<StudioTab>('script');
  const [activeArticleSlug, setActiveArticleSlug] = useState<string | null>(null);
  const [activeArticleTab, setActiveArticleTab] = useState<ArticleStudioTab>('edit');
  const [episodeRefreshSignal, setEpisodeRefreshSignal] = useState(0);
  const [newArtOpen, setNewArtOpen] = useState(false);
  const [newArtForm, setNewArtForm] = useState({
    slug: '',
    title: '',
    track: 'bigtech_capital',
    tier: 'A',
    kind: 'article',
    digest: '',
    scheduleDateBjt: '',
  });
  const [creatingArt, setCreatingArt] = useState(false);

  const [activeTask, setActiveTask] = useState<TaskRecord | null>(null);
  const activeTaskLogsRef = useRef(0);
  const [drawerExpanded, setDrawerExpanded] = useState(true);
  const [toast, setToast] = useState<string | null>(null);
  const [organizing, setOrganizing] = useState(false);

  const [newEpOpen, setNewEpOpen] = useState(false);
  const [newEpForm, setNewEpForm] = useState({
    pipeline: 'remotion' as 'remotion' | 'y2d',
    youtubeUrl: '',
    slug: '',
    title: '',
    shortTitle: '',
    topic: '',
    contentTrack: 'ai_tools',
    contentFormat: 'short',
  });
  const [creatingEp, setCreatingEp] = useState(false);

  const showToast = useCallback((msg: string) => {
    setToast(msg);
  }, []);

  useEffect(() => {
    document.documentElement.dataset.theme = uiTheme;
    localStorage.setItem('workbench_theme', uiTheme);
  }, [uiTheme]);

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 3200);
    return () => clearTimeout(t);
  }, [toast]);

  const loadOverview = useCallback(async () => {
    try {
      const res = await api.getOverview();
      setData(res);
      setError(null);
    } catch (err: any) {
      setError(err.message || '无法连接工作台后端服务');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  useEffect(() => {
    activeTaskLogsRef.current = activeTask?.totalLogs ?? 0;
  }, [activeTask?.id, activeTask?.totalLogs]);

  useEffect(() => {
    if (!activeTask || (activeTask.status !== 'running' && activeTask.status !== 'queued')) return;
    const taskId = activeTask.id;
    let cancelled = false;
    const timer = setInterval(async () => {
      try {
        const next = await api.getTask(taskId, activeTaskLogsRef.current);
        if (cancelled) return;
        activeTaskLogsRef.current = next.totalLogs;
        setActiveTask((prev) => {
          if (!prev || prev.id !== next.id) return prev;
          return {
            ...next,
            logs: [...prev.logs, ...next.logs],
          };
        });
        if (next.status !== 'running' && next.status !== 'queued') {
          clearInterval(timer);
          loadOverview();
          setEpisodeRefreshSignal((n) => n + 1);
          if (next.status === 'done') {
            showToast(`✅ 任务完成：${next.label}`);
          } else if (next.status === 'error') {
            showToast(`❌ 任务失败：${next.label}，请查看日志`);
          }
        }
      } catch {
        // ignore transient poll errors
      }
    }, 800);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [activeTask?.id, activeTask?.status, loadOverview, showToast]);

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

  const openNewArticleFromAngle = (draft: { slug: string; title: string; digest: string; track: string }) => {
    setNewArtForm({
      slug: draft.slug,
      title: draft.title.slice(0, 28),
      track: draft.track || 'bigtech_capital',
      tier: draft.track === 'ai_tools_config' ? 'B' : 'A',
      kind: 'article',
      digest: draft.digest || '',
      scheduleDateBjt: '',
    });
    setNewArtOpen(true);
  };

  const handleCreateArticle = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingArt(true);
    try {
      const res = await api.createArticle(newArtForm);
      setNewArtOpen(false);
      setNewArtForm({ slug: '', title: '', track: 'bigtech_capital', tier: 'A', kind: 'article', digest: '', scheduleDateBjt: '' });
      await loadOverview();
      openArticle(res.slug, 'edit');
      showToast(`✅ 已创建公众号文章脚手架：${res.slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    } finally {
      setCreatingArt(false);
    }
  };

  const handleBuildArticle = async (slug: string) => {
    try {
      const res = await api.buildArticle(slug, false);
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`⚙️ 正在构建公众号 HTML：${slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handlePushArticle = async (slug: string) => {
    try {
      const res = await api.pushArticleDraft(slug, { dryRun: false });
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`🚀 正在推送至微信公众号草稿箱：${slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleStartRender = async (slug: string, opts: { forceTts?: boolean } = {}) => {
    try {
      const res = await api.startRender({ slug, forceTts: opts.forceTts });
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(res.task.status === 'queued' ? `🕒 已加入渲染队列：${slug}（前序完成后自动启动）` : `🚀 已开始渲染：${slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleFetchGithubAssets = async (slug: string, repoUrl: string) => {
    try {
      const res = await api.fetchGithubAssets(slug, repoUrl);
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`📦 正在稀疏拉取 GitHub 仓库素材：${slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleStartY2dClip = async (payload: {
    slug: string;
    start: number;
    end: number;
    line1: string;
    line2: string;
    tag?: string;
  }) => {
    try {
      const res = await api.startY2dClip(payload);
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`✂️ 正在生成 9:16 高潮引流短切：${payload.slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleCleanY2dTemp = async (slug: string) => {
    try {
      const res = await api.cleanY2dTemp(slug);
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`🧹 正在清理中间大文件：${slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleStartCoverRender = async (slug: string) => {
    try {
      const res = await api.startCoverRender(slug);
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`🖼️ 3 秒重渲封面中：${slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleStartSwapBgm = async (slug: string, bgm: string, volume: number) => {
    try {
      const res = await api.startSwapBgm({ slug, bgm, volume, syncScript: true });
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`🎵 2 秒极速换配乐：${slug} → ${bgm}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleBatchRender = async () => {
    try {
      const res = await api.startBatchRender();
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast('⚡ 已启动批量增量渲染');
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleOpenStudio = async () => {
    try {
      const res = await api.startStudio();
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast('🎬 正在启动 Remotion Studio');
      setTimeout(() => {
        window.open(res.url || 'http://localhost:3000', '_blank', 'noopener,noreferrer');
      }, 1800);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleOpenFolder = async (slug: string) => {
    try {
      await api.openFolder(slug);
      showToast(`📂 已在 Finder 打开 ${slug}`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleMarkPublished = async (slug: string, platform: 'douyin' | 'wechat' | 'all') => {
    try {
      const res = await api.markPublished(slug, { platform, moveDir: true });
      await loadOverview();
      setEpisodeRefreshSignal((n) => n + 1);
      showToast(
        res.movedTo
          ? `✅ 已标记发布并归档至 ${res.movedTo}`
          : `✅ 已更新 ${slug} 为已发布`
      );
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleUnpublish = async (slug: string) => {
    try {
      const res = await api.unpublish(slug);
      await loadOverview();
      setEpisodeRefreshSignal((n) => n + 1);
      showToast(res.movedTo ? `↩️ 已移回待发目录 ${res.movedTo}` : `↩️ 已移回待发状态`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleArchive = async (slug: string) => {
    try {
      const res = await api.archiveEpisode(slug);
      await loadOverview();
      setEpisodeRefreshSignal((n) => n + 1);
      showToast(res.movedTo ? `🗄️ 已归档至 ${res.movedTo}` : `🗄️ 已归档`);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    }
  };

  const handleOrganizeOut = async () => {
    setOrganizing(true);
    try {
      const res = await api.organizeOut();
      await loadOverview();
      if (res.movedCount > 0) {
        showToast(`🧹 已自动整理归位 ${res.movedCount} 个目录`);
      } else {
        showToast('✨ out/ 目录已非常整洁，无需移动');
      }
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    } finally {
      setOrganizing(false);
    }
  };

  const handleCancelTask = async (id: string) => {
    try {
      await api.cancelTask(id);
      const latest = await api.getTask(id, 0);
      setActiveTask(latest);
      showToast('🛑 任务已取消');
    } catch (err: any) {
      showToast(`❌ 取消失败：${err.message}`);
    }
  };

  const openNewEpisodeFromIdea = (idea: IdeaItem) => {
    setNewEpForm({
      pipeline: 'remotion',
      youtubeUrl: '',
      slug: idea.slug,
      title: idea.title,
      shortTitle: idea.title.slice(0, 14),
      topic: idea.topic || '',
      contentTrack: 'ai_tools',
      contentFormat: 'short',
    });
    setNewEpOpen(true);
  };

  const openNewEpisodeFromAngle = (draft: {
    slug: string;
    title: string;
    shortTitle: string;
    topic: string;
    contentTrack: string;
  }) => {
    setNewEpForm({
      pipeline: 'remotion',
      youtubeUrl: '',
      slug: draft.slug,
      title: draft.title,
      shortTitle: draft.shortTitle,
      topic: draft.topic,
      contentTrack: draft.contentTrack || 'ai_frontier',
      contentFormat: 'short',
    });
    setNewEpOpen(true);
  };

  const handleCreateEpisode = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingEp(true);
    try {
      if (newEpForm.pipeline === 'y2d') {
        const res = await api.importY2dFromUrl({
          slug: newEpForm.slug,
          url: newEpForm.youtubeUrl,
          title: newEpForm.title,
        });
        setNewEpOpen(false);
        setNewEpForm({
          pipeline: 'remotion',
          youtubeUrl: '',
          slug: '',
          title: '',
          shortTitle: '',
          topic: '',
          contentTrack: 'ai_tools',
          contentFormat: 'short',
        });
        setActiveTask(res.task);
        setDrawerExpanded(true);
        showToast(`📥 正在后台下载 YouTube 视频并生成脚本：${res.slug}`);
      } else {
        const res = await api.createEpisode(newEpForm);
        setNewEpOpen(false);
        setNewEpForm({
          pipeline: 'remotion',
          youtubeUrl: '',
          slug: '',
          title: '',
          shortTitle: '',
          topic: '',
          contentTrack: 'ai_tools',
          contentFormat: 'short',
        });
        await loadOverview();
        openEpisode(res.slug, 'script');
        showToast(`✅ 已创建剧集脚手架：${res.slug}`);
      }
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    } finally {
      setCreatingEp(false);
    }
  };

  const handleTaskStarted = useCallback((t: TaskRecord) => {
    setActiveTask(t);
    setDrawerExpanded(true);
  }, []);

  const handleAddIdea = async (payload: {
    slug: string;
    title: string;
    priority: string;
    mainType: string;
    topic: string;
    numbers: string;
    logic: string;
  }) => {
    try {
      await api.createIdea(payload);
      await loadOverview();
      showToast('✅ 已加入选题库');
    } catch (err: any) {
      showToast(`❌ ${err?.message || '添加选题失败'}`);
    }
  };

  const episodes = data?.episodes || [];
  const articles = data?.articles || [];
  const scheduleStrip = data?.bjtScheduleStrip || [];
  const ideas = data?.ideas || [];
  const bgmCatalog = data?.bgmCatalog || [];
  const mpPendingCount = useMemo(
    () => articles.filter((a) => a.meta.status !== 'published' && a.meta.status !== 'archived').length,
    [articles]
  );

  const navCounts = useMemo(() => {
    let douyinPending = 0;
    let wechatPending = 0;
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
      } else {
        wechatPending++;
      }
    }
    return { douyinPending, wechatPending, published, archived };
  }, [episodes]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">AI</div>
          <div className="flex-1">
            <div className="brand-title">AI风向标</div>
            <div className="brand-sub">BROADCAST CONSOLE</div>
          </div>
          <button
            type="button"
            className="btn btn-sm theme-toggle"
            onClick={() => setUiTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
            title={uiTheme === 'dark' ? '切换到日间模式' : '切换到夜间模式'}
            aria-label={uiTheme === 'dark' ? '切换到日间模式' : '切换到夜间模式'}
          >
            {uiTheme === 'dark' ? (
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41" />
              </svg>
            ) : (
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
              </svg>
            )}
          </button>
        </div>

        <div className="nav-group">
          <div className="nav-label">发现 · 找事件与观点</div>
          <button
            className={`nav-item ${page === 'events' ? 'active' : ''}`}
            onClick={() => setPage('events')}
          >
            <span>🔥 事件与观点</span>
          </button>
        </div>

        <div className="nav-group">
          <div className="nav-label">分平台分发队列</div>
          <button
            className={`nav-item ${page === 'overview' && boardView === 'douyin_pending' ? 'active-douyin' : ''}`}
            onClick={() => openBoard('douyin_pending')}
          >
            <span>📡 抖音待发 · 开源</span>
            <span className="nav-badge">{navCounts.douyinPending}</span>
          </button>
          <button
            className={`nav-item ${page === 'overview' && boardView === 'wechat_pending' ? 'active-wechat' : ''}`}
            onClick={() => openBoard('wechat_pending')}
          >
            <span>💬 视频号待发 · 科普</span>
            <span className="nav-badge">{navCounts.wechatPending}</span>
          </button>
          <button
            className={`nav-item ${page === 'articles' || page === 'article' ? 'active' : ''}`}
            onClick={() => setPage('articles')}
          >
            <span>📝 公众号待发 · 图文</span>
            <span className="nav-badge">{mpPendingCount}</span>
          </button>
          <button
            className={`nav-item ${page === 'overview' && boardView === 'published' ? 'active' : ''}`}
            onClick={() => openBoard('published')}
          >
            <span>📦 已发布归档</span>
            <span className="nav-badge">{navCounts.published}</span>
          </button>
          <button
            className={`nav-item ${page === 'overview' && boardView === 'all' ? 'active' : ''}`}
            onClick={() => openBoard('all')}
          >
            <span>🗂️ 全部剧集</span>
            <span className="nav-badge">{episodes.length}</span>
          </button>
        </div>

        <div className="nav-group">
          <div className="nav-label">制片与复盘</div>
          <button
            className={`nav-item ${page === 'ideas' ? 'active' : ''}`}
            onClick={() => setPage('ideas')}
          >
            <span>💡 爆款选题库</span>
            <span className="nav-badge">{ideas.filter((i) => !i.hasEpisode).length}</span>
          </button>
          <button
            className={`nav-item ${page === 'bgm' ? 'active' : ''}`}
            onClick={() => setPage('bgm')}
          >
            <span>🎵 BGM 音乐库</span>
            <span className="nav-badge">{bgmCatalog.length}</span>
          </button>
          <button
            className={`nav-item ${page === 'analytics' ? 'active' : ''}`}
            onClick={() => setPage('analytics')}
          >
            <span>📊 三平台复盘</span>
          </button>
        </div>

        {activeSlug && (
          <div className="nav-group">
            <div className="nav-label">当前打开剧集</div>
            <button
              className={`nav-item ${page === 'episode' ? 'active' : ''}`}
              onClick={() => setPage('episode')}
            >
              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                🎬 {activeSlug}
              </span>
            </button>
          </div>
        )}

        <div className="sidebar-footer">
          <button className="btn btn-sm w-full" onClick={() => setNewEpOpen(true)}>
            <IconPlus size={13} />
            新建视频剧集
          </button>
          <button className="btn btn-sm w-full" onClick={() => setNewArtOpen(true)}>
            <IconPlus size={13} />
            新建公众号文章
          </button>
          <button
            className="btn btn-sm btn-ghost w-full"
            onClick={handleOrganizeOut}
            disabled={organizing}
          >
            <IconFolderSync size={13} />
            {organizing ? '整理中...' : '整理 out/ 目录'}
          </button>
          <button className="btn btn-sm btn-ghost w-full" onClick={loadOverview}>
            <IconRefresh size={13} />
            刷新工作区
          </button>
        </div>
      </aside>

      <main className="main-area">
        <div className="main-scroll">
          {loading ? (
            <div className="card text-center p-48 text-muted">
              正在扫描剧集、out/ 归档目录与成片状态...
            </div>
          ) : error ? (
            <div className="card border-red p-24">
              <h3 className="mt-0 text-red">连接工作台服务失败</h3>
              <p>{error}</p>
              <button className="btn btn-primary" onClick={loadOverview}>
                重试
              </button>
            </div>
          ) : (
            <>
              {page === 'events' && (
                <EventHub
                  onCreateFromAngle={openNewEpisodeFromAngle}
                  onCreateArticleFromAngle={openNewArticleFromAngle}
                  onAddIdea={handleAddIdea}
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
                  onNewEpisode={() => setNewEpOpen(true)}
                  onBatchRender={handleBatchRender}
                  onRenderEpisode={(s) => handleStartRender(s)}
                  onRenderCover={handleStartCoverRender}
                  onOpenStudio={handleOpenStudio}
                  onOpenFolder={handleOpenFolder}
                  onMarkPublished={handleMarkPublished}
                  onUnpublish={handleUnpublish}
                  onArchive={handleArchive}
                  onOrganizeOut={handleOrganizeOut}
                />
              )}

              {page === 'articles' && (
                <ArticlesBoard
                  articles={articles}
                  scheduleStrip={scheduleStrip}
                  mpStatus={data?.mpStatus}
                  onOpenArticle={openArticle}
                  onNewArticle={() => setNewArtOpen(true)}
                  onBuildArticle={handleBuildArticle}
                  onPushArticle={handlePushArticle}
                  onOpenEpisode={(s) => openEpisode(s, 'script')}
                />
              )}

              {page === 'article' && activeArticleSlug && (
                <ArticleStudio
                  slug={activeArticleSlug}
                  initialTab={activeArticleTab}
                  refreshSignal={episodeRefreshSignal}
                  onBack={() => setPage('articles')}
                  onToast={showToast}
                  onOverviewDirty={loadOverview}
                  onTaskStarted={handleTaskStarted}
                  onOpenEpisode={(s) => openEpisode(s, 'script')}
                />
              )}

              {page === 'ideas' && (
                <IdeasPool
                  ideas={ideas}
                  onCreateFromIdea={openNewEpisodeFromIdea}
                  onOpenEpisode={(s) => openEpisode(s, 'script')}
                  onAddIdea={handleAddIdea}
                />
              )}

              {page === 'bgm' && (
                <BgmLibrary
                  catalog={bgmCatalog}
                  episodes={episodes}
                  onSwapBgm={handleStartSwapBgm}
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

              {page === 'episode' && activeSlug && (
                <EpisodeStudio
                  slug={activeSlug}
                  initialTab={activeStudioTab}
                  bgmCatalog={bgmCatalog}
                  themes={data?.themes || []}
                  voices={data?.voices || []}
                  sceneTypes={data?.sceneTypes || []}
                  refreshSignal={episodeRefreshSignal}
                  onBack={() => setPage('overview')}
                  onToast={showToast}
                  onStartRender={handleStartRender}
                  onStartCoverRender={handleStartCoverRender}
                  onStartSwapBgm={handleStartSwapBgm}
                  onFetchGithubAssets={handleFetchGithubAssets}
                  onStartY2dClip={handleStartY2dClip}
                  onCleanY2dTemp={handleCleanY2dTemp}
                  onOpenStudio={handleOpenStudio}
                  onOverviewDirty={loadOverview}
                  onTaskStarted={handleTaskStarted}
                />
              )}
            </>
          )}
        </div>
      </main>

      {newEpOpen && (
        <div className="modal-backdrop" onClick={() => setNewEpOpen(false)}>
          <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={handleCreateEpisode}>
            <h3 className="m-0">新建剧集脚手架</h3>
            <p className="page-subtitle" style={{ marginTop: -8 }}>
              {newEpForm.pipeline === 'y2d'
                ? '粘贴 YouTube 链接自动下载原片、提取英文字幕并生成海外复刻脚本'
                : '按赛道自动绑定分发平台：开源项目 → 抖音，科普/历史 → 微信视频号'}
            </p>

            <div className="pill-group" style={{ marginBottom: 4 }}>
              <button
                type="button"
                className={`filter-pill ${newEpForm.pipeline === 'remotion' ? 'active' : ''}`}
                onClick={() => setNewEpForm({ ...newEpForm, pipeline: 'remotion' })}
              >
                原创动效 (Remotion)
              </button>
              <button
                type="button"
                className={`filter-pill ${newEpForm.pipeline === 'y2d' ? 'active' : ''}`}
                onClick={() => setNewEpForm({ ...newEpForm, pipeline: 'y2d' })}
              >
                海外复刻 (YouTube → y2d)
              </button>
            </div>

            {newEpForm.pipeline === 'y2d' ? (
              <>
                <label className="field">
                  <span className="field-label">YouTube 视频链接</span>
                  <input
                    className="input"
                    required
                    type="url"
                    placeholder="https://www.youtube.com/watch?v=..."
                    value={newEpForm.youtubeUrl}
                    onChange={(e) => setNewEpForm({ ...newEpForm, youtubeUrl: e.target.value })}
                  />
                </label>

                <div className="form-grid-2">
                  <label className="field">
                    <span className="field-label">英文 Slug（目录名）</span>
                    <input
                      className="input"
                      required
                      placeholder="如 sleep_myth_full_zh"
                      value={newEpForm.slug}
                      onChange={(e) => setNewEpForm({ ...newEpForm, slug: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">中文拟定标题（可选）</span>
                    <input
                      className="input"
                      placeholder="留空先用原视频标题"
                      value={newEpForm.title}
                      onChange={(e) => setNewEpForm({ ...newEpForm, title: e.target.value })}
                    />
                  </label>
                </div>
              </>
            ) : (
              <>
                <div className="form-grid-2">
                  <label className="field">
                    <span className="field-label">英文 Slug（目录名）</span>
                    <input
                      className="input"
                      required
                      placeholder="如 artcraft-ai-director"
                      value={newEpForm.slug}
                      onChange={(e) => setNewEpForm({ ...newEpForm, slug: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">内容形态</span>
                    <select
                      className="select"
                      value={newEpForm.contentFormat}
                      onChange={(e) => setNewEpForm({ ...newEpForm, contentFormat: e.target.value })}
                    >
                      <option value="short">short · 主力短爆款 (48~58s)</option>
                      <option value="deep">deep · 深度长片 (90~180s)</option>
                    </select>
                  </label>
                </div>

                <label className="field">
                  <span className="field-label">唯一主标题（≤30字，开源项目以「X万星」开头）</span>
                  <input
                    className="input"
                    required
                    placeholder="如 4.3万星神器！像摆人偶一样拍AI电影"
                    value={newEpForm.title}
                    onChange={(e) => setNewEpForm({ ...newEpForm, title: e.target.value })}
                  />
                </label>

                <div className="form-grid-2">
                  <label className="field">
                    <span className="field-label">微信视频号短标题（6~16字）</span>
                    <input
                      className="input"
                      placeholder="留空默认截取前14字"
                      value={newEpForm.shortTitle}
                      onChange={(e) => setNewEpForm({ ...newEpForm, shortTitle: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">垂直赛道（自动匹配平台）</span>
                    <select
                      className="select"
                      value={newEpForm.contentTrack}
                      onChange={(e) => setNewEpForm({ ...newEpForm, contentTrack: e.target.value })}
                    >
                      <option value="ai_tools">开源神器 → 抖音</option>
                      <option value="extreme_science">硬核科普 → 微信视频号</option>
                      <option value="ai_frontier">AI 前沿大事件 → 双平台</option>
                      <option value="history_deep">硬核历史 → 微信视频号</option>
                    </select>
                  </label>
                </div>

                <label className="field">
                  <span className="field-label">核心主题简介 (topic)</span>
                  <input
                    className="input"
                    placeholder="一句话概括核心看点"
                    value={newEpForm.topic}
                    onChange={(e) => setNewEpForm({ ...newEpForm, topic: e.target.value })}
                  />
                </label>
              </>
            )}

            <div className="flex justify-end gap-8">
              <button type="button" className="btn" onClick={() => setNewEpOpen(false)}>
                取消
              </button>
              <button type="submit" className="btn btn-primary" disabled={creatingEp}>
                {creatingEp
                  ? '提交中...'
                  : newEpForm.pipeline === 'y2d'
                    ? '开始下载并生成脚本'
                    : '立即创建并编辑'}
              </button>
            </div>
          </form>
        </div>
      )}

      {newArtOpen && (
        <div className="modal-backdrop" onClick={() => setNewArtOpen(false)}>
          <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={handleCreateArticle}>
            <h3 className="m-0">新建公众号文章脚手架</h3>
            <p className="page-subtitle" style={{ marginTop: -8 }}>
              自动生成标准 articles/&lt;slug&gt;/ 结构，接入红线质检、1:1 封面安全区与微信草稿箱推送
            </p>
            <div className="form-grid-2">
              <label className="field">
                <span className="field-label">英文 Slug（目录名）</span>
                <input
                  className="input"
                  required
                  placeholder="如 musk-colossus-space-ai"
                  value={newArtForm.slug}
                  onChange={(e) => setNewArtForm({ ...newArtForm, slug: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">北京排期（单日唯一防撞车）</span>
                <input
                  className="input"
                  type="date"
                  value={newArtForm.scheduleDateBjt}
                  onChange={(e) => setNewArtForm({ ...newArtForm, scheduleDateBjt: e.target.value })}
                />
              </label>
            </div>
            <label className="field">
              <span className="field-label">公众号标题（建议 ≤28 字）</span>
              <input
                className="input"
                required
                placeholder="如 马斯克放大招！单座AI机房超全欧盟，还要花190亿上太空"
                value={newArtForm.title}
                onChange={(e) => setNewArtForm({ ...newArtForm, title: e.target.value })}
              />
            </label>
            <div className="form-grid-2">
              <label className="field">
                <span className="field-label">内容轨道（70/30 变现配比）</span>
                <select
                  className="select"
                  value={newArtForm.track}
                  onChange={(e) => setNewArtForm({ ...newArtForm, track: e.target.value })}
                >
                  <option value="bigtech_capital">70% 科技商业/算力深度（高 RPM）</option>
                  <option value="ai_tools_config">30% AI工具/配置实测（搜一搜长尾）</option>
                </select>
              </label>
              <label className="field">
                <span className="field-label">分级 / 形态</span>
                <div className="flex gap-6">
                  <select
                    className="select flex-1"
                    value={newArtForm.tier}
                    onChange={(e) => setNewArtForm({ ...newArtForm, tier: e.target.value })}
                  >
                    <option value="A">A 级 (2500-4000字)</option>
                    <option value="B">B 级 (1500-2500字)</option>
                    <option value="C">C 级 (800-1500字)</option>
                  </select>
                  <select
                    className="select"
                    style={{ width: 92 }}
                    value={newArtForm.kind}
                    onChange={(e) => setNewArtForm({ ...newArtForm, kind: e.target.value })}
                  >
                    <option value="article">长文</option>
                    <option value="sticker_post">贴图</option>
                  </select>
                </div>
              </label>
            </div>
            <label className="field">
              <span className="field-label">导语摘要（可选）</span>
              <input
                className="input"
                placeholder="一句话核心反差结论"
                value={newArtForm.digest}
                onChange={(e) => setNewArtForm({ ...newArtForm, digest: e.target.value })}
              />
            </label>
            <div className="flex justify-end gap-8">
              <button type="button" className="btn" onClick={() => setNewArtOpen(false)}>
                取消
              </button>
              <button type="submit" className="btn btn-primary" disabled={creatingArt}>
                {creatingArt ? '创建中...' : '立即创建并编辑'}
              </button>
            </div>
          </form>
        </div>
      )}

      <TaskDrawer
        task={activeTask}
        expanded={drawerExpanded}
        onToggle={() => setDrawerExpanded((v) => !v)}
        onClose={() => setActiveTask(null)}
        onCancel={handleCancelTask}
      />

      {toast && <div className="toast">{toast}</div>}
    </div>
  );
};
