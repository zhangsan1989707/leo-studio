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
      {/* Scheme A 统一顶栏 */}
      <div className="dash-topbar">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">音频素材库</h1>
            <span className="dash-date-chip">
              {catalog.length} 首内置 BGM · 2 秒无损侧链换配乐
            </span>
          </div>
        </div>
        <div className="header-actions">
          <input
            className="input input-compact"
            style={{ width: 220, height: 30 }}
            placeholder="搜索曲名 / BPM / 场景..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      <audio
        ref={audioRef}
        onEnded={() => setPlayingId(null)}
        className="hidden"
      />

      {/* 快捷换配乐目标条 */}
      <div className="wb-filter-bar">
        <span className="text-xs text-muted">
          显示 {filtered.length} / {catalog.length} 首曲目
        </span>
        <div className="flex items-center gap-10 flex-wrap">
          <span className="text-xs text-muted">目标成片</span>
          <select
            className="select"
            style={{ width: 220, height: 30, fontSize: 12 }}
            title={targetSlug || undefined}
            value={targetSlug}
            onChange={(e) => setTargetSlug(e.target.value)}
          >
            <option value="">-- 选择已有成片的剧集 --</option>
            {renderedEpisodes.map((ep) => (
              <option key={ep.dirSlug} value={ep.dirSlug}>
                {ep.title.length > 16 ? `${ep.title.slice(0, 16)}…` : ep.title}
              </option>
            ))}
          </select>
          <span className="text-xs text-muted font-mono">音量 {volume.toFixed(2)}</span>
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

      <div className="card p-0 overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th>曲目</th>
              <th>BPM</th>
              <th>适用场景</th>
              <th>已用于</th>
              <th style={{ textAlign: 'right' }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((t) => {
              const isPlaying = playingId === t.id;
              const usedBy = usageMap[t.id] || [];
              return (
                <tr key={t.id} style={isPlaying ? { background: 'var(--surface-2)' } : undefined}>
                  <td>
                    <div className="fw-medium">{t.label}</div>
                    <div className="ep-slug">{t.id}</div>
                  </td>
                  <td>
                    <span className="badge badge-accent">{t.bpm} BPM</span>
                  </td>
                  <td className="text-sm text-soft">{t.best_for}</td>
                  <td className="text-xs text-muted">
                    {usedBy.length > 0 ? usedBy.slice(0, 3).join(', ') + (usedBy.length > 3 ? ` +${usedBy.length - 3}` : '') : '—'}
                  </td>
                  <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                    <div className="flex items-center justify-end gap-6">
                      <button
                        className={`btn btn-sm ${isPlaying ? 'btn-primary' : ''}`}
                        disabled={!t.exists}
                        onClick={() => togglePlay(t)}
                      >
                        {isPlaying ? '暂停' : '试听'}
                      </button>
                      <button
                        className="btn btn-sm btn-green"
                        disabled={!targetSlug || !t.exists}
                        onClick={() => onSwapBgm(targetSlug, t.id, volume)}
                        title={targetSlug ? `2秒无损替换 ${targetSlug} 的 BGM` : '请先在上方选择目标剧集'}
                      >
                        2秒应用
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
