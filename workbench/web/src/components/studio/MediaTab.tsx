import React, { useEffect, useRef, useState } from 'react';
import { api } from '../../api';
import type { BgmTrack, EpisodeDetailResponse } from '../../types';

interface Props {
  slug: string;
  summary: EpisodeDetailResponse['summary'];
  bgmCatalog: BgmTrack[];
  initialBgmId: string;
  initialBgmVol: number;
  hasVerticalVideo: boolean;
  hasLandscapeVideo: boolean;
  effectiveVideoAspect: 'vertical' | 'landscape';
  activeVideoUrl: string | null;
  onVideoAspectChange: (aspect: 'vertical' | 'landscape') => void;
  onFetchGithubAssets: (slug: string, repoUrl: string) => void;
  onStartSwapBgm: (slug: string, bgm: string, volume: number) => void;
  onUploadComplete: (res: { relPath: string; updatedScript: boolean; assets: EpisodeDetailResponse['summary']['assets']; script: Record<string, any> }) => void;
  onCopyText: (text: string, label: string) => void;
  onToast: (msg: string) => void;
}

export const MediaTab: React.FC<Props> = ({
  slug,
  summary,
  bgmCatalog,
  initialBgmId,
  initialBgmVol,
  hasVerticalVideo,
  hasLandscapeVideo,
  effectiveVideoAspect,
  activeVideoUrl,
  onVideoAspectChange,
  onFetchGithubAssets,
  onStartSwapBgm,
  onUploadComplete,
  onCopyText,
  onToast,
}) => {
  const [ghRepoUrl, setGhRepoUrl] = useState('');
  const [uploadingKey, setUploadingKey] = useState<string | null>(null);
  const [dragKey, setDragKey] = useState<string | null>(null);
  const [swapBgmId, setSwapBgmId] = useState(initialBgmId);
  const [swapBgmVol, setSwapBgmVol] = useState(initialBgmVol);
  const [previewPlayingBgm, setPreviewPlayingBgm] = useState<string | null>(null);
  const bgmAudioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => { setSwapBgmId(initialBgmId); }, [initialBgmId]);
  useEffect(() => { setSwapBgmVol(initialBgmVol); }, [initialBgmVol]);
  useEffect(() => () => { bgmAudioRef.current?.pause(); }, []);

  const toggleBgmPreview = (bgmId: string) => {
    const audio = bgmAudioRef.current;
    if (!audio) return;
    if (previewPlayingBgm === bgmId) {
      audio.pause();
      setPreviewPlayingBgm(null);
      return;
    }
    const track = bgmCatalog.find((b) => b.id === bgmId);
    if (!track) return;
    audio.src = track.url;
    audio.volume = 0.55;
    audio.play().catch(() => {});
    setPreviewPlayingBgm(bgmId);
  };

  const handleUploadFile = async (file: File, opts: { sceneId?: string; kind: 'video' | 'media'; targetRel?: string }) => {
    const key = opts.sceneId || opts.targetRel || file.name;
    setUploadingKey(key);
    try {
      const res = await api.uploadAsset(slug, file, opts);
      onUploadComplete(res);
      onToast(`✅ 已上传归位：public/${res.relPath}`);
    } catch (err: any) {
      onToast(`❌ ${err?.message || '上传失败'}`);
    } finally {
      setUploadingKey(null);
    }
  };

  const selectedBgm = bgmCatalog.find((b) => b.id === swapBgmId);

  return (
    <div className="flex-col gap-20">
      <audio ref={bgmAudioRef} onEnded={() => setPreviewPlayingBgm(null)} className="hidden" />

      <div className="card">
        <div className="flex justify-between items-center flex-wrap gap-10 mb-10">
          <div>
            <h3 className="m-0 text-md">⚡ 一键稀疏拉取 GitHub 官方 Demo 与 UI 截图（0 Flow 额度）</h3>
            <p className="page-subtitle">
              自动执行 shallow sparse-clone 提取高清 MP4（GIF 自动转 30fps MP4）与截图至 public/episodes/{slug}/
            </p>
          </div>
        </div>
        <div className="flex gap-8 flex-wrap">
          <input
            className="input flex-1 min-w-260"
            placeholder="粘贴 GitHub 仓库地址，例如 https://github.com/owner/repo"
            value={ghRepoUrl}
            onChange={(e) => setGhRepoUrl(e.target.value)}
          />
          <button className="btn btn-primary" disabled={!ghRepoUrl.trim()} onClick={() => onFetchGithubAssets(slug, ghRepoUrl.trim())}>
            📦 一键拉取仓库素材
          </button>
        </div>
      </div>

      <div className="card">
        <div className="flex justify-between items-center mb-14">
          <div>
            <h3 className="m-0 text-md">🎞 实机演示视频、电影运镜图与图文素材位</h3>
            <p className="page-subtitle">支持拖拽 GitHub 官方演示 .mp4、暗黑 UI 截图或 0-Flow 多图运镜素材到对应槽位自动归位</p>
          </div>
          <span className={`badge ${summary.assets.missingClips ? 'badge-warn' : 'badge-ok'}`}>
            已就位 {summary.assets.totalClips - summary.assets.missingClips} / {summary.assets.totalClips}
          </span>
        </div>

        {summary.assets.clips.length === 0 ? (
          <div className="card-subtle text-muted text-center p-24">
            当前剧集不包含 video 或 media 分镜（纯动效/火柴人剧集无需额外视频素材）。
          </div>
        ) : (
          <div className="episode-grid">
            {summary.assets.clips.map((c) => {
              const isUp = uploadingKey === c.sceneId;
              const isDrag = dragKey === c.sceneId;
              return (
                <div className="card-subtle flex-col gap-10" key={c.sceneId}>
                  <div className="flex justify-between items-center">
                    <span className="fw-strong text-base">#{c.sceneIndex + 1} · {c.sceneId}</span>
                    <span className={`badge ${c.exists ? 'badge-ok' : 'badge-err'}`}>
                      {c.exists ? `✅ 已就位 (${c.sizeMb} MB)` : '❌ 缺失素材'}
                    </span>
                  </div>

                  <div className="ep-slug break-all">public/{c.src || '(未设置路径)'}</div>

                  {c.prompt && (
                    <div className="prompt-snippet">
                      <div className="mb-6">{c.prompt}</div>
                      <button className="btn btn-sm" onClick={() => onCopyText(c.prompt, `${c.sceneId} 提示词`)}>
                        📋 复制 Veo / Flow 提示词
                      </button>
                    </div>
                  )}

                  {c.exists && c.url && (
                    <div className="media-thumb-box">
                      {c.kind === 'video' ? (
                        <video src={c.url} controls muted className="media-thumb-el" />
                      ) : (
                        <img src={c.url} alt={c.sceneId} className="media-thumb-el contain" />
                      )}
                    </div>
                  )}

                  <label
                    className={`dropzone ${isDrag ? 'dragover' : ''}`}
                    onDragOver={(e) => { e.preventDefault(); setDragKey(c.sceneId); }}
                    onDragLeave={() => setDragKey(null)}
                    onDrop={(e) => {
                      e.preventDefault();
                      setDragKey(null);
                      const f = e.dataTransfer.files?.[0];
                      if (f) handleUploadFile(f, { sceneId: c.sceneId, kind: c.kind, targetRel: c.isTodo ? undefined : c.src });
                    }}
                  >
                    <input
                      type="file"
                      accept={c.kind === 'video' ? 'video/*' : 'image/*'}
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handleUploadFile(f, { sceneId: c.sceneId, kind: c.kind, targetRel: c.isTodo ? undefined : c.src });
                      }}
                    />
                    <div className="text-sm fw-medium">
                      {isUp ? '⏳ 正在上传归位...' : c.exists ? '🔄 拖拽或点击替换此镜头素材' : '⬆️ 拖拽 .mp4 / 图片到此处，或点击上传'}
                    </div>
                  </label>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="split-2">
        <div className="card flex-col gap-12">
          <div>
            <h3 className="m-0 text-md">🎵 2 秒无损换 BGM（自动复用干声母版）</h3>
            <p className="page-subtitle">不重渲染视频画面，直接用 _dry.mp4 + 人声侧链闪避 + -16 LUFS 母带重混</p>
          </div>

          {!summary.render.hasFinal && (
            <div className="alert-item alert-warn">当前尚未生成成片 _final.mp4，请先点击右上角「一键渲染成片」。</div>
          )}
          {summary.render.hasFinal && !summary.render.hasDry && (
            <div className="alert-item alert-warn">未检测到干声母版 _dry.mp4，建议重渲染一次以支持无叠播的真正无损替换。</div>
          )}

          <div className="form-grid-2">
            <label className="field">
              <span className="field-label">选择曲目（{bgmCatalog.length} 首）</span>
              <select className="select" value={swapBgmId} onChange={(e) => setSwapBgmId(e.target.value)}>
                <optgroup label={`内置 BGM (${bgmCatalog.filter((b) => b.source !== 'douyin_bgm').length})`}>
                  {bgmCatalog.filter((b) => b.source !== 'douyin_bgm').map((b) => (
                    <option key={b.id} value={b.id}>{b.label}</option>
                  ))}
                </optgroup>
                {bgmCatalog.some((b) => b.source === 'douyin_bgm') && (
                  <optgroup label={`抖音曲库 (${bgmCatalog.filter((b) => b.source === 'douyin_bgm').length})`}>
                    {bgmCatalog.filter((b) => b.source === 'douyin_bgm').map((b) => (
                      <option key={b.id} value={b.id}>{b.label}</option>
                    ))}
                  </optgroup>
                )}
              </select>
            </label>
            <label className="field">
              <span className="field-label">
                <span>混音音量</span>
                <span>{swapBgmVol.toFixed(2)}</span>
              </span>
              <input type="range" min={0.1} max={0.45} step={0.02} value={swapBgmVol} onChange={(e) => setSwapBgmVol(Number(e.target.value))} />
            </label>
          </div>

          {selectedBgm && <div className="card-subtle text-sm text-muted">适用风格：{selectedBgm.best_for}</div>}

          <div className="flex gap-8">
            <button className="btn" onClick={() => toggleBgmPreview(swapBgmId)}>
              {previewPlayingBgm === swapBgmId ? '⏸ 暂停试听 BGM' : '▶ 先试听这首 BGM'}
            </button>
            <button className="btn btn-primary" disabled={!summary.render.hasFinal} onClick={() => onStartSwapBgm(slug, swapBgmId, swapBgmVol)}>
              ⚡ 2 秒无损替换并同步脚本
            </button>
          </div>
        </div>

        <div className="card text-center">
          <div className="fw-strong mb-10">成片即时回听对比</div>
          {hasVerticalVideo && hasLandscapeVideo && (
            <div className="pill-group flex-wrap justify-center mb-10">
              <button className={`filter-pill ${effectiveVideoAspect === 'vertical' ? 'active' : ''}`} onClick={() => onVideoAspectChange('vertical')}>9:16 竖屏</button>
              <button className={`filter-pill ${effectiveVideoAspect === 'landscape' ? 'active' : ''}`} onClick={() => onVideoAspectChange('landscape')}>16:9 横屏</button>
            </div>
          )}
          {activeVideoUrl ? (
            <div className={`phone-frame ${effectiveVideoAspect === 'landscape' ? 'landscape' : 'compact'}`}>
              <video key={activeVideoUrl} src={activeVideoUrl} controls playsInline />
            </div>
          ) : (
            <div className="p-48 text-muted">暂无成片可预览</div>
          )}
        </div>
      </div>
    </div>
  );
};
