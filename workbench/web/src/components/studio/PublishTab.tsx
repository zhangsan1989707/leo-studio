import React, { Suspense, lazy, useState } from 'react';
import { api } from '../../api';
import { patchEpisode } from '../../store';
import type { EpisodeDetailResponse, EpisodeMeta, TaskRecord } from '../../types';
import { IconCheck, IconFolder, IconImage, IconPlay, IconRotateCcw, IconUploadCheck } from '../Icons';

const DouyinCliPublishPanel = lazy(() => import('./DouyinCliPublishPanel').then((m) => ({ default: m.DouyinCliPublishPanel })));
const Y2dToolsPanel = lazy(() => import('./Y2dToolsPanel').then((m) => ({ default: m.Y2dToolsPanel })));

interface Props {
  slug: string;
  isY2d: boolean;
  detail: EpisodeDetailResponse;
  draft: Record<string, any>;
  metaDraft: EpisodeMeta;
  dirty: boolean;
  hasVerticalVideo: boolean;
  hasLandscapeVideo: boolean;
  effectiveVideoAspect: 'vertical' | 'landscape';
  activeVideoUrl: string | null;
  activeVideoSizeMb: number;
  extraCovers: Array<{ label: string; name: string; url: string }>;
  effectiveDouyinTitle: string;
  effectiveShortTitle: string;
  effectiveTagsLine: string;
  effectivePinQuestion: string;
  shortTitleLen: number;
  shortTitleOk: boolean;
  onVideoAspectChange: (aspect: 'vertical' | 'landscape') => void;
  onSaveScript: () => Promise<boolean>;
  onSaveMeta: (next: EpisodeMeta, silent?: boolean) => Promise<void>;
  onMetaDraftChange: (next: EpisodeMeta) => void;
  onReloadEpisode: () => Promise<void>;
  onRebuildPublishInfo: () => Promise<void>;
  onStartRender: (slug: string, opts: { forceTts?: boolean }) => void;
  onStartCoverRender: (slug: string) => void;
  onStartY2dClip: (payload: { slug: string; start: number; end: number; line1: string; line2: string; tag?: string }) => void;
  onCleanY2dTemp: (slug: string) => void;
  onCopyText: (text: string, label: string) => void;
  onToast: (msg: string) => void;
  onTaskStarted?: (task: TaskRecord) => void;
}

