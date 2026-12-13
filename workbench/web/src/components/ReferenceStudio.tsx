import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../api';
import { runAction, useStore } from '../store';
import type {
  DouyinRefCookieStatus,
  ReferenceBreakdown,
  ReferenceDetailResponse,
  ReferenceFrameItem,
  ReferenceShot,
  ReferenceSummary,
  TaskRecord,
  WxDownloaderStatus,
} from '../types';

interface ReferenceStudioProps {
  onTaskStarted: (task: TaskRecord) => void;
  onToast: (msg: string) => void;
  onCreateEpisodeFromRef: (prefill: { slug?: string; title?: string; shortTitle?: string; topic?: string }) => void;
}

type DetailTab = 'cuts' | 'frames' | 'breakdown';

function fmtTime(sec: number): string {
  const s = Math.max(0, Number.isFinite(sec) ? sec : 0);
  const mins = Math.floor(s / 60);
  const rem = s - mins * 60;
  return `${String(mins).padStart(2, '0')}:${rem.toFixed(2).padStart(5, '0')}`;
}

function fmtCount(n?: number): string {
  if (!n) return '0';
  if (n >= 10000) return `${(n / 10000).toFixed(1)}w`;
  return String(n);
}

const SHOT_TYPES = ['钩子开场', '核心画面', '对比演示', '数据卡片', '口播讲解', '转场过渡', '结尾引导'];

