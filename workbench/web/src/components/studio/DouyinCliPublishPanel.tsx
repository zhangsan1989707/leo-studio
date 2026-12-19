import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../../api';
import { useStore } from '../../store';
import type { TaskRecord } from '../../types';
import {
  IconCheck,
  IconImage,
  IconRefresh,
  IconRotateCcw,
  IconSend,
  IconUploadCheck,
  IconX,
} from '../Icons';

interface Props {
  slug: string;
  douyinTitle: string;
  topic: string;
  tags: string[];
  pinQuestion: string;
  hasFinal: boolean;
  finalSizeMb: number;
  actualDurationSec: number | null;
  hasCover: boolean;
  coverUrl?: string | null;
  extraCovers?: Array<{ label: string; name: string; url: string }>;
  outRelPath: string;
  onToast: (msg: string) => void;
  onTaskStarted?: (task: TaskRecord) => void;
  onCoverUpdated?: () => void;
}

interface ScheduleItem {
  id: string;
  slug: string;
  scheduledAt: string;
  scheduledTs: number;
  status: 'scheduled' | 'triggering' | 'triggered' | 'failed' | 'cancelled';
  createdAt: string;
  taskId?: string;
  error?: string;
  payload: {
    text: string;
    useCover: boolean;
    coverName?: string;
    coverTsp?: number | null;
    privateStatus: 0 | 1 | 2;
    comment?: string;
    autoArchive?: boolean;
  };
}

/**
 * 强制确保每个 #话题标签 后面都跟一个半角空格（含最后一个标签末尾），
 * 避免抖音发布后话题标签无法生效。
 */