export const PublishTab: React.FC<Props> = ({
  slug,
  isY2d,
  detail,
  draft,
  metaDraft,
  dirty,
  hasVerticalVideo,
  hasLandscapeVideo,
  effectiveVideoAspect,
  activeVideoUrl,
  activeVideoSizeMb,
  extraCovers,
  effectiveDouyinTitle,
  effectiveShortTitle,
  effectiveTagsLine,
  effectivePinQuestion,
  shortTitleLen,
  shortTitleOk,
  onVideoAspectChange,
  onSaveScript,
  onSaveMeta,
  onMetaDraftChange,
  onReloadEpisode,
  onRebuildPublishInfo,
  onStartRender,
  onStartCoverRender,
  onStartY2dClip,
  onCleanY2dTemp,
  onCopyText,
  onToast,
  onTaskStarted,
}) => {
  const [previewMode, setPreviewMode] = useState<'video' | 'cover'>('video');
  const [selectedCoverIdx, setSelectedCoverIdx] = useState(0);
  const [forceTts, setForceTts] = useState(false);
  const [confirmPublish, setConfirmPublish] = useState(false);
  const [rebuildingPub, setRebuildingPub] = useState(false);
  const [schedInputs, setSchedInputs] = useState<Record<'douyin' | 'wechat', string>>({
    douyin: metaDraft.platforms.douyin.scheduledAt || '',
    wechat: metaDraft.platforms.wechat.scheduledAt || '',
  });
  React.useEffect(() => {
    setSchedInputs({
      douyin: metaDraft.platforms.douyin.scheduledAt || '',
      wechat: metaDraft.platforms.wechat.scheduledAt || '',
    });
  }, [slug, metaDraft.platforms.douyin.scheduledAt, metaDraft.platforms.wechat.scheduledAt]);

  const summary = detail.summary;
  const isDocu = summary.pipeline === 'docu';
  const copyData = detail.publishCopy;
  const activeCover = extraCovers[selectedCoverIdx] || extraCovers[0] || null;
  const activeCoverUrl = activeCover?.url || summary.render.coverUrl || null;
  const isLandscapePreview =
    previewMode === 'video'
      ? effectiveVideoAspect === 'landscape'
      : Boolean(activeCover && /横屏|16:9|landscape|16x9|4:3|4x3/i.test(`${activeCover.label} ${activeCover.name}`));

  const handleRebuild = async () => {
    setRebuildingPub(true);
    try { await onRebuildPublishInfo(); } finally { setRebuildingPub(false); }
  };

  return (
    <div className="split-publish">
      {/* 左侧：成片/封面预览与快捷渲染 */}
      <div className="card flex-col gap-12">
        <div className="flex justify-between items-center">
          <div className="pill-group">
            <button className={`filter-pill ${previewMode === 'video' ? 'active' : ''}`} onClick={() => setPreviewMode('video')}>成片视频</button>
            <button className={`filter-pill ${previewMode === 'cover' ? 'active' : ''}`} onClick={() => setPreviewMode('cover')}>封面图</button>
          </div>
          {activeVideoSizeMb > 0 && <span className="badge badge-neutral">{activeVideoSizeMb} MB</span>}
        </div>

        {previewMode === 'video' && hasVerticalVideo && hasLandscapeVideo && (
          <div className="pill-group flex-wrap">
            <button className={`filter-pill ${effectiveVideoAspect === 'vertical' ? 'active' : ''}`} onClick={() => onVideoAspectChange('vertical')}>9:16 竖屏成片</button>
            <button className={`filter-pill ${effectiveVideoAspect === 'landscape' ? 'active' : ''}`} onClick={() => onVideoAspectChange('landscape')}>16:9 横屏成片</button>
          </div>
        )}

        {previewMode === 'cover' && extraCovers.length > 1 && (
          <div className="pill-group flex-wrap">
            {extraCovers.map((cov, idx) => (
              <button key={cov.name} className={`filter-pill ${selectedCoverIdx === idx ? 'active' : ''}`} onClick={() => setSelectedCoverIdx(idx)}>
                {cov.label}
              </button>
            ))}
          </div>
        )}

        <div className={`phone-frame ${isLandscapePreview ? 'landscape' : ''}`}>
          {previewMode === 'video' ? (
            activeVideoUrl ? <video key={activeVideoUrl} src={activeVideoUrl} controls playsInline /> : <div className="text-muted p-20 text-center">尚未渲染成片</div>
          ) : activeCoverUrl ? (
            <img src={activeCoverUrl} alt={activeCover?.label || '封面'} />
          ) : (
            <div className="text-muted p-20 text-center">尚未生成封面图</div>
          )}
        </div>

        <div className="card-subtle flex-col gap-8">
          {!isDocu && (
            <label className="flex items-center gap-8 text-sm cursor-pointer">
              <input type="checkbox" checked={forceTts} onChange={(e) => setForceTts(e.target.checked)} />
              强制重新合成配音（--force-tts）
            </label>
          )}
          <button
            className="btn btn-primary"
            onClick={async () => {
              if (dirty && !(await onSaveScript())) return;
              onStartRender(slug, { forceTts });
            }}
          >
            <IconPlay size={14} /> {summary.render.hasFinal ? '重新渲染成片与封面' : '首次渲染成片与封面'}
          </button>
          <div className="flex gap-8">
            <button
              className="btn btn-sm flex-1"
              onClick={async () => {
                try {
                  await api.openFolder(slug);
                  onToast(`📂 已在 Finder 打开 ${summary.render.outRelPath || slug}`);
                } catch (err: any) { onToast(`❌ ${err.message}`); }
              }}
            >
              <IconFolder size={13} /> 打开目录
            </button>
            <button
              className="btn btn-sm flex-1"
              onClick={async () => {
                if (dirty && !(await onSaveScript())) return;
                onStartCoverRender(slug);
              }}
            >
              <IconImage size={13} /> 重渲封面
            </button>
          </div>
          {summary.render.hasDuplicateOutDirs && (
            <div className="text-xs text-amber">⚠️ 检测到重复输出目录，建议点击左侧「整理目录」自动合并归位。</div>
          )}
        </div>
      </div>

      {/* 右侧：发布归档 + 抖音 CLI + 双平台打卡 + 5秒自检 + 一键复制 */}
      <div className="flex-col gap-16">
        <div className={`publish-platform-card ${summary.primaryPlatform === 'douyin' ? 'is-primary-douyin' : 'is-primary-wechat'}`}>
          <div className="flex justify-between items-center flex-wrap gap-10">
            <div>
              <div className="flex items-center gap-8">
                <span className={`badge ${summary.primaryPlatform === 'douyin' ? 'badge-douyin' : 'badge-wechat'}`}>
                  {summary.primaryPlatform === 'douyin' ? '📡 主发平台：抖音（开源项目）' : '💬 主发平台：微信视频号（科普）'}
                </span>
                <span className="ep-slug">📁 {summary.render.outRelPath || `out/${slug}`}</span>
              </div>
              <div className="text-sm text-muted mt-4">
                {(summary.render.outBucket || 'pending') === 'pending'
                  ? `手工上传完平台后，点右侧「标为已发并归档」自动将文件夹移入 out/已发布/${slug}-已发布`
                  : `✅ 已归档至 ${summary.render.outRelPath || `out/已发布/${slug}-已发布`}（已从待发队列移出，如需重发可点右侧「移回待发」）`}
              </div>
            </div>
            <div className="flex gap-8">
              {(summary.render.outBucket || 'pending') === 'pending' ? (
                confirmPublish ? (
                  <div className="confirm-inline">
                    <button
                      className={`btn btn-sm ${summary.primaryPlatform === 'douyin' ? 'btn-douyin-solid' : 'btn-wechat-solid'}`}
                      onClick={async () => {
                        setConfirmPublish(false);
                        try {
                          const res = await api.markPublished(slug, { platform: summary.primaryPlatform, moveDir: true });
                          if (res?.summary) patchEpisode(res.summary);
                          await onReloadEpisode();
                          onToast(res.movedTo ? `✅ 已标记发布并归档至 ${res.movedTo}` : '✅ 已标记发布');
                        } catch (err: any) { onToast(`❌ ${err.message}`); }
                      }}
                    >
                      <IconCheck size={13} /> 确认已发并归档
                    </button>
                    <button className="btn btn-sm btn-ghost" onClick={() => setConfirmPublish(false)}>取消</button>
                  </div>
                ) : (
                  <button
                    className={`btn btn-sm ${summary.primaryPlatform === 'douyin' ? 'btn-douyin' : 'btn-wechat'}`}
                    onClick={() => setConfirmPublish(true)}
                  >
                    <IconUploadCheck size={13} /> 标为已发并归档
                  </button>
                )
              ) : (
                <button
                  className="btn btn-sm"
                  onClick={async () => {
                    try {
                      const res = await api.unpublish(slug);
                      if (res?.summary) patchEpisode(res.summary);
                      await onReloadEpisode();
                      onToast(res.movedTo ? `↩️ 已移回 ${res.movedTo}` : '↩️ 已移回待发');
                    } catch (err: any) { onToast(`❌ ${err.message}`); }
                  }}
                >
                  <IconRotateCcw size={13} /> 移回待发
                </button>
              )}
            </div>
          </div>
        </div>

        <Suspense fallback={<div className="card p-24 text-muted">加载抖音发布台...</div>}>
          <DouyinCliPublishPanel
            slug={slug}
            douyinTitle={effectiveDouyinTitle}
            topic={String(draft.topic || '')}
            tags={copyData?.tags || (Array.isArray(draft.tags) ? draft.tags : [])}
            pinQuestion={effectivePinQuestion}
            hasFinal={summary.render.hasFinal}
            finalSizeMb={summary.render.finalSizeMb}
            actualDurationSec={summary.render.actualDurationSec}
            hasCover={summary.render.hasCover}
            coverUrl={summary.render.coverUrl}
            extraCovers={extraCovers}
            outRelPath={summary.render.outRelPath || `out/${slug}`}
            onToast={onToast}
            onTaskStarted={onTaskStarted}
            onCoverUpdated={onReloadEpisode}
          />
        </Suspense>

        <div className="card">
          <h3 className="card-title">📱 双平台发布状态打卡</h3>
          <div className="form-grid-2">
            {([['douyin', '抖音 (Douyin)'], ['wechat', '微信视频号 (WeChat Channels)']] as const).map(([plat, label]) => {
              const p = metaDraft.platforms[plat];
              const isSched = Boolean(p.scheduled) && !p.published;
              return (
                <div className="card-subtle flex-col gap-8" key={plat}>
                  <div className="flex justify-between items-center gap-8 flex-wrap">
                    <div className="flex items-center gap-6">
                      <strong>{label}</strong>
                      {p.published ? (
                        <span className="badge badge-ok">已发布</span>
                      ) : isSched ? (
                        <span className="badge badge-warn">已定时</span>
                      ) : (
                        <span className="badge badge-neutral">未发布</span>
                      )}
                    </div>
                    <button
                      className={`btn btn-sm ${p.published ? 'btn-green' : ''}`}
                      onClick={() => {
                        const nextPub = !p.published;
                        const today = new Date().toISOString().slice(0, 10);
                        onSaveMeta({
                          ...metaDraft,
                          platforms: {
                            ...metaDraft.platforms,
                            [plat]: {
                              ...p,
                              published: nextPub,
                              publishedAt: nextPub ? p.publishedAt || today : '',
                              scheduled: nextPub ? false : p.scheduled,
                              scheduledAt: nextPub ? '' : p.scheduledAt,
                            },
                          },
                        });
                      }}
                    >
                      {p.published ? '✅ 已发布' : '标记为已发布'}
                    </button>
                  </div>

                  {!p.published && (
                    <div className="flex-col gap-6">
                      <div className="flex gap-6 items-center flex-wrap">
                        <input
                          className="input input-compact"
                          style={{ flex: 1, minWidth: 160 }}
                          placeholder="定时时间，如 2026-12-20 10:30（留空则待核实）"
                          value={schedInputs[plat] || ''}
                          onChange={(e) => setSchedInputs((prev) => ({ ...prev, [plat]: e.target.value }))}
                        />
                        <button
                          className={`btn btn-sm ${isSched ? 'btn-primary' : ''}`}
                          onClick={() =>
                            onSaveMeta({
                              ...metaDraft,
                              platforms: {
                                ...metaDraft.platforms,
                                [plat]: {
                                  ...p,
                                  published: false,
                                  publishedAt: '',
                                  scheduled: true,
                                  scheduledAt: (schedInputs[plat] || '').trim(),
                                },
                              },
                            })
                          }
                        >
                          {isSched ? '⏰ 更新定时' : '⏰ 标记已定时'}
                        </button>
                        {isSched && (
                          <button
                            className="btn btn-sm"
                            onClick={() => {
                              setSchedInputs((prev) => ({ ...prev, [plat]: '' }));
                              onSaveMeta({
                                ...metaDraft,
                                platforms: {
                                  ...metaDraft.platforms,
                                  [plat]: {
                                    ...p,
                                    scheduled: false,
                                    scheduledAt: '',
                                  },
                                },
                              });
                            }}
                          >
                            取消定时
                          </button>
                        )}
                      </div>
                      {isSched && (
                        <div className="text-xs text-muted">
                          定时状态不计入今日实发，待线上同步确认真实发布后自动转正{p.scheduledAt ? `（预定：${p.scheduledAt}）` : '（原定时时间待核实）'}。
                        </div>
                      )}
                    </div>
                  )}

                  <div className="form-grid-2">
                    <input
                      type="date"
                      className="input input-compact"
                      value={p.publishedAt || ''}
                      onChange={(e) => onSaveMeta({ ...metaDraft, platforms: { ...metaDraft.platforms, [plat]: { ...p, publishedAt: e.target.value } } }, true)}
                    />
                    <input
                      className="input input-compact"
                      placeholder="作品链接（可选）"
                      value={p.url || ''}
                      onChange={(e) => onMetaDraftChange({ ...metaDraft, platforms: { ...metaDraft.platforms, [plat]: { ...p, url: e.target.value } } })}
                      onBlur={() => onSaveMeta(metaDraft, true)}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div className="card">
          <h3 className="card-title">✅ 发布前 5 秒红线自检</h3>
          <div className="checklist-grid">
            {([
              ['titleChecked', '标题无错字、无空标题'],
              ['shortTitleChecked', `视频号短标题 6~16 字（当前 ${shortTitleLen} 字）`],
              ['tagsClean', '无英文 slug / 无 #作品由ai生成 标签'],
              ['aiDeclareChecked', '如需 AI 声明，仅在平台「自主声明」勾选'],
              ['pinCommentReady', '发布后 1 分钟内发置顶首评'],
            ] as const).map(([key, text]) => (
              <label key={key} className="card-subtle flex items-center gap-8 cursor-pointer text-sm">
                <input
                  type="checkbox"
                  checked={!!metaDraft.checklist[key]}
                  onChange={(e) => onSaveMeta({ ...metaDraft, checklist: { ...metaDraft.checklist, [key]: e.target.checked } }, true)}
                />
                <span>{text}</span>
              </label>
            ))}
          </div>
        </div>

        <div className="card flex-col gap-10">
          <div className="flex justify-between items-center">
            <h3 className="m-0 text-md">📋 双平台一键复制台</h3>
            <button className="btn btn-sm" disabled={rebuildingPub} onClick={handleRebuild}>
              {rebuildingPub ? '生成中...' : '🔄 0.1秒重建发布文案'}
            </button>
          </div>

          {[
            { label: '抖音主标题', val: effectiveDouyinTitle, empty: '(未填)', cls: 'fw-medium' },
            { label: `微信视频号短标题（${shortTitleLen} 字 · 要求 6~16 字）`, val: effectiveShortTitle, empty: '(未填，请在脚本页补充)', cls: 'fw-medium', labelCls: shortTitleOk ? 'text-green' : 'text-red' },
            { label: '精准话题标签', val: effectiveTagsLine, empty: '(未设置)', cls: 'text-accent fw-medium' },
            { label: '置顶首评话术（发布后 1 分钟内发）', val: effectivePinQuestion, empty: '(未设置)', cls: '' },
            ...(copyData?.followupComment ? [{ label: '补充二评 / 追评话术', val: copyData.followupComment, empty: '', cls: '' }] : []),
            ...(copyData?.chaptersText ? [{ label: '抖音 / 视频号章节时间轴', val: copyData.chaptersText, empty: '', cls: 'text-xs' }] : []),
            ...(copyData?.bgmTip ? [{ label: '推荐 BGM 贴士', val: copyData.bgmTip, empty: '', cls: 'text-xs text-muted' }] : []),
          ].map((row) => (
            <div className="copy-row" key={row.label}>
              <div>
                <div className={`text-xs ${row.labelCls || 'text-muted'}`}>{row.label}</div>
                <div className={row.cls} style={{ whiteSpace: 'pre-wrap' }}>{row.val || row.empty}</div>
              </div>
              <button className="btn btn-sm" disabled={!row.val} onClick={() => onCopyText(row.val, row.label)}>复制</button>
            </div>
          ))}

          {detail.publishInfoText && (
            <div className="field mt-4">
              <div className="field-label">
                <span>完整发布文案（douyin_publish_info.txt）</span>
                <button className="btn btn-sm" onClick={() => onCopyText(detail.publishInfoText, '抖音完整发布文案')}>复制全文</button>
              </div>
              <textarea className="textarea textarea-mono min-h-200" readOnly value={detail.publishInfoText} />
            </div>
          )}

          {detail.wechatPublishInfoText && (
            <div className="field mt-4">
              <div className="field-label">
                <span>微信视频号发布文案（wechat_publish_info.txt）</span>
                <button className="btn btn-sm" onClick={() => onCopyText(detail.wechatPublishInfoText || '', '视频号完整发布文案')}>复制全文</button>
              </div>
              <textarea className="textarea textarea-mono min-h-200" readOnly value={detail.wechatPublishInfoText} />
            </div>
          )}
        </div>

        {isY2d && (
          <Suspense fallback={<div className="card p-24 text-muted">加载 y2d 工具...</div>}>
            <Y2dToolsPanel slug={slug} hasFinal={summary.render.hasFinal} onStartClip={onStartY2dClip} onCleanTemp={onCleanY2dTemp} />
          </Suspense>
        )}
      </div>
    </div>
  );
};
