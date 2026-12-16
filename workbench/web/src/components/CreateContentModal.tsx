import React, { useEffect, useState } from 'react';
import { api } from '../api';
import { patchArticle, patchEpisode, runAction, trackTask } from '../store';
import type { TemplateInfo } from '../types';

export interface EpisodePrefill {
  pipeline?: 'remotion' | 'y2d';
  youtubeUrl?: string;
  slug?: string;
  title?: string;
  shortTitle?: string;
  topic?: string;
  contentTrack?: string;
  contentFormat?: string;
  templateId?: string;
}

export interface ArticlePrefill {
  slug?: string;
  title?: string;
  track?: string;
  tier?: string;
  kind?: string;
  digest?: string;
  scheduleDateBjt?: string;
}

interface Props {
  mode: 'episode' | 'article' | null;
  episodePrefill?: EpisodePrefill | null;
  articlePrefill?: ArticlePrefill | null;
  onSwitchMode?: (m: 'episode' | 'article') => void;
  onClose: () => void;
  onCreatedEpisode: (slug: string) => void;
  onCreatedArticle: (slug: string) => void;
}

const DEFAULT_EP = {
  pipeline: 'remotion' as 'remotion' | 'y2d',
  youtubeUrl: '',
  slug: '',
  title: '',
  shortTitle: '',
  topic: '',
  contentTrack: 'ai_tools',
  contentFormat: 'short',
  templateId: 'douyin_tool_viral',
};

const DEFAULT_ART = {
  slug: '',
  title: '',
  track: 'bigtech_capital',
  tier: 'A',
  kind: 'article',
  digest: '',
  scheduleDateBjt: '',
};

