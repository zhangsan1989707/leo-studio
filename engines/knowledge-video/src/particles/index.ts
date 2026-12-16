export * from "./geometry";
export { Particles } from "./Particles";
export { asset, sampleShape, type ShapeSource } from "./sample";
export { useShapes } from "./useShapes";

// 自绘剪影（public/assets/*.svg）
export const ASSET_NAMES = [
  "person",
  "pigeon",
  "phone",
  "chat",
  "brain",
  "card",
  "coin",
  "clock",
  "calendar",
  "dinosaur",
  "eye",
  "window",
  "pyramid",
  "wall",
  "tablet",
  "gazer",
] as const;
export type AssetName = (typeof ASSET_NAMES)[number];
