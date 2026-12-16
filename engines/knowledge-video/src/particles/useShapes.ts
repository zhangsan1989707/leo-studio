import { useEffect, useState } from "react";
import { cancelRender, continueRender, delayRender } from "remotion";
import type { Shape } from "./geometry";
import { sampleShape, type ShapeSource } from "./sample";

// 采样一组形状（同样的点数，便于互相变形）。采样完成前阻塞渲染。
export const useShapes = <K extends string>(
  sources: Record<K, ShapeSource>,
  n: number,
  seed = 1,
): Record<K, Shape> | null => {
  const key = JSON.stringify([sources, n, seed]);
  const [shapes, setShapes] = useState<Record<K, Shape> | null>(null);
  const [handle] = useState(() => delayRender(`采样粒子形状 ${Object.keys(sources).join(",")}`));

  useEffect(() => {
    let alive = true;
    const entries = Object.entries(sources) as [K, ShapeSource][];
    Promise.all(entries.map(([k, s], i) => sampleShape(s, n, seed + i).then((sh) => [k, sh] as const)))
      .then((list) => {
        if (!alive) return;
        setShapes(Object.fromEntries(list) as Record<K, Shape>);
        continueRender(handle);
      })
      .catch((e) => cancelRender(e));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  return shapes;
};