export function ensureHashtagSpaces(raw: string): string {
  if (!raw) return '';
  let out = raw.replace(/#([^\s#]+)/g, '#$1 ');
  out = out
    .split('\n')
    .map((line) => {
      const keepTrailing = line.endsWith(' ');
      const collapsed = line.replace(/ {2,}/g, ' ').trim();
      return keepTrailing && collapsed ? `${collapsed} ` : collapsed;
    })
    .join('\n')
    .replace(/^\n+/, '');
  if (/#[^\s#]+$/.test(out)) {
    out += ' ';
  }
  return out;
}

function buildAutoDouyinText(title: string, topic: string, tags: string[]): string {
  const cleanTitle = title.trim();
  const cleanTopic = topic.trim();
  const cleanTags = tags
    .map((t) => String(t).replace(/^#/, '').trim())
    .filter(Boolean)
    .slice(0, 5);
  const tagsLine = cleanTags.map((t) => `#${t} `).join('');

  const parts: string[] = [];
  if (cleanTitle) parts.push(cleanTitle);
  if (cleanTopic && cleanTopic !== cleanTitle) parts.push(cleanTopic);
  const body = parts.join('\n');
  if (tagsLine) {
    return ensureHashtagSpaces(body ? `${body}\n\n${tagsLine}` : tagsLine);
  }
  return body;
}

function toLocalDatetimeValue(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function buildNextSlot(hour: number, minute: number): string {
  const now = new Date();
  const target = new Date(now.getFullYear(), now.getMonth(), now.getDate(), hour, minute, 0, 0);
  if (target.getTime() <= now.getTime() + 60_000) {
    target.setDate(target.getDate() + 1);
  }
  return toLocalDatetimeValue(target);
}

export const DouyinCliPublishPanel: React.FC<Props> = ({
  slug,
  douyinTitle,
  topic,
  tags,
  pinQuestion,
  hasFinal,
  finalSizeMb,
  actualDurationSec,
  hasCover,
  coverUrl,
  extraCovers = [],
  outRelPath,
  onToast,
  onTaskStarted,
  onCoverUpdated,
}) => {
  const [authLoading, setAuthLoading] = useState(false);
  const [auth, setAuth] = useState<{
    installed: boolean;
    loggedIn: boolean;
    canPublish?: boolean;
    credentialStatus: string;
    openId?: string;
    expiresAt?: string;
    error?: string;
  } | null>(null);

  const [qrState, setQrState] = useState<{
    qrUrl: string | null;
    expiresAt: string;
    verificationUrl: string;
  } | null>(null);
  const [loginBusy, setLoginBusy] = useState(false);

  // 自动预填表单状态
  const [text, setText] = useState('');
  const [coverMode, setCoverMode] = useState<'image' | 'frame'>(hasCover ? 'image' : 'frame');
  const [selectedCoverName, setSelectedCoverName] = useState<string>('');
  const [uploadedCover, setUploadedCover] = useState<{ name: string; url: string } | null>(null);
  const [uploadingCover, setUploadingCover] = useState(false);
  const [coverTsp, setCoverTsp] = useState<string>('1.0');
  const coverInputRef = useRef<HTMLInputElement | null>(null);

  const [publishTiming, setPublishTiming] = useState<'now' | 'scheduled'>('now');
  const [scheduledAt, setScheduledAt] = useState<string>(() => buildNextSlot(19, 0));
  const [schedules, setSchedules] = useState<ScheduleItem[]>([]);

  const [privateStatus, setPrivateStatus] = useState<0 | 1 | 2>(0);
  const [sendComment, setSendComment] = useState(true);
  const [commentText, setCommentText] = useState('');
  const [autoArchive, setAutoArchive] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [confirmNowPublish, setConfirmNowPublish] = useState(false);
  const seenTriggeredRef = useRef<Set<string>>(new Set());

  const autoFill = useCallback(() => {
    setText(buildAutoDouyinText(douyinTitle, topic, tags));
    setCoverMode(hasCover ? 'image' : 'frame');
    setSelectedCoverName(extraCovers[0]?.name || '');
    setUploadedCover(null);
    setCommentText(pinQuestion.trim());
    setSendComment(Boolean(pinQuestion.trim()));
    setConfirmNowPublish(false);
  }, [douyinTitle, topic, tags, hasCover, extraCovers, pinQuestion]);

  const autoFillRef = useRef(autoFill);
  autoFillRef.current = autoFill;

  // 仅在切换剧集 slug 时自动预填，避免父组件重渲染静默覆盖用户正在编辑的文案
  useEffect(() => {
    autoFillRef.current();
    seenTriggeredRef.current = new Set();
  }, [slug]);

  useEffect(() => {
    if (!confirmNowPublish) return;
    const t = setTimeout(() => setConfirmNowPublish(false), 6000);
    return () => clearTimeout(t);
  }, [confirmNowPublish]);

  const onTaskStartedRef = useRef(onTaskStarted);
  onTaskStartedRef.current = onTaskStarted;

  const onToastRef = useRef(onToast);
  onToastRef.current = onToast;

  const refreshAuth = useCallback(async () => {
    setAuthLoading(true);
    try {
      const res = await api.getDouyinAuthStatus();
      setAuth(res);
      if (res.loggedIn) {
        setQrState(null);
      }
    } catch (err: any) {
      onToastRef.current(`查询抖音登录状态失败：${err.message}`);
    } finally {
      setAuthLoading(false);
    }
  }, []);

  const refreshSchedules = useCallback(async () => {
    try {
      const res = await api.listDouyinSchedules(slug);
      const list = res.schedules || [];
      setSchedules(list);
      // 若定时任务刚刚被后台触发，自动拉取并挂载到右下角任务抽屉展示实时日志
      for (const job of list) {
        if (job.status === 'triggered' && job.taskId && !seenTriggeredRef.current.has(job.id)) {
          seenTriggeredRef.current.add(job.id);
          try {
            const task = await api.getTask(job.taskId, 0);
            if (task.status === 'running' || task.status === 'queued') {
              onTaskStartedRef.current?.(task);
            }
          } catch {
            // ignore
          }
        }
      }
    } catch {
      // ignore if backend not restarted yet
    }
  }, [slug]);

  const scheduleVersion = useStore((s) => s.scheduleVersion);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

  useEffect(() => {
    refreshSchedules();
  }, [refreshSchedules, scheduleVersion]);

  const handleBeginLogin = async (force = false) => {
    setLoginBusy(true);
    try {
      const res = await api.beginDouyinLogin(force);
      if (res.status === 'success') {
        setQrState(null);
        await refreshAuth();
        onToast('✅ 已复用有效抖音登录态');
      } else if (res.hasQr && res.qrUrl) {
        setQrState({
          qrUrl: res.qrUrl,
          expiresAt: res.expiresAt,
          verificationUrl: res.verificationUrl,
        });
        onToast('📱 请使用抖音 App 扫一扫下方二维码，扫码确认后点「我已扫码确认」');
      } else {
        onToast(`❌ 发起扫码失败：${res.error || '未返回二维码'}`);
      }
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    } finally {
      setLoginBusy(false);
    }
  };

  const handleCompleteLogin = async () => {
    setLoginBusy(true);
    try {
      const res = await api.completeDouyinLogin();
      if (res.loggedIn) {
        setQrState(null);
        await refreshAuth();
        onToast('✅ 抖音 CLI 授权登录成功！');
      } else {
        onToast(`⏳ 当前状态：${res.status === 'pending' ? '等待手机端确认授权' : res.error || res.status}`);
      }
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    } finally {
      setLoginBusy(false);
    }
  };

  const handleUploadCover = async (file: File) => {
    setUploadingCover(true);
    try {
      const res = await api.uploadDouyinCover(slug, file);
      setUploadedCover({ name: res.coverName, url: res.coverUrl });
      setSelectedCoverName(res.coverName);
      setCoverMode('image');
      onCoverUpdated?.();
      onToast(`✅ 封面已更新：${res.coverName}`);
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    } finally {
      setUploadingCover(false);
    }
  };

  const activeCoverUrl = useMemo(() => {
    if (uploadedCover) return uploadedCover.url;
    if (selectedCoverName) {
      const hit = extraCovers.find((c) => c.name === selectedCoverName);
      if (hit) return hit.url;
    }
    return coverUrl || null;
  }, [uploadedCover, selectedCoverName, extraCovers, coverUrl]);

  const activeCoverLabel = useMemo(() => {
    if (uploadedCover) return uploadedCover.name;
    if (selectedCoverName) return selectedCoverName;
    return `${slug}_cover.jpeg`;
  }, [uploadedCover, selectedCoverName, slug]);

  const hasAnyCover = Boolean(hasCover || uploadedCover);

  const normalizedPreview = useMemo(() => ensureHashtagSpaces(text), [text]);
  const parsedHashtags = useMemo(() => {
    const matches = normalizedPreview.match(/#[^\s#]+ /g) || [];
    return matches.map((m) => m.trim());
  }, [normalizedPreview]);
  const missingSpaceTags = useMemo(() => {
    const allTags = text.match(/#[^\s#]+/g) || [];
    const spacedTags = text.match(/#[^\s#]+ /g) || [];
    return allTags.length > spacedTags.length;
  }, [text]);

  const hoursUntilScheduled = useMemo(() => {
    if (publishTiming !== 'scheduled' || !scheduledAt) return 0;
    const ts = Date.parse(scheduledAt);
    if (Number.isNaN(ts)) return 0;
    return (ts - Date.now()) / 3600_000;
  }, [publishTiming, scheduledAt]);

  const handlePublish = async (dryRun: boolean) => {
    const finalText = ensureHashtagSpaces(text);
    if (!finalText.trim()) {
      onToast('投稿文案不能为空');
      return;
    }
    if (finalText.length > 1000) {
      onToast(`文案共 ${finalText.length} 字，超过抖音 1000 字限制`);
      return;
    }

    const useCover = coverMode === 'image' && hasAnyCover;
    const parsedTsp = coverMode === 'frame' && coverTsp.trim() !== '' ? Number(coverTsp) : null;
    if (coverMode === 'frame' && parsedTsp !== null && (Number.isNaN(parsedTsp) || parsedTsp < 0)) {
      onToast('请输入有效的封面抽帧秒数（≥ 0）');
      return;
    }

    // 定时发布模式（非 Dry-Run）
    if (!dryRun && publishTiming === 'scheduled') {
      if (!scheduledAt) {
        onToast('请选择定时发布时间');
        return;
      }
      const ts = Date.parse(scheduledAt);
      if (Number.isNaN(ts) || ts <= Date.now() + 15_000) {
        onToast('定时发布时间必须晚于当前时间');
        return;
      }
      setSubmitting(true);
      try {
        if (finalText !== text) setText(finalText);
        const res = await api.scheduleDouyinCli(slug, {
          scheduledAt,
          text: finalText,
          useCover,
          coverName: useCover ? (uploadedCover?.name || selectedCoverName || undefined) : undefined,
          coverTsp: parsedTsp,
          privateStatus,
          comment: sendComment ? commentText.trim() : '',
          autoArchive,
        });
        await refreshSchedules();
        onToast(`⏰ 已预约 ${res.schedule.scheduledAt} 自动通过 CLI 投稿到抖音`);
      } catch (err: any) {
        onToast(`❌ 预约失败：${err.message}`);
      } finally {
        setSubmitting(false);
      }
      return;
    }

    setConfirmNowPublish(false);
    setSubmitting(true);
    try {
      if (finalText !== text) {
        setText(finalText);
      }
      const res = await api.publishDouyinCli(slug, {
        text: finalText,
        useCover,
        coverName: useCover ? (uploadedCover?.name || selectedCoverName || undefined) : undefined,
        coverTsp: parsedTsp,
        privateStatus,
        comment: sendComment ? commentText.trim() : '',
        autoArchive: dryRun ? false : autoArchive,
        dryRun,
      });
      onTaskStarted?.(res.task);
      onToast(dryRun ? `🧪 已启动抖音 CLI 本地预演：${slug}` : `🚀 已启动抖音 CLI 上传投稿：${slug}`);
    } catch (err: any) {
      onToast(`❌ ${err.message}`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancelSchedule = async (jobId: string) => {
    try {
      await api.cancelDouyinSchedule(jobId);
      await refreshSchedules();
      onToast('已取消该定时发布预约');
    } catch (err: any) {
      onToast(`❌ 取消失败：${err.message}`);
    }
  };

  const pendingSchedules = schedules.filter((s) => s.status === 'scheduled' || s.status === 'triggering');
  const recentSchedules = schedules.filter((s) => s.status !== 'scheduled' && s.status !== 'triggering').slice(0, 3);

  return (
    <div className="card flex-col gap-12" style={{ borderColor: 'rgba(255, 230, 0, 0.35)' }}>
      <div className="flex justify-between items-center flex-wrap gap-8">
        <div>
          <div className="flex items-center gap-8 flex-wrap">
            <h3 className="m-0 text-md">抖音官方 CLI 一键发布台 (douyin-open-cli)</h3>
            {authLoading ? (
              <span className="badge badge-neutral">检测授权中...</span>
            ) : !auth?.installed ? (
              <span className="badge badge-err">未检测到 CLI</span>
            ) : auth.loggedIn ? (
              <span className="badge badge-ok">已授权登录</span>
            ) : (
              <span className="badge badge-warn">未登录 / 24h已过期</span>
            )}
          </div>
          <p className="page-subtitle" style={{ marginTop: 4 }}>
            自动预填成片、封面、标题简介与话题标签（每个 #标签 后强制补空格防失效），支持立即投稿或本地定时自动投稿
          </p>
        </div>

        <div className="flex gap-6 flex-wrap">
          <button className="btn btn-sm" disabled={authLoading} onClick={refreshAuth}>
            <IconRefresh size={13} />
            刷新登录态
          </button>
          {auth?.installed && !auth.loggedIn && (
            <button className="btn btn-sm btn-primary" disabled={loginBusy} onClick={() => handleBeginLogin(false)}>
              {loginBusy ? '生成二维码...' : '抖音扫码登录'}
            </button>
          )}
          {auth?.installed && auth.loggedIn && (
            <button
              className="btn btn-sm btn-ghost"
              disabled={loginBusy}
              onClick={async () => {
                setLoginBusy(true);
                try {
                  await api.logoutDouyin();
                  await refreshAuth();
                  onToast('已退出抖音 CLI 登录');
                } catch (err: any) {
                  onToast(`❌ 退出登录失败：${err?.message || '未知错误'}`);
                } finally {
                  setLoginBusy(false);
                }
              }}
            >
              退出登录
            </button>
          )}
        </div>
      </div>

      {/* 页内二维码扫码区 */}
      {qrState && qrState.qrUrl && (
        <div className="card-subtle flex items-center gap-16 flex-wrap" style={{ padding: 14 }}>
          <img
            src={qrState.qrUrl}
            alt="抖音登录二维码"
            style={{ width: 156, height: 156, borderRadius: 8, background: '#fff', padding: 6 }}
          />
          <div className="flex-1 flex-col gap-8" style={{ minWidth: 220 }}>
            <div className="fw-strong">请用抖音 App「扫一扫」完成授权（有效期约 24 小时）</div>
            <div className="text-xs text-muted">
              使用前请知悉{' '}
              <a
                href="https://lf3-cdn-tos.draftstatic.com/obj/ies-hotsoon-draft/microapp/86028a46-aa98-44d8-96eb-7b6add11cbe9.html"
                target="_blank"
                rel="noreferrer"
                style={{ color: 'var(--accent)' }}
              >
                抖音 CLI 开放接口使用说明
              </a>
              {qrState.expiresAt ? ` · 二维码过期：${qrState.expiresAt}` : ''}
            </div>
            <div className="flex gap-8">
              <button className="btn btn-sm btn-green" disabled={loginBusy} onClick={handleCompleteLogin}>
                <IconCheck size={13} />
                {loginBusy ? '核对中...' : '我已在手机确认授权'}
              </button>
              <button className="btn btn-sm" disabled={loginBusy} onClick={() => handleBeginLogin(true)}>
                刷新二维码
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 成片 + 可视化封面配置 */}
      <div className="form-grid-2">
        <div className="card-subtle text-sm flex-col justify-between gap-8">
          <div>
            <div className="text-xs text-muted mb-4">成片文件（自动定位）</div>
            <div className="fw-medium break-all">
              {hasFinal ? `${outRelPath}/${slug}_final.mp4` : '尚未渲染成片'}
            </div>
          </div>
          {hasFinal && (
            <div className="text-xs text-faint">
              {finalSizeMb} MB{actualDurationSec ? ` · 时长 ${actualDurationSec}s` : ''}
            </div>
          )}
        </div>

        <div className="card-subtle text-sm flex gap-10 items-start">
          {/* 3:4 封面缩略图 */}
          <div
            style={{
              width: 54,
              height: 72,
              borderRadius: 6,
              overflow: 'hidden',
              background: 'var(--surface-2)',
              border: '1px solid var(--border)',
              flexShrink: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: 'var(--muted)',
              fontSize: 10,
              textAlign: 'center',
            }}
          >
            {coverMode === 'image' && activeCoverUrl ? (
              <img
                src={activeCoverUrl}
                alt="封面预览"
                style={{ width: '100%', height: '100%', objectFit: 'cover' }}
              />
            ) : (
              <span>{coverMode === 'frame' ? `${coverTsp || '0'}s 帧` : '无封面'}</span>
            )}
          </div>

          <div className="flex-1 flex-col gap-6 min-w-0">
            <div className="flex items-center justify-between gap-6 flex-wrap">
              <span className="text-xs text-muted">封面设置</span>
              <div className="pill-group">
                <button
                  type="button"
                  className={`filter-pill ${coverMode === 'image' ? 'active' : ''}`}
                  style={{ height: 22, padding: '0 7px', fontSize: 11 }}
                  onClick={() => setCoverMode('image')}
                >
                  自定义封面图
                </button>
                <button
                  type="button"
                  className={`filter-pill ${coverMode === 'frame' ? 'active' : ''}`}
                  style={{ height: 22, padding: '0 7px', fontSize: 11 }}
                  onClick={() => setCoverMode('frame')}
                >
                  视频抽帧
                </button>
              </div>
            </div>

            {coverMode === 'image' ? (
              <div className="flex-col gap-6">
                <div className="flex items-center gap-6 flex-wrap">
                  {extraCovers.length > 1 ? (
                    <select
                      className="select"
                      style={{ height: 26, fontSize: 11.5, flex: 1, minWidth: 110 }}
                      value={selectedCoverName || extraCovers[0]?.name || ''}
                      onChange={(e) => {
                        setUploadedCover(null);
                        setSelectedCoverName(e.target.value);
                      }}
                    >
                      {extraCovers.map((c) => (
                        <option key={c.name} value={c.name}>
                          {c.label} ({c.name})
                        </option>
                      ))}
                      {uploadedCover && !extraCovers.some((c) => c.name === uploadedCover.name) && (
                        <option value={uploadedCover.name}>已上传 ({uploadedCover.name})</option>
                      )}
                    </select>
                  ) : (
                    <span className="text-xs truncate flex-1" title={activeCoverLabel}>
                      {hasAnyCover ? activeCoverLabel : '未检测到默认封面，可手动上传'}
                    </span>
                  )}

                  <input
                    ref={coverInputRef}
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) handleUploadCover(f);
                      e.target.value = '';
                    }}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ height: 26, padding: '0 8px', fontSize: 11.5 }}
                    disabled={uploadingCover}
                    onClick={() => coverInputRef.current?.click()}
                  >
                    <IconImage size={12} />
                    {uploadingCover ? '上传中...' : hasAnyCover ? '替换封面' : '上传封面'}
                  </button>
                </div>
              </div>
            ) : (
              <div className="flex items-center gap-6 flex-wrap">
                <span className="text-xs text-muted">第</span>
                <input
                  type="number"
                  step="0.1"
                  min="0"
                  max={actualDurationSec || 900}
                  className="input"
                  style={{ width: 68, height: 26, padding: '0 7px', fontSize: 12 }}
                  value={coverTsp}
                  onChange={(e) => setCoverTsp(e.target.value)}
                />
                <span className="text-xs text-muted">秒</span>
                {['0.5', '1.5', '3.0'].map((sec) => (
                  <button
                    key={sec}
                    type="button"
                    className="btn btn-sm btn-ghost"
                    style={{ height: 24, padding: '0 6px', fontSize: 11 }}
                    onClick={() => setCoverTsp(sec)}
                  >
                    {sec}s
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 自动预填完整投稿文案 */}
      <div className="field">
        <div className="field-label">
          <span>完整投稿文案（标题 + 简介 + #话题标签，支持直接修改）</span>
          <div className="flex items-center gap-8">
            <span style={{ color: normalizedPreview.length > 1000 ? 'var(--red)' : 'var(--muted-2)' }}>
              {normalizedPreview.length} / 1000 字
            </span>
            <button type="button" className="btn btn-sm btn-ghost" onClick={autoFill}>
              <IconRotateCcw size={12} />
              重置自动预填
            </button>
            {missingSpaceTags && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setText(ensureHashtagSpaces(text))}
              >
                补齐 #标签 空格
              </button>
            )}
          </div>
        </div>
        <textarea
          className="textarea"
          style={{ minHeight: 110 }}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="自动填入抖音主标题、简介与带空格的 #话题标签 "
        />
        <div className="flex items-center gap-6 flex-wrap mt-4">
          <span className="text-xs text-muted">将生效话题（每个标签后自动带空格）：</span>
          {parsedHashtags.length > 0 ? (
            parsedHashtags.map((t, i) => (
              <span className="badge badge-accent" key={`${t}-${i}`}>
                {t}␣
              </span>
            ))
          ) : (
            <span className="text-xs text-amber">未检测到 #话题标签</span>
          )}
        </div>
      </div>

      {/* 发布时机（立即 / 本地定时） */}
      <div className="card-subtle flex-col gap-10">
        <div className="flex items-center justify-between flex-wrap gap-8">
          <div className="flex items-center gap-8">
            <span className="text-sm fw-medium">发布时机</span>
            <div className="pill-group">
              <button
                type="button"
                className={`filter-pill ${publishTiming === 'now' ? 'active' : ''}`}
                onClick={() => setPublishTiming('now')}
              >
                立即发布
              </button>
              <button
                type="button"
                className={`filter-pill ${publishTiming === 'scheduled' ? 'active-douyin' : ''}`}
                onClick={() => setPublishTiming('scheduled')}
              >
                定时发布（本地自动触发）
              </button>
            </div>
          </div>

          {publishTiming === 'scheduled' && (
            <div className="flex items-center gap-4 flex-wrap">
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={() => setScheduledAt(buildNextSlot(12, 30))}
              >
                12:30 午间窗
              </button>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={() => setScheduledAt(buildNextSlot(19, 0))}
              >
                19:00 晚间窗
              </button>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={() => setScheduledAt(buildNextSlot(20, 30))}
              >
                20:30 黄金窗
              </button>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={() => setScheduledAt(toLocalDatetimeValue(new Date(Date.now() + 3600_000)))}
              >
                1 小时后
              </button>
            </div>
          )}
        </div>

        {publishTiming === 'scheduled' && (
          <div className="flex items-center gap-12 flex-wrap">
            <input
              type="datetime-local"
              className="input"
              style={{ width: 215, height: 32, padding: '0 10px' }}
              value={scheduledAt}
              onChange={(e) => setScheduledAt(e.target.value)}
            />
            <span className="text-xs text-muted flex-1" style={{ minWidth: 200 }}>
              由本地工作台后台到点自动调用 CLI 上传投稿，请保持 Mac 唤醒与工作台运行。
              {hoursUntilScheduled > 20 && (
                <strong className="text-amber"> 预约超过 20 小时，请留意 CLI 24h 登录态是否过期。</strong>
              )}
            </span>
          </div>
        )}
      </div>

      {/* 可见范围 + 自动归档 */}
      <div className="form-grid-2">
        <label className="field">
          <span className="field-label">可见范围 (private_status)</span>
          <select
            className="select"
            value={privateStatus}
            onChange={(e) => setPrivateStatus(Number(e.target.value) as 0 | 1 | 2)}
          >
            <option value={0}>0 · 全部人可见（正式发布）</option>
            <option value={1}>1 · 仅自己可见（首次测试推荐）</option>
            <option value={2}>2 · 好友可见</option>
          </select>
        </label>

        <div className="field">
          <span className="field-label">发布后自动联动</span>
          <label className="card-subtle flex items-center gap-8 cursor-pointer text-sm" style={{ padding: '7px 10px' }}>
            <input
              type="checkbox"
              checked={autoArchive}
              onChange={(e) => setAutoArchive(e.target.checked)}
            />
            <span>投稿成功后自动归档至 out/已发布/{slug}-已发布</span>
          </label>
        </div>
      </div>

      <div className="field">
        <label className="flex items-center gap-8 text-sm cursor-pointer mb-4">
          <input
            type="checkbox"
            checked={sendComment}
            onChange={(e) => setSendComment(e.target.checked)}
          />
          <span>投稿成功后自动发一条互动首评 (comment create)</span>
        </label>
        {sendComment && (
          <input
            className="input"
            value={commentText}
            onChange={(e) => setCommentText(e.target.value)}
            placeholder="自动填入当前剧集 pinQuestion 互动首评"
          />
        )}
      </div>

      {/* 已预约的定时任务列表 */}
      {(pendingSchedules.length > 0 || recentSchedules.length > 0) && (
        <div className="card-subtle flex-col gap-8">
          <div className="text-xs fw-medium text-muted">
            本期定时发布队列（{pendingSchedules.length} 个待执行）
          </div>
          {[...pendingSchedules, ...recentSchedules].map((job) => (
            <div key={job.id} className="flex items-center justify-between gap-8 flex-wrap text-sm">
              <div className="flex items-center gap-8 flex-wrap">
                <span
                  className={`badge ${
                    job.status === 'scheduled'
                      ? 'badge-douyin'
                      : job.status === 'triggered'
                      ? 'badge-ok'
                      : job.status === 'failed'
                      ? 'badge-err'
                      : 'badge-neutral'
                  }`}
                >
                  {job.status === 'scheduled'
                    ? '待执行'
                    : job.status === 'triggering'
                    ? '触发中'
                    : job.status === 'triggered'
                    ? '已触发投稿'
                    : job.status === 'failed'
                    ? '触发失败'
                    : '已取消'}
                </span>
                <span className="font-mono text-xs">{job.scheduledAt}</span>
                <span className="text-xs text-muted">
                  {job.payload.useCover
                    ? `自定义封面${job.payload.coverName ? ` (${job.payload.coverName})` : ''}`
                    : job.payload.coverTsp != null
                    ? `第 ${job.payload.coverTsp}s 抽帧`
                    : '默认帧'}
                </span>
                {job.error && <span className="text-xs text-red">{job.error}</span>}
              </div>
              {job.status === 'scheduled' && (
                <button
                  type="button"
                  className="btn btn-sm btn-ghost-danger"
                  onClick={() => handleCancelSchedule(job.id)}
                >
                  <IconX size={12} />
                  取消预约
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      {/* 执行按钮 */}
      <div className="flex justify-between items-center flex-wrap gap-8">
        <span className="text-xs text-muted">
          {publishTiming === 'scheduled'
            ? '预约后保存在 episodes/douyin_schedules.json，重启工作台仍有效'
            : '点击正式投稿前会弹窗确认；过程日志将在右下角任务抽屉实时展示'}
        </span>
        <div className="flex gap-8">
          <button
            className="btn btn-sm"
            disabled={!hasFinal || submitting}
            onClick={() => handlePublish(true)}
          >
            本地预演 (Dry-Run)
          </button>
          {publishTiming === 'now' && confirmNowPublish ? (
            <div className="confirm-inline">
              <button
                className="btn btn-sm btn-douyin-solid"
                disabled={!hasFinal || submitting || !auth?.installed}
                onClick={() => handlePublish(false)}
              >
                <IconCheck size={13} />
                {submitting ? '提交中...' : '确认正式发布'}
              </button>
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={() => setConfirmNowPublish(false)}
              >
                取消
              </button>
            </div>
          ) : (
            <button
              className={`btn btn-sm ${publishTiming === 'scheduled' ? 'btn-douyin-solid' : 'btn-douyin'}`}
              disabled={!hasFinal || submitting || !auth?.installed}
              onClick={() => {
                if (publishTiming === 'now') {
                  setConfirmNowPublish(true);
                } else {
                  handlePublish(false);
                }
              }}
            >
              {publishTiming === 'scheduled' ? <IconUploadCheck size={13} /> : <IconSend size={13} />}
              {submitting
                ? '提交中...'
                : publishTiming === 'scheduled'
                ? `预约定时发布 (${scheduledAt.slice(5).replace('T', ' ')})`
                : 'CLI 发布到抖音'}
            </button>
          )}
        </div>
      </div>
    </div>
  );
};
