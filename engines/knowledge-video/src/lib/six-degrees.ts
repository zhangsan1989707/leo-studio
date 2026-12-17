// 014：六度分隔与小世界网络（Watts-Strogatz Small-World Network, 1998）纯计算模块
import { mulberry32 } from "./random";

export interface Edge {
  u: number;
  v: number;
  shortcut: boolean;
}

function avgShortestPath(n: number, adj: number[][]): number {
  let totalDist = 0;
  let pairs = 0;
  for (let s = 0; s < n; s++) {
    const dist = new Array<number>(n).fill(-1);
    dist[s] = 0;
    const q = [s];
    let head = 0;
    while (head < q.length) {
      const cur = q[head++];
      for (const nxt of adj[cur]) {
        if (dist[nxt] === -1) {
          dist[nxt] = dist[cur] + 1;
          q.push(nxt);
        }
      }
    }
    for (let t = s + 1; t < n; t++) {
      if (dist[t] > 0) {
        totalDist += dist[t];
        pairs++;
      }
    }
  }
  return Math.round((totalDist / Math.max(1, pairs)) * 100) / 100;
}

/** 构造 40 节点环形近邻网络（每点连左右各 2 个邻居），并逐步加入跨圈捷径边 */
export function buildSmallWorld(n = 40, shortcutCount = 6, seed = 1998): {
  n: number;
  ringEdges: Edge[];
  shortcuts: Edge[];
  ringAvgPath: number;
  smallWorldAvgPath: number;
  reductionPct: number;
} {
  const rng = mulberry32(seed);
  const ringEdges: Edge[] = [];
  const adjRing: number[][] = Array.from({ length: n }, () => []);

  for (let i = 0; i < n; i++) {
    for (const d of [1, 2]) {
      const j = (i + d) % n;
      ringEdges.push({ u: i, v: j, shortcut: false });
      adjRing[i].push(j);
      adjRing[j].push(i);
    }
  }
  const ringAvgPath = avgShortestPath(n, adjRing);

  const adjSw = adjRing.map((arr) => [...arr]);
  const shortcuts: Edge[] = [];
  const used = new Set<string>();
  while (shortcuts.length < shortcutCount) {
    const u = Math.floor(rng() * n);
    const v = (u + 8 + Math.floor(rng() * (n - 16))) % n;
    const key = u < v ? `${u}-${v}` : `${v}-${u}`;
    if (u === v || used.has(key)) continue;
    used.add(key);
    shortcuts.push({ u, v, shortcut: true });
    adjSw[u].push(v);
    adjSw[v].push(u);
  }
  const smallWorldAvgPath = avgShortestPath(n, adjSw);
  const reductionPct = Math.round(((ringAvgPath - smallWorldAvgPath) / ringAvgPath) * 100);

  return { n, ringEdges, shortcuts, ringAvgPath, smallWorldAvgPath, reductionPct };
}

export const SMALL_WORLD_FACTS = {
  milgramYear: 1967,
  wattsStrogatzYear: 1998,
  medianSteps: 6,
};
