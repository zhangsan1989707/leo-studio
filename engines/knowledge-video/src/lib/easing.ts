// 纯函数缓动（不依赖 remotion），供 src/lib 与 src/particles 使用

// 三次贝塞尔缓动，与 CSS cubic-bezier 一致
export const cubicBezier = (x1: number, y1: number, x2: number, y2: number) => {
  const cx = 3 * x1;
  const bx = 3 * (x2 - x1) - cx;
  const ax = 1 - cx - bx;
  const cy = 3 * y1;
  const by = 3 * (y2 - y1) - cy;
  const ay = 1 - cy - by;
  const sx = (t: number) => ((ax * t + bx) * t + cx) * t;
  const sy = (t: number) => ((ay * t + by) * t + cy) * t;
  return (x: number) => {
    if (x <= 0) return 0;
    if (x >= 1) return 1;
    // 二分求 t，稳定且足够快
    let lo = 0;
    let hi = 1;
    let t = x;
    for (let i = 0; i < 30; i++) {
      t = (lo + hi) / 2;
      if (sx(t) < x) lo = t;
      else hi = t;
    }
    return sy(t);
  };
};

// 主缓动 cubic-bezier(0.22, 1, 0.36, 1)
export const easeMain = cubicBezier(0.22, 1, 0.36, 1);
export const easeInOut = cubicBezier(0.65, 0, 0.35, 1);

export const clamp01 = (x: number) => (x < 0 ? 0 : x > 1 ? 1 : x);
export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
// 把 x 从 [a,b] 映射到 [0,1] 并截断
export const progress = (x: number, a: number, b: number) => clamp01((x - a) / (b - a));
