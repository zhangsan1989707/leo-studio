import React, { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import { AnalyticsView } from './components/AnalyticsView';
import { BgmLibrary } from './components/BgmLibrary';
import { EpisodeStudio, type StudioTab } from './components/EpisodeStudio';
import { IdeasPool } from './components/IdeasPool';
import { OverviewBoard } from './components/OverviewBoard';
import { TaskDrawer } from './components/TaskDrawer';
import type { IdeaItem, OverviewResponse, TaskRecord } from './types';

type NavPage = 'overview' | 'ideas' | 'bgm' | 'analytics' | 'episode';

export const App: React.FC = () => {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState<NavPage>('overview');
  const [activeSlug, setActiveSlug] = useState<string | null>(null);
  const [activeStudioTab, setActiveStudioTab] = useState<StudioTab>('script');
  const [episodeRefreshSignal, setEpisodeRefreshSignal] = useState(0);

  // Task runner & live terminal
  const [activeTask, setActiveTask] = useState<TaskRecord | null>(null);
  const [drawerExpanded, setDrawerExpanded] = useState(true);

  // Toast
  const [toast, setToast] = useState<string | null>(null);

  // New Episode Modal
  const [newEpOpen, setNewEpOpen] = useState(false);
  const [newEpForm, setNewEpForm] = useState({
    slug: '',
    title: '',
    shortTitle: '',
    topic: '',
    contentTrack: 'extreme_science',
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

  // Poll active task incrementally while running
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

  const handleStartSwapBgm = async (slug: string, bgm: string, volume: number) => {
    try {
      const res = await api.startSwapBgm({ slug, bgm, volume, syncScript: true });
      setActiveTask(res.task);
      setDrawerExpanded(true);
      showToast(`🎵 2秒极速换配乐中：${slug} → ${bgm}`);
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
      showToast('🎬 正在启动 Remotion Studio（http://localhost:3000）');
      setTimeout(() => {
        window.open(res.url || 'http://localhost:3000', '_blank', 'noopener,noreferrer');
      }, 1800);
    } catch (err: any) {
      showToast(`❌ ${err.message}`);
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
      contentTrack: 'ai_frontier',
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
        contentTrack: 'extreme_science',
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

  return (
    <div className="app-shell">
      {/* 左侧导航栏 */}
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">AI</div>
          <div>
            <div className="brand-title">AI风向标</div>
            <div className="brand-sub">创作工作台 · STUDIO</div>
          </div>
        </div>

        <div className="nav-group">
          <div className="nav-label">创作全流程</div>
          <button
            className={`nav-item ${page === 'overview' ? 'active' : ''}`}
            onClick={() => setPage('overview')}
          >
            <span>📋 总览看板</span>
            <span className="nav-badge">{episodes.length}</span>
          </button>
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
              <span
                style={{
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                🎬 {activeSlug}
              </span>
            </button>
          </div>
        )}

        <div className="sidebar-footer">
          <button className="btn btn-primary" style={{ width: '100%' }} onClick={() => setNewEpOpen(true)}>
            + 新建剧集
          </button>
          <button className="btn btn-sm" style={{ width: '100%' }} onClick={loadOverview}>
            🔄 刷新工作区状态
          </button>
        </div>
      </aside>

      {/* 主内容区 */}
      <main className="main-area">
        <div className="main-scroll">
          {loading ? (
            <div className="card" style={{ textAlign: 'center', padding: 48, color: 'var(--muted)' }}>
              正在扫描剧集、素材与渲染状态...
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
                  onOpenEpisode={openEpisode}
                  onNewEpisode={() => setNewEpOpen(true)}
                  onBatchRender={handleBatchRender}
                  onRenderEpisode={(s) => handleStartRender(s)}
                  onOpenStudio={handleOpenStudio}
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
                  onStartSwapBgm={handleStartSwapBgm}
                  onOpenStudio={handleOpenStudio}
                  onOverviewDirty={loadOverview}
                />
              )}
            </>
          )}
        </div>
      </main>

      {/* 新建剧集弹窗 */}
      {newEpOpen && (
        <div className="modal-backdrop" onClick={() => setNewEpOpen(false)}>
          <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={handleCreateEpisode}>
            <h3 style={{ margin: 0 }}>新建剧集脚手架</h3>
            <p className="page-subtitle" style={{ marginTop: -8 }}>
              将自动生成符合双平台爆款规范的 episodes/&lt;slug&gt;/script.json
            </p>

            <div className="form-grid-2">
              <label className="field">
                <span className="field-label">英文 Slug（目录名）</span>
                <input
                  className="input"
                  required
                  placeholder="如 mariana-trench-fall"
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
                  <option value="short">short · 主力短爆款 (48~60s)</option>
                  <option value="deep">deep · 深度长片 (90~180s)</option>
                </select>
              </label>
            </div>

            <label className="field">
              <span className="field-label">钩子标题（≤20字）</span>
              <input
                className="input"
                required
                placeholder="如 掉进马里亚纳海沟，人体会怎样？"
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
                <span className="field-label">垂直赛道</span>
                <select
                  className="select"
                  value={newEpForm.contentTrack}
                  onChange={(e) => setNewEpForm({ ...newEpForm, contentTrack: e.target.value })}
                >
                  <option value="extreme_science">极限科学 / 反常识</option>
                  <option value="ai_frontier">AI / 芯片前沿</option>
                  <option value="history_deep">硬核历史深度</option>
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

      {/* 底部实时任务日志抽屉 */}
      <TaskDrawer
        task={activeTask}
        expanded={drawerExpanded}
        onToggle={() => setDrawerExpanded((v) => !v)}
        onClose={() => setActiveTask(null)}
        onCancel={handleCancelTask}
      />

      {/* Toast 提示 */}
      {toast && <div className="toast">{toast}</div>}
    </div>
  );
};
