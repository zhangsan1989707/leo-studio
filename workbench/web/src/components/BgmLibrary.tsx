import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { BgmTrack, EpisodeSummary } from '../types';

interface Props {
  catalog: BgmTrack[];
  episodes: EpisodeSummary[];
  onSwapBgm: (slug: string, bgmId: string, volume: number) => void;
  onDeleteBgm: (track: BgmTrack) => Promise<boolean>;
}

type SourceFilter = 'all' | 'bgm' | 'douyin_bgm';

const STORAGE_KEY = 'wb-bgm-library-v1';
const PAGE_SIZE_OPTIONS = [20, 30, 50, 100] as const;

interface PersistedState {
  sourceFilter?: SourceFilter;
  narrationSafeOnly?: boolean;
  pageSize?: number;
  page?: number;
  lastPlayedId?: string | null;
  recentIds?: string[];
  volume?: number;
  targetSlug?: string;
}

function loadPersisted(): PersistedState {
  if (typeof window === 'undefined') return {};
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === 'object' ? parsed : {};
  } catch {
    return {};
  }
}

function savePersisted(patch: PersistedState) {
  if (typeof window === 'undefined') return;
  try {
    const cur = loadPersisted();
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ ...cur, ...patch }));
  } catch {
    // ignore storage quota errors
  }
}

