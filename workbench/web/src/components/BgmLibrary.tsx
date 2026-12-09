import React, { useMemo, useRef, useState } from 'react';
import type { BgmTrack, EpisodeSummary } from '../types';

interface Props {
  catalog: BgmTrack[];
  episodes: EpisodeSummary[];
  onSwapBgm: (slug: string, bgmId: string, volume: number) => void;
}

export const BgmLibrary: React.FC<Props> = ({ catalog, episodes, onSwapBgm }) => {
  const [search, setSearch] = useState('');
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [targetSlug, setTargetSlug] = useState<string>(
    () => episodes.find((e) => e.render.hasFinal)?.dirSlug || ''
  );
  const [volume, setVolume] = useState<number>(0.24);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const renderedEpisodes = useMemo(
    () => episodes.filter((e) => e.render.hasFinal),
    [episodes]
  );

  const usageMap = useMemo(() => {
    const m: Record<string, string[]> = {};
    episodes.forEach((e) => {
      const id = (e.bgm || '').replace(/^bgm\//, '').replace(/\.mp3$/, '');
      if (!m[id]) m[id] = [];
      m[id].push(e.dirSlug);
    });
    return m;
  }, [episodes]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return catalog;
    return catalog.filter((t) =>
      `${t.id} ${t.label} ${t.best_for} ${t.bpm}`.toLowerCase().includes(q)
    );
  }, [catalog, search]);

  const togglePlay = (track: BgmTrack) => {
    const el = audioRef.current;
    if (!el) return;
    if (playingId === track.id && !el.paused) {
      el.pause();
      setPlayingId(null);
    } else {
      el.src = track.url;
      el.play().catch(() => {});
      setPlayingId(track.id);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">24 首内置 BGM 音乐库</h1>
          <p className="page-subtitle">
            在线试听全部曲目，并支持对任意已有成片执行 2 秒无损换 BGM（自动复用 _dry.mp4 + 人声侧链闪避）
          </p>
        </div>
      </div>

      <audio
        ref={audioRef}
        onEnded={() => setPlayingId(null)}
        className="hidden"
      />

      <div className="card mb-16">
        <div className="flex gap-12 items-center flex-wrap">
          <input
            className="input"
            style={{ width: 260 }}
            placeholder="搜索曲名 / BPM / 适用场景..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <div className="flex items-center gap-8 ml-auto flex-wrap">
            <span className="text-sm text-muted">快捷换配乐目标剧集：</span>
            <select
              className="select"
              style={{ width: 240 }}
              title={targetSlug || undefined}
              value={targetSlug}
              onChange={(e) => setTargetSlug(e.target.value)}
            >
              <option value="">-- 选择已有成片的剧集 --</option>
              {renderedEpisodes.map((ep) => (
                <option key={ep.dirSlug} value={ep.dirSlug}>
                  {ep.title.length > 14 ? `${ep.title.slice(0, 14)}…` : ep.title}
                </option>
              ))}
            </select>
            <span className="text-sm text-muted">音量 {volume.toFixed(2)}</span>
            <input
              type="range"
              min={0.1}
              max={0.45}
              step={0.02}
              value={volume}
              onChange={(e) => setVolume(Number(e.target.value))}
            />
          </div>
        </div>
      </div>

      <div className="episode-grid">
        {filtered.map((t) => {
          const isPlaying = playingId === t.id;
          const usedBy = usageMap[t.id] || [];
          return (
            <div
              className="ep-card"
              key={t.id}
              style={{
                borderColor: isPlaying ? 'var(--accent)' : undefined,
              }}
            >
              <div className="flex justify-between items-center gap-8">
                <div>
                  <div className="fw-strong text-md">{t.label}</div>
                  <div className="ep-slug">{t.id}</div>
                </div>
                <span className="badge badge-accent">{t.bpm} BPM</span>
              </div>

              <div className="text-sm text-muted lh-normal">
                {t.best_for}
              </div>

              {usedBy.length > 0 && (
                <div className="text-xs text-muted">
                  已用于：{usedBy.join(', ')}
                </div>
              )}

              <div className="ep-card-footer mt-auto">
                <button
                  className={`btn btn-sm ${isPlaying ? 'btn-primary' : ''}`}
                  disabled={!t.exists}
                  onClick={() => togglePlay(t)}
                >
                  {isPlaying ? '⏸ 暂停试听' : '▶ 试听'}
                </button>
                <button
                  className="btn btn-sm btn-green"
                  disabled={!targetSlug || !t.exists}
                  onClick={() => onSwapBgm(targetSlug, t.id, volume)}
                  title={targetSlug ? `2秒无损替换 ${targetSlug} 的 BGM` : '请先在上方选择目标剧集'}
                >
                  ⚡ 2秒应用到剧集
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
