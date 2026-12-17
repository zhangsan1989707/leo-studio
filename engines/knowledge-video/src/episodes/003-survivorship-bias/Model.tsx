// 003：二战轰炸机蓝图 + 200 架次弹孔模拟 + 幽灵坠毁层显影（b13–b24）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { simulateBomberSorties } from "../../lib/survivorship-bias";
import { useTheme } from "../../styles";

export const BomberModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin, frame } = useBeatEase();
  const sim = useMemo(() => simulateBomberSorties(1943, 200), []);

  const showPlane = p("b13", 0, 0.45);
  const hitProg = lin("b14", 0.05, 0.92);
  const markSurv = p("b16", 0.05, 0.6);
  const markLost = p("b17", 0.05, 0.65);
  const hideLost = p("b18", 0.05, 0.65);
  const ghostReveal = p("b21", 0.05, 0.7);
  const addArmor = p("b22", 0.1, 0.7);
  const lockArmor = p("b23", 0.05, 0.6);
  const showCard = p("b24", 0.05, 0.55);

  const visibleCount = Math.round(sim.hits.length * hitProg);
  const pulse = 0.5 + 0.5 * Math.sin(frame / 7);

  // 引擎坠毁点透明度：b18 消失，b21 作为红色幽灵层重新显影
  const lostAlpha = Math.max(1 - hideLost, ghostReveal * 0.92);

  return (
    <AbsoluteFill style={{ opacity: showPlane }}>
      <Tag text="示意模拟 · 200 架次轰炸机中弹分布" opacity={showPlane} />

      {/* 左侧读数面板 */}
      <div style={{ position: "absolute", left: 100, top: 150, opacity: Math.max(markSurv, hideLost) * (1 - showCard * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted }}>返航样本中 · 引擎中弹占比</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 60, color: COLORS.gold, marginTop: 4 }}>
          {sim.survivorEngineShare}%
        </div>
        {ghostReveal > 0.05 ? (
          <div style={{ marginTop: 26, opacity: ghostReveal }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.red }}>坠毁样本中 · 引擎中弹占比</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.red, filter: glow(COLORS.red, 0.6), marginTop: 4 }}>
              {sim.lostEngineShare}%
            </div>
          </div>
        ) : null}
      </div>

      {/* 右侧状态标牌 */}
      <div style={{ position: "absolute", right: 110, top: 170, textAlign: "right", opacity: hideLost * (1 - showCard * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted }}>当前可见样本</div>
        <div style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 38, color: ghostReveal > 0.3 ? COLORS.red : COLORS.gold, marginTop: 6 }}>
          {ghostReveal > 0.3 ? "返航 + 坠毁全样本" : `仅返航 ${sim.survivedSorties} 架`}
        </div>
      </div>

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showCard * 0.75 }}>
        {/* 轰炸机工程蓝图轮廓（中心 960, 445） */}
        <g stroke={COLORS.text} strokeWidth={2.5} fill={`${COLORS.bg}AA`} strokeOpacity={0.75}>
          {/* 机身 */}
          <path d="M 960 220 C 986 240, 992 310, 990 480 L 978 655 L 942 655 L 930 480 C 928 310, 934 240, 960 220 Z" />
          {/* 左右主翼 */}
          <path d="M 932 365 L 595 405 L 595 445 L 930 462 Z" />
          <path d="M 988 365 L 1325 405 L 1325 445 L 990 462 Z" />
          {/* 水平尾翼 */}
          <path d="M 944 600 L 825 628 L 825 650 L 944 646 Z" />
          <path d="M 976 600 L 1095 628 L 1095 650 L 976 646 Z" />
          {/* 左右双发引擎舱 */}
          <rect x={812} y={358} width={48} height={82} rx={14} stroke={COLORS.gold} strokeWidth={3} />
          <rect x={1060} y={358} width={48} height={82} rx={14} stroke={COLORS.gold} strokeWidth={3} />
        </g>

        {/* 引擎空白警示圈 + 金色装甲盾 */}
        {addArmor > 0.05 ? (
          <g opacity={addArmor}>
            {[836, 1084].map((ex) => (
              <g key={ex}>
                <circle cx={ex} cy={398} r={54 + pulse * 10} fill="none" stroke={COLORS.gold} strokeWidth={3} style={{ filter: glow(COLORS.gold, 0.7) }} />
                <rect
                  x={ex - 32}
                  y={352}
                  width={64}
                  height={94}
                  rx={16}
                  fill={`${COLORS.gold}33`}
                  stroke={COLORS.gold}
                  strokeWidth={4}
                  opacity={lockArmor}
                />
              </g>
            ))}
            <text x={960} y={310} fill={COLORS.gold} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={30} textAnchor="middle" opacity={lockArmor}>
              双发引擎 · 优先加装装甲
            </text>
          </g>
        ) : null}

        {/* 200 个弹孔分布 */}
        {sim.hits.slice(0, visibleCount).map((h, i) => {
          const op = h.survived ? 0.92 : lostAlpha;
          if (op <= 0.02) return null;
          const col = h.survived
            ? markSurv > 0.2
              ? COLORS.gold
              : COLORS.red
            : markLost > 0.2 || ghostReveal > 0.2
            ? COLORS.red
            : COLORS.red;
          return (
            <circle
              key={i}
              cx={h.x}
              cy={h.y}
              r={h.survived ? 4.5 : 5.5}
              fill={col}
              opacity={op}
              style={!h.survived && ghostReveal > 0.2 ? { filter: glow(COLORS.red, 0.7) } : undefined}
            />
          );
        })}
      </svg>

      {/* b24 核心法则卡片 */}
      {showCard > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 100, opacity: showCard }}>
          <div
            style={{
              padding: "44px 74px",
              border: `1px solid ${COLORS.gold}66`,
              background: `${COLORS.bg}DD`,
              borderRadius: 14,
              textAlign: "center",
              boxShadow: `0 0 50px ${COLORS.gold}22`,
            }}
          >
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted, letterSpacing: "0.14em", marginBottom: 16 }}>
              ABRAHAM WALD · 1943
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontWeight: 900, fontSize: 64, color: COLORS.gold, filter: glow(COLORS.gold, 0.7) }}>
              可见样本 ≠ 全体样本
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.text, marginTop: 22 }}>
              沉默的坠毁数据，才是决定生死的分母
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