function formatDuration(sec?: number): string {
  if (!sec || !Number.isFinite(sec) || sec <= 0) return '0:00';
  const total = Math.floor(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function buildPageNumbers(current: number, total: number): Array<number | 'ellipsis'> {
  if (total <= 7) {
    return Array.from({ length: total }, (_, i) => i + 1);
  }
  const pages: Array<number | 'ellipsis'> = [1];
  const left = Math.max(2, current - 1);
  const right = Math.min(total - 1, current + 1);
  if (left > 2) pages.push('ellipsis');
  for (let p = left; p <= right; p++) pages.push(p);
  if (right < total - 1) pages.push('ellipsis');
  pages.push(total);
  return pages;
}

export const BgmLibrary: React.FC<Props> = ({ catalog, episodes, onSwapBgm, onDeleteBgm }) => {
  const initial = useMemo(() => loadPersisted(), []);

  const [search, setSearch] = useState('');
  const [sourceFilter, setSourceFilter] = useState<SourceFilter>(
    initial.sourceFilter === 'bgm' || initial.sourceFilter === 'douyin_bgm' ? initial.sourceFilter : 'all'
  );
  const [narrationSafeOnly, setNarrationSafeOnly] = useState<boolean>(Boolean(initial.narrationSafeOnly));
  const [pageSize, setPageSize] = useState<number>(
    PAGE_SIZE_OPTIONS.includes(initial.pageSize as any) ? (initial.pageSize as number) : 30
  );
  const [page, setPage] = useState<number>(Math.max(1, Number(initial.page) || 1));
  const [jumpInput, setJumpInput] = useState('');

  // 播放状态与记忆
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [isPaused, setIsPaused] = useState<boolean>(true);
  const [lastPlayedId, setLastPlayedId] = useState<string | null>(initial.lastPlayedId || null);
  const [recentIds, setRecentIds] = useState<string[]>(
    Array.isArray(initial.recentIds) ? initial.recentIds.slice(0, 8) : []
  );
  const [currentTime, setCurrentTime] = useState<number>(0);
  const [audioDuration, setAudioDuration] = useState<number>(0);

  // 光标、高亮定位、行内二次确认删除
  const [cursorId, setCursorId] = useState<string | null>(initial.lastPlayedId || null);
  const [flashingId, setFlashingId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const [targetSlug, setTargetSlug] = useState<string>(() => {
    const saved = initial.targetSlug;
    if (saved && episodes.some((e) => e.dirSlug === saved && e.render.hasFinal)) return saved;
    return episodes.find((e) => e.render.hasFinal)?.dirSlug || '';
  });
  const [volume, setVolume] = useState<number>(
    typeof initial.volume === 'number' && initial.volume >= 0.1 && initial.volume <= 0.45 ? initial.volume : 0.24
  );

  const audioRef = useRef<HTMLAudioElement | null>(null);
  const rowRefs = useRef<Record<string, HTMLTableRowElement | null>>({});
  const tableTopRef = useRef<HTMLDivElement | null>(null);
  const pendingScrollIdRef = useRef<string | null>(null);
  const confirmTimerRef = useRef<number | null>(null);
  const flashTimerRef = useRef<number | null>(null);

  // 持久化用户偏好与记忆播放
  useEffect(() => {
    savePersisted({
      sourceFilter,
      narrationSafeOnly,
      pageSize,
      page,
      lastPlayedId,
      recentIds,
      volume,
      targetSlug,
    });
  }, [sourceFilter, narrationSafeOnly, pageSize, page, lastPlayedId, recentIds, volume, targetSlug]);

  const renderedEpisodes = useMemo(
    () => episodes.filter((e) => e.render.hasFinal),
    [episodes]
  );

  const trackById = useMemo(() => {
    const map = new Map<string, BgmTrack>();
    for (const t of catalog) map.set(t.id, t);
    return map;
  }, [catalog]);

  const counts = useMemo(() => {
    let builtin = 0;
    let douyin = 0;
    for (const t of catalog) {
      if (t.source === 'douyin_bgm') douyin++;
      else builtin++;
    }
    return { all: catalog.length, builtin, douyin };
  }, [catalog]);

  const usageMap = useMemo(() => {
    const byId: Record<string, string[]> = {};
    const byDouyinIndex: Record<number, string[]> = {};
    episodes.forEach((e) => {
      const raw = (e.bgm || '').trim();
      if (!raw) return;
      if (raw.startsWith('douyin_bgm/')) {
        if (!byId[raw]) byId[raw] = [];
        byId[raw].push(e.dirSlug);
      } else if (raw.startsWith('douyin:')) {
        const idx = Number(raw.slice(7));
        if (Number.isFinite(idx)) {
          if (!byDouyinIndex[idx]) byDouyinIndex[idx] = [];
          byDouyinIndex[idx].push(e.dirSlug);
        }
      } else {
        const id = raw.replace(/^bgm\//, '').replace(/\.mp3$/, '');
        if (!byId[id]) byId[id] = [];
        byId[id].push(e.dirSlug);
      }
    });
    return { byId, byDouyinIndex };
  }, [episodes]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return catalog.filter((t) => {
      const src = t.source === 'douyin_bgm' ? 'douyin_bgm' : 'bgm';
      if (sourceFilter !== 'all' && src !== sourceFilter) return false;
      if (narrationSafeOnly && src === 'douyin_bgm' && !t.narrationSafe) return false;
      if (!q) return true;
      return `${t.id} ${t.label} ${t.author || ''} ${t.best_for} ${t.bpm}`
        .toLowerCase()
        .includes(q);
    });
  }, [catalog, search, sourceFilter, narrationSafeOnly]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);

  useEffect(() => {
    if (page > totalPages) setPage(totalPages);
  }, [page, totalPages]);

  const pageTracks = useMemo(() => {
    const start = (safePage - 1) * pageSize;
    return filtered.slice(start, start + pageSize);
  }, [filtered, safePage, pageSize]);

  // 当前播放或上次记忆播放的曲目对象
  const activePlayerTrack = useMemo(() => {
    if (playingId && trackById.has(playingId)) return trackById.get(playingId)!;
    if (lastPlayedId && trackById.has(lastPlayedId)) return trackById.get(lastPlayedId)!;
    return null;
  }, [playingId, lastPlayedId, trackById]);

  const recentTracks = useMemo(
    () => recentIds.map((id) => trackById.get(id)).filter((t): t is BgmTrack => Boolean(t)),
    [recentIds, trackById]
  );

  // 触发高亮并滚动到目标行
  const triggerLocateScroll = useCallback((id: string) => {
    const row = rowRefs.current[id];
    if (!row) return false;
    row.scrollIntoView({ behavior: 'smooth', block: 'center' });
    row.focus({ preventScroll: true });
    setFlashingId(id);
    if (flashTimerRef.current) window.clearTimeout(flashTimerRef.current);
    flashTimerRef.current = window.setTimeout(() => setFlashingId(null), 1600);
    return true;
  }, []);

  // 翻页/重置筛选后如果有待定位的曲目，渲染完立即滚动过去
  useEffect(() => {
    const targetId = pendingScrollIdRef.current;
    if (!targetId) return;
    const raf = window.requestAnimationFrame(() => {
      if (triggerLocateScroll(targetId)) {
        pendingScrollIdRef.current = null;
      }
    });
    return () => window.cancelAnimationFrame(raf);
  }, [safePage, pageTracks, triggerLocateScroll]);

  // 清理定时器
  useEffect(() => {
    return () => {
      if (confirmTimerRef.current) window.clearTimeout(confirmTimerRef.current);
      if (flashTimerRef.current) window.clearTimeout(flashTimerRef.current);
    };
  }, []);

  const recordPlayed = useCallback((id: string) => {
    setLastPlayedId(id);
    setRecentIds((prev) => [id, ...prev.filter((x) => x !== id)].slice(0, 8));
  }, []);

  const playTrack = useCallback(
    (track: BgmTrack) => {
      const el = audioRef.current;
      if (!el || !track.exists) return;
      setCursorId(track.id);
      if (playingId === track.id) {
        if (el.paused) {
          el.play().catch(() => {});
          setIsPaused(false);
        } else {
          el.pause();
          setIsPaused(true);
        }
        return;
      }
      el.src = track.url;
      el.currentTime = 0;
      setCurrentTime(0);
      setAudioDuration(track.duration || 0);
      el.play().catch(() => {});
      setPlayingId(track.id);
      setIsPaused(false);
      recordPlayed(track.id);
    },
    [playingId, recordPlayed]
  );

  // 定位任意曲目（默认定位当前/上次播放曲目）
  const locateTrack = useCallback(
    (targetId?: string | null) => {
      const id = targetId || playingId || lastPlayedId;
      if (!id || !trackById.has(id)) return;
      setCursorId(id);

      const idxInFiltered = filtered.findIndex((t) => t.id === id);
      if (idxInFiltered >= 0) {
        const targetPage = Math.floor(idxInFiltered / pageSize) + 1;
        pendingScrollIdRef.current = id;
        if (targetPage !== safePage) {
          setPage(targetPage);
        } else {
          window.requestAnimationFrame(() => {
            if (triggerLocateScroll(id)) pendingScrollIdRef.current = null;
          });
        }
        return;
      }

      // 当前曲目被搜索或筛选隐藏了：自动切回全部并清空搜索词以显示并定位
      const idxInAll = catalog.findIndex((t) => t.id === id);
      if (idxInAll >= 0) {
        setSearch('');
        setSourceFilter('all');
        setNarrationSafeOnly(false);
        const targetPage = Math.floor(idxInAll / pageSize) + 1;
        pendingScrollIdRef.current = id;
        setPage(targetPage);
      }
    },
    [playingId, lastPlayedId, trackById, filtered, pageSize, safePage, catalog, triggerLocateScroll]
  );

  // 上一首 / 下一首（基于当前筛选列表）
  const stepPlay = useCallback(
    (delta: -1 | 1) => {
      if (filtered.length === 0) return;
      const curId = playingId || lastPlayedId || cursorId;
      const curIdx = curId ? filtered.findIndex((t) => t.id === curId) : -1;
      const nextIdx = curIdx < 0 ? 0 : (curIdx + delta + filtered.length) % filtered.length;
      const nextTrack = filtered[nextIdx];
      if (!nextTrack) return;
      playTrack(nextTrack);
      const nextPage = Math.floor(nextIdx / pageSize) + 1;
      if (nextPage !== safePage) setPage(nextPage);
    },
    [filtered, playingId, lastPlayedId, cursorId, playTrack, pageSize, safePage]
  );

  const goToPage = useCallback(
    (nextPage: number, scrollTop = true) => {
      const clamped = Math.max(1, Math.min(totalPages, nextPage));
      setPage(clamped);
      if (scrollTop) {
        tableTopRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    },
    [totalPages]
  );

  // 行内二次确认删除，删除后保持滚动位置与光标顺延到下一首
  const requestDelete = (trackId: string) => {
    if (confirmTimerRef.current) window.clearTimeout(confirmTimerRef.current);
    setConfirmDeleteId(trackId);
    confirmTimerRef.current = window.setTimeout(() => {
      setConfirmDeleteId((cur) => (cur === trackId ? null : cur));
    }, 4500);
  };

  const executeDelete = async (track: BgmTrack) => {
    if (confirmTimerRef.current) window.clearTimeout(confirmTimerRef.current);
    setConfirmDeleteId(null);

    // 1. 记录删除前的滚动容器位置与顺延目标曲目
    const scrollContainer = document.querySelector('.main-scroll') as HTMLElement | null;
    const savedScrollTop = scrollContainer ? scrollContainer.scrollTop : 0;

    const idxInFiltered = filtered.findIndex((t) => t.id === track.id);
    const nextCursorTrack =
      (idxInFiltered >= 0 && filtered[idxInFiltered + 1]) ||
      (idxInFiltered > 0 && filtered[idxInFiltered - 1]) ||
      null;

    // 2. 如果删的是正在播放的曲目，先优雅暂停
    if (playingId === track.id && audioRef.current) {
      audioRef.current.pause();
      audioRef.current.removeAttribute('src');
      setPlayingId(null);
      setIsPaused(true);
      setCurrentTime(0);
    }

    setDeletingId(track.id);
    try {
      const ok = await onDeleteBgm(track);
      if (ok) {
        if (lastPlayedId === track.id) {
          setLastPlayedId(recentIds.find((id) => id !== track.id) || null);
        }
        setRecentIds((prev) => prev.filter((id) => id !== track.id));
        if (nextCursorTrack) {
          setCursorId(nextCursorTrack.id);
        }
        // 3. 恢复滚动位置并把焦点平滑移到下一行，不丢位置
        window.requestAnimationFrame(() => {
          if (scrollContainer) {
            scrollContainer.scrollTop = savedScrollTop;
          }
          if (nextCursorTrack) {
            rowRefs.current[nextCursorTrack.id]?.focus({ preventScroll: true });
          }
        });
      }
    } finally {
      setDeletingId(null);
    }
  };

  // 键盘快捷键：↑↓/jk 选曲，Space 播放/暂停，←→ 翻页，L 定位当前播放，Esc 取消删除确认
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;

      if (e.key === 'Escape' && confirmDeleteId) {
        setConfirmDeleteId(null);
        return;
      }

      if (e.key === 'l' || e.key === 'L') {
        if (playingId || lastPlayedId) {
          e.preventDefault();
          locateTrack();
        }
        return;
      }

      if (e.key === 'ArrowLeft') {
        if (safePage > 1) {
          e.preventDefault();
          goToPage(safePage - 1);
        }
        return;
      }

      if (e.key === 'ArrowRight') {
        if (safePage < totalPages) {
          e.preventDefault();
          goToPage(safePage + 1);
        }
        return;
      }

      if (e.key === 'ArrowDown' || e.key === 'j' || e.key === 'ArrowUp' || e.key === 'k') {
        if (filtered.length === 0) return;
        e.preventDefault();
        const delta = e.key === 'ArrowDown' || e.key === 'j' ? 1 : -1;
        const curIdx = cursorId ? filtered.findIndex((t) => t.id === cursorId) : -1;
        const baseIdx = curIdx >= 0 ? curIdx : (safePage - 1) * pageSize;
        const nextIdx = Math.max(0, Math.min(filtered.length - 1, curIdx >= 0 ? baseIdx + delta : baseIdx));
        const nextTrack = filtered[nextIdx];
        if (!nextTrack) return;
        setCursorId(nextTrack.id);
        const targetPage = Math.floor(nextIdx / pageSize) + 1;
        if (targetPage !== safePage) {
          setPage(targetPage);
          pendingScrollIdRef.current = nextTrack.id;
        } else {
          const row = rowRefs.current[nextTrack.id];
          if (row) {
            row.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
            row.focus({ preventScroll: true });
          }
        }
        return;
      }

      if (e.key === ' ') {
        const target =
          (cursorId && trackById.get(cursorId)) ||
          (playingId && trackById.get(playingId)) ||
          pageTracks[0];
        if (target) {
          e.preventDefault();
          playTrack(target);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [
    confirmDeleteId,
    playingId,
    lastPlayedId,
    locateTrack,
    safePage,
    totalPages,
    goToPage,
    filtered,
    cursorId,
    pageSize,
    trackById,
    pageTracks,
    playTrack,
  ]);

  const pageNumbers = useMemo(() => buildPageNumbers(safePage, totalPages), [safePage, totalPages]);

  return (
    <div className="bgm-root">
      {/* Scheme A 统一顶栏 */}
      <div className="dash-topbar mb-0">
        <div className="dash-topbar-left">
          <div className="dash-topbar-title-group">
            <h1 className="dash-topbar-title">音频素材库</h1>
            <span className="dash-date-chip">
              内置 {counts.builtin} 首 + 抖音曲库 {counts.douyin} 首 · 2 秒无损侧链换配乐
            </span>
          </div>
        </div>
        <div className="header-actions">
          {activePlayerTrack && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => locateTrack(activePlayerTrack.id)}
              title={`快速定位到：${activePlayerTrack.label} (快捷键 L)`}
            >
              🎯 定位{playingId && !isPaused ? '正在播放' : '上次播放'}
            </button>
          )}
          <input
            className="input input-compact"
            style={{ width: 240, height: 30 }}
            placeholder="搜索曲名 / 作者 / BPM / 场景..."
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </div>
      </div>

      <audio
        ref={audioRef}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setAudioDuration(e.currentTarget.duration || 0)}
        onPlay={() => setIsPaused(false)}
        onPause={() => setIsPaused(true)}
        onEnded={() => {
          setIsPaused(true);
          setCurrentTime(0);
        }}
        className="hidden"
      />

      {/* 最近听过（记忆播放历史） */}
      {recentTracks.length > 0 && (
        <div className="bgm-recent-strip">
          <span className="text-xs text-muted fw-medium nowrap">最近听过：</span>
          {recentTracks.map((rt) => {
            const active = playingId === rt.id && !isPaused;
            return (
              <button
                key={rt.id}
                type="button"
                className={`bgm-recent-chip ${active ? 'is-playing' : ''}`}
                onClick={() => {
                  locateTrack(rt.id);
                  playTrack(rt);
                }}
                title={`点击定位并试听：${rt.label}`}
              >
                <span className="truncate">{active ? '▶ ' : ''}{rt.label}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* 来源筛选与快捷换配乐目标条 */}
      <div className="wb-filter-bar flex-wrap gap-10 mb-0" ref={tableTopRef}>
        <div className="flex items-center gap-8 flex-wrap">
          <div className="pill-group">
            <button
              type="button"
              className={`filter-pill ${sourceFilter === 'all' ? 'active' : ''}`}
              onClick={() => {
                setSourceFilter('all');
                setPage(1);
              }}
            >
              全部 ({counts.all})
            </button>
            <button
              type="button"
              className={`filter-pill ${sourceFilter === 'bgm' ? 'active' : ''}`}
              onClick={() => {
                setSourceFilter('bgm');
                setPage(1);
              }}
            >
              内置 BGM ({counts.builtin})
            </button>
            <button
              type="button"
              className={`filter-pill ${sourceFilter === 'douyin_bgm' ? 'active' : ''}`}
              onClick={() => {
                setSourceFilter('douyin_bgm');
                setPage(1);
              }}
            >
              抖音曲库 ({counts.douyin})
            </button>
          </div>

          {sourceFilter !== 'bgm' && (
            <label
              className="flex items-center gap-4 text-xs text-muted"
              style={{ cursor: 'pointer', userSelect: 'none' }}
              title="仅显示抖音曲库中判定为纯音乐/可配解说的曲目"
            >
              <input
                type="checkbox"
                checked={narrationSafeOnly}
                onChange={(e) => {
                  setNarrationSafeOnly(e.target.checked);
                  setPage(1);
                }}
              />
              <span>仅纯音乐</span>
            </label>
          )}

          <span className="text-xs text-muted">
            第 {safePage} / {totalPages} 页 · 共 {filtered.length} 首
          </span>
        </div>

        <div className="flex items-center gap-10 flex-wrap">
          <span className="text-xs text-muted">目标成片</span>
          <select
            className="select"
            style={{ width: 210, height: 30, fontSize: 12 }}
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

      {/* 曲目列表表格 + 分页栏 */}
      <div className="card p-0 overflow-x-auto">
        <table className="data-table">
          <thead>
            <tr>
              <th style={{ width: 44 }}>#</th>
              <th>曲目</th>
              <th>来源</th>
              <th>BPM</th>
              <th>适用场景 / 属性</th>
              <th>已用于</th>
              <th style={{ textAlign: 'right' }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {pageTracks.map((t, rowIdx) => {
              const globalNum = (safePage - 1) * pageSize + rowIdx + 1;
              const isCurrentPlaying = playingId === t.id && !isPaused;
              const isLastPlayed = lastPlayedId === t.id && !isCurrentPlaying;
              const isCursor = cursorId === t.id;
              const isFlashing = flashingId === t.id;
              const isConfirming = confirmDeleteId === t.id;
              const isDeleting = deletingId === t.id;
              const isDouyin = t.source === 'douyin_bgm';
              const usedBy = [
                ...(usageMap.byId[t.id] || []),
                ...(t.index != null ? usageMap.byDouyinIndex[t.index] || [] : []),
              ];
              const durLabel = t.duration && t.duration > 0 ? formatDuration(t.duration) : '';

              const rowClass = [
                'bgm-row',
                isCurrentPlaying ? 'is-playing' : isCursor ? 'is-cursor' : '',
                isFlashing ? 'is-flashing' : '',
              ]
                .filter(Boolean)
                .join(' ');

              return (
                <tr
                  key={t.id}
                  ref={(el) => {
                    rowRefs.current[t.id] = el;
                  }}
                  tabIndex={-1}
                  className={rowClass}
                  onClick={() => setCursorId(t.id)}
                >
                  <td className="text-xs text-muted font-mono">{globalNum}</td>
                  <td>
                    <div className="fw-medium flex items-center gap-6 flex-wrap">
                      <span>
                        {isCurrentPlaying && <span className="bgm-playing-dot" />}
                        {t.label}
                      </span>
                      {isCurrentPlaying && <span className="badge badge-accent">播放中</span>}
                      {isLastPlayed && <span className="badge badge-neutral">上次播放</span>}
                    </div>
                    <div className="ep-slug">
                      {t.id}
                      {durLabel ? ` · ${durLabel}` : ''}
                    </div>
                  </td>
                  <td style={{ whiteSpace: 'nowrap' }}>
                    <span className={`badge ${isDouyin ? 'badge-info' : 'badge-ok'}`}>
                      {isDouyin ? '抖音曲库' : '内置'}
                    </span>
                  </td>
                  <td style={{ whiteSpace: 'nowrap' }}>
                    {t.bpm > 0 ? (
                      <span className="badge badge-accent">{t.bpm} BPM</span>
                    ) : (
                      <span className="text-xs text-muted">—</span>
                    )}
                  </td>
                  <td className="text-sm text-soft">{t.best_for}</td>
                  <td className="text-xs text-muted">
                    {usedBy.length > 0
                      ? usedBy.slice(0, 3).join(', ') + (usedBy.length > 3 ? ` +${usedBy.length - 3}` : '')
                      : '—'}
                  </td>
                  <td style={{ textAlign: 'right', whiteSpace: 'nowrap' }}>
                    <div className="flex items-center justify-end gap-6">
                      <button
                        type="button"
                        className={`btn btn-sm ${isCurrentPlaying ? 'btn-primary' : ''}`}
                        disabled={!t.exists || isDeleting}
                        onClick={(e) => {
                          e.stopPropagation();
                          playTrack(t);
                        }}
                      >
                        {isCurrentPlaying ? '暂停' : '试听'}
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm btn-green"
                        disabled={!targetSlug || !t.exists || isDeleting}
                        onClick={(e) => {
                          e.stopPropagation();
                          onSwapBgm(targetSlug, t.id, volume);
                        }}
                        title={targetSlug ? `2秒无损替换 ${targetSlug} 的 BGM` : '请先在上方选择目标剧集'}
                      >
                        2秒应用
                      </button>
                      {isConfirming ? (
                        <span className="confirm-inline" onClick={(e) => e.stopPropagation()}>
                          <button
                            type="button"
                            className="btn btn-sm btn-danger-solid"
                            disabled={isDeleting}
                            onClick={() => executeDelete(t)}
                            title={
                              usedBy.length > 0
                                ? `注意：已有 ${usedBy.length} 期剧集引用该曲目，点击确认永久删除`
                                : `永久删除 public/${t.file}`
                            }
                          >
                            {isDeleting ? '删除中...' : usedBy.length > 0 ? `确认删(${usedBy.length}期在用)` : '确认删除'}
                          </button>
                          <button
                            type="button"
                            className="btn btn-sm btn-ghost"
                            disabled={isDeleting}
                            onClick={() => setConfirmDeleteId(null)}
                          >
                            取消
                          </button>
                        </span>
                      ) : (
                        <button
                          type="button"
                          className="btn btn-sm btn-danger"
                          disabled={isDeleting}
                          onClick={(e) => {
                            e.stopPropagation();
                            setCursorId(t.id);
                            requestDelete(t.id);
                          }}
                          title={`删除音频文件 public/${t.file}（点击后行内确认，不跳滚动条）`}
                        >
                          {isDeleting ? '删除中...' : '删除'}
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              );
            })}
            {pageTracks.length === 0 && (
              <tr>
                <td colSpan={7} className="text-center text-muted p-24">
                  没有匹配的音频素材
                </td>
              </tr>
            )}
          </tbody>
        </table>

        {/* 完整分页条 */}
        <div className="bgm-pagination">
          <div className="flex items-center gap-10 flex-wrap">
            <span className="text-xs text-muted">
              显示 {filtered.length === 0 ? 0 : (safePage - 1) * pageSize + 1}–
              {Math.min(safePage * pageSize, filtered.length)} / 共 {filtered.length} 首
            </span>
            <select
              className="select"
              style={{ height: 28, fontSize: 12, paddingLeft: 8 }}
              value={pageSize}
              onChange={(e) => {
                setPageSize(Number(e.target.value));
                setPage(1);
              }}
            >
              {PAGE_SIZE_OPTIONS.map((sz) => (
                <option key={sz} value={sz}>
                  每页 {sz} 首
                </option>
              ))}
            </select>
            <span className="text-xs text-faint">
              快捷键：↑↓ 选曲 · Space 试听 · ←→ 翻页 · L 定位当前播放
            </span>
          </div>

          <div className="bgm-page-btns">
            <button
              type="button"
              className="bgm-page-btn"
              disabled={safePage <= 1}
              onClick={() => goToPage(1)}
              title="第一页"
            >
              «
            </button>
            <button
              type="button"
              className="bgm-page-btn"
              disabled={safePage <= 1}
              onClick={() => goToPage(safePage - 1)}
            >
              上一页
            </button>
            {pageNumbers.map((p, idx) =>
              p === 'ellipsis' ? (
                <span key={`e-${idx}`} className="bgm-page-ellipsis">
                  …
                </span>
              ) : (
                <button
                  key={p}
                  type="button"
                  className={`bgm-page-btn ${p === safePage ? 'active' : ''}`}
                  onClick={() => goToPage(p)}
                >
                  {p}
                </button>
              )
            )}
            <button
              type="button"
              className="bgm-page-btn"
              disabled={safePage >= totalPages}
              onClick={() => goToPage(safePage + 1)}
            >
              下一页
            </button>
            <button
              type="button"
              className="bgm-page-btn"
              disabled={safePage >= totalPages}
              onClick={() => goToPage(totalPages)}
              title="最后一页"
            >
              »
            </button>
            <form
              className="flex items-center gap-4 ml-auto"
              onSubmit={(e) => {
                e.preventDefault();
                const n = parseInt(jumpInput, 10);
                if (Number.isFinite(n) && n >= 1) {
                  goToPage(n);
                  setJumpInput('');
                }
              }}
            >
              <input
                className="input input-compact"
                style={{ width: 52, height: 28, textAlign: 'center' }}
                placeholder="页码"
                value={jumpInput}
                onChange={(e) => setJumpInput(e.target.value.replace(/[^\d]/g, ''))}
              />
              <button type="submit" className="bgm-page-btn" disabled={!jumpInput}>
                跳转
              </button>
            </form>
          </div>
        </div>
      </div>

      {/* 吸底迷你播放条：随时控制播放、拖拽进度、一键定位回原位置 */}
      {activePlayerTrack && (
        <div className="bgm-mini-player">
          <div className="bgm-mini-info">
            <span className={`badge ${activePlayerTrack.source === 'douyin_bgm' ? 'badge-info' : 'badge-ok'}`}>
              {activePlayerTrack.source === 'douyin_bgm' ? '抖音曲库' : '内置'}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-6">
                {playingId === activePlayerTrack.id && !isPaused && <span className="bgm-playing-dot" style={{ marginRight: 0 }} />}
                <button
                  type="button"
                  className="bgm-mini-title-btn"
                  onClick={() => locateTrack(activePlayerTrack.id)}
                  title="点击快速定位到列表中这首歌的位置"
                >
                  {activePlayerTrack.label}
                </button>
                {activePlayerTrack.bpm > 0 && (
                  <span className="badge badge-accent">{activePlayerTrack.bpm} BPM</span>
                )}
              </div>
              <div className="text-xs text-muted truncate">
                {playingId === activePlayerTrack.id && !isPaused ? '正在播放' : '上次播放记忆'} · {activePlayerTrack.best_for}
              </div>
            </div>
          </div>

          <div className="bgm-mini-controls">
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => stepPlay(-1)}
              title="上一首"
            >
              ⏮
            </button>
            <button
              type="button"
              className="btn btn-sm btn-primary"
              onClick={() => playTrack(activePlayerTrack)}
            >
              {playingId === activePlayerTrack.id && !isPaused ? '⏸ 暂停' : '▶ 播放'}
            </button>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => stepPlay(1)}
              title="下一首"
            >
              ⏭
            </button>
            <span className="text-xs text-muted font-mono nowrap">
              {formatDuration(currentTime)}
            </span>
            <input
              type="range"
              className="bgm-seek-range"
              min={0}
              max={Math.max(1, audioDuration || activePlayerTrack.duration || 1)}
              step={0.5}
              value={Math.min(currentTime, Math.max(1, audioDuration || activePlayerTrack.duration || 1))}
              onChange={(e) => {
                const t = Number(e.target.value);
                setCurrentTime(t);
                if (audioRef.current && playingId === activePlayerTrack.id) {
                  audioRef.current.currentTime = t;
                }
              }}
            />
            <span className="text-xs text-muted font-mono nowrap">
              {formatDuration(audioDuration || activePlayerTrack.duration)}
            </span>
          </div>

          <div className="bgm-mini-actions">
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => locateTrack(activePlayerTrack.id)}
              title="跳转到这首歌所在页并高亮定位 (快捷键 L)"
            >
              🎯 定位
            </button>
            <button
              type="button"
              className="btn btn-sm btn-green"
              disabled={!targetSlug || !activePlayerTrack.exists}
              onClick={() => onSwapBgm(targetSlug, activePlayerTrack.id, volume)}
              title={targetSlug ? `2秒无损替换 ${targetSlug} 的 BGM` : '请先选择目标剧集'}
            >
              2秒应用
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