export const ReferenceStudio: React.FC<ReferenceStudioProps> = ({
  onTaskStarted,
  onToast,
  onCreateEpisodeFromRef,
}) => {
  const referenceVersion = useStore((s) => s.referenceVersion);

  const [items, setItems] = useState<ReferenceSummary[]>([]);
  const [cookie, setCookie] = useState<DouyinRefCookieStatus | null>(null);
  const [wxStatus, setWxStatus] = useState<WxDownloaderStatus | null>(null);
  const [wxBusy, setWxBusy] = useState(false);
  const [loadingList, setLoadingList] = useState(true);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ReferenceDetailResponse | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // 下载 / 上传输入状态
  const [douyinInput, setDouyinInput] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // Cookie 弹窗
  const [cookieModalOpen, setCookieModalOpen] = useState(false);
  const [cookieDraft, setCookieDraft] = useState('');
  const [uaDraft, setUaDraft] = useState('');
  const [cookieBusy, setCookieBusy] = useState(false);

  // 逐帧播放器状态
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playbackRate, setPlaybackRate] = useState(1);
  const [detailTab, setDetailTab] = useState<DetailTab>('cuts');
  const [sceneThreshold, setSceneThreshold] = useState(0.3);
  const [sampleFps, setSampleFps] = useState(1.0);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);

  // 拆解笔记状态
  const [breakdown, setBreakdown] = useState<ReferenceBreakdown>({
    summary: '',
    hookNote: '',
    pacingNote: '',
    shots: [],
    updatedAt: 0,
  });
  const [savingBreakdown, setSavingBreakdown] = useState(false);
  const [dirtyBreakdown, setDirtyBreakdown] = useState(false);

  const loadList = useCallback(async (preferId?: string | null) => {
    try {
      const res = await api.listReferences();
      setItems(res.references || []);
      setCookie(res.cookie || null);
      if (res.wxStatus) setWxStatus(res.wxStatus);
      setActiveId((prev) => {
        if (preferId && res.references.some((r) => r.id === preferId)) return preferId;
        if (prev && res.references.some((r) => r.id === prev)) return prev;
        return res.references[0]?.id || null;
      });
    } catch (err: any) {
      onToast(`❌ 加载参考视频列表失败：${err?.message || ''}`);
    } finally {
      setLoadingList(false);
    }
  }, [onToast]);

  const loadDetail = useCallback(async (refId: string) => {
    setLoadingDetail(true);
    try {
      const res = await api.getReference(refId);
      setDetail(res);
      setBreakdown(res.breakdown);
      setDirtyBreakdown(false);
      setSceneThreshold(res.summary.sceneThreshold || 0.3);
      setSampleFps(res.summary.sampleFps || 1.0);
      setCurrentTime(0);
      setIsPlaying(false);
    } catch (err: any) {
      onToast(`❌ 读取参考视频详情失败：${err?.message || ''}`);
    } finally {
      setLoadingDetail(false);
    }
  }, [onToast]);

  useEffect(() => {
    loadList();
  }, [loadList, referenceVersion]);

  useEffect(() => {
    if (activeId) {
      loadDetail(activeId);
    } else {
      setDetail(null);
    }
  }, [activeId, loadDetail, referenceVersion]);

  const fps = detail?.summary.fps || 30;
  const durationSec = detail?.summary.durationSec || 0;
  const currentFrame = Math.round(currentTime * fps);
  const isLandscape = (detail?.summary.width || 0) > (detail?.summary.height || 0);

  const seekTo = useCallback((sec: number) => {
    const v = videoRef.current;
    if (!v) return;
    const clamped = Math.max(0, Math.min(Number.isFinite(v.duration) ? v.duration : durationSec || 9999, sec));
    v.pause();
    v.currentTime = clamped;
    setCurrentTime(clamped);
    setIsPlaying(false);
  }, [durationSec]);

  const stepFrames = useCallback((deltaFrames: number) => {
    const v = videoRef.current;
    if (!v) return;
    v.pause();
    const next = Math.max(0, Math.min(Number.isFinite(v.duration) ? v.duration : durationSec || 9999, v.currentTime + deltaFrames / fps));
    v.currentTime = next;
    setCurrentTime(next);
    setIsPlaying(false);
  }, [durationSec, fps]);

  const togglePlay = useCallback(() => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      v.playbackRate = playbackRate;
      v.play().catch(() => {});
    } else {
      v.pause();
    }
  }, [playbackRate]);

  const addShotAt = useCallback((sec: number, frame?: number, shotType = '核心画面') => {
    const t = Number(sec.toFixed(3));
    const fr = frame ?? Math.round(t * fps);
    setBreakdown((prev) => {
      const nextShot: ReferenceShot = {
        id: `shot_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 5)}`,
        startSec: t,
        endSec: null,
        frame: fr,
        shotType,
        visual: '',
        camera: '',
        text: '',
        audio: '',
        note: '',
      };
      const shots = [...prev.shots, nextShot].sort((a, b) => a.startSec - b.startSec);
      return { ...prev, shots };
    });
    setDirtyBreakdown(true);
    setDetailTab('breakdown');
  }, [fps]);

  // 键盘快捷键：Space 播放/暂停，←/→ 逐帧，Shift+←/→ 步进 1 秒，M 记入当前帧
  useEffect(() => {
    if (!detail?.summary.hasVideo || cookieModalOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName?.toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select') return;
      if (e.code === 'Space') {
        e.preventDefault();
        togglePlay();
      } else if (e.code === 'ArrowLeft') {
        e.preventDefault();
        stepFrames(e.shiftKey ? -Math.round(fps) : -1);
      } else if (e.code === 'ArrowRight') {
        e.preventDefault();
        stepFrames(e.shiftKey ? Math.round(fps) : 1);
      } else if (e.key === 'm' || e.key === 'M') {
        e.preventDefault();
        addShotAt(videoRef.current?.currentTime ?? currentTime);
        onToast(`🔖 已在 ${fmtTime(videoRef.current?.currentTime ?? currentTime)} 记录新镜头`);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [addShotAt, cookieModalOpen, currentTime, detail, fps, onToast, stepFrames, togglePlay]);

  const handleDownload = async () => {
    const trimmed = douyinInput.trim();
    if (!trimmed) {
      onToast('⚠️ 请先粘贴抖音或微信视频号分享链接/文案');
      return;
    }
    const isWx = /\/sph(?:\/|\?)/i.test(trimmed);
    setSubmitting(true);
    try {
      const res = await runAction(
        () => api.downloadDouyinReference({ input: trimmed, sceneThreshold, sampleFps }),
        isWx ? '⬇️ 已启动微信视频号下载（保存至 public/复刻视频下载）与自动切镜' : '⬇️ 已启动抖音视频解析下载与自动切镜'
      );
      if (res?.task) {
        onTaskStarted(res.task);
        setDouyinInput('');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleUploadFile = async (file: File | null | undefined) => {
    if (!file) return;
    setUploading(true);
    try {
      const res = await runAction(
        () => api.uploadLocalReference(file, { sceneThreshold, sampleFps }),
        `📤 已导入 ${file.name}，正在自动切镜抽帧...`
      );
      if (res?.task) {
        onTaskStarted(res.task);
        setActiveId(res.id);
      }
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const handleReanalyze = async () => {
    if (!activeId) return;
    const res = await runAction(
      () => api.reanalyzeReference(activeId, { sceneThreshold, sampleFps }),
      '✂️ 正在按新参数重新切镜与抽帧...'
    );
    if (res?.task) onTaskStarted(res.task);
  };

  const handleSaveBreakdown = async () => {
    if (!activeId) return;
    setSavingBreakdown(true);
    try {
      const res = await runAction(() => api.saveReferenceBreakdown(activeId, breakdown), '💾 已保存分镜拆解笔记');
      if (res?.breakdown) {
        setBreakdown(res.breakdown);
        setDirtyBreakdown(false);
      }
    } finally {
      setSavingBreakdown(false);
    }
  };

  const handleDelete = async (refId: string) => {
    const res = await runAction(() => api.deleteReference(refId), '🗑️ 已删除参考视频');
    if (res?.ok) {
      setConfirmDeleteId(null);
      if (activeId === refId) setActiveId(null);
      loadList();
    }
  };

  const handleImportLegacyCookie = async () => {
    setCookieBusy(true);
    try {
      const res = await runAction(() => api.importLegacyRefCookie(), '✅ 已从旧项目导入抖音 Cookie');
      if (res?.cookie) setCookie(res.cookie);
    } finally {
      setCookieBusy(false);
    }
  };

  const handleStartQrLogin = async () => {
    setCookieBusy(true);
    try {
      const res = await runAction(
        () => api.startRefCookieLogin(180),
        '📱 正在打开抖音扫码窗口，扫码后将自动保存 Cookie'
      );
      if (res?.task) {
        onTaskStarted(res.task);
        setCookieModalOpen(false);
      }
    } finally {
      setCookieBusy(false);
    }
  };

  const handleVerifyCookie = async () => {
    setCookieBusy(true);
    try {
      const status = await runAction(() => api.getRefCookieStatus(true));
      if (status) {
        setCookie(status);
        onToast(status.liveValid ? `✅ ${status.liveMessage}` : `⚠️ ${status.liveMessage}`);
      }
    } finally {
      setCookieBusy(false);
    }
  };

  const handleSaveCookie = async () => {
    setCookieBusy(true);
    try {
      const res = await runAction(
        () => api.saveRefCookie({ cookie: cookieDraft, userAgent: uaDraft }),
        '✅ 抖音 Cookie 已保存'
      );
      if (res?.cookie) {
        setCookie(res.cookie);
        setCookieDraft('');
        setCookieModalOpen(false);
      }
    } finally {
      setCookieBusy(false);
    }
  };

  const handleCheckWxStatus = async () => {
    setWxBusy(true);
    try {
      const st = await runAction(() => api.getWxDownloaderStatus());
      if (st) {
        setWxStatus(st);
        onToast(st.loggedIn ? `✅ ${st.statusText}` : `⚠️ ${st.statusText}`);
      }
    } finally {
      setWxBusy(false);
    }
  };

  const handleWxLogin = async () => {
    setWxBusy(true);
    try {
      const res = await runAction(
        () => api.startWxDownloaderLogin(),
        '📱 已唤起腾讯元宝扫码窗口，请在弹出的浏览器中扫码登录'
      );
      if (res?.task) onTaskStarted(res.task);
    } finally {
      setWxBusy(false);
    }
  };

  const handleCopyMarkdown = async () => {
    if (!detail) return;
    const lines = [
      `# 拆解复刻：${detail.summary.title}`,
      `- 来源：${detail.summary.sourceUrl || detail.summary.id}`,
      `- 规格：${detail.summary.width}x${detail.summary.height} · ${detail.summary.fps.toFixed(2)}fps · ${detail.summary.durationSec.toFixed(2)}s`,
      breakdown.hookNote ? `- 钩子分析：${breakdown.hookNote}` : '',
      breakdown.pacingNote ? `- 节奏规律：${breakdown.pacingNote}` : '',
      breakdown.summary ? `- 复刻思路：${breakdown.summary}` : '',
      '',
      '| # | 时间 | 类型 | 画面/构图 | 运镜/动效 | 文案/字幕 | BGM/音效 |',
      '| :-- | :-- | :-- | :-- | :-- | :-- | :-- |',
      ...breakdown.shots.map((s, i) => {
        const range = s.endSec != null ? `${fmtTime(s.startSec)}-${fmtTime(s.endSec)}` : fmtTime(s.startSec);
        return `| ${i + 1} | ${range} | ${s.shotType || '-'} | ${s.visual || '-'} | ${s.camera || '-'} | ${s.text || '-'} | ${s.audio || '-'} |`;
      }),
    ].filter((x) => x !== null);
    try {
      await navigator.clipboard.writeText(lines.join('\n'));
      onToast('📋 已复制 Markdown 拆解表到剪贴板');
    } catch {
      onToast('❌ 剪贴板写入失败');
    }
  };

  const handleCreateEpisode = () => {
    if (!detail) return;
    const shotBrief = breakdown.shots
      .slice(0, 8)
      .map((s, idx) => `镜头${idx + 1}(${fmtTime(s.startSec)}): ${s.shotType || ''} ${s.visual || s.text || s.note || ''}`.trim())
      .join('；');
    const topicParts = [
      `参考视频复刻（${detail.summary.title}）`,
      breakdown.hookNote ? `钩子：${breakdown.hookNote}` : '',
      breakdown.pacingNote ? `节奏：${breakdown.pacingNote}` : '',
      shotBrief ? `分镜结构：${shotBrief}` : '',
    ].filter(Boolean);
    onCreateEpisodeFromRef({
      title: `${detail.summary.title.slice(0, 26)}（复刻）`,
      shortTitle: detail.summary.title.slice(0, 14),
      topic: topicParts.join('\n'),
    });
  };

  const activeCutIndex = useMemo(() => {
    if (!detail?.cuts?.length) return -1;
    let idx = 0;
    for (let i = 0; i < detail.cuts.length; i++) {
      if (detail.cuts[i].timeSec <= currentTime + 0.05) idx = i;
    }
    return idx;
  }, [detail, currentTime]);

  const updateShot = (id: string, patch: Partial<ReferenceShot>) => {
    setBreakdown((prev) => ({
      ...prev,
      shots: prev.shots.map((s) => (s.id === id ? { ...s, ...patch } : s)),
    }));
    setDirtyBreakdown(true);
  };

  const removeShot = (id: string) => {
    setBreakdown((prev) => ({
      ...prev,
      shots: prev.shots.filter((s) => s.id !== id),
    }));
    setDirtyBreakdown(true);
  };

  const renderFrameGrid = (list: ReferenceFrameItem[], isCutList: boolean) => {
    if (!list.length) {
      return <div className="card text-center p-40 text-muted">暂无抽帧结果，可点击上方「重新切镜分析」生成。</div>;
    }
    return (
      <div className="ref-thumb-grid">
        {list.map((item, idx) => {
          const isActive = isCutList ? idx === activeCutIndex : Math.abs(item.timeSec - currentTime) < 0.5 / Math.max(0.2, sampleFps);
          return (
            <div key={`${item.file}_${idx}`} className={`ref-frame-card ${isActive ? 'active' : ''}`}>
              <button
                type="button"
                className={`ref-frame-img-btn ${isLandscape ? 'landscape' : ''}`}
                onClick={() => seekTo(item.timeSec)}
                title={`跳转到 ${fmtTime(item.timeSec)} (第 ${item.frame} 帧)`}
              >
                {item.url ? <img src={item.url} alt={`#${item.index}`} loading="lazy" /> : null}
              </button>
              <div className="ref-frame-meta">
                <span>#{item.index} · {fmtTime(item.timeSec)}</span>
                <button
                  type="button"
                  className="btn btn-sm btn-ghost p-0"
                  onClick={() => {
                    addShotAt(item.timeSec, item.frame, isCutList && idx === 0 ? '钩子开场' : '核心画面');
                    onToast(`🔖 已加入分镜表（${fmtTime(item.timeSec)}）`);
                  }}
                  title="加入分镜拆解表"
                >
                  +记
                </button>
              </div>
            </div>
          );
        })}
      </div>
    );
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-eyebrow">REFERENCE BREAKDOWN STUDIO</div>
          <h1 className="page-title">拆解复刻 · 抖音/视频号下载与逐帧分析</h1>
          <p className="page-subtitle">
            支持粘贴抖音分享文案、微信视频号链接（weixin.qq.com/sph/...）或拖入本地视频，自动切镜抽帧并逐帧拆解节奏。
          </p>
        </div>
        <div className="header-actions">
          <button
            type="button"
            className={`badge ${wxStatus?.loggedIn ? 'badge-ok' : 'badge-warn'}`}
            style={{ cursor: 'pointer', border: 'none' }}
            onClick={handleCheckWxStatus}
            disabled={wxBusy}
            title={wxStatus?.statusText || '点击检测视频号 (wx-downloader) 登录态'}
          >
            {!wxStatus?.installed ? '未装视频号 CLI' : wxStatus.loggedIn ? '视频号已登录' : '视频号未登录'}
          </button>
          <button
            className="btn btn-sm"
            onClick={handleWxLogin}
            disabled={wxBusy || !wxStatus?.installed}
            title="弹出浏览器扫码登录腾讯元宝，用于下载微信视频号原片"
          >
            📱 视频号扫码登录
          </button>
          <span className={`badge ${cookie?.formatValid ? 'badge-ok' : 'badge-warn'}`}>
            {cookie?.formatValid ? '抖音 Cookie 已配' : '未配抖音 Cookie'}
          </span>
          <button
            className="btn btn-sm btn-douyin"
            onClick={handleStartQrLogin}
            disabled={cookieBusy}
            title="弹出浏览器扫码登录抖音，自动提取并保存 Cookie"
          >
            📱 抖音扫码登录
          </button>
          <button className="btn btn-sm" onClick={() => setCookieModalOpen(true)}>
            🍪 Cookie 设置
          </button>
          <button className="btn btn-sm btn-ghost" onClick={() => loadList(activeId)}>
            刷新列表
          </button>
        </div>
      </div>

      {/* 顶部解析下载 + 本地拖拽入库条 */}
      <div
        className={`card ref-intake-card ${dragOver ? 'dropzone dragover' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          const f = e.dataTransfer.files?.[0];
          if (f) handleUploadFile(f);
        }}
      >
        <div className="ref-intake-row">
          <input
            className="input flex-1"
            placeholder="粘贴抖音分享文案（v.douyin.com）、微信视频号链接（weixin.qq.com/sph/...）或 aweme_id..."
            value={douyinInput}
            onChange={(e) => setDouyinInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !submitting) handleDownload(); }}
          />
          <button className="btn btn-primary" onClick={handleDownload} disabled={submitting}>
            {submitting ? '启动中...' : '⬇️ 下载并逐帧切镜'}
          </button>
          <button
            className="btn"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
          >
            {uploading ? '上传中...' : '📂 导入本地视频'}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept="video/*,.mp4,.mov,.webm,.mkv"
            className="hidden"
            onChange={(e) => handleUploadFile(e.target.files?.[0])}
          />
        </div>
        <div className="flex items-center justify-between gap-12 flex-wrap text-xs text-muted">
          <span>
            提示：也可直接把本地 <span className="inline-code">.mp4</span> / <span className="inline-code">.mov</span> 拖到此区域自动切镜；产物存放在 <span className="inline-code">out/_references/</span>。
          </span>
          <span>快捷键：<span className="inline-code">Space</span> 播放 · <span className="inline-code">← / →</span> 单帧步进 · <span className="inline-code">Shift+←/→</span> ±1秒 · <span className="inline-code">M</span> 标记新镜头</span>
        </div>
      </div>

      {/* 主体：左侧参考视频库 + 右侧逐帧分析台 */}
      {loadingList ? (
        <div className="card text-center p-48 text-muted">正在加载参考视频库...</div>
      ) : items.length === 0 ? (
        <div className="card text-center p-48">
          <p className="text-md m-0 mb-10">还没有参考视频</p>
          <p className="text-sm text-muted m-0">
            在上方粘贴一条抖音分享链接（首次使用请先点击右上角「Cookie 设置」从旧项目一键导入），或直接拖入本地视频。
          </p>
        </div>
      ) : (
        <div className="ref-layout">
          {/* 左侧视频库 */}
          <div className="ref-list">
            {items.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`ref-item ${item.id === activeId ? 'active' : ''}`}
                onClick={() => setActiveId(item.id)}
              >
                <div className="ref-item-thumb">
                  {item.coverUrl ? <img src={item.coverUrl} alt={item.title} loading="lazy" /> : 'MP4'}
                </div>
                <div className="flex-1 min-w-0 flex-col gap-4">
                  <div className="text-base fw-medium truncate">{item.title}</div>
                  <div className="flex gap-4 flex-wrap">
                    <span className={`badge ${item.source === 'douyin' ? 'badge-douyin' : item.source === 'wechat_channels' ? 'badge-wechat' : 'badge-neutral'}`}>
                      {item.source === 'douyin' ? '抖音' : item.source === 'wechat_channels' ? '视频号' : '本地'}
                    </span>
                    <span className="badge badge-neutral">{item.durationSec.toFixed(1)}s</span>
                    <span className="badge badge-neutral">{item.cutsCount} 镜</span>
                  </div>
                  <div className="text-xs text-faint truncate">
                    {item.authorNickname ? `@${item.authorNickname}` : item.id}
                    {item.shotsCount > 0 ? ` · ${item.shotsCount} 条笔记` : ''}
                  </div>
                </div>
              </button>
            ))}
          </div>

          {/* 右侧逐帧分析工作区 */}
          {loadingDetail || !detail ? (
            <div className="card text-center p-48 text-muted">加载视频与帧序列中...</div>
          ) : (
            <div className="flex-col gap-16 min-w-0">
              {/* 顶部视频信息条 */}
              <div className="card flex-col gap-12">
                <div className="flex items-start justify-between gap-12 flex-wrap">
                  <div className="min-w-0 flex-1">
                    <h2 className="m-0 text-lg">{detail.summary.title}</h2>
                    <div className="flex gap-8 flex-wrap mt-4 text-xs text-muted">
                      {detail.summary.authorNickname && <span>作者：@{detail.summary.authorNickname}</span>}
                      <span>{detail.summary.width}×{detail.summary.height}</span>
                      <span>{detail.summary.fps.toFixed(2)} fps</span>
                      <span>{(detail.summary.sizeBytes / (1024 * 1024)).toFixed(2)} MB</span>
                      {detail.summary.stats?.diggCount ? (
                        <span>👍 {fmtCount(detail.summary.stats.diggCount)} · 💬 {fmtCount(detail.summary.stats.commentCount)}</span>
                      ) : null}
                      {detail.summary.musicTitle && <span>🎵 {detail.summary.musicTitle}</span>}
                    </div>
                  </div>
                  <div className="flex gap-6 flex-wrap items-center">
                    <button className="btn btn-primary btn-sm" onClick={handleCreateEpisode}>
                      🎬 按此结构新建剧集
                    </button>
                    <button
                      className="btn btn-sm"
                      onClick={() => runAction(() => api.openReferenceFolder(detail.summary.id), '📂 已在 Finder 打开目录')}
                    >
                      打开目录
                    </button>
                    {confirmDeleteId === detail.summary.id ? (
                      <span className="confirm-inline">
                        <button className="btn btn-sm btn-danger-solid" onClick={() => handleDelete(detail.summary.id)}>确认删除</button>
                        <button className="btn btn-sm btn-ghost" onClick={() => setConfirmDeleteId(null)}>取消</button>
                      </span>
                    ) : (
                      <button className="btn btn-sm btn-danger" onClick={() => setConfirmDeleteId(detail.summary.id)}>
                        删除
                      </button>
                    )}
                  </div>
                </div>

                {/* 切镜灵敏度与重分析工具条 */}
                <div className="flex items-center gap-12 flex-wrap text-xs text-muted">
                  <label className="flex items-center gap-6">
                    <span>切镜阈值</span>
                    <select
                      className="select input-compact"
                      value={String(sceneThreshold)}
                      onChange={(e) => setSceneThreshold(Number(e.target.value))}
                    >
                      <option value="0.18">0.18（极敏感 · 快剪）</option>
                      <option value="0.25">0.25（较敏感）</option>
                      <option value="0.3">0.30（默认均衡）</option>
                      <option value="0.4">0.40（仅大转场）</option>
                    </select>
                  </label>
                  <label className="flex items-center gap-6">
                    <span>抽帧频率</span>
                    <select
                      className="select input-compact"
                      value={String(sampleFps)}
                      onChange={(e) => setSampleFps(Number(e.target.value))}
                    >
                      <option value="0.5">每 2 秒 1 帧</option>
                      <option value="1">每秒 1 帧</option>
                      <option value="2">每秒 2 帧</option>
                    </select>
                  </label>
                  <button className="btn btn-sm" onClick={handleReanalyze}>
                    ✂️ 重新切镜抽帧
                  </button>
                </div>
              </div>

              {/* 播放器 + 帧序列/拆解表双栏 */}
              <div className="ref-workspace">
                {/* 左列：逐帧播放器 */}
                <div className="ref-player-col">
                  <div className={`ref-player-box ${isLandscape ? 'landscape' : ''}`}>
                    {detail.summary.videoUrl ? (
                      <video
                        ref={videoRef}
                        src={detail.summary.videoUrl}
                        controls
                        preload="metadata"
                        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                        onPlay={() => setIsPlaying(true)}
                        onPause={() => setIsPlaying(false)}
                      />
                    ) : (
                      <span className="text-muted text-sm">视频文件不存在</span>
                    )}
                  </div>

                  {/* 精确帧数 HUD */}
                  <div className="ref-hud-grid">
                    <div className="ref-hud-cell">
                      <span className="ref-hud-label">时间码</span>
                      <span className="ref-hud-val">{fmtTime(currentTime)}</span>
                    </div>
                    <div className="ref-hud-cell">
                      <span className="ref-hud-label">当前帧</span>
                      <span className="ref-hud-val">#{currentFrame}</span>
                    </div>
                    <div className="ref-hud-cell">
                      <span className="ref-hud-label">总帧 / FPS</span>
                      <span className="ref-hud-val">{detail.summary.frameCount} · {fps.toFixed(0)}</span>
                    </div>
                  </div>

                  {/* 逐帧控制条 */}
                  <div className="ref-step-bar">
                    <button className="btn btn-sm flex-1" onClick={() => stepFrames(-Math.round(fps))} title="后退 1 秒 (Shift+←)">
                      -1s
                    </button>
                    <button className="btn btn-sm flex-1" onClick={() => stepFrames(-1)} title="上一帧 (←)">
                      -1帧
                    </button>
                    <button className="btn btn-sm btn-primary flex-1" onClick={togglePlay} title="播放/暂停 (Space)">
                      {isPlaying ? '暂停' : '播放'}
                    </button>
                    <button className="btn btn-sm flex-1" onClick={() => stepFrames(1)} title="下一帧 (→)">
                      +1帧
                    </button>
                    <button className="btn btn-sm flex-1" onClick={() => stepFrames(Math.round(fps))} title="前进 1 秒 (Shift+→)">
                      +1s
                    </button>
                  </div>

                  <div className="flex items-center justify-between gap-8">
                    <div className="pill-group">
                      {[0.25, 0.5, 1, 1.5, 2].map((rate) => (
                        <button
                          key={rate}
                          type="button"
                          className={`filter-pill ${playbackRate === rate ? 'active' : ''}`}
                          onClick={() => {
                            setPlaybackRate(rate);
                            if (videoRef.current) videoRef.current.playbackRate = rate;
                          }}
                        >
                          {rate}x
                        </button>
                      ))}
                    </div>
                    <button
                      className="btn btn-sm btn-douyin"
                      onClick={() => {
                        addShotAt(currentTime, currentFrame);
                        onToast(`🔖 已标记 ${fmtTime(currentTime)}`);
                      }}
                    >
                      + 标记当前帧 (M)
                    </button>
                  </div>
                </div>

                {/* 右列：切镜 / 逐帧 / 拆解笔记 */}
                <div className="card min-w-0">
                  <div className="tabs">
                    <button
                      className={`tab-btn ${detailTab === 'cuts' ? 'active' : ''}`}
                      onClick={() => setDetailTab('cuts')}
                    >
                      ✂️ 自动切镜 ({detail.cuts.length})
                    </button>
                    <button
                      className={`tab-btn ${detailTab === 'frames' ? 'active' : ''}`}
                      onClick={() => setDetailTab('frames')}
                    >
                      🎞️ 逐帧缩略图 ({detail.frames.length})
                    </button>
                    <button
                      className={`tab-btn ${detailTab === 'breakdown' ? 'active' : ''}`}
                      onClick={() => setDetailTab('breakdown')}
                    >
                      📝 分镜拆解表 ({breakdown.shots.length}){dirtyBreakdown ? ' *' : ''}
                    </button>
                  </div>

                  {detailTab === 'cuts' && renderFrameGrid(detail.cuts, true)}
                  {detailTab === 'frames' && renderFrameGrid(detail.frames, false)}

                  {detailTab === 'breakdown' && (
                    <div className="flex-col gap-14">
                      <div className="flex items-center justify-between gap-8 flex-wrap">
                        <div className="flex gap-6 flex-wrap">
                          <button
                            className="btn btn-sm btn-primary"
                            onClick={handleSaveBreakdown}
                            disabled={savingBreakdown}
                          >
                            {savingBreakdown ? '保存中...' : '💾 保存拆解笔记'}
                          </button>
                          <button
                            className="btn btn-sm"
                            onClick={() => addShotAt(currentTime, currentFrame)}
                          >
                            + 记录当前帧 ({fmtTime(currentTime)})
                          </button>
                          <button className="btn btn-sm btn-ghost" onClick={handleCopyMarkdown}>
                            📋 复制 Markdown
                          </button>
                        </div>
                        {dirtyBreakdown && <span className="text-xs text-amber">有未保存修改</span>}
                      </div>

                      <div className="form-grid-2">
                        <div className="field">
                          <label className="field-label">前 3 秒钩子拆解</label>
                          <input
                            className="input"
                            placeholder="例：前 1.2s 反差提问 + 强视觉冲击特写"
                            value={breakdown.hookNote}
                            onChange={(e) => { setBreakdown((p) => ({ ...p, hookNote: e.target.value })); setDirtyBreakdown(true); }}
                          />
                        </div>
                        <div className="field">
                          <label className="field-label">整体节奏与切镜规律</label>
                          <input
                            className="input"
                            placeholder="例：平均每 2.1 秒切一镜，重音落点切换数据卡"
                            value={breakdown.pacingNote}
                            onChange={(e) => { setBreakdown((p) => ({ ...p, pacingNote: e.target.value })); setDirtyBreakdown(true); }}
                          />
                        </div>
                      </div>

                      <div className="field">
                        <label className="field-label">复刻改编思路</label>
                        <textarea
                          className="textarea"
                          placeholder="记录准备保留的结构、替换的题材与视觉风格..."
                          value={breakdown.summary}
                          onChange={(e) => { setBreakdown((p) => ({ ...p, summary: e.target.value })); setDirtyBreakdown(true); }}
                        />
                      </div>

                      {breakdown.shots.length === 0 ? (
                        <div className="card-subtle text-center p-24 text-sm text-muted">
                          还没有分镜记录。播放时按 <span className="inline-code">M</span> 键，或在「自动切镜」缩略图上点击 <span className="inline-code">+记</span> 即可快速添加。
                        </div>
                      ) : (
                        <div className="flex-col gap-10">
                          {breakdown.shots.map((shot, idx) => (
                            <div key={shot.id} className="ref-shot-row">
                              <div className="flex items-center justify-between gap-8 flex-wrap">
                                <div className="flex items-center gap-8">
                                  <span className="badge badge-accent">#{idx + 1}</span>
                                  <button
                                    type="button"
                                    className="btn btn-sm btn-ghost font-mono"
                                    onClick={() => seekTo(shot.startSec)}
                                    title="跳转到此镜头起点"
                                  >
                                    {fmtTime(shot.startSec)}
                                    {shot.endSec != null ? ` → ${fmtTime(shot.endSec)}` : ''}
                                  </button>
                                  <select
                                    className="select input-compact"
                                    value={shot.shotType || '核心画面'}
                                    onChange={(e) => updateShot(shot.id, { shotType: e.target.value })}
                                  >
                                    {SHOT_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
                                  </select>
                                </div>
                                <div className="flex gap-4">
                                  <button
                                    type="button"
                                    className="btn btn-sm btn-ghost"
                                    onClick={() => updateShot(shot.id, { endSec: Number(currentTime.toFixed(3)) })}
                                    title="把播放器当前时间设为本镜头结束时间"
                                  >
                                    设为终点
                                  </button>
                                  <button
                                    type="button"
                                    className="btn btn-sm btn-ghost-danger"
                                    onClick={() => removeShot(shot.id)}
                                  >
                                    删除
                                  </button>
                                </div>
                              </div>
                              <div className="form-grid-2">
                                <input
                                  className="input input-compact"
                                  placeholder="画面构图 / 主体元素"
                                  value={shot.visual}
                                  onChange={(e) => updateShot(shot.id, { visual: e.target.value })}
                                />
                                <input
                                  className="input input-compact"
                                  placeholder="运镜 / 转场 / 动效"
                                  value={shot.camera}
                                  onChange={(e) => updateShot(shot.id, { camera: e.target.value })}
                                />
                                <input
                                  className="input input-compact"
                                  placeholder="口播文案 / 屏幕大字"
                                  value={shot.text}
                                  onChange={(e) => updateShot(shot.id, { text: e.target.value })}
                                />
                                <input
                                  className="input input-compact"
                                  placeholder="BGM / 音效 / 节奏卡点"
                                  value={shot.audio}
                                  onChange={(e) => updateShot(shot.id, { audio: e.target.value })}
                                />
                              </div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Cookie 设置弹窗 */}
      {cookieModalOpen && (
        <div className="modal-backdrop" onClick={() => setCookieModalOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3 className="m-0">抖音解析 Cookie 设置</h3>
            <p className="text-sm text-muted m-0">
              Cookie 仅保存在本机 <span className="inline-code">config/douyin_ref_cookie.json</span>（已加入 <span className="inline-code">.gitignore</span>，不会提交到仓库）。
            </p>

            <div className="card-subtle flex items-center justify-between gap-8 flex-wrap text-sm">
              <div>
                当前状态：
                <strong className={cookie?.formatValid ? 'text-green' : 'text-amber'}>
                  {cookie?.formatValid ? `已配置（${cookie.cookieLength} 字符）` : '未配置或缺少关键字段'}
                </strong>
                {cookie?.liveMessage && <div className="text-xs text-muted mt-2">{cookie.liveMessage}</div>}
              </div>
              <div className="flex gap-6 flex-wrap">
                <button className="btn btn-sm btn-primary" onClick={handleStartQrLogin} disabled={cookieBusy}>
                  📱 抖音扫码自动获取
                </button>
                <button className="btn btn-sm" onClick={handleVerifyCookie} disabled={cookieBusy || !cookie?.configured}>
                  联网检测有效性
                </button>
              </div>
            </div>

            <div className="field">
              <label className="field-label">手动粘贴新 Cookie（从浏览器打开 douyin.com → F12 Network 复制 Request Header 的 Cookie）</label>
              <textarea
                className="textarea textarea-mono"
                placeholder="ttwid=...; sessionid=...; ..."
                value={cookieDraft}
                onChange={(e) => setCookieDraft(e.target.value)}
              />
            </div>

            <div className="field">
              <label className="field-label">User-Agent（可选，留空使用内置 Chrome 132 默认值）</label>
              <input
                className="input font-mono text-xs"
                placeholder="Mozilla/5.0 ..."
                value={uaDraft}
                onChange={(e) => setUaDraft(e.target.value)}
              />
            </div>

            <div className="flex justify-end gap-8">
              <button className="btn btn-ghost" onClick={() => setCookieModalOpen(false)}>关闭</button>
              <button
                className="btn btn-primary"
                onClick={handleSaveCookie}
                disabled={cookieBusy || !cookieDraft.trim()}
              >
                {cookieBusy ? '保存中...' : '保存 Cookie'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
