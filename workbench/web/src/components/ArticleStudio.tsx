import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import type { ArticleDetailResponse, ArticleToutiaoMeta, TaskRecord, ToutiaoPublishBundle, ValidationResult } from '../types';
import { CLEAN_UNSAVED_GUARD, UnsavedChangesModal, type UnsavedGuardState } from './UnsavedChangesModal';

export type ArticleStudioTab = 'edit' | 'assets' | 'preview' | 'publish' | 'toutiao';

interface Props {
  slug: string;
  initialTab?: ArticleStudioTab;
  refreshSignal: number;
  onBack: () => void;
  onToast: (msg: string) => void;
  onOverviewDirty: () => void;
  onTaskStarted: (task: TaskRecord) => void;
  onOpenEpisode: (slug: string) => void;
  onUnsavedChange?: (state: UnsavedGuardState) => void;
}

const DEFAULT_TT_FORM: ArticleToutiaoMeta = {
  enabled: false,
  status: 'draft',
  contentType: 'article',
  claimOriginal: true,
  claimExclusive: false,
  publishedAtBjt: '',
  exclusiveLockUntilBjt: '',
  activityName: '',
  seriesTag: '',
  aiDisclosed: true,
  boostPackUsed: 0,
  notes: '',
};

export const ArticleStudio: React.FC<Props> = ({
  slug,
  initialTab = 'edit',
  refreshSignal,
  onBack,
  onToast,
  onOverviewDirty,
  onTaskStarted,
  onOpenEpisode,
  onUnsavedChange,
}) => {
  const [tab, setTab] = useState<ArticleStudioTab>(initialTab);
  const [detail, setDetail] = useState<ArticleDetailResponse | null>(null);
  const [articleJson, setArticleJson] = useState<Record<string, any>>({});
  const [markdown, setMarkdown] = useState('');
  const [sources, setSources] = useState('');
  const [formattedHtml, setFormattedHtml] = useState('');
  const [liveValidation, setLiveValidation] = useState<ValidationResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [confirmArchive, setConfirmArchive] = useState(false);
  const [archiveGuardOpen, setArchiveGuardOpen] = useState(false);
  const [archiving, setArchiving] = useState(false);
  const [schedInput, setSchedInput] = useState('');
  const [ttBundle, setTtBundle] = useState<ToutiaoPublishBundle | null>(null);
  const [ttExporting, setTtExporting] = useState(false);
  const [ttForm, setTtForm] = useState<ArticleToutiaoMeta>(DEFAULT_TT_FORM);
  const [savedSnap, setSavedSnap] = useState({
    articleJsonStr: '{}',
    markdown: '',
    sources: '',
    metricsStr: '{}',
    ttFormStr: JSON.stringify(DEFAULT_TT_FORM),
  });
  const hasUnsavedRef = useRef(false);

  const loadDetail = useCallback(async (preserveDraft = false) => {
    if (!preserveDraft) setLoading(true);
    try {
      const res = await api.getArticle(slug);
      const nextArticle = res.article || {};
      const nextMarkdown = res.markdown || '';
      const nextSources = res.sources || '';
      const nextTt = res.summary.meta.toutiao || DEFAULT_TT_FORM;
      setDetail((prev) => {
        if (preserveDraft && hasUnsavedRef.current && prev) {
          return { ...res, summary: { ...res.summary, meta: prev.summary.meta } };
        }
        return res;
      });
      setFormattedHtml(res.formattedHtml || '');
      setLiveValidation(res.summary.validation);
      if (!preserveDraft || !hasUnsavedRef.current) {
        setArticleJson(nextArticle);
        setMarkdown(nextMarkdown);
        setSources(nextSources);
        setSchedInput(res.summary.meta.scheduledAtBjt || '');
        setTtForm(nextTt);
        setSavedSnap({
          articleJsonStr: JSON.stringify(nextArticle),
          markdown: nextMarkdown,
          sources: nextSources,
          metricsStr: JSON.stringify(res.summary.meta.metrics || {}),
          ttFormStr: JSON.stringify(nextTt),
        });
      }
      api.getToutiaoBundle(slug).then((ttRes) => {
        if (ttRes.bundle) setTtBundle(ttRes.bundle);
        if (ttRes.toutiao && (!preserveDraft || !hasUnsavedRef.current)) {
          setTtForm(ttRes.toutiao);
          setSavedSnap((prev) => ({ ...prev, ttFormStr: JSON.stringify(ttRes.toutiao) }));
        }
      }).catch(() => {});
    } catch (err: any) {
      onToast(`❌ 加载文章失败：${err.message}`);
    } finally {
      setLoading(false);
    }
  }, [slug, onToast]);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab, slug]);

  useEffect(() => {
    loadDetail(false);
  }, [loadDetail]);

  useEffect(() => {
    if (refreshSignal > 0) {
      loadDetail(true);
    }
  }, [refreshSignal, loadDetail]);

  const contentDirty = useMemo(
    () =>
      JSON.stringify(articleJson) !== savedSnap.articleJsonStr
      || markdown !== savedSnap.markdown
      || sources !== savedSnap.sources,
    [articleJson, markdown, sources, savedSnap]
  );
  const metricsDirty = useMemo(
    () => Boolean(detail && JSON.stringify(detail.summary.meta.metrics || {}) !== savedSnap.metricsStr),
    [detail, savedSnap.metricsStr]
  );
  const ttDirty = useMemo(
    () => JSON.stringify(ttForm) !== savedSnap.ttFormStr,
    [ttForm, savedSnap.ttFormStr]
  );
  const hasUnsaved = !loading && Boolean(detail) && (contentDirty || metricsDirty || ttDirty);
  hasUnsavedRef.current = hasUnsaved;

  const handleSave = async (): Promise<boolean> => {
    try {
      const res = await api.saveArticle(slug, {
        article: articleJson,
        markdown,
        sources,
      });
      setFormattedHtml(res.formattedHtml);
      setLiveValidation(res.summary.validation);
      setDetail((prev) => {
        if (!prev) return prev;
        const nextSummary = metricsDirty
          ? { ...res.summary, meta: { ...res.summary.meta, metrics: prev.summary.meta.metrics } }
          : res.summary;
        return { ...prev, summary: nextSummary, article: res.article };
      });
      setSavedSnap((prev) => ({
        ...prev,
        articleJsonStr: JSON.stringify(articleJson),
        markdown,
        sources,
      }));
      onOverviewDirty();
      onToast('✅ 已保存 article.json 与正文 Markdown');
      return true;
    } catch (err: any) {
      onToast(`❌ 保存失败：${err.message}`);
      return false;
    }
  };

  const updateMetaPatch = async (patch: Record<string, any>): Promise<boolean> => {
    try {
      const res = await api.saveArticleMeta(slug, patch);
      const savedMetrics = 'metrics' in patch;
      const savedToutiao = 'toutiao' in patch;
      setDetail((prev) => {
        if (!prev) return prev;
        const mergedMeta = !savedMetrics && metricsDirty
          ? { ...res.meta, metrics: prev.summary.meta.metrics }
          : res.meta;
        return { ...prev, summary: { ...prev.summary, meta: mergedMeta } };
      });
      if ((savedToutiao || !ttDirty) && res.meta.toutiao) {
        setTtForm(res.meta.toutiao);
      }
      setSavedSnap((prev) => ({
        ...prev,
        metricsStr: savedMetrics || !metricsDirty ? JSON.stringify(res.meta.metrics || {}) : prev.metricsStr,
        ttFormStr: savedToutiao || !ttDirty ? JSON.stringify(res.meta.toutiao || ttForm) : prev.ttFormStr,
      }));
      onOverviewDirty();
      onToast('✅ 已保存发布状态与复盘指标');
      return true;
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
      return false;
    }
  };

  const handleSaveAll = async (opts?: { forceContent?: boolean }): Promise<boolean> => {
    setSaving(true);
    try {
      if (contentDirty || opts?.forceContent) {
        const ok = await handleSave();
        if (!ok) return false;
      }
      if ((metricsDirty || ttDirty) && detail) {
        const patch: Record<string, any> = {};
        if (metricsDirty) patch.metrics = detail.summary.meta.metrics;
        if (ttDirty) patch.toutiao = { ...ttForm, enabled: true };
        const ok = await updateMetaPatch(patch);
        if (!ok) return false;
      }
      return true;
    } finally {
      setSaving(false);
    }
  };

  const saveAllRef = useRef<() => Promise<boolean>>(async () => true);
  saveAllRef.current = () => handleSaveAll();

  const saveShortcutRef = useRef<() => void>(() => {});
  saveShortcutRef.current = () => {
    if (!saving) handleSaveAll({ forceContent: !hasUnsaved });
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

  const handleValidateDraft = async () => {
    try {
      const res = await api.validateArticleDraft(slug, { article: articleJson, markdown });
      setLiveValidation(res.validation);
      onToast(
        res.validation.status === 'ok'
          ? '✅ 红线质检全部通过'
          : `⚠️ 质检完成：${res.validation.errors.length} 错误，${res.validation.warnings.length} 提醒`
      );
    } catch (err: any) {
      onToast(`❌ 质检失败：${err.message}`);
    }
  };

  const handleUploadImage = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const res = await api.uploadArticleImage(slug, file);
      setDetail((prev) => (prev ? { ...prev, summary: res.summary } : prev));
      onOverviewDirty();
      onToast(`✅ 已上传配图：${res.relPath}`);
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleBuild = async (alsoCover = false) => {
    const ok = await saveAllRef.current();
    if (!ok) return;
    try {
      const res = await api.buildArticle(slug, alsoCover);
      onTaskStarted(res.task);
      onToast('⚡ 已启动公众号 HTML 构建');
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    }
  };

  const handleRenderCover = async () => {
    const ok = await saveAllRef.current();
    if (!ok) return;
    try {
      const res = await api.renderArticleCover(slug);
      onTaskStarted(res.task);
      onToast('🖼️ 正在合成 2.35:1 + 1:1 安全区双封面');
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    }
  };

  const handlePush = async (dryRun = false) => {
    const ok = await saveAllRef.current();
    if (!ok) return;
    try {
      const valRes = await api.validateArticleDraft(slug, { article: articleJson, markdown });
      setLiveValidation(valRes.validation);
      if (!dryRun && valRes.validation.status === 'error') {
        onToast(`❌ 发布前质检未通过（${valRes.validation.errors.length} 项阻断错误），请先修复后再推送`);
        return;
      }
      const res = await api.pushArticleDraft(slug, { dryRun });
      onTaskStarted(res.task);
      onToast(dryRun ? '🧪 正在预演推送检查' : '🚀 正在推送至微信公众号草稿箱');
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    }
  };

  const handleDeriveEpisode = async () => {
    const ok = await saveAllRef.current();
    if (!ok) return;
    try {
      const res = await api.deriveEpisodeFromArticle(slug);
      onTaskStarted(res.task);
      onToast('🎬 正在从本文一键派生同源短视频脚手架');
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    }
  };

  useEffect(() => {
    onUnsavedChange?.({
      dirty: hasUnsaved,
      label: articleJson.title ? `公众号文章《${articleJson.title}》` : `公众号文章 ${slug}`,
      save: () => saveAllRef.current(),
    });
  }, [hasUnsaved, articleJson.title, slug, onUnsavedChange]);

  useEffect(() => {
    return () => {
      onUnsavedChange?.(CLEAN_UNSAVED_GUARD);
    };
  }, [onUnsavedChange]);

  const executeArchive = async (allowDiscard = false) => {
    if (!allowDiscard && hasUnsavedRef.current) {
      setConfirmArchive(false);
      setArchiveGuardOpen(true);
      return;
    }
    setArchiving(true);
    try {
      const res = await api.saveArticleMeta(slug, { status: 'archived' });
      setDetail((prev) =>
        prev ? { ...prev, summary: { ...prev.summary, meta: res.meta } } : prev
      );
      setConfirmArchive(false);
      setArchiveGuardOpen(false);
      onUnsavedChange?.(CLEAN_UNSAVED_GUARD);
      onOverviewDirty();
      onToast('📦 已归档文章，已从待发队列和排期中移出');
      onBack();
    } catch (err: any) {
      onToast(`❌ 归档失败：${err.message}`);
    } finally {
      setArchiving(false);
    }
  };

  const handleRequestArchive = () => {
    if (hasUnsaved) {
      setConfirmArchive(false);
      setArchiveGuardOpen(true);
      return;
    }
    setConfirmArchive(true);
  };

  const handleSaveAndArchive = async () => {
    const ok = await saveAllRef.current();
    if (!ok) return;
    await executeArchive(true);
  };

  const handleRestore = async () => {
    setArchiving(true);
    try {
      const res = await api.saveArticleMeta(slug, { status: 'draft' });
      setDetail((prev) =>
        prev ? { ...prev, summary: { ...prev.summary, meta: res.meta } } : prev
      );
      onOverviewDirty();
      onToast('↩️ 已恢复至公众号待发队列');
    } catch (err: any) {
      onToast(`❌ 恢复失败：${err.message}`);
    } finally {
      setArchiving(false);
    }
  };

  const handleExportToutiao = async () => {
    const ok = await saveAllRef.current();
    if (!ok) return;
    setTtExporting(true);
    try {
      const res = await api.exportToutiaoBundle(slug);
      setTtBundle(res.bundle);
      if (res.meta?.toutiao) setTtForm(res.meta.toutiao);
      if (res.summary) {
        setDetail((prev) => (prev ? { ...prev, summary: res.summary! } : prev));
      }
      onOverviewDirty();
      onToast('✅ 已生成头条发布包（清洗正文 + 16:9封面 + 每日微头条/笔记草稿）');
    } catch (err: any) {
      onToast(`❌ 导出头条包失败：${err.message}`);
    } finally {
      setTtExporting(false);
    }
  };

  if (loading || !detail) {
    return <div className="card p-48 text-center text-muted">正在加载公众号文章 {slug}...</div>;
  }

  const { summary } = detail;
  const coverCfg = articleJson.cover || {};
  const val = liveValidation || summary.validation;
  const titleLen = String(articleJson.title || '').length;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="flex items-center gap-8 mb-6">
            <button className="btn btn-sm" onClick={onBack}>
              ← 返回公众号队列
            </button>
            <span className="font-mono text-xs text-muted">articles/{slug}/</span>
            {hasUnsaved && <span className="badge badge-warn">● 有未保存修改</span>}
            {summary.meta.status === 'archived' && (
              <span className="badge badge-neutral">已归档</span>
            )}
            {summary.linkedEpisode && (
              <button
                className="btn btn-sm"
                onClick={() => onOpenEpisode(summary.linkedEpisode)}
              >
                🎬 打开同源视频 ({summary.linkedEpisode})
              </button>
            )}
          </div>
          <h1 className="page-title">{articleJson.title || slug}</h1>
        </div>
        <div className="header-actions">
          <button className="btn btn-sm" onClick={() => api.openArticleFolder(slug)}>
            📂 打开目录
          </button>
          <button className="btn btn-sm" onClick={handleValidateDraft}>
            🔍 实时质检
          </button>
          <button className="btn btn-sm" onClick={() => handleBuild(false)}>
            ⚙️ 构建 HTML
          </button>
          {summary.meta.status === 'archived' ? (
            <button className="btn btn-sm" onClick={handleRestore} disabled={archiving}>
              {archiving ? '恢复中...' : '↩️ 恢复草稿'}
            </button>
          ) : confirmArchive ? (
            <div className="confirm-inline">
              <button className="btn btn-sm btn-danger-solid" onClick={() => executeArchive(false)} disabled={archiving}>
                {archiving ? '归档中...' : '确认归档'}
              </button>
              <button className="btn btn-sm btn-ghost" onClick={() => setConfirmArchive(false)} disabled={archiving}>
                取消
              </button>
            </div>
          ) : (
            <button
              className="btn btn-sm btn-ghost-danger"
              onClick={handleRequestArchive}
              title="不发布了，归档移出待发队列并释放排期"
            >
              📦 归档
            </button>
          )}
          <button className="btn btn-primary" onClick={() => handleSaveAll({ forceContent: !hasUnsaved })} disabled={saving}>
            {saving ? '保存中...' : '💾 保存修改'}
          </button>
        </div>
      </div>

      {/* 5 个极简 Tab */}
      <div className="pill-group mb-16">
        <button className={`filter-pill ${tab === 'edit' ? 'active' : ''}`} onClick={() => setTab('edit')}>
          ✍️ 正文与红线
        </button>
        <button className={`filter-pill ${tab === 'assets' ? 'active' : ''}`} onClick={() => setTab('assets')}>
          🖼️ 配图与封面 ({summary.assets.length})
        </button>
        <button className={`filter-pill ${tab === 'preview' ? 'active' : ''}`} onClick={() => setTab('preview')}>
          📱 手机排版预览
        </button>
        <button className={`filter-pill ${tab === 'publish' ? 'active' : ''}`} onClick={() => setTab('publish')}>
          🚀 公众号推送{summary.meta.toutiaoLock?.locked ? ' 🔒' : ''}
        </button>
        <button className={`filter-pill ${tab === 'toutiao' ? 'active' : ''}`} onClick={() => setTab('toutiao')}>
          🗞️ 头条发布包{summary.meta.toutiaoLock?.locked ? ' (72h锁)' : ''}
        </button>
      </div>

      {/* Tab 1: 正文与红线 */}
      {tab === 'edit' && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 320px', gap: 16, alignItems: 'start' }}>
          <div className="flex-col gap-12">
            <div className="card flex-col gap-10">
              <div className="form-grid-2">
                <label className="field">
                  <span className="field-label">
                    文章标题（当前 {titleLen} 字 · 建议 ≤28 字）
                  </span>
                  <input
                    className="input"
                    value={articleJson.title || ''}
                    onChange={(e) => setArticleJson({ ...articleJson, title: e.target.value })}
                  />
                </label>
                <label className="field">
                  <span className="field-label">北京排期（YYYY-MM-DD，单日唯一防撞车）</span>
                  <div className="flex gap-6">
                    <input
                      className="input flex-1"
                      type="date"
                      value={articleJson.scheduleDateBjt || ''}
                      onChange={(e) =>
                        setArticleJson({ ...articleJson, scheduleDateBjt: e.target.value })
                      }
                    />
                    <select
                      className="select"
                      style={{ width: 96 }}
                      value={articleJson.scheduleSlotBjt || '20:30'}
                      onChange={(e) =>
                        setArticleJson({ ...articleJson, scheduleSlotBjt: e.target.value })
                      }
                    >
                      <option value="07:45">07:45</option>
                      <option value="12:00">12:00</option>
                      <option value="20:30">20:30</option>
                    </select>
                  </div>
                </label>
              </div>

              <div className="form-grid-2">
                <div className="flex gap-8">
                  <label className="field flex-1">
                    <span className="field-label">内容轨道（70/30）</span>
                    <select
                      className="select"
                      value={articleJson.track || 'bigtech_capital'}
                      onChange={(e) => setArticleJson({ ...articleJson, track: e.target.value })}
                    >
                      <option value="bigtech_capital">70% 科技商业/算力深度</option>
                      <option value="ai_tools_config">30% AI工具/配置实测</option>
                    </select>
                  </label>
                  <label className="field" style={{ width: 90 }}>
                    <span className="field-label">分级</span>
                    <select
                      className="select"
                      value={articleJson.tier || 'A'}
                      onChange={(e) => setArticleJson({ ...articleJson, tier: e.target.value })}
                    >
                      <option value="A">A 级</option>
                      <option value="B">B 级</option>
                      <option value="C">C 级</option>
                    </select>
                  </label>
                </div>
                <div className="flex gap-8">
                  <label className="field flex-1">
                    <span className="field-label">原生合集标签</span>
                    <input
                      className="input"
                      value={articleJson.collectionTag || ''}
                      onChange={(e) =>
                        setArticleJson({ ...articleJson, collectionTag: e.target.value })
                      }
                    />
                  </label>
                  <label className="field" style={{ width: 120 }}>
                    <span className="field-label">CTA 关键词</span>
                    <input
                      className="input"
                      value={articleJson.ctaKeyword || ''}
                      onChange={(e) =>
                        setArticleJson({ ...articleJson, ctaKeyword: e.target.value })
                      }
                    />
                  </label>
                </div>
              </div>

              <label className="field">
                <span className="field-label">阅读原文 URL（开源仓库 / 官方报告，破 0 跳转）</span>
                <input
                  className="input"
                  placeholder="https://..."
                  value={articleJson.sourceUrl || ''}
                  onChange={(e) => setArticleJson({ ...articleJson, sourceUrl: e.target.value })}
                />
              </label>
            </div>

            <div className="card flex-col gap-8">
              <div className="flex items-center justify-between">
                <span className="text-sm fw-strong">正文 Markdown（article.md）</span>
                <span className="text-xs text-muted">
                  当前 {summary.wordCount} 字 · {summary.imageCount} 张图
                </span>
              </div>
              <textarea
                className="textarea textarea-mono"
                style={{ minHeight: 460, lineHeight: 1.7 }}
                value={markdown}
                onChange={(e) => setMarkdown(e.target.value)}
              />
            </div>

            <div className="card flex-col gap-8">
              <span className="text-sm fw-strong">外部资料内参（sources.md，构建时物理隔离，永不进正文）</span>
              <textarea
                className="textarea textarea-mono"
                style={{ minHeight: 120 }}
                value={sources}
                onChange={(e) => setSources(e.target.value)}
              />
            </div>
          </div>

          {/* 右侧实时红线质检栏 */}
          <div className="card flex-col gap-10" style={{ position: 'sticky', top: 16 }}>
            <div className="flex items-center justify-between">
              <span className="text-sm fw-strong">公众号红线质检</span>
              <span
                className={`badge ${
                  val.status === 'error'
                    ? 'badge-err'
                    : val.status === 'warn'
                      ? 'badge-warn'
                      : 'badge-ok'
                }`}
              >
                {val.status === 'error' ? '阻断项' : val.status === 'warn' ? '待优化' : '全部通过'}
              </span>
            </div>

            {val.errors.length === 0 && val.warnings.length === 0 && (
              <div className="alert-item alert-ok">✅ 标题、排期防撞车、配图密度、无泄漏全部达标</div>
            )}

            {val.errors.map((err, i) => (
              <div key={`e-${i}`} className="alert-item alert-err">
                ❌ {err}
              </div>
            ))}
            {val.warnings.map((w, i) => (
              <div key={`w-${i}`} className="alert-item alert-warn">
                ⚠️ {w}
              </div>
            ))}

            <div className="flex-col gap-6 pt-8" style={{ borderTop: '1px solid var(--border)' }}>
              <span className="text-xs text-muted">一题多吃 · 跨平台派生</span>
              <button className="btn btn-sm w-full" onClick={handleDeriveEpisode}>
                🎬 一键派生同源短视频脚本
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Tab 2: 配图与封面（双框安全区预览） */}
      {tab === 'assets' && (
        <div className="flex-col gap-16">
          <div className="card flex-col gap-12">
            <div className="flex items-center justify-between flex-wrap gap-8">
              <div>
                <div className="text-sm fw-strong">封面双框实时校验（2.35:1 横幅 + 中间 1:1 信息流安全区）</div>
                <div className="text-xs text-muted">
                  所有核心大字与人物面部锁死在正中间 766×766 区域，防止微信列表与聊天转发切字切头
                </div>
              </div>
              <button className="btn btn-primary btn-sm" onClick={handleRenderCover}>
                🖼️ 3 秒合成双封面
              </button>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 14, alignItems: 'start' }}>
              <div className="flex-col gap-6">
                <span className="text-xs text-muted">2.35:1 完整头图（1800×766）</span>
                <div
                  style={{
                    border: '1px solid var(--border)',
                    borderRadius: 6,
                    overflow: 'hidden',
                    background: 'var(--surface-2)',
                    aspectRatio: '1800 / 766',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  {summary.build.coverUrl ? (
                    <img
                      src={summary.build.coverUrl}
                      alt="2.35:1 cover"
                      style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                    />
                  ) : (
                    <span className="text-xs text-muted">点击右上角「3 秒合成双封面」生成</span>
                  )}
                </div>
              </div>

              <div className="flex-col gap-6">
                <span className="text-xs text-accent">1:1 居中安全区裁切实况（766×766）</span>
                <div
                  style={{
                    border: '1px solid var(--accent)',
                    borderRadius: 6,
                    overflow: 'hidden',
                    background: 'var(--surface-2)',
                    aspectRatio: '1 / 1',
                    maxWidth: 260,
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  {summary.build.cover1x1Url ? (
                    <img
                      src={summary.build.cover1x1Url}
                      alt="1:1 safe zone"
                      style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                    />
                  ) : (
                    <span className="text-xs text-muted">待生成</span>
                  )}
                </div>
              </div>
            </div>

            {/* 封面文案与底图配置 */}
            <div className="form-grid-2">
              <label className="field">
                <span className="field-label">封面底图（bgImage，相对路径如 assets/photo-01.jpg）</span>
                <input
                  className="input font-mono"
                  value={coverCfg.bgImage || ''}
                  onChange={(e) =>
                    setArticleJson({
                      ...articleJson,
                      cover: { ...coverCfg, bgImage: e.target.value },
                    })
                  }
                />
              </label>
              <label className="field">
                <span className="field-label">前景人物图（fgImage，可选）</span>
                <input
                  className="input font-mono"
                  value={coverCfg.fgImage || ''}
                  onChange={(e) =>
                    setArticleJson({
                      ...articleJson,
                      cover: { ...coverCfg, fgImage: e.target.value },
                    })
                  }
                />
              </label>
              <label className="field">
                <span className="field-label">主标题第 1 行（白字，≤10 字）</span>
                <input
                  className="input"
                  value={coverCfg.h1 || ''}
                  onChange={(e) =>
                    setArticleJson({
                      ...articleJson,
                      cover: { ...coverCfg, h1: e.target.value },
                    })
                  }
                />
              </label>
              <label className="field">
                <span className="field-label">主标题第 2 行（高对比彩字，≤10 字）</span>
                <input
                  className="input"
                  value={coverCfg.h2 || ''}
                  onChange={(e) =>
                    setArticleJson({
                      ...articleJson,
                      cover: { ...coverCfg, h2: e.target.value },
                    })
                  }
                />
              </label>
              <label className="field">
                <span className="field-label">顶部胶囊标签</span>
                <input
                  className="input"
                  value={coverCfg.badge || ''}
                  onChange={(e) =>
                    setArticleJson({
                      ...articleJson,
                      cover: { ...coverCfg, badge: e.target.value },
                    })
                  }
                />
              </label>
              <label className="field">
                <span className="field-label">底部副标题条</span>
                <input
                  className="input"
                  value={coverCfg.sub || ''}
                  onChange={(e) =>
                    setArticleJson({
                      ...articleJson,
                      cover: { ...coverCfg, sub: e.target.value },
                    })
                  }
                />
              </label>
            </div>
          </div>

          {/* 正文配图池 */}
          <div className="card flex-col gap-12">
            <div className="flex items-center justify-between flex-wrap gap-8">
              <span className="text-sm fw-strong">正文实景配图池（articles/{slug}/assets/）</span>
              <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
                {uploading ? '上传中...' : '📤 上传本地图片'}
                <input
                  type="file"
                  accept="image/*"
                  style={{ display: 'none' }}
                  onChange={handleUploadImage}
                  disabled={uploading}
                />
              </label>
            </div>

            {summary.assets.length === 0 ? (
              <div className="text-sm text-muted p-24 text-center">
                暂无配图，请上传无版权高清实拍图或实测截图
              </div>
            ) : (
              <div
                style={{
                  display: 'grid',
                  gridTemplateColumns: 'repeat(auto-fill, minmax(180px, 1fr))',
                  gap: 10,
                }}
              >
                {summary.assets.map((img) => (
                  <div
                    key={img.relPath}
                    style={{
                      background: 'var(--surface-2)',
                      border: '1px solid var(--border)',
                      borderRadius: 6,
                      overflow: 'hidden',
                    }}
                  >
                    <img
                      src={img.url}
                      alt={img.name}
                      style={{ width: '100%', height: 112, objectFit: 'cover', display: 'block' }}
                    />
                    <div style={{ padding: 8 }} className="flex-col gap-4">
                      <div className="text-xs font-mono truncate" title={img.relPath}>
                        {img.name}
                      </div>
                      <div className="flex items-center justify-between gap-4">
                        <span className="text-xs text-faint">{img.sizeKb} KB</span>
                        <button
                          type="button"
                          className="btn btn-sm"
                          style={{ padding: '2px 6px', fontSize: 11 }}
                          onClick={() => {
                            navigator.clipboard.writeText(`![${img.name}](${img.relPath})`);
                            onToast(`📋 已复制 Markdown 引用：${img.relPath}`);
                          }}
                        >
                          复制引用
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Tab 3: 375px 手机排版实时预览 */}
      {tab === 'preview' && (
        <div className="flex-col gap-12 items-center">
          <div className="flex items-center justify-between w-full">
            <span className="text-sm text-muted">
              现代极简风微信合规 HTML（零 ul/li、内联浅灰表头、浅灰代码块卡片）
            </span>
            <button className="btn btn-primary btn-sm" onClick={() => handleBuild(false)}>
              ⚙️ 重新构建 formatted.html
            </button>
          </div>
          <div
            style={{
              width: 390,
              maxWidth: '100%',
              background: '#ffffff',
              color: '#2c2c2c',
              borderRadius: 12,
              border: '1px solid var(--border-strong)',
              padding: '20px 16px',
              maxHeight: '75vh',
              overflowY: 'auto',
            }}
          >
            <h1 style={{ fontSize: 20, fontWeight: 700, color: '#111827', margin: '0 0 8px', lineHeight: 1.4 }}>
              {articleJson.title || slug}
            </h1>
            <div style={{ fontSize: 12, color: '#6b7280', marginBottom: 16 }}>
              {articleJson.author || 'Leohang'} · {articleJson.collectionTag || 'AI风向标'}
            </div>
            <div
              dangerouslySetInnerHTML={{
                __html: formattedHtml.replace(
                  /src=["'](assets\/[^"']+)["']/g,
                  `src="/media/articles/${encodeURIComponent(slug)}/$1"`
                ),
              }}
            />
          </div>
        </div>
      )}

      {/* Tab 4: 推送与流量主复盘 */}
      {tab === 'publish' && (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16, alignItems: 'start' }}>
          <div className="card flex-col gap-12">
            <div className="flex items-center justify-between">
              <span className="text-sm fw-strong">推送微信公众号草稿箱</span>
              <span className={`badge ${detail.mpStatus.configured ? 'badge-ok' : 'badge-warn'}`}>
                {detail.mpStatus.configured ? '凭证已配置' : '缺少 .env'}
              </span>
            </div>
            <div className="text-xs text-muted lh-normal">
              自动流程：红线校验 → 拉取草稿箱防重 → 上传 2.35:1 封面 → 批量上传正文图片并替换微信 CDN 链接 → 写入草稿箱并开启留言与阅读原文。
            </div>
            {summary.meta.toutiaoLock?.locked && (
              <div className="alert-item alert-err">
                🔒 头条 72 小时首发保护锁生效中（预计 {summary.meta.toutiaoLock.unlockAtBjt} 解锁，剩余 {summary.meta.toutiaoLock.remainingHours}h），已暂停公众号一键推送以防扣回首发补贴与信用分。
              </div>
            )}
            <div className="flex gap-8 flex-wrap">
              <button className="btn btn-sm" onClick={() => handlePush(true)}>
                🧪 预演检查 (Dry Run)
              </button>
              <button
                className="btn btn-primary btn-sm"
                disabled={Boolean(summary.meta.toutiaoLock?.locked)}
                onClick={() => handlePush(false)}
              >
                {summary.meta.toutiaoLock?.locked ? '🔒 72h 首发锁定中' : '🚀 一键推送到草稿箱'}
              </button>
              <button
                className="btn btn-sm"
                onClick={() =>
                  updateMetaPatch({
                    status: 'published',
                    publishedAtBjt: new Date().toISOString().slice(0, 10),
                    scheduledAtBjt: '',
                  })
                }
              >
                ✅ 标记已在微信后台发布
              </button>
            </div>

            {summary.meta.status !== 'published' && (
              <div className="card-subtle flex-col gap-6">
                <div className="flex items-center justify-between gap-8">
                  <span className="text-xs fw-strong">⏰ 公众号定时发布记录</span>
                  <span className={`badge ${summary.meta.status === 'scheduled' ? 'badge-warn' : 'badge-neutral'}`}>
                    {summary.meta.status === 'scheduled' ? '已定时' : '未定时'}
                  </span>
                </div>
                <div className="flex gap-6 items-center flex-wrap">
                  <input
                    className="input input-compact"
                    style={{ flex: 1, minWidth: 180 }}
                    placeholder="定时时间（BJT），如 2026-12-20 08:30（留空则待核实）"
                    value={schedInput}
                    onChange={(e) => setSchedInput(e.target.value)}
                  />
                  <button
                    className={`btn btn-sm ${summary.meta.status === 'scheduled' ? 'btn-primary' : ''}`}
                    onClick={() =>
                      updateMetaPatch({
                        status: 'scheduled',
                        scheduledAtBjt: schedInput.trim(),
                      })
                    }
                  >
                    {summary.meta.status === 'scheduled' ? '⏰ 更新定时' : '⏰ 标记已定时'}
                  </button>
                  {summary.meta.status === 'scheduled' && (
                    <button
                      className="btn btn-sm"
                      onClick={() => {
                        setSchedInput('');
                        updateMetaPatch({
                          status: summary.meta.draftMediaId ? 'draft_pushed' : 'draft',
                          scheduledAtBjt: '',
                        });
                      }}
                    >
                      取消定时
                    </button>
                  )}
                </div>
                {summary.meta.status === 'scheduled' && (
                  <div className="text-xs text-muted">
                    定时状态不计入今日实发，待线上同步确认真实发布后自动转正
                    {summary.meta.scheduledAtBjt ? `（预定：${summary.meta.scheduledAtBjt}）` : '（原定时时间待核实）'}。
                  </div>
                )}
              </div>
            )}

            {summary.meta.pushedAtBjt && (
              <div className="alert-item alert-ok">
                最近推送：{summary.meta.pushedAtBjt}（{summary.meta.pushedAtPst}）
              </div>
            )}

            <div className="flex-col gap-8 pt-8" style={{ borderTop: '1px solid var(--border)' }}>
              <span className="text-sm fw-strong">微信后台发前必检 Checklist</span>
              {(
                [
                  ['originalDeclared', '已勾选原创声明'],
                  ['inlineAdEnabled', '已开启智能插入文中广告 + 文末广告'],
                  ['collectionTagged', `已挂载原生合集（${articleJson.collectionTag || '待填'}）`],
                  ['sourceUrlChecked', '已核对「阅读原文」链接'],
                  ['safeZoneChecked', '已核对 1:1 信息流安全区封面不切字'],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="flex items-center gap-8 text-sm" style={{ cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={Boolean(summary.meta.checklist[key])}
                    onChange={(e) =>
                      updateMetaPatch({
                        checklist: { ...summary.meta.checklist, [key]: e.target.checked },
                      })
                    }
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </div>

          {/* 流量主 48h + 7d 复盘录入 */}
          <div className="card flex-col gap-12">
            <div className="flex items-center justify-between">
              <span className="text-sm fw-strong">流量主复盘（48h 破池线 + 7d RPM）</span>
              {summary.meta.metrics.rpm != null && (
                <span className="badge badge-accent">RPM ¥{summary.meta.metrics.rpm} / 千读</span>
              )}
            </div>
            <div className="text-xs text-muted">
              48h 晋级线：推荐 ≥100 / 聊天转发 ≥5 / 收藏 ≥3；转发 ≥10 立即追更续集。
            </div>
            <div className="form-grid-2">
              {(
                [
                  ['views48h', '48h 总阅读'],
                  ['recommend48h', '48h 推荐阅读'],
                  ['shares48h', '48h 聊天转发'],
                  ['collects48h', '48h 微信收藏'],
                  ['views7d', '7 天总阅读'],
                  ['search7d', '7 天搜一搜'],
                  ['revenueYuan', '单篇流量主收入 (元)'],
                ] as const
              ).map(([k, lbl]) => (
                <label key={k} className="field">
                  <span className="field-label">{lbl}</span>
                  <input
                    className="input"
                    type="number"
                    step={k === 'revenueYuan' ? '0.01' : '1'}
                    value={summary.meta.metrics[k] ?? ''}
                    onChange={(e) => {
                      const v = e.target.value === '' ? null : Number(e.target.value);
                      setDetail((prev) =>
                        prev
                          ? {
                              ...prev,
                              summary: {
                                ...prev.summary,
                                meta: {
                                  ...prev.summary.meta,
                                  metrics: { ...prev.summary.meta.metrics, [k]: v },
                                },
                              },
                            }
                          : prev
                      );
                    }}
                  />
                </label>
              ))}
            </div>
            <button
              className="btn btn-primary btn-sm"
              onClick={() => updateMetaPatch({ metrics: summary.meta.metrics })}
            >
              💾 保存流量主复盘数据（自动算 RPM）
            </button>
          </div>
        </div>
      )}

      {/* Tab 5: 头条号发布包（一键清洗 + 72h首发锁 + 每日微头条/笔记草稿） */}
      {tab === 'toutiao' && (
        <div className="flex-col gap-16">
          <div className="card flex items-center justify-between flex-wrap gap-10">
            <div>
              <div className="text-sm fw-strong">头条号 Leohang 一键发布包（含合规清洗 + 16:9封面 + 每日激励任务草稿）</div>
              <div className="text-xs text-muted">
                首发不是必选：普通公众号复用稿请勿勾「头条首发」；仅 S/A 级独家稿勾选首发并触发 72h 公众号防撞锁。
              </div>
            </div>
            <div className="flex gap-8">
              <button className="btn btn-sm" onClick={() => api.openToutiaoFolder(slug)}>
                📂 打开导出目录
              </button>
              <button className="btn btn-primary btn-sm" onClick={handleExportToutiao} disabled={ttExporting}>
                {ttExporting ? '导出中...' : '⚡ 一键生成头条发布包'}
              </button>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: 16, alignItems: 'start' }}>
            <div className="flex-col gap-12">
              <div className="card flex-col gap-10">
                <div className="flex items-center justify-between">
                  <span className="text-sm fw-strong">头条合规红线质检</span>
                  {ttBundle ? (
                    <span className={`badge ${ttBundle.compliance.status === 'error' ? 'badge-err' : ttBundle.compliance.status === 'warn' ? 'badge-warn' : 'badge-ok'}`}>
                      {ttBundle.compliance.status === 'error' ? '存在阻断项' : ttBundle.compliance.status === 'warn' ? '建议微调' : '合规通过'}
                    </span>
                  ) : (
                    <span className="badge">尚未导出</span>
                  )}
                </div>
                {ttBundle ? (
                  <div className="flex-col gap-6">
                    <div className="text-xs text-muted">
                      清洗后 {ttBundle.wordCount} 字 · {ttBundle.imageCount} 张图 · 导出于 {ttBundle.exportedAtBjt}
                    </div>
                    {ttBundle.compliance.errors.length === 0 && ttBundle.compliance.warnings.length === 0 && (
                      <div className="alert-item alert-ok">✅ 无导流词、无无资质财经/健康词、满足头条发布与首发字数要求</div>
                    )}
                    {ttBundle.compliance.errors.map((e, i) => (
                      <div key={`te-${i}`} className="alert-item alert-err">❌ {e}</div>
                    ))}
                    {ttBundle.compliance.warnings.map((w, i) => (
                      <div key={`tw-${i}`} className="alert-item alert-warn">⚠️ {w}</div>
                    ))}
                  </div>
                ) : (
                  <div className="text-xs text-muted">点击右上角「一键生成头条发布包」执行自动清洗与合规检查。</div>
                )}
              </div>

              <div className="card flex-col gap-10">
                <div className="flex items-center justify-between">
                  <span className="text-sm fw-strong">首发锁与运营配置</span>
                  {summary.meta.toutiaoLock?.locked ? (
                    <span className="badge badge-err">🔒 锁定至 {summary.meta.toutiaoLock.unlockAtBjt}</span>
                  ) : (
                    <span className="badge">{ttForm.status === 'published' ? '已在头条发布' : ttForm.status === 'exported' ? '已导出待发' : '草稿'}</span>
                  )}
                </div>

                <div className="form-grid-2">
                  <label className="field">
                    <span className="field-label">发布体裁</span>
                    <select
                      className="select"
                      value={ttForm.contentType || 'article'}
                      onChange={(e) => setTtForm({ ...ttForm, contentType: e.target.value })}
                    >
                      <option value="article">头条长文章（0粉广告分成）</option>
                      <option value="weitoutiao">微头条 / 优质笔记观点</option>
                    </select>
                  </label>
                  <label className="field">
                    <span className="field-label">专栏沉淀系列标签（阶段2-3）</span>
                    <input
                      className="input"
                      placeholder="如 ai-tools-100"
                      value={ttForm.seriesTag || ''}
                      onChange={(e) => setTtForm({ ...ttForm, seriesTag: e.target.value })}
                    />
                  </label>
                </div>

                <label className="field">
                  <span className="field-label">关联官方活动 / 激励任务（如 12/22前发文200加油包、15万问答红包）</span>
                  <input
                    className="input"
                    placeholder="填写活动名以便复盘"
                    value={ttForm.activityName || ''}
                    onChange={(e) => setTtForm({ ...ttForm, activityName: e.target.value })}
                  />
                </label>

                <div className="flex-col gap-6">
                  <label className="flex items-center gap-8 text-sm" style={{ cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={Boolean(ttForm.claimOriginal)}
                      onChange={(e) => setTtForm({ ...ttForm, claimOriginal: e.target.checked })}
                    />
                    <span>勾选「原创声明」</span>
                  </label>
                  <label className="flex items-center gap-8 text-sm" style={{ cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={Boolean(ttForm.claimExclusive)}
                      onChange={(e) => setTtForm({ ...ttForm, claimExclusive: e.target.checked })}
                    />
                    <span>勾选「头条首发」（仅 S/A 级独家稿勾选，发后锁公众号 72h）</span>
                  </label>
                  <label className="flex items-center gap-8 text-sm" style={{ cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={Boolean(ttForm.aiDisclosed)}
                      onChange={(e) => setTtForm({ ...ttForm, aiDisclosed: e.target.checked })}
                    />
                    <span>已确认按规范勾选 AI 辅助创作标识</span>
                  </label>
                </div>

                <div className="flex gap-8 flex-wrap pt-6">
                  <button
                    className="btn btn-sm"
                    onClick={() => updateMetaPatch({ toutiao: { ...ttForm, enabled: true } })}
                  >
                    💾 保存头条配置
                  </button>
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={() =>
                      updateMetaPatch({
                        toutiao: { ...ttForm, enabled: true, status: 'published' },
                      })
                    }
                  >
                    ✅ 标记已在头条发布{ttForm.claimExclusive ? '（启动 72h 锁）' : ''}
                  </button>
                </div>
              </div>
            </div>

            <div className="flex-col gap-12">
              {ttBundle && (
                <>
                  <div className="card flex-col gap-10">
                    <span className="text-sm fw-strong">16:9 头条封面 & 冲突型备选标题</span>
                    {ttBundle.cover16x9Url && (
                      <img
                        src={`${ttBundle.cover16x9Url}?v=${encodeURIComponent(ttBundle.exportedAtBjt)}`}
                        alt="Toutiao 16:9 cover"
                        style={{ width: '100%', maxHeight: 200, objectFit: 'cover', borderRadius: 6, border: '1px solid var(--border)' }}
                      />
                    )}
                    <div className="flex-col gap-6">
                      {ttBundle.altTitles.map((t, i) => (
                        <div key={i} className="flex items-center justify-between gap-8" style={{ background: 'var(--surface-2)', padding: '6px 10px', borderRadius: 6 }}>
                          <span className="text-sm">{t}</span>
                          <button
                            className="btn btn-sm"
                            style={{ padding: '2px 8px', fontSize: 11 }}
                            onClick={() => {
                              navigator.clipboard.writeText(t);
                              onToast('📋 已复制头条标题');
                            }}
                          >
                            复制
                          </button>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="card flex-col gap-8">
                    <div className="flex items-center justify-between">
                      <span className="text-sm fw-strong">头条长文正文（已剥离微信话术 + 附评论钩子）</span>
                      <div className="flex gap-6">
                        <button
                          className="btn btn-sm"
                          onClick={() => {
                            navigator.clipboard.writeText(ttBundle.articlePlain);
                            onToast('📋 已复制纯文本版（带插图提示）');
                          }}
                        >
                          复制纯文本
                        </button>
                        <button
                          className="btn btn-primary btn-sm"
                          onClick={() => {
                            navigator.clipboard.writeText(ttBundle.articleMarkdown);
                            onToast('📋 已复制 Markdown 版');
                          }}
                        >
                          复制 Markdown
                        </button>
                      </div>
                    </div>
                    <textarea
                      className="textarea textarea-mono"
                      style={{ minHeight: 180, fontSize: 12 }}
                      readOnly
                      value={ttBundle.articlePlain}
                    />
                  </div>

                  <div className="card flex-col gap-8">
                    <div className="flex items-center justify-between">
                      <span className="text-sm fw-strong">每日微头条 / 优质笔记观点草稿（清每日激励任务用）</span>
                      <button
                        className="btn btn-primary btn-sm"
                        onClick={() => {
                          navigator.clipboard.writeText(ttBundle.weitoutiaoText);
                          onToast('📋 已复制微头条 / 笔记观点草稿');
                        }}
                      >
                        复制去发微头条
                      </button>
                    </div>
                    <textarea
                      className="textarea"
                      style={{ minHeight: 140, fontSize: 13, lineHeight: 1.6 }}
                      readOnly
                      value={ttBundle.weitoutiaoText}
                    />
                  </div>
                </>
              )}
            </div>
          </div>
        </div>
      )}
      <UnsavedChangesModal
        open={archiveGuardOpen}
        mode="archive"
        label={articleJson.title ? `公众号文章《${articleJson.title}》` : `公众号文章 ${slug}`}
        saving={saving || archiving}
        title="归档当前文章？"
        description="当前文章存在尚未保存的修改。归档前请先保存全部修改，或明确放弃修改后再归档。"
        saveLabel="保存并归档"
        savingLabel="正在保存并归档..."
        saveHint="推荐 · 保存成功后再归档"
        discardLabel="放弃修改并归档"
        cancelLabel="继续编辑"
        onSaveAndLeave={handleSaveAndArchive}
        onDiscardAndLeave={() => executeArchive(true)}
        onCancel={() => setArchiveGuardOpen(false)}
      />
    </div>
  );
};
