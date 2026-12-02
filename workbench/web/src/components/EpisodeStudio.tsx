import React, { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import type {
  BgmTrack,
  EpisodeDetailResponse,
  EpisodeMeta,
  SceneTypeInfo,
  ThemeInfo,
  ValidationResult,
  VoiceInfo,
} from '../types';

export type StudioTab = 'script' | 'media' | 'publish' | 'metrics';

interface Props {
  slug: string;
  initialTab?: StudioTab;
  bgmCatalog: BgmTrack[];
  themes: ThemeInfo[];
  voices: VoiceInfo[];
  sceneTypes: SceneTypeInfo[];
  refreshSignal: number;
  onBack: () => void;
  onToast: (msg: string) => void;
  onStartRender: (slug: string, opts: { forceTts?: boolean }) => void;
  onStartSwapBgm: (slug: string, bgm: string, volume: number) => void;
  onOpenStudio: () => void;
  onOverviewDirty: () => void;
}

export const EpisodeStudio: React.FC<Props> = ({
  slug,
  initialTab = 'script',
  bgmCatalog,
  themes,
  voices,
  sceneTypes,
  refreshSignal,
  onBack,
  onToast,
  onStartRender,
  onStartSwapBgm,
  onOpenStudio,
  onOverviewDirty,
}) => {
  const [tab, setTab] = useState<StudioTab>(initialTab);
  const [detail, setDetail] = useState<EpisodeDetailResponse | null>(null);
  const [draft, setDraft] = useState<Record<string, any> | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [rawJsonMode, setRawJsonMode] = useState(false);
  const [rawJsonText, setRawJsonText] = useState('');
  const [rawJsonErr, setRawJsonErr] = useState<string | null>(null);
  const [expandedVisualJson, setExpandedVisualJson] = useState<Record<string, boolean>>({});
  const [visualJsonErrs, setVisualJsonErrs] = useState<Record<string, string>>({});

  // Live preflight validation
  const [liveVal, setLiveVal] = useState<ValidationResult | null>(null);
  const [liveChars, setLiveChars] = useState<number>(0);
  const [liveEstSec, setLiveEstSec] = useState<number>(0);

  // Media / BGM state
  const [uploadingKey, setUploadingKey] = useState<string | null>(null);
  const [dragKey, setDragKey] = useState<string | null>(null);
  const [swapBgmId, setSwapBgmId] = useState<string>('tech_pulse');
  const [swapBgmVol, setSwapBgmVol] = useState<number>(0.24);
  const bgmAudioRef = useRef<HTMLAudioElement | null>(null);
  const [previewPlayingBgm, setPreviewPlayingBgm] = useState<string | null>(null);

  // Publish & Render state
  const [previewMode, setPreviewMode] = useState<'video' | 'cover'>('video');
  const [forceTts, setForceTts] = useState(false);
  const [metaDraft, setMetaDraft] = useState<EpisodeMeta | null>(null);
  const [rebuildingPub, setRebuildingPub] = useState(false);

  // Tag input
  const [tagInput, setTagInput] = useState('');

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab, slug]);

  const loadEpisode = async (preserveDraft = false) => {
    try {
      const res = await api.getEpisode(slug);
      setDetail(res);
      setMetaDraft(res.summary.meta);
      if (!preserveDraft || !dirty) {
        setDraft(res.script);
        setRawJsonText(JSON.stringify(res.script, null, 2));
        setRawJsonErr(null);
        setDirty(false);
        setLiveVal(res.summary.validation);
        setLiveChars(res.summary.totalChars);
        setLiveEstSec(res.summary.estDurationSec);
        const bgmStem = String(res.script.bgm || 'tech_pulse')
          .replace(/^bgm\//, '')
          .replace(/\.mp3$/, '');
        setSwapBgmId(bgmStem || 'tech_pulse');
        setSwapBgmVol(typeof res.script.bgmVolume === 'number' ? res.script.bgmVolume : 0.24);
      }
    } catch (err: any) {
      onToast(`加载剧集失败：${err.message}`);
    }
  };

  useEffect(() => {
    loadEpisode(false);
  }, [slug]);

  useEffect(() => {
    if (refreshSignal > 0) {
      loadEpisode(true);
    }
  }, [refreshSignal]);

  // Debounced live draft validation
  useEffect(() => {
    if (!draft || !dirty) return;
    const t = setTimeout(async () => {
      try {
        const res = await api.validateDraft(slug, draft);
        setLiveVal(res.validation);
        setLiveChars(res.totalChars);
        setLiveEstSec(res.estDurationSec);
      } catch {
        // ignore transient validation error
      }
    }, 450);
    return () => clearTimeout(t);
  }, [draft, dirty, slug]);

  const updateDraft = (updater: (prev: Record<string, any>) => Record<string, any>) => {
    setDraft((prev) => {
      if (!prev) return prev;
      const next = updater(prev);
      setRawJsonText(JSON.stringify(next, null, 2));
      setDirty(true);
      return next;
    });
  };

  const handleSaveScript = async () => {
    if (!draft) return;
    if (rawJsonMode && rawJsonErr) {
      onToast('JSON 语法有误，请先修正后再保存');
      return;
    }
    setSaving(true);
    try {
      const res = await api.saveScript(slug, draft);
      setDirty(false);
      setLiveVal(res.summary.validation);
      setLiveChars(res.summary.totalChars);
      setLiveEstSec(res.summary.estDurationSec);
      setDetail((prev) => (prev ? { ...prev, summary: res.summary, script: res.script } : prev));
      onOverviewDirty();
      onToast('✅ 脚本已原子保存并完成预检');
    } catch (err: any) {
      onToast(`❌ 保存失败：${err.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleSaveMeta = async (nextMeta: EpisodeMeta, silent = false) => {
    setMetaDraft(nextMeta);
    try {
      const res = await api.saveMeta(slug, nextMeta);
      setMetaDraft(res.meta);
      setDetail((prev) =>
        prev ? { ...prev, summary: { ...prev.summary, meta: res.meta } } : prev
      );
      onOverviewDirty();
      if (!silent) onToast('✅ 状态与复盘数据已保存');
    } catch (err: any) {
      onToast(`❌ 保存状态失败：${err.message}`);
    }
  };

  const handleUploadFile = async (
    file: File,
    opts: { sceneId?: string; kind: 'video' | 'media'; targetRel?: string }
  ) => {
    const key = opts.sceneId || opts.targetRel || 'upload';
    setUploadingKey(key);
    try {
      const res = await api.uploadAsset(slug, file, opts);
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              summary: { ...prev.summary, assets: res.assets },
              script: res.script,
            }
          : prev
      );
      if (!dirty) {
        setDraft(res.script);
        setRawJsonText(JSON.stringify(res.script, null, 2));
      }
      onOverviewDirty();
      onToast(`✅ 素材已归位：public/${res.relPath}`);
    } catch (err: any) {
      onToast(`❌ 上传失败：${err.message}`);
    } finally {
      setUploadingKey(null);
    }
  };

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      onToast(`📋 已复制：${label}`);
    } catch {
      onToast('复制失败，请手动选中复制');
    }
  };

  const handleRebuildPublishInfo = async () => {
    setRebuildingPub(true);
    try {
      if (dirty && draft) {
        await api.saveScript(slug, draft);
        setDirty(false);
      }
      const res = await api.rebuildPublishInfo(slug);
      setDetail((prev) => (prev ? { ...prev, publishInfoText: res.publishInfoText } : prev));
      onToast('✅ 已重新生成双平台发布文案');
    } catch (err: any) {
      onToast(`❌ 生成失败：${err.message}`);
    } finally {
      setRebuildingPub(false);
    }
  };

  const toggleBgmPreview = (trackId: string) => {
    const el = bgmAudioRef.current;
    const track = bgmCatalog.find((b) => b.id === trackId);
    if (!el || !track) return;
    if (previewPlayingBgm === trackId && !el.paused) {
      el.pause();
      setPreviewPlayingBgm(null);
    } else {
      el.src = track.url;
      el.play().catch(() => {});
      setPreviewPlayingBgm(trackId);
    }
  };

  const scenes: any[] = useMemo(() => (Array.isArray(draft?.scenes) ? draft!.scenes : []), [draft]);

  if (!detail || !draft || !metaDraft) {
    return (
      <div className="card" style={{ padding: 40, textAlign: 'center', color: 'var(--muted)' }}>
        正在加载剧集 {slug} ...
      </div>
    );
  }

  const { summary } = detail;
  const val = liveVal || summary.validation;
  const shortTitleLen = String(draft.shortTitle || '').trim().length;
  const shortTitleOk = shortTitleLen >= 6 && shortTitleLen <= 16;
  const isShortFormat = (draft.contentFormat || 'short') !== 'deep';

  const moveScene = (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= scenes.length) return;
    updateDraft((prev) => {
      const nextScenes = [...prev.scenes];
      const [item] = nextScenes.splice(idx, 1);
      nextScenes.splice(target, 0, item);
      return { ...prev, scenes: nextScenes };
    });
  };

  const deleteScene = (idx: number) => {
    if (scenes.length <= 1) {
      onToast('至少保留 1 个分镜');
      return;
    }
    updateDraft((prev) => ({
      ...prev,
      scenes: prev.scenes.filter((_: any, i: number) => i !== idx),
    }));
  };

  const addScene = (type = 'stickman') => {
    const n = scenes.length + 1;
    const newScene = {
      id: `scene-${n}-${type}`,
      type,
      narration: '',
      visual:
        type === 'video'
          ? {
              kicker: '视觉奇观',
              video: {
                src: `episodes/${slug}/clips/clip${n}.mp4`,
                placeholderPrompt: 'Veo 3 Fast 9:16 镜头提示词...',
                layout: 'fullscreen',
                muted: true,
              },
            }
          : type === 'outro'
          ? { kicker: '互动提问', question: '', cta: '转给朋友测测 · 关注 AI风向标' }
          : { kicker: `第${n}镜`, title: '' },
    };
    updateDraft((prev) => ({ ...prev, scenes: [...(prev.scenes || []), newScene] }));
  };

  const addTag = () => {
    const clean = tagInput.trim().replace(/^#/, '');
    if (!clean) return;
    const cur: string[] = Array.isArray(draft.tags) ? draft.tags : [];
    if (!cur.includes(clean)) {
      updateDraft((prev) => ({ ...prev, tags: [...cur, clean] }));
    }
    setTagInput('');
  };

  const removeTag = (t: string) => {
    updateDraft((prev) => ({
      ...prev,
      tags: (prev.tags || []).filter((x: string) => x !== t),
    }));
  };

  const tagsHashtagString = (draft.tags || []).map((t: string) => `#${String(t).replace(/^#/, '')}`).join(' ');

  return (
    <div>
      {/* 顶部栏 */}
      <div className="page-header" style={{ marginBottom: 14 }}>
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
          <button className="btn btn-sm" onClick={onBack}>
            ← 返回看板
          </button>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <h1 className="page-title" style={{ fontSize: 19 }}>
                {draft.title || slug}
              </h1>
              <span className="ep-slug">{slug}</span>
              {dirty && <span className="badge badge-warn">● 有未保存修改</span>}
              {summary.render.isLegacyPublishedDir && (
                <span className="badge badge-info" title="兼容读取 out/<slug>-已发布 目录">
                  📂 {summary.render.outDirName}
                </span>
              )}
            </div>
            <p className="page-subtitle">
              {scenes.length} 个分镜 · 约 {liveChars} 字 / 预估 {liveEstSec}s
              {summary.render.actualDurationSec ? `（实测成片 ${summary.render.actualDurationSec}s）` : ''}
            </p>
          </div>
        </div>

        <div className="header-actions">
          <button
            className="btn btn-sm"
            onClick={async () => {
              try {
                await api.openFolder(slug);
                onToast(`📂 已在 Finder 打开 ${summary.render.outRelPath || slug}`);
              } catch (err: any) {
                onToast(`❌ ${err.message}`);
              }
            }}
          >
            📂 打开目录
          </button>
          <button className="btn btn-sm" onClick={onOpenStudio}>
            🎬 Studio
          </button>
          <button
            className={`btn btn-sm ${dirty ? 'btn-primary' : ''}`}
            disabled={saving || !dirty}
            onClick={handleSaveScript}
          >
            {saving ? '保存中...' : '💾 保存脚本'}
          </button>
          <button
            className="btn btn-sm btn-green"
            onClick={async () => {
              if (dirty) await handleSaveScript();
              onStartRender(slug, { forceTts });
            }}
          >
            🚀 渲染成片
          </button>
        </div>
      </div>

      {/* 子标签页 */}
      <div className="tabs">
        <button className={`tab-btn ${tab === 'script' ? 'active' : ''}`} onClick={() => setTab('script')}>
          ✏️ 分镜脚本 & 预检
          {val.errors.length > 0 ? (
            <span className="badge badge-err">{val.errors.length}</span>
          ) : val.warnings.length > 0 ? (
            <span className="badge badge-warn">{val.warnings.length}</span>
          ) : (
            <span className="badge badge-ok">✓</span>
          )}
        </button>
        <button className={`tab-btn ${tab === 'media' ? 'active' : ''}`} onClick={() => setTab('media')}>
          🎞 Veo 素材 & 2秒换BGM
          {summary.assets.missingClips > 0 && (
            <span className="badge badge-warn">缺 {summary.assets.missingClips}</span>
          )}
        </button>
        <button className={`tab-btn ${tab === 'publish' ? 'active' : ''}`} onClick={() => setTab('publish')}>
          🚀 成片预览 & 双平台发布台
          {summary.render.hasFinal && <span className="badge badge-ok">就绪</span>}
        </button>
        <button className={`tab-btn ${tab === 'metrics' ? 'active' : ''}`} onClick={() => setTab('metrics')}>
          📊 数据复盘
        </button>
      </div>

      {/* ================= TAB 1: 分镜脚本 & 预检 ================= */}
      {tab === 'script' && (
        <div className="split-2">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span style={{ fontWeight: 700, fontSize: 15 }}>基础配置与发布元数据</span>
              <button
                className="btn btn-sm"
                onClick={() => {
                  setRawJsonMode((v) => !v);
                  setRawJsonText(JSON.stringify(draft, null, 2));
                  setRawJsonErr(null);
                }}
              >
                {rawJsonMode ? '📋 切回混合表单模式' : '{ } 切换整篇原始 JSON'}
              </button>
            </div>

            {rawJsonMode ? (
              <div className="card">
                {rawJsonErr && (
                  <div className="alert-item alert-err" style={{ marginBottom: 10 }}>
                    JSON 语法错误：{rawJsonErr}
                  </div>
                )}
                <textarea
                  className="textarea textarea-mono"
                  style={{ minHeight: 560 }}
                  value={rawJsonText}
                  onChange={(e) => {
                    const txt = e.target.value;
                    setRawJsonText(txt);
                    try {
                      const parsed = JSON.parse(txt);
                      setDraft(parsed);
                      setRawJsonErr(null);
                      setDirty(true);
                    } catch (err: any) {
                      setRawJsonErr(err.message);
                    }
                  }}
                />
              </div>
            ) : (
              <>
                {/* 顶层元数据卡片 */}
                <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <div className="form-grid-2">
                    <label className="field">
                      <span className="field-label">
                        <span>钩子标题 (title)</span>
                        <span style={{ color: String(draft.title || '').length > 22 ? 'var(--amber)' : 'var(--muted-2)' }}>
                          {String(draft.title || '').length} / 20字
                        </span>
                      </span>
                      <input
                        className="input"
                        value={draft.title || ''}
                        onChange={(e) => updateDraft((p) => ({ ...p, title: e.target.value }))}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">
                        <span>微信视频号短标题 (shortTitle · 必填)</span>
                        <span style={{ color: shortTitleOk ? 'var(--green)' : 'var(--red)' }}>
                          {shortTitleLen} 字 (要求 6~16)
                        </span>
                      </span>
                      <input
                        className="input"
                        placeholder="严格 6~16 字"
                        value={draft.shortTitle || ''}
                        onChange={(e) => updateDraft((p) => ({ ...p, shortTitle: e.target.value }))}
                      />
                    </label>
                  </div>

                  <label className="field">
                    <span className="field-label">核心话题简介 (topic)</span>
                    <input
                      className="input"
                      value={draft.topic || ''}
                      onChange={(e) => updateDraft((p) => ({ ...p, topic: e.target.value }))}
                    />
                  </label>

                  <div className="form-grid-3">
                    {[0, 1, 2].map((i) => (
                      <label className="field" key={i}>
                        <span className="field-label">封面大字 第{i + 1}行</span>
                        <input
                          className="input"
                          value={(draft.coverTitle || [])[i] || ''}
                          onChange={(e) => {
                            const arr = [...(draft.coverTitle || ['', '', ''])];
                            arr[i] = e.target.value;
                            updateDraft((p) => ({ ...p, coverTitle: arr }));
                          }}
                        />
                      </label>
                    ))}
                  </div>

                  <div className="form-grid-3">
                    <label className="field">
                      <span className="field-label">内容形态 (contentFormat)</span>
                      <select
                        className="select"
                        value={draft.contentFormat || 'short'}
                        onChange={(e) => updateDraft((p) => ({ ...p, contentFormat: e.target.value }))}
                      >
                        <option value="short">short · 短爆款 (48~60s)</option>
                        <option value="deep">deep · 深度长片 (90~180s)</option>
                      </select>
                    </label>
                    <label className="field">
                      <span className="field-label">内容赛道 (contentTrack)</span>
                      <select
                        className="select"
                        value={draft.contentTrack || 'extreme_science'}
                        onChange={(e) => updateDraft((p) => ({ ...p, contentTrack: e.target.value }))}
                      >
                        <option value="extreme_science">extreme_science · 极限科学/冷知识</option>
                        <option value="ai_frontier">ai_frontier · AI/芯片前沿</option>
                        <option value="history_deep">history_deep · 硬核历史深度</option>
                      </select>
                    </label>
                    <label className="field">
                      <span className="field-label">配音语速 (rate)</span>
                      <input
                        className="input"
                        value={draft.rate || '+20%'}
                        onChange={(e) => updateDraft((p) => ({ ...p, rate: e.target.value }))}
                      />
                    </label>
                  </div>

                  <div className="form-grid-3">
                    <label className="field">
                      <span className="field-label">配音音色 (voice)</span>
                      <select
                        className="select"
                        value={draft.voice || 'zh-CN-YunxiNeural'}
                        onChange={(e) => updateDraft((p) => ({ ...p, voice: e.target.value }))}
                      >
                        {voices.map((v) => (
                          <option key={v.id} value={v.id}>
                            {v.name}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="field">
                      <span className="field-label">背景音乐 (bgm)</span>
                      <select
                        className="select"
                        value={String(draft.bgm || 'tech_pulse').replace(/^bgm\//, '').replace(/\.mp3$/, '')}
                        onChange={(e) => updateDraft((p) => ({ ...p, bgm: e.target.value }))}
                      >
                        {bgmCatalog.map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="field">
                      <span className="field-label">
                        <span>BGM 音量</span>
                        <span>{Number(draft.bgmVolume ?? 0.24).toFixed(2)}</span>
                      </span>
                      <input
                        type="range"
                        min={0.08}
                        max={0.45}
                        step={0.02}
                        value={Number(draft.bgmVolume ?? 0.24)}
                        onChange={(e) => updateDraft((p) => ({ ...p, bgmVolume: Number(e.target.value) }))}
                      />
                    </label>
                  </div>

                  {/* 5套主题可视化选择 */}
                  <div className="field">
                    <span className="field-label">视觉主题 (theme)</span>
                    <div className="theme-grid">
                      {themes.map((th) => (
                        <button
                          type="button"
                          key={th.id}
                          className={`theme-btn ${draft.theme === th.id ? 'active' : ''}`}
                          style={{ background: th.bg, color: th.text }}
                          onClick={() => updateDraft((p) => ({ ...p, theme: th.id }))}
                        >
                          <div
                            style={{
                              width: 18,
                              height: 6,
                              borderRadius: 3,
                              background: th.accent,
                            }}
                          />
                          <div style={{ fontSize: 11.5, fontWeight: 700 }}>{th.name}</div>
                        </button>
                      ))}
                    </div>
                  </div>

                  {/* 精准中文标签 */}
                  <div className="field">
                    <span className="field-label">
                      <span>垂直话题标签 (tags · 建议 4~5 个精准中文标签，严禁英文 slug)</span>
                      <span>{(draft.tags || []).length} 个</span>
                    </span>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginBottom: 4 }}>
                      {(draft.tags || []).map((t: string) => (
                        <span className="badge badge-accent" key={t} style={{ padding: '4px 9px' }}>
                          #{String(t).replace(/^#/, '')}
                          <button
                            type="button"
                            onClick={() => removeTag(t)}
                            style={{
                              background: 'none',
                              border: 'none',
                              color: 'inherit',
                              cursor: 'pointer',
                              padding: 0,
                              marginLeft: 4,
                              fontWeight: 700,
                            }}
                          >
                            ×
                          </button>
                        </span>
                      ))}
                    </div>
                    <div style={{ display: 'flex', gap: 8 }}>
                      <input
                        className="input"
                        placeholder="输入中文标签后回车添加，如 宇宙科普"
                        value={tagInput}
                        onChange={(e) => setTagInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === 'Enter') {
                            e.preventDefault();
                            addTag();
                          }
                        }}
                      />
                      <button type="button" className="btn btn-sm" onClick={addTag}>
                        添加
                      </button>
                    </div>
                  </div>

                  <label className="field">
                    <span className="field-label">高互动置顶首评话术 (pinQuestion)</span>
                    <input
                      className="input"
                      placeholder="发布后 1 分钟内发置顶首评，如：如果给你一张免费太空船票，你敢上吗？"
                      value={draft.pinQuestion || ''}
                      onChange={(e) => updateDraft((p) => ({ ...p, pinQuestion: e.target.value }))}
                    />
                  </label>
                </div>

                {/* 分镜列表 */}
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span style={{ fontWeight: 700, fontSize: 15 }}>分镜时间轴 ({scenes.length} 镜)</span>
                  <div style={{ display: 'flex', gap: 6 }}>
                    <button className="btn btn-sm" onClick={() => addScene('video')}>
                      + 视频镜
                    </button>
                    <button className="btn btn-sm" onClick={() => addScene('stickman')}>
                      + 火柴人镜
                    </button>
                    <button className="btn btn-sm" onClick={() => addScene('bignumber')}>
                      + 数据镜
                    </button>
                  </div>
                </div>

                {scenes.map((sc, idx) => {
                  const sid = sc.id || `scene-${idx + 1}`;
                  const narLen = String(sc.narration || '').replace(/\s+/g, '').length;
                  const isFirst = idx === 0;
                  const isOutro = sc.type === 'outro';
                  const narWarn =
                    (isFirst && narLen > 55) || (isOutro && narLen > 35);
                  const actualSec = detail.sceneTimings[sid];
                  const visOpen = !!expandedVisualJson[sid];
                  const vis = sc.visual || {};

                  const patchScene = (patch: Record<string, any>) => {
                    updateDraft((prev) => {
                      const arr = [...prev.scenes];
                      arr[idx] = { ...arr[idx], ...patch };
                      return { ...prev, scenes: arr };
                    });
                  };

                  const patchVisual = (vPatch: Record<string, any>) => {
                    patchScene({ visual: { ...(sc.visual || {}), ...vPatch } });
                  };

                  return (
                    <div className="scene-card" key={`${sid}-${idx}`}>
                      <div className="scene-card-header">
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                          <span className="badge badge-accent">#{idx + 1}</span>
                          <select
                            className="select"
                            style={{ width: 195, padding: '4px 8px', fontSize: 12.5 }}
                            value={sc.type || 'hook'}
                            onChange={(e) => patchScene({ type: e.target.value })}
                          >
                            {sceneTypes.map((st) => (
                              <option key={st.id} value={st.id}>
                                {st.label}
                              </option>
                            ))}
                          </select>
                          <input
                            className="input"
                            style={{ width: 165, padding: '4px 8px', fontSize: 12, fontFamily: 'var(--font-mono)' }}
                            value={sc.id || ''}
                            onChange={(e) => patchScene({ id: e.target.value })}
                          />
                          {actualSec != null && (
                            <span className="badge badge-info">实测 {actualSec}s</span>
                          )}
                        </div>

                        <div style={{ display: 'flex', gap: 4 }}>
                          <button className="btn btn-sm btn-ghost" onClick={() => moveScene(idx, -1)} disabled={idx === 0}>
                            ↑
                          </button>
                          <button
                            className="btn btn-sm btn-ghost"
                            onClick={() => moveScene(idx, 1)}
                            disabled={idx === scenes.length - 1}
                          >
                            ↓
                          </button>
                          <button
                            className="btn btn-sm"
                            onClick={() =>
                              setExpandedVisualJson((m) => ({ ...m, [sid]: !m[sid] }))
                            }
                          >
                            {visOpen ? '收起 visual JSON' : '{ } visual JSON'}
                          </button>
                          <button className="btn btn-sm btn-danger" onClick={() => deleteScene(idx)}>
                            删
                          </button>
                        </div>
                      </div>

                      <label className="field">
                        <span className="field-label">
                          <span>配音口播 (narration)</span>
                          <span style={{ color: narWarn ? 'var(--red)' : 'var(--muted-2)' }}>
                            {narLen} 字
                            {isFirst ? '（首镜红线 ≤55字）' : isOutro ? '（片尾红线 ≤35字）' : ''}
                          </span>
                        </span>
                        <textarea
                          className="textarea"
                          style={{ minHeight: 62 }}
                          value={sc.narration || ''}
                          onChange={(e) => patchScene({ narration: e.target.value })}
                        />
                      </label>

                      <div className="form-grid-3">
                        <label className="field">
                          <span className="field-label">角标 (kicker)</span>
                          <input
                            className="input"
                            value={vis.kicker || ''}
                            onChange={(e) => patchVisual({ kicker: e.target.value })}
                          />
                        </label>
                        <label className="field">
                          <span className="field-label">高亮黄词 (逗号分隔)</span>
                          <input
                            className="input"
                            value={(vis.emphasis || []).join('，')}
                            onChange={(e) =>
                              patchVisual({
                                emphasis: e.target.value
                                  .split(/[,，]/)
                                  .map((s) => s.trim())
                                  .filter(Boolean),
                              })
                            }
                          />
                        </label>
                        <label className="field">
                          <span className="field-label">警示红词 (逗号分隔)</span>
                          <input
                            className="input"
                            value={(vis.redWords || []).join('，')}
                            onChange={(e) =>
                              patchVisual({
                                redWords: e.target.value
                                  .split(/[,，]/)
                                  .map((s) => s.trim())
                                  .filter(Boolean),
                              })
                            }
                          />
                        </label>
                      </div>

                      {sc.type === 'video' && (
                        <div className="card-subtle" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                          <div className="form-grid-2">
                            <label className="field">
                              <span className="field-label">视频相对路径 (public/ 下)</span>
                              <input
                                className="input"
                                value={vis.video?.src || ''}
                                onChange={(e) =>
                                  patchVisual({ video: { ...(vis.video || {}), src: e.target.value } })
                                }
                              />
                            </label>
                            <label className="field">
                              <span className="field-label">画幅布局</span>
                              <select
                                className="select"
                                value={vis.video?.layout || 'fullscreen'}
                                onChange={(e) =>
                                  patchVisual({ video: { ...(vis.video || {}), layout: e.target.value } })
                                }
                              >
                                <option value="fullscreen">fullscreen · 9:16 满屏沉浸</option>
                                <option value="framed">framed · 卡片画框</option>
                              </select>
                            </label>
                          </div>
                          <label className="field">
                            <span className="field-label">Veo / Flow 镜头提示词 (placeholderPrompt)</span>
                            <input
                              className="input"
                              value={vis.video?.placeholderPrompt || ''}
                              onChange={(e) =>
                                patchVisual({
                                  video: { ...(vis.video || {}), placeholderPrompt: e.target.value },
                                })
                              }
                            />
                          </label>
                        </div>
                      )}

                      {sc.type === 'outro' && (
                        <div className="form-grid-2">
                          <label className="field">
                            <span className="field-label">结尾互动反问 (question)</span>
                            <input
                              className="input"
                              value={vis.question || ''}
                              onChange={(e) => patchVisual({ question: e.target.value })}
                            />
                          </label>
                          <label className="field">
                            <span className="field-label">引导行动 (cta)</span>
                            <input
                              className="input"
                              value={vis.cta || ''}
                              onChange={(e) => patchVisual({ cta: e.target.value })}
                            />
                          </label>
                        </div>
                      )}

                      {visOpen && (
                        <div className="field">
                          <span className="field-label">
                            <span>分镜 visual JSON（完整字段自由编辑）</span>
                            {visualJsonErrs[sid] && (
                              <span style={{ color: 'var(--red)' }}>{visualJsonErrs[sid]}</span>
                            )}
                          </span>
                          <textarea
                            className="textarea textarea-mono"
                            style={{ minHeight: 180 }}
                            defaultValue={JSON.stringify(vis, null, 2)}
                            key={`${sid}-json-${dirty ? 'd' : 'c'}`}
                            onChange={(e) => {
                              try {
                                const parsed = JSON.parse(e.target.value);
                                setVisualJsonErrs((m) => {
                                  const cp = { ...m };
                                  delete cp[sid];
                                  return cp;
                                });
                                patchScene({ visual: parsed });
                              } catch (err: any) {
                                setVisualJsonErrs((m) => ({ ...m, [sid]: err.message }));
                              }
                            }}
                          />
                        </div>
                      )}
                    </div>
                  );
                })}
              </>
            )}
          </div>

          {/* 右侧：实时预检与节奏仪表盘 */}
          <div style={{ position: 'sticky', top: 0, display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                <span style={{ fontWeight: 700 }}>节奏与爆款红线仪表盘</span>
                <span className={`badge ${isShortFormat ? 'badge-accent' : 'badge-info'}`}>
                  {isShortFormat ? '短爆款 48~60s' : '深度长片 90~180s'}
                </span>
              </div>
              <div className="form-grid-2" style={{ marginBottom: 10 }}>
                <div className="card-subtle">
                  <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>口播总字数</div>
                  <div
                    style={{
                      fontSize: 22,
                      fontWeight: 800,
                      color:
                        isShortFormat && (liveChars < 250 || liveChars > 360)
                          ? 'var(--amber)'
                          : 'var(--green)',
                    }}
                  >
                    {liveChars} 字
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--muted-2)' }}>
                    {isShortFormat ? '建议 270~340 字' : '深度长片不限'}
                  </div>
                </div>
                <div className="card-subtle">
                  <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>预估成片时长</div>
                  <div
                    style={{
                      fontSize: 22,
                      fontWeight: 800,
                      color:
                        isShortFormat && liveEstSec >= 46 && liveEstSec <= 63
                          ? 'var(--green)'
                          : isShortFormat
                          ? 'var(--amber)'
                          : 'var(--cyan)',
                    }}
                  >
                    {liveEstSec}s
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--muted-2)' }}>
                    {summary.render.actualDurationSec
                      ? `上次实测 ${summary.render.actualDurationSec}s`
                      : '按当前语速估算'}
                  </div>
                </div>
              </div>
            </div>

            <div className="card">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10 }}>
                <span style={{ fontWeight: 700 }}>实时分镜预检（复用 pipeline.py）</span>
                {val.status === 'ok' && <span className="badge badge-ok">✅ 零错误零告警</span>}
                {val.status === 'warn' && <span className="badge badge-warn">⚠️ {val.warnings.length} 条告警</span>}
                {val.status === 'error' && <span className="badge badge-err">❌ {val.errors.length} 条错误</span>}
              </div>

              <div className="alert-list">
                {val.errors.length === 0 && val.warnings.length === 0 && (
                  <div className="alert-item alert-ok">
                    🎉 所有分镜结构、at 音画锚点、字数节奏与双平台标签规范全部通过！
                  </div>
                )}
                {val.errors.map((e, i) => (
                  <div className="alert-item alert-err" key={`e-${i}`}>
                    ❌ {e}
                  </div>
                ))}
                {val.warnings.map((w, i) => (
                  <div className="alert-item alert-warn" key={`w-${i}`}>
                    ⚠️ {w}
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* ================= TAB 2: Veo 素材 & 2秒换BGM ================= */}
      {tab === 'media' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          <audio
            ref={bgmAudioRef}
            onEnded={() => setPreviewPlayingBgm(null)}
            style={{ display: 'none' }}
          />

          {/* Veo/Flow 素材管理 */}
          <div className="card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
              <div>
                <h3 style={{ margin: 0, fontSize: 16 }}>🎞 Veo / Flow 视频片段与图文素材位</h3>
                <p className="page-subtitle">
                  支持一键复制镜头提示词去 Google Flow / Veo 生成，再直接拖拽 .mp4 到对应槽位自动归位
                </p>
              </div>
              <span className={`badge ${summary.assets.missingClips ? 'badge-warn' : 'badge-ok'}`}>
                已就位 {summary.assets.totalClips - summary.assets.missingClips} / {summary.assets.totalClips}
              </span>
            </div>

            {summary.assets.clips.length === 0 ? (
              <div className="card-subtle" style={{ color: 'var(--muted)', textAlign: 'center', padding: 24 }}>
                当前剧集不包含 video 或 media 分镜（纯动效/火柴人剧集无需额外视频素材）。
              </div>
            ) : (
              <div className="episode-grid">
                {summary.assets.clips.map((c) => {
                  const isUp = uploadingKey === c.sceneId;
                  const isDrag = dragKey === c.sceneId;
                  return (
                    <div className="card-subtle" key={c.sceneId} style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <span style={{ fontWeight: 700, fontSize: 13.5 }}>
                          #{c.sceneIndex + 1} · {c.sceneId}
                        </span>
                        <span className={`badge ${c.exists ? 'badge-ok' : 'badge-err'}`}>
                          {c.exists ? `✅ 已就位 (${c.sizeMb} MB)` : '❌ 缺失素材'}
                        </span>
                      </div>

                      <div className="ep-slug" style={{ wordBreak: 'break-all' }}>
                        public/{c.src || '(未设置路径)'}
                      </div>

                      {c.prompt && (
                        <div
                          style={{
                            fontSize: 12,
                            color: 'var(--muted)',
                            background: 'var(--surface)',
                            padding: 9,
                            borderRadius: 6,
                            border: '1px solid var(--border)',
                          }}
                        >
                          <div style={{ marginBottom: 6 }}>{c.prompt}</div>
                          <button
                            className="btn btn-sm"
                            onClick={() => copyText(c.prompt, `${c.sceneId} 提示词`)}
                          >
                            📋 复制 Veo / Flow 提示词
                          </button>
                        </div>
                      )}

                      {c.exists && c.url && (
                        <div style={{ borderRadius: 8, overflow: 'hidden', background: '#000', maxHeight: 220 }}>
                          {c.kind === 'video' ? (
                            <video
                              src={c.url}
                              controls
                              muted
                              style={{ width: '100%', maxHeight: 220, display: 'block' }}
                            />
                          ) : (
                            <img
                              src={c.url}
                              alt={c.sceneId}
                              style={{ width: '100%', maxHeight: 220, objectFit: 'contain', display: 'block' }}
                            />
                          )}
                        </div>
                      )}

                      <label
                        className={`dropzone ${isDrag ? 'dragover' : ''}`}
                        onDragOver={(e) => {
                          e.preventDefault();
                          setDragKey(c.sceneId);
                        }}
                        onDragLeave={() => setDragKey(null)}
                        onDrop={(e) => {
                          e.preventDefault();
                          setDragKey(null);
                          const f = e.dataTransfer.files?.[0];
                          if (f) {
                            handleUploadFile(f, {
                              sceneId: c.sceneId,
                              kind: c.kind,
                              targetRel: c.isTodo ? undefined : c.src,
                            });
                          }
                        }}
                      >
                        <input
                          type="file"
                          accept={c.kind === 'video' ? 'video/*' : 'image/*'}
                          style={{ display: 'none' }}
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) {
                              handleUploadFile(f, {
                                sceneId: c.sceneId,
                                kind: c.kind,
                                targetRel: c.isTodo ? undefined : c.src,
                              });
                            }
                          }}
                        />
                        <div style={{ fontSize: 12.5, fontWeight: 600 }}>
                          {isUp
                            ? '⏳ 正在上传归位...'
                            : c.exists
                            ? '🔄 拖拽或点击替换此镜头素材'
                            : '⬆️ 拖拽 .mp4 / 图片到此处，或点击上传'}
                        </div>
                      </label>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* 2秒极速换 BGM 对比区 */}
          <div className="split-2">
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div>
                <h3 style={{ margin: 0, fontSize: 16 }}>🎵 2 秒无损换 BGM（自动复用干声母版）</h3>
                <p className="page-subtitle">
                  不重渲染视频画面，直接用 _dry.mp4 + 人声侧链闪避 + -16 LUFS 母带重混
                </p>
              </div>

              {!summary.render.hasFinal && (
                <div className="alert-item alert-warn">
                  当前尚未生成成片 _final.mp4，请先点击右上角「一键渲染成片」。
                </div>
              )}
              {summary.render.hasFinal && !summary.render.hasDry && (
                <div className="alert-item alert-warn">
                  未检测到干声母版 _dry.mp4，建议重渲染一次以支持无叠播的真正无损替换。
                </div>
              )}

              <div className="form-grid-2">
                <label className="field">
                  <span className="field-label">选择曲目（24 首）</span>
                  <select
                    className="select"
                    value={swapBgmId}
                    onChange={(e) => setSwapBgmId(e.target.value)}
                  >
                    {bgmCatalog.map((b) => (
                      <option key={b.id} value={b.id}>
                        {b.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  <span className="field-label">
                    <span>混音音量</span>
                    <span>{swapBgmVol.toFixed(2)}</span>
                  </span>
                  <input
                    type="range"
                    min={0.1}
                    max={0.45}
                    step={0.02}
                    value={swapBgmVol}
                    onChange={(e) => setSwapBgmVol(Number(e.target.value))}
                  />
                </label>
              </div>

              {bgmCatalog.find((b) => b.id === swapBgmId) && (
                <div className="card-subtle" style={{ fontSize: 12.5, color: 'var(--muted)' }}>
                  适用风格：{bgmCatalog.find((b) => b.id === swapBgmId)?.best_for}
                </div>
              )}

              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  className="btn"
                  onClick={() => toggleBgmPreview(swapBgmId)}
                >
                  {previewPlayingBgm === swapBgmId ? '⏸ 暂停试听 BGM' : '▶ 先试听这首 BGM'}
                </button>
                <button
                  className="btn btn-primary"
                  disabled={!summary.render.hasFinal}
                  onClick={() => onStartSwapBgm(slug, swapBgmId, swapBgmVol)}
                >
                  ⚡ 2 秒无损替换并同步脚本
                </button>
              </div>
            </div>

            <div className="card" style={{ textAlign: 'center' }}>
              <div style={{ fontWeight: 700, marginBottom: 10 }}>成片即时回听对比</div>
              {summary.render.finalUrl ? (
                <div className="phone-frame" style={{ maxWidth: 260 }}>
                  <video key={summary.render.finalUrl} src={summary.render.finalUrl} controls playsInline />
                </div>
              ) : (
                <div style={{ padding: 48, color: 'var(--muted)' }}>暂无成片可预览</div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ================= TAB 3: 成片预览 & 双平台发布台 ================= */}
      {tab === 'publish' && (
        <div className="split-publish">
          {/* 左侧：9:16 手机预览框 */}
          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <div className="pill-group">
                <button
                  className={`filter-pill ${previewMode === 'video' ? 'active' : ''}`}
                  onClick={() => setPreviewMode('video')}
                >
                  成片视频
                </button>
                <button
                  className={`filter-pill ${previewMode === 'cover' ? 'active' : ''}`}
                  onClick={() => setPreviewMode('cover')}
                >
                  封面图
                </button>
              </div>
              {summary.render.finalSizeMb > 0 && (
                <span className="badge badge-neutral">{summary.render.finalSizeMb} MB</span>
              )}
            </div>

            <div className="phone-frame">
              {previewMode === 'video' ? (
                summary.render.finalUrl ? (
                  <video key={summary.render.finalUrl} src={summary.render.finalUrl} controls playsInline />
                ) : (
                  <div style={{ color: 'var(--muted)', padding: 20, textAlign: 'center' }}>
                    尚未渲染成片
                  </div>
                )
              ) : summary.render.coverUrl ? (
                <img src={summary.render.coverUrl} alt="封面" />
              ) : (
                <div style={{ color: 'var(--muted)', padding: 20, textAlign: 'center' }}>
                  尚未生成封面图
                </div>
              )}
            </div>

            <div className="card-subtle" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 12.5, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={forceTts}
                  onChange={(e) => setForceTts(e.target.checked)}
                />
                强制重新合成配音（--force-tts）
              </label>
              <button
                className="btn btn-primary"
                onClick={async () => {
                  if (dirty) await handleSaveScript();
                  onStartRender(slug, { forceTts });
                }}
              >
                🎬 {summary.render.hasFinal ? '重新渲染成片与封面' : '首次渲染成片与封面'}
              </button>
              <div style={{ display: 'flex', gap: 8 }}>
                <button
                  className="btn btn-sm"
                  style={{ flex: 1 }}
                  onClick={async () => {
                    try {
                      await api.openFolder(slug);
                      onToast(`📂 已在 Finder 打开 ${summary.render.outRelPath || slug}`);
                    } catch (err: any) {
                      onToast(`❌ ${err.message}`);
                    }
                  }}
                >
                  📂 Finder 打开目录
                </button>
                <button
                  className="btn btn-sm"
                  style={{ flex: 1 }}
                  onClick={async () => {
                    try {
                      if (dirty) await handleSaveScript();
                      await api.startCoverRender(slug);
                      onToast(`🖼️ 已触发 3 秒重渲封面：${slug}`);
                      setTimeout(() => { loadEpisode(true); onOverviewDirty(); }, 3800);
                    } catch (err: any) {
                      onToast(`❌ ${err.message}`);
                    }
                  }}
                >
                  🖼️ 3秒重渲封面
                </button>
              </div>
              {summary.render.hasDuplicateOutDirs && (
                <div style={{ fontSize: 11.5, color: 'var(--amber)' }}>
                  ⚠️ 检测到重复输出目录，建议点击左侧「一键整理 out/ 目录」自动合并归位。
                </div>
              )}
            </div>
          </div>

          {/* 右侧：一键发完归档 + 双平台打卡 + 5秒自检 + 一键复制发布文案 */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            <div
              className={`publish-platform-card ${
                summary.primaryPlatform === 'douyin' ? 'is-primary-douyin' : 'is-primary-wechat'
              }`}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <span className={`badge ${summary.primaryPlatform === 'douyin' ? 'badge-douyin' : 'badge-wechat'}`}>
                      {summary.primaryPlatform === 'douyin' ? '📡 主发平台：抖音（开源项目）' : '💬 主发平台：微信视频号（科普）'}
                    </span>
                    <span className="ep-slug">📁 {summary.render.outRelPath || `out/${slug}`}</span>
                  </div>
                  <div style={{ fontSize: 12, color: 'var(--muted)', marginTop: 4 }}>
                    手工上传完平台后，点右侧按钮自动标记已发布并将文件夹移入 out/已发布/{slug}-已发布
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  {(summary.render.outBucket || 'pending') === 'pending' ? (
                    <button
                      className={`btn btn-sm ${summary.primaryPlatform === 'douyin' ? 'btn-douyin' : 'btn-wechat'}`}
                      onClick={async () => {
                        try {
                          const res = await api.markPublished(slug, {
                            platform: summary.primaryPlatform,
                            moveDir: true,
                          });
                          await loadEpisode(true);
                          onOverviewDirty();
                          onToast(res.movedTo ? `✅ 已标记发布并归档至 ${res.movedTo}` : '✅ 已标记发布');
                        } catch (err: any) {
                          onToast(`❌ ${err.message}`);
                        }
                      }}
                    >
                      ✅ 标记已发并归档目录
                    </button>
                  ) : (
                    <button
                      className="btn btn-sm"
                      onClick={async () => {
                        try {
                          const res = await api.unpublish(slug);
                          await loadEpisode(true);
                          onOverviewDirty();
                          onToast(res.movedTo ? `↩️ 已移回 ${res.movedTo}` : '↩️ 已移回待发');
                        } catch (err: any) {
                          onToast(`❌ ${err.message}`);
                        }
                      }}
                    >
                      ↩️ 撤销归档并移回待发
                    </button>
                  )}
                </div>
              </div>
            </div>

            {/* 双平台发布打卡 */}
            <div className="card">
              <h3 style={{ margin: '0 0 12px', fontSize: 15.5 }}>📱 双平台发布状态打卡</h3>
              <div className="form-grid-2">
                {(
                  [
                    ['douyin', '抖音 (Douyin)'],
                    ['wechat', '微信视频号 (WeChat Channels)'],
                  ] as const
                ).map(([plat, label]) => {
                  const p = metaDraft.platforms[plat];
                  return (
                    <div className="card-subtle" key={plat} style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                        <strong>{label}</strong>
                        <button
                          className={`btn btn-sm ${p.published ? 'btn-green' : ''}`}
                          onClick={() => {
                            const nextPub = !p.published;
                            const today = new Date().toISOString().slice(0, 10);
                            handleSaveMeta({
                              ...metaDraft,
                              platforms: {
                                ...metaDraft.platforms,
                                [plat]: {
                                  ...p,
                                  published: nextPub,
                                  publishedAt: nextPub ? p.publishedAt || today : '',
                                },
                              },
                            });
                          }}
                        >
                          {p.published ? '✅ 已发布' : '标记为已发布'}
                        </button>
                      </div>
                      <div className="form-grid-2">
                        <input
                          type="date"
                          className="input"
                          style={{ padding: '5px 8px', fontSize: 12 }}
                          value={p.publishedAt || ''}
                          onChange={(e) =>
                            handleSaveMeta(
                              {
                                ...metaDraft,
                                platforms: {
                                  ...metaDraft.platforms,
                                  [plat]: { ...p, publishedAt: e.target.value },
                                },
                              },
                              true
                            )
                          }
                        />
                        <input
                          className="input"
                          style={{ padding: '5px 8px', fontSize: 12 }}
                          placeholder="作品链接（可选）"
                          value={p.url || ''}
                          onChange={(e) =>
                            setMetaDraft({
                              ...metaDraft,
                              platforms: {
                                ...metaDraft.platforms,
                                [plat]: { ...p, url: e.target.value },
                              },
                            })
                          }
                          onBlur={() => handleSaveMeta(metaDraft, true)}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* 发布前 5 秒自检清单 */}
            <div className="card">
              <h3 style={{ margin: '0 0 10px', fontSize: 15.5 }}>✅ 发布前 5 秒红线自检</h3>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 8 }}>
                {(
                  [
                    ['titleChecked', '标题无错字、无空标题'],
                    ['shortTitleChecked', `视频号短标题 6~16 字（当前 ${shortTitleLen} 字）`],
                    ['tagsClean', '无英文 slug / 无 #作品由ai生成 标签'],
                    ['aiDeclareChecked', '如需 AI 声明，仅在平台「自主声明」勾选'],
                    ['pinCommentReady', '发布后 1 分钟内发置顶首评'],
                  ] as const
                ).map(([key, text]) => (
                  <label
                    key={key}
                    className="card-subtle"
                    style={{ display: 'flex', alignItems: 'center', gap: 8, cursor: 'pointer', fontSize: 12.5 }}
                  >
                    <input
                      type="checkbox"
                      checked={!!metaDraft.checklist[key]}
                      onChange={(e) =>
                        handleSaveMeta(
                          {
                            ...metaDraft,
                            checklist: { ...metaDraft.checklist, [key]: e.target.checked },
                          },
                          true
                        )
                      }
                    />
                    <span>{text}</span>
                  </label>
                ))}
              </div>
            </div>

            {/* 一键复制核心字段 */}
            <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <h3 style={{ margin: 0, fontSize: 15.5 }}>📋 双平台一键复制台</h3>
                <button className="btn btn-sm" disabled={rebuildingPub} onClick={handleRebuildPublishInfo}>
                  {rebuildingPub ? '生成中...' : '🔄 0.1秒重建发布文案'}
                </button>
              </div>

              <div className="copy-row">
                <div>
                  <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>抖音主标题</div>
                  <div style={{ fontWeight: 600 }}>{draft.title || '(未填)'}</div>
                </div>
                <button className="btn btn-sm" onClick={() => copyText(draft.title || '', '抖音主标题')}>
                  复制
                </button>
              </div>

              <div className="copy-row">
                <div>
                  <div style={{ fontSize: 11.5, color: shortTitleOk ? 'var(--green)' : 'var(--red)' }}>
                    微信视频号短标题（{shortTitleLen} 字 · 要求 6~16 字）
                  </div>
                  <div style={{ fontWeight: 600 }}>{draft.shortTitle || '(未填，请在脚本页补充)'}</div>
                </div>
                <button
                  className="btn btn-sm"
                  disabled={!draft.shortTitle}
                  onClick={() => copyText(draft.shortTitle || '', '视频号短标题')}
                >
                  复制
                </button>
              </div>

              <div className="copy-row">
                <div>
                  <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>精准话题标签</div>
                  <div style={{ color: 'var(--accent)', fontWeight: 600 }}>{tagsHashtagString || '(未设置)'}</div>
                </div>
                <button
                  className="btn btn-sm"
                  disabled={!tagsHashtagString}
                  onClick={() => copyText(tagsHashtagString, '话题标签')}
                >
                  复制
                </button>
              </div>

              <div className="copy-row">
                <div>
                  <div style={{ fontSize: 11.5, color: 'var(--muted)' }}>置顶首评话术（发布后 1 分钟内发）</div>
                  <div>{draft.pinQuestion || '(未设置)'}</div>
                </div>
                <button
                  className="btn btn-sm"
                  disabled={!draft.pinQuestion}
                  onClick={() => copyText(draft.pinQuestion || '', '置顶首评')}
                >
                  复制
                </button>
              </div>

              {detail.publishInfoText && (
                <div className="field" style={{ marginTop: 4 }}>
                  <div className="field-label">
                    <span>完整发布文案（douyin_publish_info.txt）</span>
                    <button
                      className="btn btn-sm"
                      onClick={() => copyText(detail.publishInfoText, '完整发布文案')}
                    >
                      复制全文
                    </button>
                  </div>
                  <textarea
                    className="textarea textarea-mono"
                    readOnly
                    style={{ minHeight: 200 }}
                    value={detail.publishInfoText}
                  />
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* ================= TAB 4: 数据复盘 ================= */}
      {tab === 'metrics' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="form-grid-2">
            {(
              [
                ['douyin', '🎵 抖音实测数据'],
                ['wechat', '💚 微信视频号实测数据'],
              ] as const
            ).map(([plat, title]) => {
              const m = metaDraft.metrics[plat];
              const setField = (k: keyof typeof m, raw: string) => {
                const valNum = raw.trim() === '' ? null : Number(raw);
                setMetaDraft({
                  ...metaDraft,
                  metrics: {
                    ...metaDraft.metrics,
                    [plat]: { ...m, [k]: Number.isNaN(valNum) ? null : valNum },
                  },
                });
              };
              return (
                <div className="card" key={plat} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  <h3 style={{ margin: 0, fontSize: 15.5 }}>{title}</h3>
                  <div className="form-grid-2">
                    <label className="field">
                      <span className="field-label">播放量</span>
                      <input
                        type="number"
                        className="input"
                        placeholder="如 15800"
                        value={m.views ?? ''}
                        onChange={(e) => setField('views', e.target.value)}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">完播率 (%)</span>
                      <input
                        type="number"
                        step="0.1"
                        className="input"
                        placeholder="如 34.5"
                        value={m.completionRate ?? ''}
                        onChange={(e) => setField('completionRate', e.target.value)}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">5s 完播率 (%)</span>
                      <input
                        type="number"
                        step="0.1"
                        className="input"
                        placeholder="目标 45~52"
                        value={m.fiveSecRate ?? ''}
                        onChange={(e) => setField('fiveSecRate', e.target.value)}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">2s 跳出率 (%)</span>
                      <input
                        type="number"
                        step="0.1"
                        className="input"
                        placeholder="红线 ≤30"
                        value={m.twoSecBounce ?? ''}
                        onChange={(e) => setField('twoSecBounce', e.target.value)}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">点赞数</span>
                      <input
                        type="number"
                        className="input"
                        value={m.likes ?? ''}
                        onChange={(e) => setField('likes', e.target.value)}
                      />
                    </label>
                    <label className="field">
                      <span className="field-label">转发数</span>
                      <input
                        type="number"
                        className="input"
                        value={m.shares ?? ''}
                        onChange={(e) => setField('shares', e.target.value)}
                      />
                    </label>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <label className="field">
              <span className="field-label">本期复盘笔记（为什么爆了 / 哪里掉了完播 / 下期如何改）</span>
              <textarea
                className="textarea"
                style={{ minHeight: 110 }}
                placeholder="例如：前 3 秒太空沸腾镜头拉高了 5s 完播率，片尾 4 秒反问让评论率提升..."
                value={metaDraft.notes || ''}
                onChange={(e) => setMetaDraft({ ...metaDraft, notes: e.target.value })}
              />
            </label>
            <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
              <button className="btn btn-primary" onClick={() => handleSaveMeta(metaDraft)}>
                💾 保存复盘数据
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
