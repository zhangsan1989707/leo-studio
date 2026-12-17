// 014：六度分隔 40 节点极简白线环网 + 6 条金色跨界捷径（5.38 → 3.47，-36%）（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { buildSmallWorld } from "../../lib/six-degrees";
import { useTheme } from "../../styles";

export const SmallWorldModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const net = useMemo(() => buildSmallWorld(40, 6, 1998), []);

  const show = p("b11", 0, 0.5);
  const shortcutProg = lin("b18", 0.05, 0.9);
  const showDrop = p("b20", 0.05, 0.65);
  const showFormula = p("b26", 0.05, 0.55);

  const cx = 960;
  const cy = 445;
  const R = 250;
  const pts = useMemo(
    () =>
      Array.from({ length: net.n }, (_, i) => {
        const a = (i / net.n) * Math.PI * 2 - Math.PI / 2;
        return [cx + Math.cos(a) * R, cy + Math.sin(a) * R] as [number, number];
      }),
    [net.n]
  );

  const visibleShortcuts = Math.round(net.shortcuts.length * shortcutProg);

  return (
    <AbsoluteFill style={{ opacity: show }}>
      <Tag text="模拟 · 40 节点瓦茨-斯托加茨小世界网络" opacity={show * (1 - showFormula * 0.7)} />

      {/* 左侧平均距离读数 */}
      <div style={{ position: "absolute", left: 100, top: 195, opacity: 1 - showFormula * 0.78 }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted }}>
          {showDrop > 0.2 ? "加入 6 条弱连接后" : "纯熟人近邻环网"}
        </div>
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 68,
            color: showDrop > 0.2 ? COLORS.gold : COLORS.text,
            filter: showDrop > 0.2 ? glow(COLORS.gold, 0.7) : undefined,
            marginTop: 6,
          }}
        >
          {showDrop > 0.2 ? `${net.smallWorldAvgPath} 步` : `${net.ringAvgPath} 步`}
        </div>
        {showDrop > 0.2 ? (
          <div style={{ fontFamily: FONTS.mono, fontSize: 28, color: COLORS.gold, marginTop: 12 }}>
            平均距离暴跌 -{net.reductionPct}%
          </div>
        ) : null}
      </div>

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.78 }}>
        {net.ringEdges.map((e, i) => (
          <line key={`r${i}`} x1={pts[e.u][0]} y1={pts[e.u][1]} x2={pts[e.v][0]} y2={pts[e.v][1]} stroke={COLORS.text} strokeWidth={1.2} strokeOpacity={0.25} />
        ))}
        {net.shortcuts.slice(0, visibleShortcuts).map((e, i) => (
          <line
            key={`s${i}`}
            x1={pts[e.u][0]}
            y1={pts[e.u][1]}
            x2={pts[e.v][0]}
            y2={pts[e.v][1]}
            stroke={COLORS.gold}
            strokeWidth={3.8}
            style={{ filter: glow(COLORS.gold, 0.85) }}
          />
        ))}
        {pts.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={5} fill={COLORS.text} />
        ))}
      </svg>

      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 95, opacity: showFormula }}>
          <div style={{ padding: "44px 72px", border: `1px solid ${COLORS.gold}66`, background: `${COLORS.bg}E6`, borderRadius: 14, textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted }}>小世界网络 · SMALL-WORLD NETWORK</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.gold, marginTop: 14 }}>
              高聚类熟人圈 + 极少数跨界弱连接
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.text, marginTop: 18 }}>
              只需 6 条随机虫洞，整个世界立刻折叠成 6 步之内
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
