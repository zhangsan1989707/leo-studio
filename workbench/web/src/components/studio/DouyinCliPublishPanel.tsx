import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../../api';
import type { TaskRecord } from '../../types';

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
  outRelPath: string;
  onToast: (msg: string) => void;
  onTaskStarted?: (task: TaskRecord) => void;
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
  outRelPath,
  onToast,
  onTaskStarted,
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
  const [useCover, setUseCover] = useState(true);
  const [privateStatus, setPrivateStatus] = useState<0 | 1 | 2>(0);
  const [sendComment, setSendComment] = useState(true);
  const [commentText, setCommentText] = useState('');
  const [autoArchive, setAutoArchive] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  const autoFill = useCallback(() => {
    setText(buildAutoDouyinText(douyinTitle, topic, tags));
    setUseCover(hasCover);
    setCommentText(pinQuestion.trim());
    setSendComment(Boolean(pinQuestion.trim()));
  }, [douyinTitle, topic, tags, hasCover, pinQuestion]);

  useEffect(() => {
    autoFill();
  }, [slug, autoFill]);

  const refreshAuth = useCallback(async () => {
    setAuthLoading(true);
    try {
      const res = await api.getDouyinAuthStatus();
      setAuth(res);
      if (res.loggedIn) {
        setQrState(null);
      }
    } catch (err: any) {
      onToast(`查询抖音登录状态失败：${err.message}`);
    } finally {
      setAuthLoading(false);
    }
  }, [onToast]);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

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
    if (!dryRun) {
      const visName = privateStatus === 0 ? '全部人可见' : privateStatus === 1 ? '仅自己可见' : '好友可见';
      const ok = window.confirm(
        `确认通过抖音官方 CLI 投稿以下作品？\n\n` +
          `• 视频：${slug}_final.mp4 (${finalSizeMb} MB)\n` +
          `• 封面：${useCover && hasCover ? `${slug}_cover.jpeg` : '默认视频帧'}\n` +
          `• 可见范围：${visName}\n` +
          `• 话题标签（已补末尾空格）：${parsedHashtags.join(' ') || '无'}\n` +
          `• 自动首评：${sendComment && commentText.trim() ? '是' : '否'}\n` +
          `• 发布后自动归档：${autoArchive ? '是' : '否'}`
      );
      if (!ok) return;
    }

    setSubmitting(true);
    try {
      // 同步回写规范化后的文本（保证最后一个 #标签 后面带空格）
      if (finalText !== text) {
        setText(finalText);
      }
      const res = await api.publishDouyinCli(slug, {
        text: finalText,
        useCover: useCover && hasCover,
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

  return (
    <div className="card flex-col gap-12" style={{ borderColor: 'rgba(255, 230, 0, 0.35)' }}>
      <div className="flex justify-between items-center flex-wrap gap-8">
        <div>
          <div className="flex items-center gap-8 flex-wrap">
            <h3 className="m-0 text-md">🚀 抖音官方 CLI 一键发布台 (douyin-open-cli)</h3>
            {authLoading ? (
              <span className="badge badge-neutral">检测授权中...</span>
            ) : !auth?.installed ? (
              <span className="badge badge-err">未检测到 CLI</span>
            ) : auth.loggedIn ? (
              <span className="badge badge-ok">✅ 已授权登录</span>
            ) : (
              <span className="badge badge-warn">⚠️ 未登录 / 24h已过期</span>
            )}
          </div>
          <p className="page-subtitle" style={{ marginTop: 4 }}>
            自动预填成片、封面、标题简介与话题标签（每个 #标签 后强制补空格防失效），支持投稿后自动发首评并归档
          </p>
        </div>

        <div className="flex gap-6 flex-wrap">
          <button className="btn btn-sm" disabled={authLoading} onClick={refreshAuth}>
            🔄 刷新登录态
          </button>
          {auth?.installed && !auth.loggedIn && (
            <button className="btn btn-sm btn-primary" disabled={loginBusy} onClick={() => handleBeginLogin(false)}>
              {loginBusy ? '生成二维码...' : '📱 抖音扫码登录'}
            </button>
          )}
          {auth?.installed && auth.loggedIn && (
            <button
              className="btn btn-sm btn-ghost"
              disabled={loginBusy}
              onClick={async () => {
                await api.logoutDouyin();
                await refreshAuth();
                onToast('已退出抖音 CLI 登录');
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
                {loginBusy ? '核对中...' : '✅ 我已在手机确认授权'}
              </button>
              <button className="btn btn-sm" disabled={loginBusy} onClick={() => handleBeginLogin(true)}>
                刷新二维码
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 自动预填的素材清单 */}
      <div className="form-grid-2">
        <div className="card-subtle text-sm">
          <div className="text-xs text-muted">成片文件（自动定位）</div>
          <div className="fw-medium break-all">
            {hasFinal ? `✅ ${outRelPath}/${slug}_final.mp4` : '❌ 尚未渲染成片'}
          </div>
          {hasFinal && (
            <div className="text-xs text-faint mt-4">
              {finalSizeMb} MB{actualDurationSec ? ` · ${actualDurationSec}s` : ''}
            </div>
          )}
        </div>
        <div className="card-subtle text-sm flex-col gap-6">
          <div className="text-xs text-muted">自定义封面（video upload-image）</div>
          <label className="flex items-center gap-8 cursor-pointer">
            <input
              type="checkbox"
              checked={useCover && hasCover}
              disabled={!hasCover}
              onChange={(e) => setUseCover(e.target.checked)}
            />
            <span>{hasCover ? `上传 ${slug}_cover.jpeg` : '暂无封面图（将用默认帧）'}</span>
          </label>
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
              ↺ 重置自动预填
            </button>
            {missingSpaceTags && (
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setText(ensureHashtagSpaces(text))}
              >
                ✨ 补齐 #标签 空格
              </button>
            )}
          </div>
        </div>
        <textarea
          className="textarea"
          style={{ minHeight: 118 }}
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

      {/* 可见范围 + 自动首评 + 自动归档 */}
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

      {/* 执行按钮 */}
      <div className="flex justify-between items-center flex-wrap gap-8">
        <span className="text-xs text-muted">
          提示：点击正式投稿前会弹窗确认；过程日志将在右下角任务抽屉实时展示
        </span>
        <div className="flex gap-8">
          <button
            className="btn btn-sm"
            disabled={!hasFinal || submitting}
            onClick={() => handlePublish(true)}
          >
            🧪 本地预演 (Dry-Run)
          </button>
          <button
            className="btn btn-sm btn-douyin"
            disabled={!hasFinal || submitting || !auth?.installed}
            onClick={() => handlePublish(false)}
          >
            {submitting ? '提交中...' : '🚀 确认并 CLI 发布到抖音'}
          </button>
        </div>
      </div>
    </div>
  );
};