export const CreateContentModal: React.FC<Props> = ({
  mode,
  episodePrefill,
  articlePrefill,
  onSwitchMode,
  onClose,
  onCreatedEpisode,
  onCreatedArticle,
}) => {
  const [ep, setEp] = useState(DEFAULT_EP);
  const [art, setArt] = useState(DEFAULT_ART);
  const [templates, setTemplates] = useState<TemplateInfo[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (mode === 'episode') {
      setEp({ ...DEFAULT_EP, ...(episodePrefill || {}) });
      if (templates.length === 0) {
        api.getTemplates().then((r) => setTemplates(r.templates || [])).catch(() => {});
      }
    }
    if (mode === 'article') setArt({ ...DEFAULT_ART, ...(articlePrefill || {}) });
  }, [mode, episodePrefill, articlePrefill]);

  if (!mode) return null;

  const submitEpisode = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (ep.pipeline === 'y2d') {
        const res = await runAction(
          () => api.importY2dFromUrl({ slug: ep.slug, url: ep.youtubeUrl, title: ep.title || undefined }),
          '🎬 已启动 YouTube 视频下载与字幕提取，请查看底部日志'
        );
        if (res) {
          trackTask(res.task);
          onClose();
        }
      } else {
        const res = await runAction(() => api.createEpisode(ep), (r) => `✨ 已创建剧集 ${r.slug}`);
        if (res) {
          patchEpisode(res.summary);
          onClose();
          onCreatedEpisode(res.slug);
        }
      }
    } finally {
      setBusy(false);
    }
  };

  const submitArticle = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await runAction(() => api.createArticle(art), (r) => `📝 已创建公众号文章 ${r.slug}`);
      if (res) {
        patchArticle(res.summary);
        onClose();
        onCreatedArticle(res.slug);
      }
    } finally {
      setBusy(false);
    }
  };

  if (mode === 'episode') {
    return (
      <div className="modal-backdrop" onClick={onClose}>
        <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={submitEpisode}>
          <div className="flex items-center justify-between gap-8">
            <h3 className="m-0">新建视频剧集</h3>
            {onSwitchMode && (
              <div className="pill-group">
                <button type="button" className="filter-pill active">🎬 视频</button>
                <button type="button" className="filter-pill" onClick={() => onSwitchMode('article')}>📝 公众号图文</button>
              </div>
            )}
          </div>
          <p className="page-subtitle">
            {ep.pipeline === 'y2d'
              ? '粘贴 YouTube 链接自动下载原片、提取英文字幕并生成海外复刻脚本'
              : '按赛道自动绑定分发平台：开源项目 → 抖音，科普/历史 → 微信视频号'}
          </p>

          <div className="pill-group">
            <button type="button" className={`filter-pill ${ep.pipeline === 'remotion' ? 'active' : ''}`} onClick={() => setEp({ ...ep, pipeline: 'remotion' })}>
              原创动效 (Remotion)
            </button>
            <button type="button" className={`filter-pill ${ep.pipeline === 'y2d' ? 'active' : ''}`} onClick={() => setEp({ ...ep, pipeline: 'y2d' })}>
              海外复刻 (YouTube → y2d)
            </button>
          </div>

          {ep.pipeline === 'y2d' ? (
            <>
              <label className="field">
                <span className="field-label">YouTube 视频链接</span>
                <input className="input" required type="url" placeholder="https://www.youtube.com/watch?v=..." value={ep.youtubeUrl} onChange={(e) => setEp({ ...ep, youtubeUrl: e.target.value })} />
              </label>
              <div className="form-grid-2">
                <label className="field">
                  <span className="field-label">英文 Slug（目录名）</span>
                  <input className="input" required placeholder="如 sleep_myth_full_zh" value={ep.slug} onChange={(e) => setEp({ ...ep, slug: e.target.value })} />
                </label>
                <label className="field">
                  <span className="field-label">中文拟定标题（可选）</span>
                  <input className="input" placeholder="留空先用原视频标题" value={ep.title} onChange={(e) => setEp({ ...ep, title: e.target.value })} />
                </label>
              </div>
            </>
          ) : (
            <>
              {templates.length > 0 && (
                <div className="field">
                  <span className="field-label">
                    <span>爆款流水线蓝图模板（自动配置张力弧线、BGM卡点与信源槽位）</span>
                    <span className="text-xs text-muted">{templates.length} 套可选</span>
                  </span>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 8 }}>
                    {templates.map((tpl) => {
                      const active = ep.templateId === tpl.id;
                      return (
                        <button
                          key={tpl.id}
                          type="button"
                          onClick={() =>
                            setEp((prev) => ({
                              ...prev,
                              templateId: tpl.id,
                              contentTrack: tpl.contentTrack,
                              contentFormat: tpl.contentFormat,
                            }))
                          }
                          style={{
                            textAlign: 'left',
                            padding: '8px 10px',
                            borderRadius: 8,
                            border: active ? '1.5px solid var(--accent)' : '1px solid var(--border)',
                            background: active ? 'rgba(250, 204, 21, 0.10)' : 'var(--bg-subtle, rgba(255,255,255,0.03))',
                            cursor: 'pointer',
                            display: 'flex',
                            flexDirection: 'column',
                            gap: 4,
                          }}
                        >
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 6 }}>
                            <span className="text-xs fw-strong" style={{ color: active ? 'var(--accent)' : 'var(--text)' }}>{tpl.name}</span>
                            <span className="badge" style={{ fontSize: 10 }}>{tpl.targetSec}</span>
                          </div>
                          <div className="text-xs text-muted" style={{ lineHeight: 1.35 }}>{tpl.sceneArc}</div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
              <div className="form-grid-2">
                <label className="field">
                  <span className="field-label">英文 Slug（目录名）</span>
                  <input className="input" required placeholder="如 artcraft-ai-director" value={ep.slug} onChange={(e) => setEp({ ...ep, slug: e.target.value })} />
                </label>
                <label className="field">
                  <span className="field-label">内容形态</span>
                  <select className="select" value={ep.contentFormat} onChange={(e) => setEp({ ...ep, contentFormat: e.target.value })}>
                    <option value="short">short · 主力短爆款 (48~58s)</option>
                    <option value="deep">deep · 深度长片 (90~180s)</option>
                  </select>
                </label>
              </div>
              <label className="field">
                <span className="field-label">唯一主标题（≤30字，开源项目以「X万星」开头）</span>
                <input className="input" required placeholder="如 4.3万星神器！像摆人偶一样拍AI电影" value={ep.title} onChange={(e) => setEp({ ...ep, title: e.target.value })} />
              </label>
              <div className="form-grid-2">
                <label className="field">
                  <span className="field-label">微信视频号短标题（6~16字）</span>
                  <input className="input" placeholder="留空默认截取前14字" value={ep.shortTitle} onChange={(e) => setEp({ ...ep, shortTitle: e.target.value })} />
                </label>
                <label className="field">
                  <span className="field-label">垂直赛道（自动匹配平台）</span>
                  <select className="select" value={ep.contentTrack} onChange={(e) => setEp({ ...ep, contentTrack: e.target.value })}>
                    <option value="ai_tools">开源神器 → 抖音</option>
                    <option value="extreme_science">硬核科普 → 微信视频号</option>
                    <option value="ai_frontier">AI 前沿大事件 → 双平台</option>
                    <option value="history_deep">硬核历史 → 微信视频号</option>
                  </select>
                </label>
              </div>
              <label className="field">
                <span className="field-label">核心主题简介 (topic)</span>
                <input className="input" placeholder="一句话概括核心看点" value={ep.topic} onChange={(e) => setEp({ ...ep, topic: e.target.value })} />
              </label>
            </>
          )}

          <div className="flex justify-end gap-8">
            <button type="button" className="btn" onClick={onClose}>取消</button>
            <button type="submit" className="btn btn-primary" disabled={busy}>
              {busy ? '提交中...' : ep.pipeline === 'y2d' ? '开始下载并生成脚本' : '立即创建并编辑'}
            </button>
          </div>
        </form>
      </div>
    );
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <form className="modal-card" onClick={(e) => e.stopPropagation()} onSubmit={submitArticle}>
        <div className="flex items-center justify-between gap-8">
          <h3 className="m-0">新建公众号图文</h3>
          {onSwitchMode && (
            <div className="pill-group">
              <button type="button" className="filter-pill" onClick={() => onSwitchMode('episode')}>🎬 视频</button>
              <button type="button" className="filter-pill active">📝 公众号图文</button>
            </div>
          )}
        </div>
        <p className="page-subtitle">自动生成标准 articles/&lt;slug&gt;/ 结构，接入红线质检、1:1 封面安全区与微信草稿箱推送</p>
        <div className="form-grid-2">
          <label className="field">
            <span className="field-label">英文 Slug（目录名）</span>
            <input className="input" required placeholder="如 musk-colossus-space-ai" value={art.slug} onChange={(e) => setArt({ ...art, slug: e.target.value })} />
          </label>
          <label className="field">
            <span className="field-label">北京排期（单日唯一防撞车）</span>
            <input className="input" type="date" value={art.scheduleDateBjt} onChange={(e) => setArt({ ...art, scheduleDateBjt: e.target.value })} />
          </label>
        </div>
        <label className="field">
          <span className="field-label">公众号标题（建议 ≤28 字）</span>
          <input className="input" required placeholder="如 马斯克放大招！单座AI机房超全欧盟，还要花190亿上太空" value={art.title} onChange={(e) => setArt({ ...art, title: e.target.value })} />
        </label>
        <div className="form-grid-2">
          <label className="field">
            <span className="field-label">内容轨道（70/30 变现配比）</span>
            <select className="select" value={art.track} onChange={(e) => setArt({ ...art, track: e.target.value })}>
              <option value="bigtech_capital">70% 科技商业/算力深度（高 RPM）</option>
              <option value="ai_tools_config">30% AI工具/配置实测（搜一搜长尾）</option>
            </select>
          </label>
          <label className="field">
            <span className="field-label">分级 / 形态</span>
            <div className="flex gap-6">
              <select className="select flex-1" value={art.tier} onChange={(e) => setArt({ ...art, tier: e.target.value })}>
                <option value="A">A 级 (2500-4000字)</option>
                <option value="B">B 级 (1500-2500字)</option>
                <option value="C">C 级 (800-1500字)</option>
              </select>
              <select className="select w-92" value={art.kind} onChange={(e) => setArt({ ...art, kind: e.target.value })}>
                <option value="article">长文</option>
                <option value="sticker_post">贴图</option>
              </select>
            </div>
          </label>
        </div>
        <label className="field">
          <span className="field-label">导语摘要（可选）</span>
          <input className="input" placeholder="一句话核心反差结论" value={art.digest} onChange={(e) => setArt({ ...art, digest: e.target.value })} />
        </label>
        <div className="flex justify-end gap-8">
          <button type="button" className="btn" onClick={onClose}>取消</button>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? '创建中...' : '立即创建并编辑'}
          </button>
        </div>
      </form>
    </div>
  );
};
