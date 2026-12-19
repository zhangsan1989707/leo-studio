import { useSyncExternalStore } from 'react';
import { api, type BootstrapResponse } from './api';
import type { ArticleSummary, BgmTrack, EpisodeSummary, OverviewResponse, TaskRecord } from './types';

export interface WorkbenchState {
  data: OverviewResponse | null;
  loading: boolean;
  error: string | null;
  activeTask: TaskRecord | null;
  drawerExpanded: boolean;
  toast: string | null;
  episodeRefreshSignal: number;
  scheduleVersion: number;
  referenceVersion: number;
  evaluationsVersion: number;
}

const listeners = new Set<() => void>();
let toastTimer: number | null = null;
let sseSource: EventSource | null = null;
let bootstrapCache: BootstrapResponse | null = null;

let state: WorkbenchState = {
  data: null,
  loading: true,
  error: null,
  activeTask: null,
  drawerExpanded: true,
  toast: null,
  episodeRefreshSignal: 0,
  scheduleVersion: 0,
  referenceVersion: 0,
  evaluationsVersion: 0,
};

function setState(patch: Partial<WorkbenchState> | ((prev: WorkbenchState) => WorkbenchState)) {
  state = typeof patch === 'function' ? patch(state) : { ...state, ...patch };
  listeners.forEach((fn) => fn());
}

export function showToast(msg: string) {
  if (toastTimer) window.clearTimeout(toastTimer);
  setState({ toast: msg });
  toastTimer = window.setTimeout(() => setState({ toast: null }), 3200);
}

export function setDrawerExpanded(expanded: boolean) {
  setState({ drawerExpanded: expanded });
}

export function clearActiveTask() {
  setState({ activeTask: null });
}

export function trackTask(task: TaskRecord) {
  setState((prev) => {
    const existing = prev.data?.tasks || [];
    const nextTasks = [task, ...existing.filter((t) => t.id !== task.id)].slice(0, 40);
    return {
      ...prev,
      activeTask: task,
      drawerExpanded: true,
      data: prev.data ? { ...prev.data, tasks: nextTasks } : prev.data,
    };
  });
}

export function patchEpisode(summary: EpisodeSummary) {
  setState((prev) => {
    if (!prev.data) return prev;
    const idx = prev.data.episodes.findIndex((e) => e.dirSlug === summary.dirSlug);
    const episodes =
      idx >= 0
        ? prev.data.episodes.map((e, i) => (i === idx ? summary : e))
        : [summary, ...prev.data.episodes];
    return {
      ...prev,
      data: { ...prev.data, episodes },
      episodeRefreshSignal: prev.episodeRefreshSignal + 1,
    };
  });
}

export function patchArticle(summary: ArticleSummary) {
  setState((prev) => {
    if (!prev.data) return prev;
    const idx = prev.data.articles.findIndex((a) => a.slug === summary.slug);
    const articles =
      idx >= 0
        ? prev.data.articles.map((a, i) => (i === idx ? summary : a))
        : [summary, ...prev.data.articles];
    return {
      ...prev,
      data: { ...prev.data, articles },
      episodeRefreshSignal: prev.episodeRefreshSignal + 1,
    };
  });
}

export function setBgmCatalog(bgmCatalog: BgmTrack[]) {
  if (bootstrapCache) {
    bootstrapCache = { ...bootstrapCache, bgmCatalog };
  }
  setState((prev) => {
    if (!prev.data) return prev;
    return {
      ...prev,
      data: { ...prev.data, bgmCatalog },
    };
  });
}

export async function refreshBgmCatalog() {
  bootstrapCache = null;
  await loadOverview();
}

export async function loadOverview() {
  try {
    const [boot, ov] = await Promise.all([
      bootstrapCache ? Promise.resolve(bootstrapCache) : api.getBootstrap(),
      api.getOverview(true),
    ]);
    bootstrapCache = boot;
    const merged: OverviewResponse = { ...boot, ...ov };
    setState((prev) => {
      const running = merged.tasks.find((t) => t.status === 'running' || t.status === 'queued') || null;
      return {
        ...prev,
        data: merged,
        loading: false,
        error: null,
        activeTask: prev.activeTask || running,
      };
    });
  } catch (err: any) {
    setState({ loading: false, error: err?.message || '无法连接工作台后端' });
  }
}

