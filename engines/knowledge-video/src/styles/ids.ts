// 风格 id 列表（纯数据，脚本和 Node 工具也能用）。新增风格时同步 themes.tsx 的 STYLES。
export const STYLE_LIST = [
  { id: "classic", name: "经典暗房" },
  { id: "noir-gold", name: "暗金档案" },
  { id: "moonlit", name: "月夜红线" },
  { id: "atlas", name: "舆图线框" },
  { id: "amber", name: "琥珀流光" },
  { id: "spotlight", name: "剧场聚光" },
  { id: "lineart", name: "白线极简" },
] as const;
export const STYLE_ID_LIST: string[] = STYLE_LIST.map((s) => s.id);
