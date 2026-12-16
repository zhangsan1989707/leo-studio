import React, { useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import type { IdeaItem, TopicGrade, TrendItem, TrendsResponse } from '../types';
import { GradeBadge } from './GradeBadge';

/** 把 IDEAS.md 中的 `code` 片段渲染为行内代码，避免显示原始反引号 */
const renderInlineCode = (text: string): React.ReactNode =>
  text.split(/(`[^`]+`)/g).map((part, i) =>
    part.length > 2 && part.startsWith('`') && part.endsWith('`') ? (
      <code className="inline-code" key={i}>
        {part.slice(1, -1)}
      </code>
    ) : (
      part
    ),
  );

interface Props {
  ideas: IdeaItem[];
  onCreateFromIdea: (idea: IdeaItem) => void;
  onOpenEpisode: (slug: string) => void;
  onAddIdea: (payload: {
    slug: string;
    title: string;
    priority: string;
    mainType: string;
    topic: string;
    numbers: string;
    logic: string;
  }) => Promise<void>;
}

const TRACK_LABEL: Record<string, string> = {
  ai_tools: '开源神器',
  ai_frontier: 'AI前沿',
  extreme_science: '硬核科普',
  history_deep: '历史深度',
};

const GRADES: TopicGrade[] = ['S', 'A', 'B', 'C', 'D'];

export const IdeasPool: React.FC<Props> = ({
  ideas,
  onCreateFromIdea,
  onOpenEpisode,
  onAddIdea,
}) => {
  const [activeMode, setActiveMode] = useState<'ideas' | 'radar'>('ideas');
  const [gradeFilter, setGradeFilter] = useState<'all' | TopicGrade>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'todo' | 'done'>('all');
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});
  const [showModal, setShowModal] = useState(false);
  const [form, setForm] = useState({
    slug: '',
    title: '',
    priority: 'S',
    mainType: 'video',
    topic: '',
    numbers: '',
    logic: '',
  });
  const [submitting, setSubmitting] = useState(false);

  // 热点雷达状态
  const [trends, setTrends] = useState<TrendsResponse | null>(null);
  const [radarLoading, setRadarLoading] = useState(false);
  const [radarError, setRadarError] = useState('');
  const [tierFilter, setTierFilter] = useState<'all' | 'realtime' | 'platform'>('all');
  const [regionFilter, setRegionFilter] = useState<'all' | 'cn' | 'global'>('all');
  const [trackFilter, setTrackFilter] = useState<'all' | 'ai_tools' | 'ai_frontier' | 'extreme_science' | 'history_deep'>('all');
  const [addedTrendIds, setAddedTrendIds] = useState<Record<string, boolean>>({});

  useEffect(() => {
    api
      .getTrends()
      .then((res) => setTrends(res))
      .catch(() => {});
  }, []);

  const handleRefreshTrends = async () => {
    setRadarLoading(true);
    setRadarError('');
    try {
      const res = await api.refreshTrends();
      setTrends(res);
      setActiveMode('radar');
    } catch (err: any) {
      setRadarError(err?.message || '抓取热点失败');
    } finally {
      setRadarLoading(false);
    }
  };

  const getIdeaGrade = (it: IdeaItem): TopicGrade => {
    const g = (it.scoreCard?.grade || it.priority || 'B').toUpperCase();
    return g === 'S' || g === 'A' || g === 'B' || g === 'C' || g === 'D' ? g : 'B';
  };

  const gradeCounts = useMemo(() => {
    const counts: Record<TopicGrade, number> = { S: 0, A: 0, B: 0, C: 0, D: 0 };
    for (const it of ideas) {
      counts[getIdeaGrade(it)]++;
    }
    return counts;
  }, [ideas]);

  const filteredIdeas = useMemo(() => {
    return ideas
      .filter((it) => {
        if (gradeFilter !== 'all' && getIdeaGrade(it) !== gradeFilter) return false;
        if (statusFilter === 'todo' && it.hasEpisode) return false;
        if (statusFilter === 'done' && !it.hasEpisode) return false;
        return true;
      })
      .sort((a, b) => {
        if (a.hasEpisode !== b.hasEpisode) return a.hasEpisode ? 1 : -1;
        return (b.scoreCard?.total ?? 0) - (a.scoreCard?.total ?? 0);
      });
  }, [ideas, gradeFilter, statusFilter]);

  const filteredTrends = useMemo(() => {
    const list = trends?.items || [];
    return list
      .filter((it) => {
        if (tierFilter !== 'all' && it.tier !== tierFilter) return false;
        if (regionFilter !== 'all' && it.region !== regionFilter) return false;
        if (trackFilter !== 'all' && it.track !== trackFilter) return false;
        return true;
      })
      .sort((a, b) => (b.scoreCard?.total ?? b.score) - (a.scoreCard?.total ?? a.score));
  }, [trends, tierFilter, regionFilter, trackFilter]);

  const realtimeCount = useMemo(
    () => (trends?.items || []).filter((i) => i.tier === 'realtime').length,
    [trends]
  );
  const platformCount = useMemo(
    () => (trends?.items || []).filter((i) => i.tier === 'platform').length,
    [trends]
  );
  const okSourceCount = useMemo(
    () => (trends?.sources || []).filter((s) => s.ok).length,
    [trends]
  );

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      await onAddIdea(form);
      setShowModal(false);
      setForm({ slug: '', title: '', priority: 'S', mainType: 'video', topic: '', numbers: '', logic: '' });
    } finally {
      setSubmitting(false);
    }
  };

  const handleAddTrendToPool = async (tr: TrendItem) => {
    await onAddIdea({
      slug: tr.suggestedSlug,
      title: tr.title.slice(0, 20),
      priority: tr.scoreCard?.grade || (tr.tier === 'realtime' ? 'S' : 'B'),
      mainType: 'video',
      topic: `${tr.sourceName}｜${tr.title}`,
      numbers: tr.heat || `${tr.score}分`,
      logic: [tr.summary, tr.url ? `参考链接：${tr.url}` : ''].filter(Boolean).join('\n'),
    });
    setAddedTrendIds((prev) => ({ ...prev, [tr.id]: true }));
  };

  const handleCreateEpisodeFromTrend = (tr: TrendItem) => {
    const pseudoIdea: IdeaItem = {
      id: tr.tier === 'realtime' ? 'S-HOT' : 'P-HOT',
      slug: tr.suggestedSlug,
      title: tr.title.slice(0, 20),
      mainType: 'video',
      timeliness: tr.tier === 'realtime' ? '🔥 实时热点' : '🌍 平台爆款',
      potential: '⭐⭐⭐⭐⭐',
      priority: tr.scoreCard?.grade || (tr.tier === 'realtime' ? 'S' : 'B'),
      topic: `${tr.sourceName}｜${tr.title}`,
      numbers: tr.heat || '',
      scenesHint: '',
      logic: tr.summary || '',
      coverHint: '',
      hasEpisode: false,
      source: 'custom',
      scoreCard: tr.scoreCard,
    };
    onCreateFromIdea(pseudoIdea);
  };

  return (
    <div>
      {/* Scheme A 统一顶栏 */}
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">灵感评分库</h1>
            {trends?.fetchedAtLocal && (
              <span className="dash-date-chip">
                雷达 {okSourceCount}/{trends.sources?.length || 0} 信源 · {trends.fetchedAtLocal}
              </span>
            )}
          </div>
          <div className="dash-seg" role="tablist">
            <button
              className={`dash-seg-btn ${activeMode === 'ideas' ? 'active' : ''}`}
              onClick={() => setActiveMode('ideas')}
            >
              灵感库 ({ideas.length})
            </button>
            <button
              className={`dash-seg-btn ${activeMode === 'radar' ? 'active' : ''}`}
              onClick={() => setActiveMode('radar')}
            >
              热点雷达 ({trends?.items?.length || 0})
            </button>
          </div>
        </div>
        <div className="header-actions">
          <button
            className="btn btn-sm"
            onClick={handleRefreshTrends}
            disabled={radarLoading}
          >
            {radarLoading ? '扫描中...' : '扫描全网热点'}
          </button>
          <button className="btn btn-sm btn-primary" onClick={() => setShowModal(true)}>
            + 新增灵感
          </button>
        </div>
      </div>

      {activeMode === 'ideas' ? (
        <>
          <div className="wb-filter-bar">
            <div className="pill-group">
              <button
                className={`filter-pill ${gradeFilter === 'all' ? 'active' : ''}`}
                onClick={() => setGradeFilter('all')}
              >
                全部 ({ideas.length})
              </button>
              {GRADES.map((g) => (
                <button
                  key={g}
                  className={`filter-pill ${gradeFilter === g ? 'active' : ''}`}
                  onClick={() => setGradeFilter(g)}
                >
                  {g} 级 ({gradeCounts[g]})
                </button>
              ))}
            </div>
            <div className="pill-group">
              <button
                className={`filter-pill ${statusFilter === 'all' ? 'active' : ''}`}
                onClick={() => setStatusFilter('all')}
              >
                全部状态
              </button>
              <button
                className={`filter-pill ${statusFilter === 'todo' ? 'active' : ''}`}
                onClick={() => setStatusFilter('todo')}
              >
                未立项 ({ideas.filter((i) => !i.hasEpisode).length})
              </button>
              <button
                className={`filter-pill ${statusFilter === 'done' ? 'active' : ''}`}
                onClick={() => setStatusFilter('done')}
              >
                已立项 ({ideas.filter((i) => i.hasEpisode).length})
              </button>
            </div>
          </div>

          {filteredIdeas.length === 0 ? (
            <div className="card text-center p-48 text-muted">当前筛选下暂无选题灵感</div>
          ) : (
            <div className="dash-task-list">
              {filteredIdeas.map((it) => {
                const key = `${it.id}-${it.slug}`;
                const expanded = Boolean(expandedIds[key]);
                return (
                  <div className="dash-task-card" key={key}>
                    <div className="dash-task-main">
                      <div className="dash-task-body">
                        <div className="dash-task-meta">
                          <GradeBadge scoreCard={it.scoreCard} fallbackGrade={it.priority} showLabel />
                          <span className="badge badge-neutral">{TRACK_LABEL[it.mainType] || it.mainType}</span>
                          {it.timeliness && <span className="badge badge-neutral">{it.timeliness}</span>}
                          <span className={`badge ${it.hasEpisode ? 'badge-ok' : 'badge-neutral'}`}>
                            {it.hasEpisode ? '已立项' : '待立项'}
                          </span>
                          <span className="font-mono text-xs text-muted">{it.id}</span>
                        </div>

                        <div className="dash-task-title">{it.title}</div>

                        {(it.topic || it.numbers) && (
                          <div className="dash-task-sub">
                            {it.topic && <span className="truncate">{it.topic}</span>}
                            {it.numbers && (
                              <>
                                {it.topic && <span>·</span>}
                                <span className="text-accent nowrap">{it.numbers}</span>
                              </>
                            )}
                          </div>
                        )}

                        {it.logic && (
                          <div
                            className={`text-xs text-muted lh-normal cursor-pointer ${expanded ? '' : 'line-clamp-2'}`}
                            onClick={() => setExpandedIds((prev) => ({ ...prev, [key]: !prev[key] }))}
                            title={expanded ? '点击收起' : '点击展开全文'}
                          >
                            {renderInlineCode(it.logic)}
                          </div>
                        )}
                      </div>

                      <div className="dash-task-actions">
                        {it.hasEpisode ? (
                          <button className="btn btn-sm" onClick={() => onOpenEpisode(it.slug)}>
                            打开工作台 →
                          </button>
                        ) : (
                          <button className="btn btn-sm btn-primary" onClick={() => onCreateFromIdea(it)}>
                            一键立项
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </>
      ) : (
        <>
          <div className="toolbar flex-wrap gap-10">
            <div className="pill-group">
              <button
                className={`filter-pill ${tierFilter === 'all' ? 'active' : ''}`}
                onClick={() => setTierFilter('all')}
              >
                全部 ({trends?.items?.length || 0})
              </button>
              <button
                className={`filter-pill ${tierFilter === 'realtime' ? 'active' : ''}`}
                onClick={() => setTierFilter('realtime')}
              >
                🔥 实时热点 ({realtimeCount})
              </button>
              <button
                className={`filter-pill ${tierFilter === 'platform' ? 'active' : ''}`}
                onClick={() => setTierFilter('platform')}
              >
                🌍 热门平台 ({platformCount})
              </button>
            </div>

            <div className="pill-group">
              <button
                className={`filter-pill ${regionFilter === 'all' ? 'active' : ''}`}
                onClick={() => setRegionFilter('all')}
              >
                全球
              </button>
              <button
                className={`filter-pill ${regionFilter === 'cn' ? 'active' : ''}`}
                onClick={() => setRegionFilter('cn')}
              >
                🇨🇳 国内
              </button>
              <button
                className={`filter-pill ${regionFilter === 'global' ? 'active' : ''}`}
                onClick={() => setRegionFilter('global')}
              >
                🌐 海外
              </button>
            </div>

            <div className="pill-group">
              <button
                className={`filter-pill ${trackFilter === 'all' ? 'active' : ''}`}
                onClick={() => setTrackFilter('all')}
              >
                全部赛道
              </button>
              <button
                className={`filter-pill ${trackFilter === 'ai_tools' ? 'active-douyin' : ''}`}
                onClick={() => setTrackFilter('ai_tools')}
              >
                开源神器
              </button>
              <button
                className={`filter-pill ${trackFilter === 'ai_frontier' ? 'active' : ''}`}
                onClick={() => setTrackFilter('ai_frontier')}
              >
                AI前沿
              </button>
              <button
                className={`filter-pill ${trackFilter === 'extreme_science' ? 'active' : ''}`}
                onClick={() => setTrackFilter('extreme_science')}
              >
                硬核科普
              </button>
              <button
                className={`filter-pill ${trackFilter === 'history_deep' ? 'active' : ''}`}
                onClick={() => setTrackFilter('history_deep')}
              >
                历史深度
              </button>
            </div>
          </div>

          {radarError && (
            <div className="card border-red mb-14 text-red">
              {radarError}
            </div>
          )}

          {!trends || !trends.items || trends.items.length === 0 ? (
            <div className="card text-center p-48">
              <h3 className="mt-0">尚未扫描全网热点</h3>
              <p style={{ color: 'var(--muted)', maxWidth: 460, margin: '8px auto 18px' }}>
                点击下方按钮并发抓取百度/抖音实时热搜、36氪、IT之家、B站知识/科技榜、Hacker News、Nature、ScienceDaily、NASA、YouTube 科普头部频道与 Reddit。
              </p>
              <button className="btn btn-primary" onClick={handleRefreshTrends} disabled={radarLoading}>
                {radarLoading ? '📡 正在并发抓取中...' : '📡 立即扫描今日热点'}
              </button>
            </div>
          ) : (
            <div className="episode-grid">
              {filteredTrends.map((tr) => (
                <div className="ep-card" key={tr.id}>
                  <div className="flex justify-between items-center gap-6">
                    <div className="flex gap-6 items-center flex-wrap">
                      <GradeBadge scoreCard={tr.scoreCard} compact />
                      <span className="badge badge-neutral">{tr.sourceName}</span>
                      <span className="badge badge-neutral">{TRACK_LABEL[tr.track] || tr.track}</span>
                    </div>
                  </div>

                  <div>
                    <a
                      href={tr.url}
                      target="_blank"
                      rel="noreferrer"
                      className="ep-title"
                      style={{ textDecoration: 'none', color: 'inherit', display: 'block' }}
                    >
                      {tr.title} ↗
                    </a>
                    <div className="flex gap-8 mt-4 text-xs text-soft">
                      {tr.heat && <span>{tr.heat}</span>}
                      <span>{tr.format === 'deep' ? 'deep 长片' : 'short 48~60s'}</span>
                      {tr.alreadyCovered && <span className="text-accent">⚠️ 已覆盖</span>}
                    </div>
                  </div>

                  {tr.summary && (
                    <div className="text-sm text-faint lh-normal line-clamp-2">
                      {tr.summary}
                    </div>
                  )}

                  <div className="ep-card-footer mt-auto gap-6">
                    <button
                      className="btn btn-sm"
                      disabled={!!addedTrendIds[tr.id]}
                      onClick={() => handleAddTrendToPool(tr)}
                    >
                      {addedTrendIds[tr.id] ? '✅ 已入库' : '+ 加入灵感库'}
                    </button>
                    <button
                      className="btn btn-sm btn-primary"
                      onClick={() => handleCreateEpisodeFromTrend(tr)}
                    >
                      ⚡ 立项建脚本
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </>
      )}

      {showModal && (
        <div className="modal-backdrop" onClick={() => setShowModal(false)}>
          <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={handleAdd}>
            <h3 className="m-0">新增选题灵感</h3>
            <div className="form-grid-2">
              <label className="field">
                <span className="field-label">英文 Slug（目录名）</span>
                <input
                  className="input"
                  required
                  placeholder="如 deep-sea-pressure"
                  value={form.slug}
                  onChange={(e) => setForm({ ...form, slug: e.target.value })}
                />
              </label>
              <label className="field">
                <span className="field-label">评级 (S / A / B / C / D)</span>
                <select
                  className="select"
                  value={form.priority}
                  onChange={(e) => setForm({ ...form, priority: e.target.value })}
                >
                  <option value="S">S 级 · 必做爆款（≥85分）</option>
                  <option value="A">A 级 · 优先制作（72–84分）</option>
                  <option value="B">B 级 · 可做备选（58–71分）</option>
                  <option value="C">C 级 · 谨慎观察（42–57分）</option>
                  <option value="D">D 级 · 建议放弃（&lt;42分）</option>
                </select>
              </label>
            </div>
            <label className="field">
              <span className="field-label">钩子标题（≤20字）</span>
              <input
                className="input"
                required
                placeholder="如 潜入马里亚纳海沟，人体几秒会被压扁？"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">核心切入点 / topic</span>
              <input
                className="input"
                placeholder="一句话讲清反常识角度"
                value={form.topic}
                onChange={(e) => setForm({ ...form, topic: e.target.value })}
              />
            </label>
            <label className="field">
              <span className="field-label">爆点数字 / 视觉构思</span>
              <textarea
                className="textarea"
                placeholder="记录关键数据、镜头画面或爆款逻辑"
                value={form.logic}
                onChange={(e) => setForm({ ...form, logic: e.target.value })}
              />
            </label>
            <div className="flex justify-end gap-8">
              <button type="button" className="btn" onClick={() => setShowModal(false)}>
                取消
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? '保存中...' : '加入灵感库'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
