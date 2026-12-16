// 浏览器端：把剪影图片 / SVG 路径 / 文字栅格化成掩膜，再交给 sampleMask 采样。
import { staticFile } from "remotion";
import { sampleMask, type Shape } from "./geometry";

export type ShapeSource =
  | { type: "image"; src: string }
  | { type: "path"; d: string; viewBox: [number, number]; evenOdd?: boolean }
  | { type: "text"; text: string; font?: string; weight?: number; letterSpacing?: number };

const RASTER = 640; // 栅格化时最长边像素

const loadImage = (src: string) =>
  new Promise<HTMLImageElement>((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error(`无法加载剪影：${src}`));
    img.src = src;
  });

const maskFromCanvas = (ctx: CanvasRenderingContext2D, w: number, h: number) => {
  const data = ctx.getImageData(0, 0, w, h).data;
  const m = new Uint8Array(w * h);
  for (let i = 0; i < w * h; i++) m[i] = data[i * 4 + 3] > 127 ? 1 : 0;
  return m;
};

const rasterize = async (src: ShapeSource) => {
  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d", { willReadFrequently: true })!;
  if (src.type === "image") {
    const img = await loadImage(src.src);
    const iw = img.naturalWidth || 400;
    const ih = img.naturalHeight || 400;
    const s = RASTER / Math.max(iw, ih);
    canvas.width = Math.round(iw * s);
    canvas.height = Math.round(ih * s);
    ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  } else if (src.type === "path") {
    const [vw, vh] = src.viewBox;
    const s = RASTER / Math.max(vw, vh);
    canvas.width = Math.round(vw * s);
    canvas.height = Math.round(vh * s);
    ctx.scale(s, s);
    ctx.fillStyle = "#fff";
    ctx.fill(new Path2D(src.d), src.evenOdd ? "evenodd" : "nonzero");
  } else {
    const family = src.font ?? '"Noto Serif SC"';
    const weight = src.weight ?? 900;
    const size = 220;
    const font = `${weight} ${size}px ${family}`;
    await document.fonts.load(font, src.text);
    ctx.font = font;
    const spacing = (src.letterSpacing ?? 0.04) * size;
    const chars = [...src.text];
    const widths = chars.map((c) => ctx.measureText(c).width);
    const total = widths.reduce((a, b) => a + b, 0) + spacing * (chars.length - 1);
    canvas.width = Math.ceil(total + size * 0.4);
    canvas.height = Math.ceil(size * 1.5);
    ctx.font = font;
    ctx.fillStyle = "#fff";
    ctx.textBaseline = "middle";
    let x = size * 0.2;
    chars.forEach((c, i) => {
      ctx.fillText(c, x, canvas.height / 2);
      x += widths[i] + spacing;
    });
  }
  return { mask: maskFromCanvas(ctx, canvas.width, canvas.height), w: canvas.width, h: canvas.height };
};

const cache = new Map<string, Promise<Shape>>();

export const sampleShape = (src: ShapeSource, n: number, seed = 1): Promise<Shape> => {
  const key = JSON.stringify([src, n, seed]);
  let p = cache.get(key);
  if (!p) {
    p = rasterize(src).then(({ mask, w, h }) => sampleMask(mask, w, h, n, seed));
    cache.set(key, p);
  }
  return p;
};

// 自绘剪影：public/assets/<name>.svg
export const asset = (name: string): ShapeSource => ({ type: "image", src: staticFile(`assets/${name}.svg`) });
