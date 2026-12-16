// 粒子几何：采样、匹配、变形、散开/聚拢、呼吸。纯函数，可在 Node 中测试。
import { clamp01, easeMain, lerp } from "../lib/easing";
import { mulberry32, noise1, rand01, shuffle } from "../lib/random";

export type Pt = { x: number; y: number };

// 归一化形状：点以包围盒中心为原点，包围盒最长边 = 1
export type Shape = { pts: Pt[]; w: number; h: number };

// —— 采样 ——

// 从二值掩膜（1 = 实心）中采样恰好 n 个点：带抖动的网格 + 补足/裁剪
export const sampleMask = (mask: Uint8Array, mw: number, mh: number, n: number, seed: number): Shape => {
  let area = 0;
  let minX = mw;
  let minY = mh;
  let maxX = -1;
  let maxY = -1;
  for (let y = 0; y < mh; y++) {
    for (let x = 0; x < mw; x++) {
      if (mask[y * mw + x]) {
        area++;
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
    }
  }
  if (area === 0) throw new Error("sampleMask：掩膜为空");
  const at = (x: number, y: number) => {
    const xi = Math.floor(x);
    const yi = Math.floor(y);
    return xi >= 0 && yi >= 0 && xi < mw && yi < mh && mask[yi * mw + xi] === 1;
  };
  const r = mulberry32(seed);
  const step = Math.sqrt(area / n);
  let pts: Pt[] = [];
  for (let gy = minY + step / 2; gy <= maxY + 1; gy += step) {
    for (let gx = minX + step / 2; gx <= maxX + 1; gx += step) {
      const x = gx + (r() - 0.5) * step * 0.5;
      const y = gy + (r() - 0.5) * step * 0.5;
      if (at(x, y)) pts.push({ x, y });
    }
  }
  if (pts.length > n) pts = shuffle(pts, seed + 1).slice(0, n);
  let guard = 0;
  while (pts.length < n && guard++ < n * 200) {
    const x = minX + r() * (maxX - minX + 1);
    const y = minY + r() * (maxY - minY + 1);
    if (at(x, y)) pts.push({ x, y });
  }
  const bw = maxX - minX + 1;
  const bh = maxY - minY + 1;
  const s = Math.max(bw, bh);
  const cx = minX + bw / 2;
  const cy = minY + bh / 2;
  return { pts: pts.map((p) => ({ x: (p.x - cx) / s, y: (p.y - cy) / s })), w: bw / s, h: bh / s };
};

// 把归一化形状放到画面上：中心 (cx, cy)，限制在 boxW × boxH 内
export const fitShape = (shape: Shape, cx: number, cy: number, boxW: number, boxH: number = boxW): Pt[] => {
  const s = Math.min(boxW / shape.w, boxH / shape.h);
  return shape.pts.map((p) => ({ x: cx + p.x * s, y: cy + p.y * s }));
};

// 均匀随机云（用于散开后的状态或从无到有）
export const cloud = (n: number, cx: number, cy: number, rx: number, ry: number, seed: number): Pt[] => {
  const r = mulberry32(seed);
  return Array.from({ length: n }, () => {
    const a = r() * Math.PI * 2;
    const d = Math.sqrt(r());
    return { x: cx + Math.cos(a) * d * rx, y: cy + Math.sin(a) * d * ry };
  });
};

// 规则网格（用于“整齐的阵列”）
export const grid = (n: number, cx: number, cy: number, w: number, h: number): Pt[] => {
  const cols = Math.max(1, Math.round(Math.sqrt((n * w) / h)));
  const rows = Math.ceil(n / cols);
  return Array.from({ length: n }, (_, i) => ({
    x: cx - w / 2 + ((i % cols) + 0.5) * (w / cols),
    y: cy - h / 2 + (Math.floor(i / cols) + 0.5) * (h / rows),
  }));
};

// 点数对齐：把 pts 重复或抽样成 n 个（固定种子）
export const resample = (pts: Pt[], n: number, seed: number): Pt[] => {
  if (pts.length === n) return pts;
  if (pts.length > n) return shuffle(pts, seed).slice(0, n);
  const r = mulberry32(seed);
  const out = pts.slice();
  while (out.length < n) {
    const p = pts[Math.floor(r() * pts.length)];
    out.push({ x: p.x + (r() - 0.5) * 2, y: p.y + (r() - 0.5) * 2 });
  }
  return out;
};

// —— 匹配：让 A[i] → B[i] 的路径尽量短、少交叉 ——

export const hilbertIndex = (x: number, y: number, order = 10) => {
  const n = 1 << order;
  let d = 0;
  let xi = Math.max(0, Math.min(n - 1, Math.floor(x * n)));
  let yi = Math.max(0, Math.min(n - 1, Math.floor(y * n)));
  for (let s = n >> 1; s > 0; s >>= 1) {
    const rx = (xi & s) > 0 ? 1 : 0;
    const ry = (yi & s) > 0 ? 1 : 0;
    d += s * s * ((3 * rx) ^ ry);
    if (ry === 0) {
      if (rx === 1) {
        xi = s - 1 - xi;
        yi = s - 1 - yi;
      }
      const tmp = xi;
      xi = yi;
      yi = tmp;
    }
  }
  return d;
};

const d2 = (a: Pt, b: Pt) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2;

export const totalCost = (a: Pt[], b: Pt[]) => a.reduce((s, p, i) => s + d2(p, b[i]), 0);

// 为 A 中每个点找 B 中的配对点下标（一一对应），matchPoints 返回重排后的 B。
// 先按希尔伯特曲线次序粗配对（相对位置相近的点配在一起），
// 再做随机两两交换的局部优化：交换后总距离平方更小就交换。
export const matchIndices = (a: Pt[], b: Pt[], seed = 1, iterations = 24): number[] => {
  if (a.length !== b.length) throw new Error(`matchPoints：点数不一致 ${a.length} vs ${b.length}`);
  const n = a.length;
  const bbox = (pts: Pt[]) => {
    let x0 = Infinity;
    let y0 = Infinity;
    let x1 = -Infinity;
    let y1 = -Infinity;
    for (const p of pts) {
      if (p.x < x0) x0 = p.x;
      if (p.y < y0) y0 = p.y;
      if (p.x > x1) x1 = p.x;
      if (p.y > y1) y1 = p.y;
    }
    return { x0, y0, span: Math.max(x1 - x0, y1 - y0) || 1 };
  };
  // 各自归一化后再排序：形状 A 的左上部分对应形状 B 的左上部分
  const ba = bbox(a);
  const bb = bbox(b);
  const ia = a
    .map((p, i) => ({ i, k: hilbertIndex((p.x - ba.x0) / ba.span, (p.y - ba.y0) / ba.span) }))
    .sort((u, v) => u.k - v.k);
  const ib = b
    .map((p, i) => ({ i, k: hilbertIndex((p.x - bb.x0) / bb.span, (p.y - bb.y0) / bb.span) }))
    .sort((u, v) => u.k - v.k);
  // out[i] 是与 a[i] 配对的 b 的下标
  const out: number[] = new Array(n);
  for (let j = 0; j < n; j++) out[ia[j].i] = ib[j].i;

  const rankOf = new Array<number>(n);
  ia.forEach((e, rank) => (rankOf[e.i] = rank));
  const r = mulberry32(seed);
  const total = n * iterations;
  for (let t = 0; t < total; t++) {
    const i = Math.floor(r() * n);
    let j: number;
    if (t % 2 === 0) {
      // 在希尔伯特次序的邻域内找（≈ 空间上相邻），收敛更快
      const rank = rankOf[i] + Math.round((r() - 0.5) * 64);
      j = ia[Math.max(0, Math.min(n - 1, rank))].i;
    } else {
      j = Math.floor(r() * n);
    }
    if (i === j) continue;
    const before = d2(a[i], b[out[i]]) + d2(a[j], b[out[j]]);
    const after = d2(a[i], b[out[j]]) + d2(a[j], b[out[i]]);
    if (after < before) {
      const tmp = out[i];
      out[i] = out[j];
      out[j] = tmp;
    }
  }
  return out;
};

export const matchPoints = (a: Pt[], b: Pt[], seed = 1, iterations = 24): Pt[] =>
  matchIndices(a, b, seed, iterations).map((k) => b[k]);

// —— 运动 ——

// 变形：A → B（B 应已与 A 匹配）。每个粒子有错开的起止时间和一点弧线，看起来像流动。
export const morph = (
  a: Pt[],
  b: Pt[],
  t: number,
  seed = 7,
  opts: { stagger?: number; curl?: number } = {},
): Pt[] => {
  const stagger = opts.stagger ?? 0.3;
  const curl = opts.curl ?? 0.18;
  if (t <= 0) return a;
  if (t >= 1) return b;
  return a.map((p, i) => {
    const q = b[i];
    const delay = rand01(seed, i) * stagger;
    const e = easeMain(clamp01((t - delay) / (1 - stagger)));
    const dx = q.x - p.x;
    const dy = q.y - p.y;
    const bend = Math.sin(e * Math.PI) * curl * (rand01(seed + 1, i) - 0.5) * 2;
    return { x: p.x + dx * e - dy * bend, y: p.y + dy * e + dx * bend };
  });
};

// 散开：amount 0 = 原形，1 = 完全散开（沿随机方向飞出 radius 左右）
export const scatter = (a: Pt[], amount: number, seed = 11, radius = 500): Pt[] => {
  if (amount <= 0) return a;
  const e = easeMain(clamp01(amount));
  return a.map((p, i) => {
    const ang = rand01(seed, i) * Math.PI * 2;
    const dist = radius * (0.25 + 0.75 * rand01(seed + 1, i));
    return { x: p.x + Math.cos(ang) * dist * e, y: p.y + Math.sin(ang) * dist * e };
  });
};

// 聚拢：从散开状态回到形状（scatter 的反向）
export const gather = (a: Pt[], t: number, seed = 11, radius = 500) => scatter(a, 1 - t, seed, radius);

// 呼吸抖动：基于帧号的平滑噪声，振幅 amp 像素
export const breathe = (a: Pt[], frame: number, amp = 1.5, seed = 3, speed = 0.04): Pt[] =>
  a.map((p, i) => ({
    x: p.x + (noise1(seed + i * 2, frame * speed + i * 0.37) - 0.5) * 2 * amp,
    y: p.y + (noise1(seed + i * 2 + 1, frame * speed + i * 0.61) - 0.5) * 2 * amp,
  }));

// 整体平移、绕 (ox, oy) 缩放
export const transform = (a: Pt[], dx: number, dy: number, scale = 1, ox = 0, oy = 0): Pt[] =>
  a.map((p) => ({ x: ox + (p.x - ox) * scale + dx, y: oy + (p.y - oy) * scale + dy }));

export const centroid = (a: Pt[]): Pt => {
  let x = 0;
  let y = 0;
  for (const p of a) {
    x += p.x;
    y += p.y;
  }
  return { x: x / a.length, y: y / a.length };
};

export const mix = (a: Pt[], b: Pt[], t: number): Pt[] =>
  a.map((p, i) => ({ x: lerp(p.x, b[i].x, t), y: lerp(p.y, b[i].y, t) }));

// 旋臂星系（倾斜的螺旋盘 + 致密核心），rotation 为整体转角（弧度）
export const galaxy = (n: number, cx: number, cy: number, r: number, seed: number, rotation = 0, arms = 2, tilt = 0.55): Pt[] => {
  const rnd = mulberry32(seed);
  return Array.from({ length: n }, (_, i) => {
    let rad: number;
    let ang: number;
    if (i % 5 === 0) {
      // 核心
      rad = r * 0.18 * Math.sqrt(rnd());
      ang = rnd() * Math.PI * 2;
    } else {
      const t = Math.pow(rnd(), 0.7);
      rad = r * (0.12 + 0.88 * t);
      ang = ((i % arms) * Math.PI * 2) / arms + t * Math.PI * 3.2 + (rnd() - 0.5) * 0.55;
    }
    ang += rotation;
    return { x: cx + Math.cos(ang) * rad, y: cy + Math.sin(ang) * rad * tilt };
  });
};

// 圆环上的点（轨道、表盘外圈）
export const ring = (n: number, cx: number, cy: number, rx: number, ry: number = rx, jitter = 0, seed = 1): Pt[] => {
  const rnd = mulberry32(seed);
  return Array.from({ length: n }, (_, i) => {
    const a = (i / n) * Math.PI * 2;
    const j = 1 + (rnd() - 0.5) * jitter;
    return { x: cx + Math.cos(a) * rx * j, y: cy + Math.sin(a) * ry * j };
  });
};
