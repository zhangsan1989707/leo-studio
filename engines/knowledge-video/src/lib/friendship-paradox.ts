// 001：《为什么你总觉得朋友比你受欢迎？》——友谊悖论纯计算与确定性模拟模块
// 所有画面数字与脚本数字均由此处算出，禁止手写近似值。
import { mulberry32 } from "./random";

export type NodeInfo = {
  id: number;
  degree: number;
  friendsMean: number;
  fewerThanFriends: boolean;
  x: number;
  y: number;
};

export type NetworkSim = {
  n: number;
  edges: [number, number][];
  nodes: NodeInfo[];
  meanDegree: number;
  variance: number;
  friendEndMean: number; // 理论公式：mu + sigma^2 / mu = <k^2>/<k>
  fewerCount: number;
  equalCount: number;
  moreCount: number;
  fewerPct: number;
  maxDegree: number;
  hubIds: number[];
};

// —— 1. 最小 5 人派对模型（1 位社交达人 + 4 位普通客人） ——
export function fivePersonParty() {
  const degrees = [4, 1, 1, 1, 1];
  const edges: [number, number][] = [
    [0, 1],
    [0, 2],
    [0, 3],
    [0, 4],
  ];
  const n = degrees.length;
  const meanDegree = degrees.reduce((a, b) => a + b, 0) / n; // 1.6
  const sumSq = degrees.reduce((a, b) => a + b * b, 0); // 16 + 4 = 20
  const sumDeg = degrees.reduce((a, b) => a + b, 0); // 8
  const friendEndMean = sumSq / sumDeg; // 2.5
  const friendsMeans = [1, 4, 4, 4, 4];
  const fewerCount = degrees.filter((d, i) => d < friendsMeans[i]).length; // 4
  const fewerPct = Math.round((fewerCount / n) * 100); // 80
  return { n, degrees, edges, meanDegree, friendEndMean, friendsMeans, fewerCount, fewerPct };
}

// —— 2. 80 人真实偏好连接社交网络模拟（固定随机种子） ——
export const SIM_CONFIG = {
  n: 80,
  seed: 20261216,
  edgesPerNewNode: 2,
} as const;

export function simulateSocialNetwork(
  n: number = SIM_CONFIG.n,
  seed: number = SIM_CONFIG.seed,
  m: number = SIM_CONFIG.edgesPerNewNode,
): NetworkSim {
  const rng = mulberry32(seed);
  const adj: Set<number>[] = Array.from({ length: n }, () => new Set<number>());
  const edges: [number, number][] = [];

  const addEdge = (u: number, v: number) => {
    if (u === v || adj[u].has(v)) return false;
    adj[u].add(v);
    adj[v].add(u);
    edges.push(u < v ? [u, v] : [v, u]);
    return true;
  };

  // 初始 4 节点全连接核心
  for (let i = 0; i < 4; i++) {
    for (let j = i + 1; j < 4; j++) addEdge(i, j);
  }

  // Barabási-Albert 偏好连接：度数越高，越容易获得新朋友
  for (let i = 4; i < n; i++) {
    const targets = new Set<number>();
    let guard = 0;
    while (targets.size < m && guard < 500) {
      guard++;
      let totalWeight = 0;
      for (let j = 0; j < i; j++) totalWeight += adj[j].size + 0.5;
      let r = rng() * totalWeight;
      for (let j = 0; j < i; j++) {
        r -= adj[j].size + 0.5;
        if (r <= 0) {
          targets.add(j);
          break;
        }
      }
    }
    for (const t of targets) addEdge(i, t);
  }

  const degrees = adj.map((s) => s.size);
  const sumDeg = degrees.reduce((a, b) => a + b, 0);
  const meanDegree = sumDeg / n;
  const variance = degrees.reduce((a, d) => a + (d - meanDegree) ** 2, 0) / n;
  const sumSq = degrees.reduce((a, d) => a + d * d, 0);
  const friendEndMean = sumSq / sumDeg;

  // 按度数从大到小排布为同心星轨坐标（中心为高连接枢纽，外围为普通节点）
  const order = Array.from({ length: n }, (_, i) => i).sort((a, b) => degrees[b] - degrees[a] || a - b);
  const pos: [number, number][] = new Array(n);
  const cx = 960;
  const cy = 470;
  const goldenAngle = Math.PI * (3 - Math.sqrt(5));
  order.forEach((id, rank) => {
    const radius = rank === 0 ? 0 : 48 + Math.sqrt(rank / n) * 295;
    const angle = rank * goldenAngle + 0.4;
    // 椭圆展开以贴合 16:9 横屏视觉区（避开底部字幕 y>=820）
    pos[id] = [cx + Math.cos(angle) * radius * 1.48, cy + Math.sin(angle) * radius * 0.84];
  });

  let fewerCount = 0;
  let equalCount = 0;
  let moreCount = 0;
  const nodes: NodeInfo[] = Array.from({ length: n }, (_, id) => {
    const nbrs = [...adj[id]];
    const friendsMean = nbrs.length ? nbrs.reduce((a, v) => a + degrees[v], 0) / nbrs.length : 0;
    const fewerThanFriends = degrees[id] < friendsMean - 1e-9;
    if (fewerThanFriends) fewerCount++;
    else if (Math.abs(degrees[id] - friendsMean) <= 1e-9) equalCount++;
    else moreCount++;
    return {
      id,
      degree: degrees[id],
      friendsMean,
      fewerThanFriends,
      x: pos[id][0],
      y: pos[id][1],
    };
  });

  const maxDegree = Math.max(...degrees);
  const hubIds = order.slice(0, 5);
  return {
    n,
    edges,
    nodes,
    meanDegree,
    variance,
    friendEndMean,
    fewerCount,
    equalCount,
    moreCount,
    fewerPct: Math.round((fewerCount / n) * 100),
    maxDegree,
    hubIds,
  };
}

// —— 3. 对照实验：当所有人朋友数完全相等（方差 = 0，4-正则环网） ——
export function simulateUniformNetwork(n: number = SIM_CONFIG.n, k = 4) {
  const meanDegree = k;
  const variance = 0;
  const friendEndMean = meanDegree + variance / meanDegree;
  const fewerCount = 0;
  const fewerPct = 0;
  return { n, k, meanDegree, variance, friendEndMean, fewerCount, fewerPct };
}

// —— 4. 经核实的真实文献数据（出处见 episodes/001-friendship-paradox/notes.md） ——
export const HISTORICAL_FACTS = {
  feldYear: 1991,
  feldTotalGirls: 146,
  feldFewer: 80,
  feldMore: 41,
  feldSame: 25,
  facebookYear: 2011,
  facebookUsersMillion: 721,
  facebookFewerPct: 92.7,
  facebookMedianFewerPct: 83.6,
  harvardYear: 2010,
  harvardFluYear: 2009,
  harvardStudents: 744,
  harvardLeadDays: 13.9,
} as const;
