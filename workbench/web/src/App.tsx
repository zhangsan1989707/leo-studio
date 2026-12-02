import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from './api';
import { AnalyticsView } from './components/AnalyticsView';
import { BgmLibrary } from './components/BgmLibrary';
import { EpisodeStudio, type StudioTab } from './components/EpisodeStudio';
import { IdeasPool } from './components/IdeasPool';
import { OverviewBoard, type BoardView } from './components/OverviewBoard';
import { TaskDrawer } from './components/TaskDrawer';
import type { IdeaItem, OverviewResponse, TaskRecord } from './types';

type NavPage = 'overview' | 'ideas' | 'bgm' | 'analytics' | 'episode';

export const App: React.FC = () => {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState<NavPage>('overview');
  const [boardView, setBoardView] = useState<BoardView>('douyin_pending');
  const [activeSlug, setActiveSlug] = useState<string | null>(null);
  const [activeStudioTab, setActiveStudioTab] = useState<StudioTab>('script');
  const [episodeRefreshSignal, setEpisodeRefreshSignal] = useState(0);

  const [activeTask, setActiveTask] = useState<TaskRecord | null>(null);
  const [drawerExpanded, setDrawerExpanded] = useState(true);
  const [toast, setToast] = useState<string | null>(null);
  const [organizing, setOrganizing] = useState(false);

  const [newEpOpen, setNewEpOpen] = useState(false);
  const [newEpForm, setNewEpForm] = useState({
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
    if (!activeTask || activeTask.status !== 'running') return;
    let cancelled = false;
    const timer = setInterval(async () => {
      try {
        const next = await api.getTask(activeTask.id, activeTask.totalLogs);
        if (cancelled) return;
        setActiveTask((prev) => {
          if (!prev || prev.id !== next.id) return prev;
          return {
            ...next,
            logs: [...prev.logs, ...next.logs],
          };
        });
        if (next.status !== 'running') {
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
  }, [activeTask?.id, activeTask?.status, activeTask?.totalLogs, loadOverview, showToast]);

  const openEpisode = (slug: string, tab: StudioTab = 'script') => {
    setActiveSlug(slug);
    setActiveStudioTab(tab);
    setPage('episode');
  };

  const openBoard = (view: BoardView) => {
    setBoardView(view);
    setPage('overview');
  };

  const handleStartRender = async (slug: string, opts: { forceTts?: boolean } = {}) => {
    try {
      const res = await api.startRender({ slug, forceTts: opts.forceTts });
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`🚀 已开始渲染：${slug}`);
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
      slug: idea.slug,
      title: idea.title,
      shortTitle: idea.title.slice(0, 14),
      topic: idea.topic || '',
      contentTrack: 'ai_tools',
      contentFormat: 'short',
    });
    setNewEpOpen(true);
  };

  const handleCreateEpisode = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreatingEp(true);
    try {
      const res = await api.createEpisode(newEpForm);
      setNewEpOpen(false);
      setNewEpForm({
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
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
    } finally {
      setCreatingEp(false);
    }
  };

  const handleAddIdea = async (payload: {
    slug: string;
    title: string;
    priority: string;
    mainType: string;
    topic: string;
    numbers: string;
    logic: string;
  }) => {
    await api.createIdea(payload);
    await loadOverview();
    showToast('✅ 已加入选题库');
  };

  const episodes = data?.episodes || [];
  const ideas = data?.ideas || [];
  const bgmCatalog = data?.bgmCatalog || [];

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
          <div>
            <div className="brand-title">AI风向标</div>
            <div className="brand-sub">BROADCAST CONSOLE</div>
          </div>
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
            <span>📊 双平台复盘</span>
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
          <button className="btn btn-primary" style={{ width: '100%' }} onClick={() => setNewEpOpen(true)}>
            + 新建剧集
          </button>
          <button
            className="btn btn-sm"
            style={{ width: '100%' }}
            onClick={handleOrganizeOut}
            disabled={organizing}
          >
            {organizing ? '整理中...' : '🧹 一键整理 out/ 目录'}
          </button>
          <button className="btn btn-sm btn-ghost" style={{ width: '100%' }} onClick={loadOverview}>
            🔄 刷新工作区
          </button>
        </div>
      </aside>

      <main className="main-area">
        <div className="main-scroll">
          {loading ? (
            <div className="card" style={{ textAlign: 'center', padding: 48, color: 'var(--muted)' }}>
              正在扫描剧集、out/ 归档目录与成片状态...
            </div>
          ) : error ? (
            <div className="card" style={{ borderColor: 'var(--red)', padding: 24 }}>
              <h3 style={{ marginTop: 0, color: 'var(--red)' }}>连接工作台服务失败</h3>
              <p>{error}</p>
              <button className="btn btn-primary" onClick={loadOverview}>
                重试
              </button>
            </div>
          ) : (
            <>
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
                  onOpenEpisode={(s, t) => openEpisode(s, t)}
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
                  onOpenStudio={handleOpenStudio}
                  onOverviewDirty={loadOverview}
                />
              )}
            </>
          )}
        </div>
      </main>

      {newEpOpen && (
        <div className="modal-backdrop" onClick={() => setNewEpOpen(false)}>
          <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={handleCreateEpisode}>
            <h3 style={{ margin: 0 }}>新建剧集脚手架</h3>
            <p className="page-subtitle" style={{ marginTop: -8 }}>
              按赛道自动绑定分发平台：开源项目 → 抖音，科普/历史 → 微信视频号
            </p>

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

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={() => setNewEpOpen(false)}>
                取消
              </button>
              <button type="submit" className="btn btn-primary" disabled={creatingEp}>
                {creatingEp ? '创建中...' : '立即创建并编辑'}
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
