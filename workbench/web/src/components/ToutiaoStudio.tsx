import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import type { ToutiaoPublishBundle } from '../types';

export interface StandaloneToutiaoItem {
  slug: string;
  title: string;
  digest: string;
  track: string;
  tier: string;
  author: string;
  scheduleDateBjt: string;
  scheduleSlotBjt?: string;
  wordCount: number;
  hasBundle: boolean;
  complianceStatus: 'ok' | 'warn' | 'error' | null;
  cover16x9Url: string | null;
  assets: Array<{ name: string; relPath: string; sizeKb: number; url: string }>;
  meta: {
    status: string;
    contentType: string;
    claimOriginal: boolean;
    claimExclusive: boolean;
    aiDisclosed: boolean;
    activityName: string;
    seriesTag: string;
    scheduledAtBjt: string;
    publishedAtBjt: string;
    platformItemId?: string;
    boostPackUsed: number;
    notes: string;
  };
}

interface Props {
  initialSlug?: string | null;
  onToast: (msg: string) => void;
}

export const ToutiaoStudio: React.FC<Props> = ({ initialSlug, onToast }) => {
  const [items, setItems] = useState<StandaloneToutiaoItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeSlug, setActiveSlug] = useState<string | null>(null);
  const [articleJson, setArticleJson] = useState<Record<string, any>>({});
  const [markdown, setMarkdown] = useState('');
  const [bundle, setBundle] = useState<ToutiaoPublishBundle | null>(null);
  const [meta, setMeta] = useState<StandaloneToutiaoItem['meta'] | null>(null);
  const [saving, setSaving] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [fillingDraft, setFillingDraft] = useState(false);
  const [hasBrowserProfile, setHasBrowserProfile] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [newSlug, setNewSlug] = useState('');
  const [newTitle, setNewTitle] = useState('');
  const [newDigest, setNewDigest] = useState('');

  const loadList = useCallback(async (selectSlug?: string) => {
    setLoading(true);
    try {
      const res = await api.listToutiao();
      setItems(res.items || []);
      const target = selectSlug || activeSlug || (res.items[0]?.slug ?? null);
      if (target) setActiveSlug(target);
    } catch (err: any) {
      onToast(`❌ 加载头条号列表失败：${err.message}`);
    } finally {
      setLoading(false);
    }
  }, [activeSlug, onToast]);

  const loadDetail = useCallback(async (slug: string) => {
    try {
      const res = await api.getToutiaoArticle(slug);
      setArticleJson(res.article || {});
      setMarkdown(res.markdown || '');
      setBundle(res.bundle || null);
      setMeta(res.summary?.meta || null);
    } catch (err: any) {
      onToast(`❌ 加载头条文章失败：${err.message}`);
    }
  }, [onToast]);

  useEffect(() => {
    loadList(initialSlug || undefined);
    api.getToutiaoBrowserStatus().then((r) => setHasBrowserProfile(Boolean(r.hasProfile))).catch(() => {});
  }, []);

  useEffect(() => {
    if (initialSlug) setActiveSlug(initialSlug);
  }, [initialSlug]);

  useEffect(() => {
    if (activeSlug) loadDetail(activeSlug);
  }, [activeSlug, loadDetail]);

  const handleCreate = async () => {
    if (!newSlug.trim() || !newTitle.trim()) {
      onToast('⚠️ 请填写英文 slug 和文章标题');
      return;
    }
    try {
      const res = await api.createToutiaoArticle({
        slug: newSlug.trim(),
        title: newTitle.trim(),
        digest: newDigest.trim(),
      });
      setShowCreate(false);
      setNewSlug('');
      setNewTitle('');
      setNewDigest('');
      onToast(`✅ 已新建头条文章：${res.slug}`);
      await loadList(res.slug);
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    }
  };

  const handleSave = async () => {
    if (!activeSlug) return;
    setSaving(true);
    try {
      await api.saveToutiaoArticle(activeSlug, { article: articleJson, markdown });
      onToast('✅ 已保存头条正文与配置');
      await loadList(activeSlug);
    } catch (err: any) {
      onToast(`❌ 保存失败：${err.message}`);
    } finally {
      setSaving(false);
    }
  };

  const handleExport = async () => {
    if (!activeSlug) return;
    setExporting(true);
    try {
      await api.saveToutiaoArticle(activeSlug, { article: articleJson, markdown });
      const res = await api.exportToutiaoStandalone(activeSlug);
      setBundle(res.bundle);
      if (res.meta) setMeta(res.meta);
      onToast('✅ 已生成独立头条发布包（合资质检 + 16:9封面 + 微头条草稿）');
      await loadList(activeSlug);
    } catch (err: any) {
      onToast(`❌ 导出失败：${err.message}`);
    } finally {
      setExporting(false);
    }
  };

  const handleUpdateMeta = async (patch: Record<string, any>) => {
    if (!activeSlug) return;
    try {
      const res = await api.saveToutiaoMeta(activeSlug, patch);
      setMeta(res.meta);
      onToast('✅ 已更新头条发布状态');
      await loadList(activeSlug);
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    }
  };

  const handleUploadImage = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !activeSlug) return;
    setUploading(true);
    try {
      const res = await api.uploadToutiaoImage(activeSlug, file);
      onToast(`✅ 已上传配图：${res.relPath}（重新点击「一键导出」可自动裁 16:9 封面）`);
      await loadList(activeSlug);
      await loadDetail(activeSlug);
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleFillDraft = async (loginOnly = false) => {
    const targetSlug = activeSlug || items[0]?.slug || 'login';
    setFillingDraft(true);
    try {
      if (!loginOnly && activeSlug) {
        await api.saveToutiaoArticle(activeSlug, { article: articleJson, markdown });
        if (!bundle) {
          const exp = await api.exportToutiaoStandalone(activeSlug);
          setBundle(exp.bundle);
        }
      }
      const res = await api.fillToutiaoDraft(targetSlug, {
        claimExclusive: meta?.claimExclusive ?? true,
        loginOnly,
      });
      onToast(`🤖 ${res.message}`);
      setTimeout(() => {
        api.getToutiaoBrowserStatus().then((r) => setHasBrowserProfile(Boolean(r.hasProfile))).catch(() => {});
      }, 3000);
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    } finally {
      setFillingDraft(false);
    }
  };

  const activeItem = items.find((i) => i.slug === activeSlug) || null;

  return (
    <div className="flex-col gap-16">
      {/* Scheme A 统一顶栏 */}
      <div className="dash-topbar mb-0">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">头条号工作台</h1>
            <span className="dash-date-chip">Leohang · 独立首发池 ({items.length} 篇)</span>
          </div>
        </div>
        <div className="header-actions">
          <span className={`badge ${hasBrowserProfile ? 'badge-ok' : 'badge-neutral'}`}>
            {hasBrowserProfile ? '浏览器登录态已缓存' : '未缓存登录态'}
          </span>
          <button className="btn btn-primary btn-sm" onClick={() => setShowCreate((v) => !v)}>
            + 新建头条文章
          </button>
        </div>
      </div>

      {showCreate && (
        <div className="card flex-col gap-10">
          <div className="text-sm fw-strong">新建独立头条文章（写入 toutiao_articles/）</div>
          <div className="form-grid-2">
            <label className="field">
              <span className="field-label">英文 Slug（如 ai-phone-compare-dec）</span>
              <input className="input font-mono" value={newSlug} onChange={(e) => setNewSlug(e.target.value)} />
            </label>
            <label className="field">
              <span className="field-label">头条标题（≤30 字，禁用标题党夸大词）</span>
              <input className="input" value={newTitle} onChange={(e) => setNewTitle(e.target.value)} />
            </label>
          </div>
          <label className="field">
            <span className="field-label">一句话核心摘要</span>
            <input className="input" value={newDigest} onChange={(e) => setNewDigest(e.target.value)} />
          </label>
          <div className="flex gap-8">
            <button className="btn btn-primary btn-sm" onClick={handleCreate}>确认创建</button>
            <button className="btn btn-sm" onClick={() => setShowCreate(false)}>取消</button>
          </div>
        </div>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: '280px 1fr', gap: 16, alignItems: 'start' }}>
        {/* 左侧：独立头条文章队列 */}
        <div className="card flex-col gap-8">
          <div className="flex items-center justify-between">
            <span className="text-sm fw-strong">头条文章队列 ({items.length})</span>
            <button className="btn btn-sm btn-ghost" onClick={() => loadList()}>刷新</button>
          </div>
          {loading ? (
            <div className="text-xs text-muted p-12">加载中...</div>
          ) : items.length === 0 ? (
            <div className="text-xs text-muted p-12">暂无头条文章，点击右上角「+ 新建头条文章」</div>
          ) : (
            <div className="flex-col gap-6">
              {items.map((it) => (
                <button
                  key={it.slug}
                  type="button"
                  onClick={() => setActiveSlug(it.slug)}
                  style={{
                    textAlign: 'left',
                    padding: '10px 12px',
                    borderRadius: 8,
                    border: it.slug === activeSlug ? '1px solid var(--accent)' : '1px solid var(--border)',
                    background: it.slug === activeSlug ? 'var(--surface-2)' : 'transparent',
                    cursor: 'pointer',
                  }}
                >
                  <div className="text-sm fw-strong" style={{ lineHeight: 1.4 }}>{it.title}</div>
                  <div className="flex items-center justify-between gap-6 mt-6">
                    <span className="text-xs text-muted">
                      {it.wordCount} 字
                      {it.meta.status === 'scheduled' ? ` · ${it.meta.scheduledAtBjt || '时间待核实'}` : ''}
                    </span>
                    <span
                      className={`badge ${
                        it.meta.status === 'published'
                          ? 'badge-ok'
                          : it.meta.status === 'scheduled'
                          ? 'badge-warn'
                          : it.hasBundle
                          ? 'badge-accent'
                          : ''
                      }`}
                    >
                      {it.meta.status === 'published'
                        ? '已发布'
                        : it.meta.status === 'scheduled'
                        ? '已定时'
                        : it.hasBundle
                        ? '已导出'
                        : '草稿'}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        {/* 右侧：正文编辑 + 合规质检 + 一键导出复制 */}
        {activeItem && meta ? (
          <div className="flex-col gap-14">
            <div className="card flex-col gap-10">
              <div className="flex items-center justify-between flex-wrap gap-8">
                <span className="font-mono text-xs text-muted">toutiao_articles/{activeItem.slug}/</span>
                <div className="flex gap-8 flex-wrap">
                  <label className="btn btn-sm" style={{ cursor: 'pointer' }}>
                    {uploading ? '上传中...' : '📤 上传配图'}
                    <input type="file" accept="image/*" style={{ display: 'none' }} onChange={handleUploadImage} disabled={uploading} />
                  </label>
                  <button className="btn btn-sm" onClick={() => api.openToutiaoStandaloneFolder(activeItem.slug)}>
                    📂 打开目录
                  </button>
                  <button className="btn btn-sm" onClick={handleSave} disabled={saving}>
                    {saving ? '保存中...' : '💾 保存正文'}
                  </button>
                  <button className="btn btn-primary btn-sm" onClick={handleExport} disabled={exporting}>
                    {exporting ? '导出中...' : '⚡ 一键质检并导出'}
                  </button>
                </div>
              </div>

              <label className="field">
                <span className="field-label">标题（当前 {String(articleJson.title || '').length} 字 · 建议 ≤30 字）</span>
                <input
                  className="input"
                  value={articleJson.title || ''}
                  onChange={(e) => setArticleJson({ ...articleJson, title: e.target.value })}
                />
              </label>

              <textarea
                className="textarea textarea-mono"
                style={{ minHeight: 280, lineHeight: 1.65 }}
                value={markdown}
                onChange={(e) => setMarkdown(e.target.value)}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1.2fr', gap: 14, alignItems: 'start' }}>
              {/* 合规状态 + 首发/活动配置 */}
              <div className="card flex-col gap-10">
                <div className="flex items-center justify-between">
                  <span className="text-sm fw-strong">头条合规质检 & 发布设置</span>
                  {bundle && (
                    <span className={`badge ${bundle.compliance.status === 'error' ? 'badge-err' : bundle.compliance.status === 'warn' ? 'badge-warn' : 'badge-ok'}`}>
                      {bundle.compliance.status === 'error' ? '存在阻断项' : bundle.compliance.status === 'warn' ? '建议微调' : '合规通过'}
                    </span>
                  )}
                </div>

                {bundle && (
                  <div className="flex-col gap-6">
                    {bundle.compliance.errors.length === 0 && bundle.compliance.warnings.length === 0 && (
                      <div className="alert-item alert-ok">✅ 零标题党、零导流、零无资质财经/医疗词（{bundle.wordCount} 字）</div>
                    )}
                    {bundle.compliance.errors.map((e, i) => <div key={`e-${i}`} className="alert-item alert-err">❌ {e}</div>)}
                    {bundle.compliance.warnings.map((w, i) => <div key={`w-${i}`} className="alert-item alert-warn">⚠️ {w}</div>)}
                  </div>
                )}

                <div className="form-grid-2">
                  <label className="field">
                    <span className="field-label">关联活动 / 激励任务</span>
                    <input
                      className="input"
                      placeholder="如 12/22前发文200加油包"
                      value={meta.activityName || ''}
                      onChange={(e) => setMeta({ ...meta, activityName: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span className="field-label">专栏沉淀系列标签</span>
                    <input
                      className="input"
                      placeholder="如 ai-practical-guide"
                      value={meta.seriesTag || ''}
                      onChange={(e) => setMeta({ ...meta, seriesTag: e.target.value })}
                    />
                  </label>
                </div>

                <div className="flex-col gap-6">
                  <label className="flex items-center gap-8 text-sm">
                    <input type="checkbox" checked={meta.claimOriginal} onChange={(e) => setMeta({ ...meta, claimOriginal: e.target.checked })} />
                    <span>勾选「原创声明」</span>
                  </label>
                  <label className="flex items-center gap-8 text-sm">
                    <input type="checkbox" checked={meta.claimExclusive} onChange={(e) => setMeta({ ...meta, claimExclusive: e.target.checked })} />
                    <span>勾选「头条首发」（独立文章不与公众号重复）</span>
                  </label>
                  <label className="flex items-center gap-8 text-sm">
                    <input type="checkbox" checked={meta.aiDisclosed} onChange={(e) => setMeta({ ...meta, aiDisclosed: e.target.checked })} />
                    <span>如实勾选「AI 辅助创作」标识</span>
                  </label>
                </div>

                <label className="field">
                  <span className="field-label">
                    定时发布时间（北京时间，选填；不计入今日实发，以线上同步为准）
                  </span>
                  <input
                    className="input font-mono"
                    placeholder="如 2026-12-20 08:30（留空则记为时间待核实）"
                    value={meta.scheduledAtBjt || ''}
                    onChange={(e) => setMeta({ ...meta, scheduledAtBjt: e.target.value })}
                  />
                </label>

                {meta.status === 'scheduled' && (
                  <div className="alert-item alert-warn">
                    ⏰ 当前为「已定时」状态（{meta.scheduledAtBjt || '原定时时间待核实'}），不计入今日实发；头条线上真正发布并同步后将自动转为已发布。
                  </div>
                )}

                <div className="flex gap-8 flex-wrap">
                  <button className="btn btn-sm" onClick={() => handleUpdateMeta(meta)}>💾 保存配置</button>
                  {meta.status === 'scheduled' ? (
                    <>
                      <button
                        className="btn btn-sm"
                        onClick={() =>
                          handleUpdateMeta({
                            ...meta,
                            status: 'scheduled',
                            scheduledAtBjt: (meta.scheduledAtBjt || '').trim(),
                            publishedAtBjt: '',
                          })
                        }
                      >
                        ⏰ 更新定时时间
                      </button>
                      <button
                        className="btn btn-sm btn-ghost"
                        onClick={() =>
                          handleUpdateMeta({
                            ...meta,
                            status: activeItem.hasBundle ? 'exported' : 'draft',
                            scheduledAtBjt: '',
                            publishedAtBjt: '',
                          })
                        }
                      >
                        ❌ 取消定时
                      </button>
                    </>
                  ) : (
                    <button
                      className="btn btn-sm"
                      onClick={() =>
                        handleUpdateMeta({
                          ...meta,
                          status: 'scheduled',
                          scheduledAtBjt: (meta.scheduledAtBjt || '').trim(),
                          publishedAtBjt: '',
                        })
                      }
                    >
                      ⏰ 标记已定时
                    </button>
                  )}
                  <button className="btn btn-primary btn-sm" onClick={() => handleUpdateMeta({ ...meta, status: 'published' })}>
                    ✅ 标记已在头条发布
                  </button>
                </div>
              </div>

              {/* 导出结果：纯文本长文 + 微头条草稿 */}
              <div className="card flex-col gap-10">
                <span className="text-sm fw-strong">一键复制去 mp.toutiao.com 发布</span>
                {bundle ? (
                  <>
                    {bundle.cover16x9Url && (
                      <img
                        src={`${bundle.cover16x9Url}?v=${encodeURIComponent(bundle.exportedAtBjt)}`}
                        alt="16:9 cover"
                        style={{ width: '100%', maxHeight: 160, objectFit: 'cover', borderRadius: 6 }}
                      />
                    )}
                    <div className="flex gap-8 flex-wrap">
                      <button
                        className="btn btn-primary btn-sm"
                        onClick={async () => {
                          if (bundle.articleHtml && typeof ClipboardItem !== 'undefined' && navigator.clipboard?.write) {
                            try {
                              await navigator.clipboard.write([
                                new ClipboardItem({
                                  'text/html': new Blob([bundle.articleHtml], { type: 'text/html' }),
                                  'text/plain': new Blob([bundle.articlePlain], { type: 'text/plain' }),
                                }),
                              ]);
                              onToast('📋 已复制干净富文本（直接 Cmd+V 粘贴进头条，保留标题/加粗/列表/表格且无底色）');
                              return;
                            } catch (richErr) {
                              console.warn('[ToutiaoStudio] Rich clipboard copy failed, falling back to plain text:', richErr);
                            }
                          }
                          try {
                            await navigator.clipboard.writeText(bundle.articlePlain);
                            onToast('📋 已复制纯文本长文');
                          } catch (plainErr: any) {
                            onToast(`❌ 复制失败，请检查浏览器剪贴板权限：${plainErr?.message || ''}`);
                          }
                        }}
                      >
                        📋 一键复制富文本（直接粘贴进头条）
                      </button>
                      {bundle.docxUrl && (
                        <a
                          className="btn btn-sm"
                          href={`${bundle.docxUrl}?v=${encodeURIComponent(bundle.exportedAtBjt)}`}
                          download={`${bundle.slug}_toutiao.docx`}
                        >
                          📄 下载 .docx（头条文档导入）
                        </a>
                      )}
                      <button
                        className="btn btn-sm"
                        onClick={async () => {
                          try {
                            await navigator.clipboard.writeText(bundle.articlePlain);
                            onToast('📋 已复制纯文本长文');
                          } catch (err: any) {
                            onToast(`❌ 复制失败：${err?.message || '请检查剪贴板权限'}`);
                          }
                        }}
                      >
                        📋 复制纯文本
                      </button>
                      <button
                        className="btn btn-sm"
                        onClick={async () => {
                          try {
                            await navigator.clipboard.writeText(bundle.weitoutiaoText);
                            onToast('📋 已复制微头条 / 笔记观点草稿');
                          } catch (err: any) {
                            onToast(`❌ 复制失败：${err?.message || '请检查剪贴板权限'}`);
                          }
                        }}
                      >
                        📋 复制微头条草稿
                      </button>
                    </div>
                    <div
                      style={{
                        padding: '10px 12px',
                        borderRadius: 8,
                        border: '1px solid var(--border)',
                        background: 'var(--surface-2)',
                      }}
                      className="flex-col gap-8"
                    >
                      <div className="flex items-center justify-between gap-8 flex-wrap">
                        <span className="text-xs fw-strong">🤖 本机半自动填草稿箱（绝不自动点发布）</span>
                        <span className={`badge ${hasBrowserProfile ? 'badge-ok' : ''}`}>
                          {hasBrowserProfile ? '已缓存登录态' : '首次需扫码登录'}
                        </span>
                      </div>
                      <div className="flex gap-8 flex-wrap">
                        <button
                          className="btn btn-sm"
                          disabled={fillingDraft}
                          onClick={() => handleFillDraft(false)}
                        >
                          {fillingDraft ? '启动浏览器中...' : '🚀 一键填进头条草稿箱（人工确认发布）'}
                        </button>
                        <button
                          className="btn btn-sm btn-ghost"
                          disabled={fillingDraft}
                          onClick={() => handleFillDraft(true)}
                        >
                          🔑 仅扫码登录并保存登录态
                        </button>
                      </div>
                      <div className="text-xs text-muted">
                        弹出本机浏览器自动填标题、导入 .docx（含配图）、传 16:9 封面并勾选广告/首发，停在草稿页等你亲自点「预览并发布」。新号前两周建议优先用「📄 下载 .docx」手动导入防风控。
                      </div>
                    </div>
                    <textarea className="textarea" style={{ minHeight: 150, fontSize: 12 }} readOnly value={bundle.weitoutiaoText} />
                  </>
                ) : (
                  <div className="text-xs text-muted">点击上方「⚡ 一键质检并导出」生成干净纯文本长文和每日微头条草稿。</div>
                )}
              </div>
            </div>
          </div>
        ) : (
          <div className="card p-48 text-center text-muted">请在左侧选择或新建一篇头条文章</div>
        )}
      </div>
    </div>
  );
};