export function connectEventStream() {
  if (sseSource) return;
  const es = new EventSource('/api/stream');
  sseSource = es;

  es.addEventListener('task.log', (e: MessageEvent) => {
    try {
      const { id, lines, totalLogs } = JSON.parse(e.data) as { id: string; lines: string[]; totalLogs: number };
      setState((prev) => {
        if (!prev.activeTask || prev.activeTask.id !== id) return prev;
        return {
          ...prev,
          activeTask: {
            ...prev.activeTask,
            logs: [...prev.activeTask.logs, ...lines].slice(-1500),
            totalLogs,
          },
        };
      });
    } catch { /* ignore */ }
  });

  es.addEventListener('task.update', (e: MessageEvent) => {
    try {
      const next = JSON.parse(e.data) as TaskRecord;
      let finishedToast: string | null = null;
      setState((prev) => {
        const prevActive = prev.activeTask;
        const isTracked = prevActive && prevActive.id === next.id;
        if (isTracked && (prevActive.status === 'running' || prevActive.status === 'queued') && next.status !== 'running' && next.status !== 'queued') {
          finishedToast =
            next.status === 'done'
              ? `✅ ${next.label} 完成`
              : next.status === 'cancelled'
              ? `🛑 ${next.label} 已取消`
              : `❌ ${next.label} 失败（退出码 ${next.exitCode}）`;
        }
        const mergedActive = isTracked
          ? { ...next, logs: prevActive.logs.length >= next.logs.length ? prevActive.logs : next.logs }
          : prevActive || (next.status === 'running' || next.status === 'queued' ? next : null);
        const tasks = prev.data
          ? [next, ...prev.data.tasks.filter((t) => t.id !== next.id)].slice(0, 40)
          : [];
        return {
          ...prev,
          activeTask: mergedActive,
          data: prev.data ? { ...prev.data, tasks } : prev.data,
          episodeRefreshSignal: finishedToast ? prev.episodeRefreshSignal + 1 : prev.episodeRefreshSignal,
        };
      });
      if (finishedToast) showToast(finishedToast);
    } catch { /* ignore */ }
  });

  es.addEventListener('episode.patch', (e: MessageEvent) => {
    try {
      const { summary } = JSON.parse(e.data) as { summary: EpisodeSummary };
      if (summary) patchEpisode(summary);
    } catch { /* ignore */ }
  });

  es.addEventListener('article.patch', (e: MessageEvent) => {
    try {
      const { summary } = JSON.parse(e.data) as { summary: ArticleSummary };
      if (summary) patchArticle(summary);
    } catch { /* ignore */ }
  });

  es.addEventListener('douyin.schedule', () => {
    setState((prev) => ({ ...prev, scheduleVersion: prev.scheduleVersion + 1 }));
  });

  es.addEventListener('reference.updated', () => {
    setState((prev) => ({ ...prev, referenceVersion: prev.referenceVersion + 1 }));
  });

  es.addEventListener('dashboard.updated', () => {
    setState((prev) => ({ ...prev, episodeRefreshSignal: prev.episodeRefreshSignal + 1 }));
  });

  es.addEventListener('bgm.updated', () => { refreshBgmCatalog(); });
  es.addEventListener('ideas.updated', () => { loadOverview(); });
  es.addEventListener('evaluations.updated', () => {
    setState((prev) => ({ ...prev, evaluationsVersion: prev.evaluationsVersion + 1 }));
  });
  es.addEventListener('workspace.refresh', () => { loadOverview(); });
}

export function useStore<T>(selector: (s: WorkbenchState) => T): T {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => selector(state)
  );
}

/** 统一异步动作执行器：自动捕获错误并弹 Toast，消除全站重复 try/catch 样板。 */
export async function runAction<T>(fn: () => Promise<T>, okMsg?: string | ((res: T) => string)): Promise<T | null> {
  try {
    const res = await fn();
    if (okMsg) showToast(typeof okMsg === 'function' ? okMsg(res) : okMsg);
    return res;
  } catch (err: any) {
    showToast(`❌ ${err?.message || '操作失败'}`);
    return null;
  }
}
