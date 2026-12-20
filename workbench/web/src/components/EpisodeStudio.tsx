import React, { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { SceneCard } from './studio/SceneCard';
import { api } from '../api';
import {
  IconArrowLeft,
  IconCheck,
  IconFilm,
  IconFolder,
  IconImage,
  IconPlay,
  IconRotateCcw,
  IconSave,
  IconUploadCheck,
} from './Icons';

const MediaTab = lazy(() => import('./studio/MediaTab').then((m) => ({ default: m.MediaTab })));
const PublishTab = lazy(() => import('./studio/PublishTab').then((m) => ({ default: m.PublishTab })));
const MetricsTab = lazy(() => import('./studio/MetricsTab').then((m) => ({ default: m.MetricsTab })));
import type {
  BgmTrack,
  EpisodeDetailResponse,
  EpisodeMeta,
  SceneTypeInfo,
  TaskRecord,
  ThemeInfo,
  ValidationResult,
  ViralScoreReport,
  VoiceInfo,
} from '../types';
import { CLEAN_UNSAVED_GUARD, type UnsavedGuardState } from './UnsavedChangesModal';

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
  onStartCoverRender: (slug: string) => void;
  onStartSwapBgm: (slug: string, bgm: string, volume: number) => void;
  onFetchGithubAssets: (slug: string, repoUrl: string) => void;
  onStartY2dClip: (payload: { slug: string; start: number; end: number; line1: string; line2: string; tag?: string }) => void;
  onCleanY2dTemp: (slug: string) => void;
  onOpenStudio: (pipeline?: 'remotion' | 'docu') => void;
  onOverviewDirty: () => void;
  onTaskStarted?: (task: TaskRecord) => void;
  onUnsavedChange?: (state: UnsavedGuardState) => void;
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
  onStartCoverRender,
  onStartSwapBgm,
  onFetchGithubAssets,
  onStartY2dClip,
  onCleanY2dTemp,
  onOpenStudio,
  onOverviewDirty,
  onTaskStarted,
  onUnsavedChange,
}) => {
  const [tab, setTab] = useState<StudioTab>(initialTab);
  const [detail, setDetail] = useState<EpisodeDetailResponse | null>(null);
  const [draft, setDraft] = useState<Record<string, any> | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [rawJsonMode, setRawJsonMode] = useState(false);
  const [rawJsonText, setRawJsonText] = useState('');
  const [rawJsonErr, setRawJsonErr] = useState<string | null>(null);


  // Live preflight validation & 6-dimension viral radar
  const [liveVal, setLiveVal] = useState<ValidationResult | null>(null);
  const [liveViral, setLiveViral] = useState<ViralScoreReport | null>(null);
  const [optimizing, setOptimizing] = useState(false);
  const [liveChars, setLiveChars] = useState<number>(0);
  const [liveEstSec, setLiveEstSec] = useState<number>(0);

  // Shared preview / BGM defaults synced from loaded script
  const [swapBgmId, setSwapBgmId] = useState<string>('tech_pulse');
  const [swapBgmVol, setSwapBgmVol] = useState<number>(0.24);
  const [videoAspect, setVideoAspect] = useState<'vertical' | 'landscape'>('vertical');
  const [metaDraft, setMetaDraft] = useState<EpisodeMeta | null>(null);
  const [metaDirty, setMetaDirty] = useState(false);
  const metaDirtyRef = useRef(false);
  const dirtyRef = useRef(false);
  dirtyRef.current = dirty;

  // Tag input
  const [tagInput, setTagInput] = useState('');

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab, slug]);

  const loadEpisode = async (preserveDraft = false) => {
    try {
      const res = await api.getEpisode(slug);
      setDetail(res);
      if (!preserveDraft || !metaDirtyRef.current) {
        setMetaDraft(res.summary.meta);
        setMetaDirty(false);
        metaDirtyRef.current = false;
      }
      if (!preserveDraft || !dirtyRef.current) {
        setDraft(res.script);
        setRawJsonText(JSON.stringify(res.script, null, 2));
        setRawJsonErr(null);
        setRawJsonMode(res.summary.pipeline === 'y2d' || res.summary.pipeline === 'docu');
        if (res.summary.pipeline === 'docu') {
          setVideoAspect('landscape');
        }
        setDirty(false);
        dirtyRef.current = false;
        setLiveVal(res.summary.validation);
        setLiveViral(res.viralScore ?? null);
        setLiveChars(res.summary.totalChars);
        setLiveEstSec(res.summary.estDurationSec);
        const rawBgm = String(res.script.bgm || 'tech_pulse');
        const bgmStem = rawBgm.startsWith('douyin_bgm/')
          ? rawBgm
          : rawBgm.replace(/^bgm\//, '').replace(/\.mp3$/, '');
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
        if (res.viralScore !== undefined) setLiveViral(res.viralScore ?? null);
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

  const handleSaveScript = async (): Promise<boolean> => {
    if (!draft) return false;
    if (rawJsonErr) {
      onToast('JSON 语法有误，请先修正后再保存');
      return false;
    }
    setSaving(true);
    try {
      const res = await api.saveScript(slug, draft);
      setDirty(false);
      dirtyRef.current = false;
      setLiveVal(res.summary.validation);
      setLiveChars(res.summary.totalChars);
      setLiveEstSec(res.summary.estDurationSec);
      setDetail((prev) => (prev ? { ...prev, summary: res.summary, script: res.script } : prev));
      await loadEpisode(true);
      onOverviewDirty();
      onToast('✅ 脚本已原子保存并完成预检');
      return true;
    } catch (err: any) {
      onToast(`❌ 保存失败：${err.message}`);
      return false;
    } finally {
      setSaving(false);
    }
  };

  const handleAutoOptimize = async () => {
    if (!draft || optimizing) return;
    setOptimizing(true);
    try {
      const res = await api.autoOptimizeDraft(slug, draft, false);
      setDraft(res.script);
      setRawJsonText(JSON.stringify(res.script, null, 2));
      setRawJsonErr(null);
      setDirty(true);
      dirtyRef.current = true;
      setLiveVal(res.validation);
      setLiveViral(res.viralScore);
      setLiveChars(res.totalChars);
      setLiveEstSec(res.estDurationSec);
      if (res.changes.length > 0) {
        onToast(`✨ 一键优化完成（${res.changes.length} 项升级，总分 ${res.viralScore.overall} / ${res.viralScore.grade}），确认后点击保存`);
      } else {
        onToast(`✅ 脚本已达标（总分 ${res.viralScore.overall} / ${res.viralScore.grade}），无需自动改动`);
      }
    } catch (err: any) {
      onToast(`❌ 一键优化失败：${err.message}`);
    } finally {
      setOptimizing(false);
    }
  };

  const handleSaveMeta = async (nextMeta: EpisodeMeta, silent = false): Promise<boolean> => {
    setMetaDraft(nextMeta);
    try {
      const res = await api.saveMeta(slug, nextMeta);
      setMetaDraft(res.meta);
      setMetaDirty(false);
      metaDirtyRef.current = false;
      setDetail((prev) =>
        prev ? { ...prev, summary: { ...prev.summary, meta: res.meta } } : prev
      );
      onOverviewDirty();
      if (!silent) onToast('✅ 状态与复盘数据已保存');
      return true;
    } catch (err: any) {
      onToast(`❌ 保存状态失败：${err.message}`);
      return false;
    }
  };

  const saveAllRef = useRef<() => Promise<boolean>>(async () => true);
  saveAllRef.current = async (): Promise<boolean> => {
    if (dirtyRef.current) {
      const ok = await handleSaveScript();
      if (!ok) return false;
    }
    if (metaDirtyRef.current && metaDraft) {
      const ok = await handleSaveMeta(metaDraft);
      if (!ok) return false;
    }
    return true;
  };

  useEffect(() => {
    onUnsavedChange?.({
      dirty: dirty || metaDirty,
      label: draft?.title ? `视频《${draft.title}》` : `视频 ${slug}`,
      save: () => saveAllRef.current(),
    });
  }, [dirty, metaDirty, draft?.title, slug, onUnsavedChange]);

  useEffect(() => {
    return () => {
      onUnsavedChange?.(CLEAN_UNSAVED_GUARD);
    };
  }, [onUnsavedChange]);

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      onToast(`📋 已复制：${label}`);
    } catch {
      onToast('复制失败，请手动选中复制');
    }
  };

  const handleRebuildPublishInfo = async () => {
    try {
      if (dirty && draft) {
        await api.saveScript(slug, draft);
        setDirty(false);
      }
      const res = await api.rebuildPublishInfo(slug);
      setDetail((prev) =>
        prev
          ? {
              ...prev,
              publishInfoText: res.publishInfoText,
              wechatPublishInfoText: res.wechatPublishInfoText ?? prev.wechatPublishInfoText,
              publishCopy: res.publishCopy ?? prev.publishCopy,
            }
          : prev
      );
      onToast('✅ 已重新生成双平台发布文案');
    } catch (err: any) {
      onToast(`❌ 生成失败：${err.message}`);
    }
  };

  const scenes: any[] = useMemo(() => (Array.isArray(draft?.scenes) ? draft!.scenes : []), [draft]);
  const extraCovers = useMemo(() => detail?.summary.render.extraCovers || [], [detail?.summary.render.extraCovers]);

  const saveShortcutRef = useRef<() => void>(() => {});
  saveShortcutRef.current = () => {
    if (dirty && !saving) handleSaveScript();
  };
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
        e.preventDefault();
        saveShortcutRef.current();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const handlePatchScene = useCallback((idx: number, patch: Record<string, any>) => {
    setDraft((prev) => {
      if (!prev || !Array.isArray(prev.scenes)) return prev;
      const arr = [...prev.scenes];
      arr[idx] = { ...arr[idx], ...patch };
      const next = { ...prev, scenes: arr };
      setRawJsonText(JSON.stringify(next, null, 2));
      return next;
    });
    setDirty(true);
    dirtyRef.current = true;
  }, []);

  const handleMoveScene = useCallback((idx: number, dir: -1 | 1) => {
    setDraft((prev) => {
      if (!prev || !Array.isArray(prev.scenes)) return prev;
      const target = idx + dir;
      if (target < 0 || target >= prev.scenes.length) return prev;
      const nextScenes = [...prev.scenes];
      const [item] = nextScenes.splice(idx, 1);
      nextScenes.splice(target, 0, item);
      const next = { ...prev, scenes: nextScenes };
      setRawJsonText(JSON.stringify(next, null, 2));
      return next;
    });
    setDirty(true);
    dirtyRef.current = true;
  }, []);

  const handleDeleteScene = useCallback((idx: number) => {
    let blocked = false;
    setDraft((prev) => {
      if (!prev || !Array.isArray(prev.scenes)) return prev;
      if (prev.scenes.length <= 1) { blocked = true; return prev; }
      const next = { ...prev, scenes: prev.scenes.filter((_: any, i: number) => i !== idx) };
      setRawJsonText(JSON.stringify(next, null, 2));
      return next;
    });
    if (blocked) {
      onToast('至少保留 1 个分镜');
    } else {
      setDirty(true);
      dirtyRef.current = true;
    }
  }, [onToast]);

  if (!detail || !draft || !metaDraft) {
    return (
      <div className="card p-40 text-center text-muted">
        正在加载剧集 {slug} ...
      </div>
    );
  }

  const { summary } = detail;
  const isY2d = summary.pipeline === 'y2d';
  const isDocu = summary.pipeline === 'docu';
  const val = liveVal || summary.validation;
  const copyData = detail.publishCopy;
  const effectiveDouyinTitle = copyData?.douyinTitle || String(draft.title || '');
  const effectiveShortTitle = copyData?.wechatShortTitle || String(draft.shortTitle || '');
  const effectiveTagsLine =
    copyData?.tagsLine ||
    (draft.tags || []).map((t: string) => `#${String(t).replace(/^#/, '')} `).join('');
  const effectivePinQuestion = copyData?.pinQuestion || String(draft.pinQuestion || '');
  const shortTitleLen = effectiveShortTitle.trim().length;
  const shortTitleOk = shortTitleLen >= 6 && shortTitleLen <= 16;
  const isShortFormat = (draft.contentFormat || 'short') !== 'deep';
  const hasVerticalVideo = Boolean(summary.render.finalUrl);
  const hasLandscapeVideo = Boolean(summary.render.landscapeFinalUrl);
  const effectiveVideoAspect: 'vertical' | 'landscape' =
    videoAspect === 'landscape' && hasLandscapeVideo
      ? 'landscape'
      : hasVerticalVideo
        ? 'vertical'
        : hasLandscapeVideo
          ? 'landscape'
          : 'vertical';
  const activeVideoUrl =
    effectiveVideoAspect === 'landscape' ? summary.render.landscapeFinalUrl : summary.render.finalUrl;
  const activeVideoSizeMb =
    effectiveVideoAspect === 'landscape' ? (summary.render.landscapeSizeMb ?? 0) : summary.render.finalSizeMb;


  const addScene = (type = 'diagram') => {
    const n = scenes.length + 1;
    const newScene = {
      id: `scene-${n}-${type}`,
      type,
      narration: '',
      visual:
        type === 'video'
          ? {
              kicker: '实机演示',
              video: {
                src: `episodes/${slug}/clips/clip${n}.mp4`,
                fallbackImages: [],
                motion: 'cinematic',
                placeholderPrompt: '方案A：官方演示 MP4；方案B：fallbackImages[] 官方截图',
                layout: 'fullscreen',
                muted: true,
              },
            }
          : type === 'diagram'
          ? {
              kicker: '架构对比',
              diagram: {
                stageTag: '新旧方案对比',
                lanes: [
                  { label: '传统方案', nodes: ['步骤一', '步骤二'], tone: 'muted' },
                  { label: '新方案', nodes: ['一步到位', '本地免费'], tone: 'accent' },
                ],
              },
            }
          : type === 'collage'
          ? {
              kicker: '杂志实证',
              collage: {
                masthead: 'AI TRENDS REPORT',
                headline: '核心实证标题',
                items: [{ text: '关键事实 1' }, { text: '关键事实 2' }],
                stamp: '实测有效',
              },
            }
          : type === 'outro'
          ? { kicker: '互动提问', question: '', cta: '关注 AI风向标 · 每天扒 1 个免费开源神器' }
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
      <div className="page-header mb-14">
        <div className="flex items-start gap-12">
          <button className="btn btn-sm btn-ghost" onClick={onBack}>
            <IconArrowLeft size={14} />
            返回看板
          </button>
          <div>
            <div className="flex items-center gap-8 flex-wrap">
              <h1 className="page-title text-lg">
                {draft.title || slug}
              </h1>
              <span className="ep-slug">{slug}</span>
              {(dirty || metaDirty) && <span className="badge badge-warn">● 有未保存修改</span>}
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
            <IconFolder size={13} />
            打开目录
          </button>
          <button className="btn btn-sm" onClick={() => onOpenStudio(isDocu ? 'docu' : 'remotion')}>
            <IconFilm size={13} />
            {isDocu ? 'Docu Studio' : 'Studio'}
          </button>
          <button
            className={`btn btn-sm ${dirty ? 'btn-primary' : ''}`}
            disabled={saving || !dirty}
            onClick={handleSaveScript}
          >
            <IconSave size={13} />
            {saving ? '保存中...' : '保存脚本'}
          </button>
          <button
            className="btn btn-sm btn-green"
            onClick={async () => {
              if (dirty) {
                const ok = await handleSaveScript();
                if (!ok) return;
              }
              onStartRender(slug, { forceTts: false });
            }}
          >
            <IconPlay size={13} />
            渲染成片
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
          {isDocu ? '🎞 质检抽帧 & Foley 音效' : '🎞 素材槽位 & 2秒换BGM'}
          {!isDocu && summary.assets.missingClips > 0 && (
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
          <div className="flex-col gap-16">
            <div className="flex justify-between items-center">
              <span className="fw-strong text-md">
                {isY2d
                  ? '海外复刻脚本 (dub_script.json · 16:9 y2d 产线)'
                  : isDocu
                  ? '知识纪录片脚本 (script.json · 16:9 docu 产线)'
                  : '基础配置与发布元数据'}
              </span>
              {!isY2d && !isDocu && (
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
              )}
            </div>

            {isDocu && detail.docuNotes && (
              <div className="card flex-col gap-8">
                <div className="flex justify-between items-center">
                  <span className="fw-strong text-sm">📝 制作笔记 & 考据 (notes.md)</span>
                  <button className="btn btn-sm" onClick={() => copyText(detail.docuNotes || '', 'notes.md')}>复制笔记</button>
                </div>
                <pre className="textarea textarea-mono" style={{ whiteSpace: 'pre-wrap', maxHeight: 280, overflow: 'auto', margin: 0 }}>
                  {detail.docuNotes}
                </pre>
              </div>
            )}

            {rawJsonMode ? (
              <div className="card">
                {rawJsonErr && (
                  <div className="alert-item alert-err mb-10">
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
                <div className="card flex-col gap-12">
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

                  <div className="form-grid-2">
                    {[0, 1].map((i) => (
                      <label className="field" key={i}>
                        <span className="field-label">
                          <span>封面大字 第{i + 1}行（{i === 0 ? '纯白' : '明黄'} · 两行总计 ≤12 字）</span>
                          <span>{String((draft.coverTitle || [])[i] || '').length} 字</span>
                        </span>
                        <input
                          className="input"
                          value={(draft.coverTitle || [])[i] || ''}
                          onChange={(e) => {
                            const arr = [((draft.coverTitle || [])[0] || ''), ((draft.coverTitle || [])[1] || '')];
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
                        <option value="tutorial">tutorial · 16:9 保姆级教程</option>
                      </select>
                    </label>
                    <label className="field">
                      <span className="field-label">内容赛道 (contentTrack)</span>
                      <select
                        className="select"
                        value={draft.contentTrack || 'ai_tools'}
                        onChange={(e) => updateDraft((p) => ({ ...p, contentTrack: e.target.value }))}
                      >
                        <option value="ai_tools">ai_tools · 开源神器 → 抖音</option>
                        <option value="extreme_science">extreme_science · 硬核科普 → 视频号</option>
                        <option value="ai_frontier">ai_frontier · AI前沿 → 双平台</option>
                        <option value="history_deep">history_deep · 硬核历史 → 视频号</option>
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
                      <span className="field-label">
                        <span>背景音乐 (bgm)</span>
                        {(() => {
                          const raw = String(draft.bgm || 'tech_pulse');
                          const curId = raw.startsWith('douyin_bgm/') ? raw : raw.replace(/^bgm\//, '').replace(/\.mp3$/, '');
                          const hit = bgmCatalog.find((b) => b.id === curId);
                          return hit?.bpm ? <span className="text-xs text-muted">{hit.bpm} BPM</span> : null;
                        })()}
                      </span>
                      <select
                        className="select"
                        value={(() => {
                          const raw = String(draft.bgm || 'tech_pulse');
                          return raw.startsWith('douyin_bgm/') ? raw : raw.replace(/^bgm\//, '').replace(/\.mp3$/, '');
                        })()}
                        onChange={(e) => updateDraft((p) => ({ ...p, bgm: e.target.value }))}
                      >
                        <optgroup label={`内置 BGM (${bgmCatalog.filter((b) => b.source !== 'douyin_bgm').length})`}>
                          {bgmCatalog.filter((b) => b.source !== 'douyin_bgm').map((b) => (
                            <option key={b.id} value={b.id}>
                              {b.label}{b.bpm ? ` (${b.bpm} BPM)` : ''}
                            </option>
                          ))}
                        </optgroup>
                        {bgmCatalog.some((b) => b.source === 'douyin_bgm') && (
                          <optgroup label={`抖音曲库 (${bgmCatalog.filter((b) => b.source === 'douyin_bgm').length})`}>
                            {bgmCatalog.filter((b) => b.source === 'douyin_bgm').map((b) => (
                              <option key={b.id} value={b.id}>
                                {b.label}{b.bpm ? ` (${b.bpm} BPM)` : ''}
                              </option>
                            ))}
                          </optgroup>
                        )}
                      </select>
                    </label>
                    <div className="field">
                      <span className="field-label">
                        <span>BGM 音量 & 节拍卡点</span>
                        <span>{Number(draft.bgmVolume ?? 0.24).toFixed(2)}</span>
                      </span>
                      <div className="flex items-center gap-8">
                        <input
                          type="range"
                          className="flex-1"
                          min={0.08}
                          max={0.45}
                          step={0.02}
                          value={Number(draft.bgmVolume ?? 0.24)}
                          onChange={(e) => updateDraft((p) => ({ ...p, bgmVolume: Number(e.target.value) }))}
                        />
                        <label className="flex items-center gap-4 text-xs" style={{ cursor: 'pointer', whiteSpace: 'nowrap' }} title="渲染时自动将分镜切换微调对齐到 BGM 强拍并启用镜头节拍呼吸">
                          <input
                            type="checkbox"
                            checked={draft.beatSync !== false}
                            onChange={(e) => updateDraft((p) => ({ ...p, beatSync: e.target.checked }))}
                          />
                          <span>🎵 卡点</span>
                        </label>
                      </div>
                    </div>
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
                          <div className="text-xs fw-strong">{th.name}</div>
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
                    <div className="flex flex-wrap gap-6 mb-4">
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
                    <div className="flex gap-8">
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
                <div className="flex justify-between items-center">
                  <span className="fw-strong text-md">分镜时间轴 ({scenes.length} 镜)</span>
                  <div className="flex gap-6 flex-wrap">
                    <button className="btn btn-sm" onClick={() => addScene('video')}>
                      + 视频/运镜
                    </button>
                    <button className="btn btn-sm" onClick={() => addScene('diagram')}>
                      + 架构对比
                    </button>
                    <button className="btn btn-sm" onClick={() => addScene('collage')}>
                      + 杂志拼贴
                    </button>
                    <button className="btn btn-sm" onClick={() => addScene('bignumber')}>
                      + 数据镜
                    </button>
                  </div>
                </div>

                {scenes.map((sc, idx) => (
                  <SceneCard
                    key={sc.id ? `${sc.id}-${idx}` : idx}
                    scene={sc}
                    idx={idx}
                    total={scenes.length}
                    actualSec={detail.sceneTimings[sc.id || `scene-${idx + 1}`]}
                    sceneTypes={sceneTypes}
                    onPatchScene={handlePatchScene}
                    onMove={handleMoveScene}
                    onDelete={handleDeleteScene}
                  />
                ))}
              </>
            )}
          </div>

          {/* 右侧：实时预检与节奏仪表盘 */}
          <div style={{ position: 'sticky', top: 0, display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div className="card">
              <div className="flex justify-between items-center mb-10">
                <span className="fw-strong">节奏与爆款红线仪表盘</span>
                <span className={`badge ${isShortFormat ? 'badge-accent' : 'badge-info'}`}>
                  {isShortFormat ? '短爆款 48~60s' : '深度长片 90~180s'}
                </span>
              </div>
              <div className="form-grid-2 mb-10">
                <div className="card-subtle">
                  <div className="text-xs text-muted">口播总字数</div>
                  <div
                    style={{
                      fontSize: 22,
                      fontWeight: 500,
                      color:
                        isShortFormat && (liveChars < 250 || liveChars > 360)
                          ? 'var(--amber)'
                          : 'var(--green)',
                    }}
                  >
                    {liveChars} 字
                  </div>
                  <div className="text-xs text-faint">
                    {isShortFormat ? '建议 270~340 字' : '深度长片不限'}
                  </div>
                </div>
                <div className="card-subtle">
                  <div className="text-xs text-muted">预估成片时长</div>
                  <div
                    style={{
                      fontSize: 22,
                      fontWeight: 500,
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
                  <div className="text-xs text-faint">
                    {summary.render.actualDurationSec
                      ? `上次实测 ${summary.render.actualDurationSec}s`
                      : '按当前语速估算'}
                  </div>
                </div>
              </div>
            </div>

            {!isY2d && !isDocu && liveViral && (
              <div className="card">
                <div className="flex justify-between items-center mb-10">
                  <div className="flex items-center gap-8">
                    <span className="fw-strong">六维爆款 & 事实核验雷达</span>
                    <span
                      className={`badge ${
                        liveViral.grade === 'S'
                          ? 'badge-ok'
                          : liveViral.grade === 'A'
                          ? 'badge-accent'
                          : liveViral.grade === 'B'
                          ? 'badge-warn'
                          : 'badge-err'
                      }`}
                    >
                      {liveViral.overall} 分 · {liveViral.grade} 级
                    </span>
                  </div>
                  <button
                    type="button"
                    className="btn btn-sm btn-primary"
                    disabled={optimizing}
                    onClick={handleAutoOptimize}
                  >
                    {optimizing ? '优化中...' : '✨ 一键优化'}
                  </button>
                </div>

                <div className="flex-col gap-8 mb-10">
                  {(['hook', 'tension', 'resonance', 'immersion', 'beatSync', 'dataAccuracy'] as const).map((k) => {
                    const dim = liveViral.dimensions[k];
                    const barColor =
                      dim.score >= 82 ? 'var(--green)' : dim.score >= 65 ? 'var(--amber)' : 'var(--red)';
                    return (
                      <div key={k} style={{ display: 'flex', flexDirection: 'column', gap: 3 }}>
                        <div className="flex justify-between items-center text-xs">
                          <span className="fw-strong">{dim.label}</span>
                          <span style={{ color: barColor, fontWeight: 600 }}>{dim.score}</span>
                        </div>
                        <div style={{ height: 6, borderRadius: 999, background: 'rgba(255,255,255,0.08)', overflow: 'hidden' }}>
                          <div style={{ width: `${Math.max(4, Math.min(100, dim.score))}%`, height: '100%', background: barColor, borderRadius: 999, transition: 'width 0.25s ease' }} />
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="card-subtle mb-10" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
                  <span>🔎 数据陈述 {liveViral.factAudit.claims.length} 处 · 信源 {liveViral.factAudit.sourcesCount} 条</span>
                  {liveViral.factAudit.mismatches.length > 0 ? (
                    <span style={{ color: 'var(--red)', fontWeight: 700 }}>
                      ⚠️ 音画数字冲突 {liveViral.factAudit.mismatches.length} 处
                    </span>
                  ) : liveViral.factAudit.placeholders.length > 0 ? (
                    <span style={{ color: 'var(--amber)', fontWeight: 700 }}>
                      ⚠️ 占位符 {liveViral.factAudit.placeholders.length} 处
                    </span>
                  ) : (
                    <span style={{ color: 'var(--green)' }}>✓ 音画数字一致</span>
                  )}
                </div>

                {liveViral.suggestions.length > 0 && (
                  <div className="alert-list">
                    {liveViral.suggestions.slice(0, 3).map((s, idx) => (
                      <div
                        key={idx}
                        className={`alert-item ${s.priority === 'high' ? 'alert-warn' : 'alert-ok'}`}
                        style={{ fontSize: 12 }}
                      >
                        {s.priority === 'high' ? '🔥' : '💡'} {s.text}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="card">
              <div className="flex justify-between items-center mb-10">
                <span className="fw-strong">实时分镜预检（复用 pipeline.py）</span>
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

      {/* ================= TAB 2: Veo 素材 & 2秒换BGM / Docu 质检与 Foley 音效 ================= */}
      {tab === 'media' && (
        isDocu ? (
          <div className="flex-col gap-16">
            <div className="card flex-col gap-12">
              <div className="flex justify-between items-center flex-wrap gap-10">
                <div>
                  <h3 className="card-title m-0">🎬 知识纪录片产线工具（Foley 音效 & 视觉抽帧质检）</h3>
                  <div className="text-sm text-muted mt-4">
                    一键重生成 9 声部 Foley 音效库，或自动对成片抽取 12 帧/拼图做视觉质检。
                  </div>
                </div>
                <div className="flex gap-8 flex-wrap">
                  <button
                    className="btn btn-sm"
                    onClick={async () => {
                      try {
                        const res = await api.startDocuSfx(slug);
                        onTaskStarted?.(res.task);
                        onToast('🔊 已启动 Foley 音效重生成任务');
                      } catch (err: any) {
                        onToast(`❌ ${err.message}`);
                      }
                    }}
                  >
                    🔊 重生成 Foley 音效
                  </button>
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={async () => {
                      try {
                        const res = await api.startDocuReview(slug);
                        onTaskStarted?.(res.task);
                        onToast(`🔍 已启动 ${slug} 视觉质检抽帧`);
                      } catch (err: any) {
                        onToast(`❌ ${err.message}`);
                      }
                    }}
                  >
                    🔍 一键视觉抽帧质检
                  </button>
                </div>
              </div>
            </div>

            <div className="card flex-col gap-12">
              <h3 className="card-title m-0">
                🖼 视觉质检拼图（review-sheet-*.jpg · {(summary.render.reviewSheets || []).length} 张）
              </h3>
              {(summary.render.reviewSheets || []).length > 0 ? (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))', gap: 14 }}>
                  {(summary.render.reviewSheets || []).map((sheet) => (
                    <div key={sheet.name} className="card-subtle flex-col gap-8">
                      <div className="flex justify-between items-center text-xs text-muted">
                        <span>{sheet.name}</span>
                        <a href={sheet.url} target="_blank" rel="noreferrer" className="text-accent">
                          新标签打开大图 ↗
                        </a>
                      </div>
                      <img
                        src={sheet.url}
                        alt={sheet.name}
                        style={{ width: '100%', borderRadius: 8, display: 'block' }}
                      />
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-sm text-muted p-20 text-center">
                  尚未生成质检拼图，点击右上角「一键视觉抽帧质检」即可生成并自动展示。
                </div>
              )}
            </div>
          </div>
        ) : (
          <Suspense fallback={<div className="card p-24 text-muted">加载素材与换 BGM 面板...</div>}>
            <MediaTab
              slug={slug}
              summary={summary}
              bgmCatalog={bgmCatalog}
              initialBgmId={swapBgmId}
              initialBgmVol={swapBgmVol}
              hasVerticalVideo={hasVerticalVideo}
              hasLandscapeVideo={hasLandscapeVideo}
              effectiveVideoAspect={effectiveVideoAspect}
              activeVideoUrl={activeVideoUrl || null}
              onVideoAspectChange={setVideoAspect}
              onFetchGithubAssets={onFetchGithubAssets}
              onStartSwapBgm={onStartSwapBgm}
              onUploadComplete={(res) => {
                setDetail((prev) =>
                  prev ? { ...prev, summary: { ...prev.summary, assets: res.assets }, script: res.script } : prev
                );
                if (!dirty) {
                  setDraft(res.script);
                  setRawJsonText(JSON.stringify(res.script, null, 2));
                }
              }}
              onCopyText={copyText}
              onToast={onToast}
            />
          </Suspense>
        )
      )}

      {/* ================= TAB 3: 成片预览 & 双平台发布台 ================= */}
      {tab === 'publish' && (
        <Suspense fallback={<div className="card p-24 text-muted">加载成片预览与发布台...</div>}>
          <PublishTab
            slug={slug}
            isY2d={isY2d}
            detail={detail}
            draft={draft}
            metaDraft={metaDraft}
            dirty={dirty}
            hasVerticalVideo={hasVerticalVideo}
            hasLandscapeVideo={hasLandscapeVideo}
            effectiveVideoAspect={effectiveVideoAspect}
            activeVideoUrl={activeVideoUrl || null}
            activeVideoSizeMb={activeVideoSizeMb}
            extraCovers={extraCovers}
            effectiveDouyinTitle={effectiveDouyinTitle}
            effectiveShortTitle={effectiveShortTitle}
            effectiveTagsLine={effectiveTagsLine}
            effectivePinQuestion={effectivePinQuestion}
            shortTitleLen={shortTitleLen}
            shortTitleOk={shortTitleOk}
            onVideoAspectChange={setVideoAspect}
            onSaveScript={handleSaveScript}
            onSaveMeta={async (next, silent) => {
              await handleSaveMeta(next, silent);
            }}
            onMetaDraftChange={(next) => {
              setMetaDraft(next);
              setMetaDirty(true);
              metaDirtyRef.current = true;
            }}
            onReloadEpisode={() => loadEpisode(true)}
            onRebuildPublishInfo={handleRebuildPublishInfo}
            onStartRender={onStartRender}
            onStartCoverRender={onStartCoverRender}
            onStartY2dClip={onStartY2dClip}
            onCleanY2dTemp={onCleanY2dTemp}
            onCopyText={copyText}
            onToast={onToast}
            onTaskStarted={onTaskStarted}
          />
        </Suspense>
      )}

      {/* ================= TAB 4: 数据复盘 ================= */}
      {tab === 'metrics' && (
        <Suspense fallback={<div className="card p-24 text-muted">加载复盘面板...</div>}>
          <MetricsTab
          metaDraft={metaDraft}
          onChange={(next) => {
            setMetaDraft(next);
            setMetaDirty(true);
            metaDirtyRef.current = true;
          }}
          onSave={async (next) => {
            await handleSaveMeta(next);
          }}
        />
        </Suspense>
      )}
    </div>
  );
};
