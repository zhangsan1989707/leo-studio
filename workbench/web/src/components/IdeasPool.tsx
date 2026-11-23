import React, { useMemo, useState } from 'react';
import type { IdeaItem } from '../types';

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

export const IdeasPool: React.FC<Props> = ({
  ideas,
  onCreateFromIdea,
  onOpenEpisode,
  onAddIdea,
}) => {
  const [priorityFilter, setPriorityFilter] = useState<'all' | 'S' | 'C'>('all');
  const [statusFilter, setStatusFilter] = useState<'all' | 'todo' | 'done'>('all');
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

  const filtered = useMemo(() => {
    return ideas.filter((it) => {
      if (priorityFilter !== 'all' && it.priority !== priorityFilter) return false;
      if (statusFilter === 'todo' && it.hasEpisode) return false;
      if (statusFilter === 'done' && !it.hasEpisode) return false;
      return true;
    });
  }, [ideas, priorityFilter, statusFilter]);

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

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">爆款选题库</h1>
          <p className="page-subtitle">
            自动同步 episodes/IDEAS.md 与自建选题，一键立项生成标准分镜脚手架
          </p>
        </div>
        <div className="header-actions">
          <button className="btn btn-primary" onClick={() => setShowModal(true)}>
            + 新增选题灵感
          </button>
        </div>
      </div>

      <div className="toolbar">
        <div className="pill-group">
          <button
            className={`filter-pill ${priorityFilter === 'all' ? 'active' : ''}`}
            onClick={() => setPriorityFilter('all')}
          >
            全部 ({ideas.length})
          </button>
          <button
            className={`filter-pill ${priorityFilter === 'S' ? 'active' : ''}`}
            onClick={() => setPriorityFilter('S')}
          >
            🔥 S 级时效热点
          </button>
          <button
            className={`filter-pill ${priorityFilter === 'C' ? 'active' : ''}`}
            onClick={() => setPriorityFilter('C')}
          >
            💎 C 级常青长尾
          </button>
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

      <div className="episode-grid">
        {filtered.map((it) => (
          <div className="ep-card" key={`${it.id}-${it.slug}`}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
              <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <span className={`badge ${it.priority === 'S' ? 'badge-err' : 'badge-info'}`}>
                  {it.id}
                </span>
                <span className="badge badge-neutral">{it.timeliness}</span>
                <span className="badge badge-neutral">{it.mainType}</span>
              </div>
              <span style={{ fontSize: 12, color: 'var(--accent)' }}>{it.potential}</span>
            </div>

            <div>
              <h3 className="ep-title" style={{ cursor: 'default' }}>
                {it.title}
              </h3>
              <div className="ep-slug" style={{ marginTop: 2 }}>
                {it.slug}
              </div>
            </div>

            {it.topic && (
              <div style={{ fontSize: 12.5, color: 'var(--muted)' }}>
                <strong>核心角度：</strong>
                {it.topic}
              </div>
            )}
            {it.numbers && (
              <div style={{ fontSize: 12, color: 'var(--cyan)' }}>
                <strong>爆点数字：</strong>
                {it.numbers}
              </div>
            )}
            {it.logic && (
              <div style={{ fontSize: 12, color: 'var(--muted-2)', lineHeight: 1.5 }}>
                {it.logic}
              </div>
            )}

            <div className="ep-card-footer" style={{ marginTop: 'auto' }}>
              <span className={`badge ${it.hasEpisode ? 'badge-ok' : 'badge-neutral'}`}>
                {it.hasEpisode ? '✅ 已创建脚本' : '待立项'}
              </span>
              {it.hasEpisode ? (
                <button className="btn btn-sm" onClick={() => onOpenEpisode(it.slug)}>
                  打开剧集工作台 →
                </button>
              ) : (
                <button className="btn btn-sm btn-primary" onClick={() => onCreateFromIdea(it)}>
                  ⚡ 一键立项创建脚本
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      {showModal && (
        <div className="modal-backdrop" onClick={() => setShowModal(false)}>
          <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={handleAdd}>
            <h3 style={{ margin: 0 }}>新增选题灵感</h3>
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
                <span className="field-label">优先级</span>
                <select
                  className="select"
                  value={form.priority}
                  onChange={(e) => setForm({ ...form, priority: e.target.value })}
                >
                  <option value="S">🔥 S 级（热点/高爆款）</option>
                  <option value="C">💎 C 级（常青长尾）</option>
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
                placeholder="记录关键数据、Veo 镜头画面或爆款逻辑"
                value={form.logic}
                onChange={(e) => setForm({ ...form, logic: e.target.value })}
              />
            </label>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
              <button type="button" className="btn" onClick={() => setShowModal(false)}>
                取消
              </button>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? '保存中...' : '加入选题库'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};
