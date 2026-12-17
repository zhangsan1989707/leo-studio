// 005：23 人极简几何圆环（22 射线 vs 253 全配对星网）+ n=1..70 精确概率曲线（b11–b26）
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { birthdayCurve } from "../../lib/birthday-paradox";
import { useTheme } from "../../styles";

export const BirthdayCircleModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin } = useBeatEase();
  const curve = useMemo(() => birthdayCurve(70), []);

  const showRing = p("b11", 0, 0.45) * (1 - p("b21", 0, 0.35));
  const show22 = p("b12", 0.05, 0.75) * (1 - p("b15", 0, 0.3));
  const show59 = p("b13", 0, 0.45) * (1 - p("b15", 0, 0.3));
  const allPairsProg = lin("b15", 0.05, 0.92);
  const show253 = p("b16", 0, 0.45);
  const showNoMatch = p("b19", 0, 0.45);
  const show5073 = p("b20", 0, 0.45);

  const showCurve = p("b21", 0.08, 0.5);
  const drawCurve = p("b22", 0.05, 0.85);
  const mark50 = p("b23", 0.05, 0.55);
  const mark70 = p("b25", 0.05, 0.55);
  const showFormula = p("b26", 0.05, 0.55);

  // 23 人环形坐标
  const cx = 960;
  const cy = 445;
  const R = 250;
  const pts = useMemo(
    () =>
      Array.from({ length: 23 }, (_, i) => {
        const a = (i / 23) * Math.PI * 2 - Math.PI / 2;
        return [cx + Math.cos(a) * R, cy + Math.sin(a) * R] as [number, number];
      }),
    []
  );

  const allPairs = useMemo(() => {
    const arr: [number, number][] = [];
    for (let i = 0; i < 23; i++) {
      for (let j = i + 1; j < 23; j++) arr.push([i, j]);
    }
    return arr;
  }, []);

  const visiblePairs = Math.round(allPairs.length * allPairsProg);

  // 曲线坐标系
  const X0 = 320;
  const X1 = 1600;
  const Y0 = 700;
  const Y1 = 220;
  const px = (n: number) => X0 + ((n - 1) / 69) * (X1 - X0);
  const py = (pct: number) => Y0 - (pct / 100) * (Y0 - Y1);

  const curveSteps = Math.max(2, Math.round(curve.length * Math.max(0.03, drawCurve)));
  const curvePath = curve
    .slice(0, curveSteps)
    .map((pt, i) => `${i === 0 ? "M" : "L"}${px(pt.n).toFixed(1)} ${py(pt.probPct).toFixed(1)}`)
    .join(" ");

  return (
    <AbsoluteFill>
      {/* Part A: 23人几何星网（b11-b20） */}
      {showRing > 0.02 ? (
        <AbsoluteFill style={{ opacity: showRing }}>
          <Tag text="精确计算 · 23 人两两配对模型" opacity={showRing} />

          {/* 左侧读数 */}
          <div style={{ position: "absolute", left: 105, top: 155, opacity: Math.max(show59, show253) }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted }}>
              {show253 > 0.2 ? "全体两两配对总数" : "仅与你一人比对"}
            </div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 66, color: show253 > 0.2 ? COLORS.gold : COLORS.blue, marginTop: 4 }}>
              {show253 > 0.2 ? "253 对" : "22 对"}
            </div>
            {showNoMatch > 0.05 ? (
              <div style={{ marginTop: 22, fontFamily: FONTS.mono, fontSize: 26, color: COLORS.muted, opacity: showNoMatch }}>
                全不撞概率：49.27%
              </div>
            ) : null}
          </div>

          {/* 右侧概率读数 */}
          <div style={{ position: "absolute", right: 105, top: 155, textAlign: "right", opacity: Math.max(show59, show5073) }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted }}>撞生日概率</div>
            <div
              style={{
                fontFamily: FONTS.mono,
                fontSize: 72,
                color: show5073 > 0.2 ? COLORS.gold : COLORS.blue,
                filter: show5073 > 0.2 ? glow(COLORS.gold, 0.7) : undefined,
                marginTop: 4,
              }}
            >
              {show5073 > 0.2 ? "50.73%" : "5.9%"}
            </div>
          </div>

          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
            {/* 仅 22 条从 0 号发出的蓝色射线 */}
            {show22 > 0.02
              ? pts.slice(1).map(([x, y], i) => (
                  <line
                    key={`s${i}`}
                    x1={pts[0][0]}
                    y1={pts[0][1]}
                    x2={pts[0][0] + (x - pts[0][0]) * show22}
                    y2={pts[0][1] + (y - pts[0][1]) * show22}
                    stroke={COLORS.blue}
                    strokeWidth={1.6}
                    strokeOpacity={0.65 * show22}
                  />
                ))
              : null}

            {/* 253 条全体两两连线 */}
            {allPairs.slice(0, visiblePairs).map(([u, v], i) => (
              <line key={`a${i}`} x1={pts[u][0]} y1={pts[u][1]} x2={pts[v][0]} y2={pts[v][1]} stroke={COLORS.text} strokeWidth={0.8} strokeOpacity={0.14} />
            ))}

            {/* 金色碰撞高亮连线（节点 3 与 14） */}
            {show253 > 0.1 ? (
              <line
                x1={pts[3][0]}
                y1={pts[3][1]}
                x2={pts[14][0]}
                y2={pts[14][1]}
                stroke={COLORS.gold}
                strokeWidth={4.5}
                opacity={show253}
                style={{ filter: glow(COLORS.gold, 0.9) }}
              />
            ) : null}

            {/* 23 个节点 */}
            {pts.map(([x, y], i) => {
              const isMatch = show253 > 0.1 && (i === 3 || i === 14);
              const isMe = show22 > 0.1 && i === 0;
              return (
                <circle
                  key={i}
                  cx={x}
                  cy={y}
                  r={isMatch ? 11 : isMe ? 10 : 6}
                  fill={isMatch ? COLORS.gold : isMe ? COLORS.blue : COLORS.text}
                  style={isMatch ? { filter: glow(COLORS.gold, 0.8) } : undefined}
                />
              );
            })}
          </svg>
        </AbsoluteFill>
      ) : null}

      {/* Part B: n=1..70 精确概率曲线（b21-b26） */}
      {showCurve > 0.02 ? (
        <AbsoluteFill style={{ opacity: showCurve }}>
          <Tag text="精确曲线 · 人数 n 与撞生日概率" opacity={showCurve * (1 - showFormula * 0.7)} />

          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.75 }}>
            <line x1={X0} x2={X1} y1={Y0} y2={Y0} stroke={COLORS.muted} strokeWidth={2} />
            <line x1={X0} x2={X0} y1={Y0} y2={Y1} stroke={COLORS.muted} strokeWidth={2} />
            {/* 50% 基准虚线 */}
            <line x1={X0} x2={X1} y1={py(50)} y2={py(50)} stroke={COLORS.gold} strokeOpacity={0.35} strokeDasharray="8 8" />
            <text x={X0 - 16} y={py(50) + 8} fill={COLORS.gold} fontFamily={FONTS.mono} fontSize={22} textAnchor="end">50%</text>
            <text x={X0 - 16} y={py(100) + 8} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={22} textAnchor="end">100%</text>

            {/* 精确概率曲线 */}
            <path d={curvePath} fill="none" stroke={COLORS.gold} strokeWidth={4.5} style={{ filter: glow(COLORS.gold, 0.5) }} />

            {/* n=23 标记 */}
            {drawCurve > 0.34 ? (
              <g>
                <circle cx={px(23)} cy={py(50.73)} r={9} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.8) }} />
                <text x={px(23) + 18} y={py(50.73) + 32} fill={COLORS.gold} fontFamily={FONTS.mono} fontWeight={700} fontSize={26}>
                  23 人 → 50.73%
                </text>
              </g>
            ) : null}

            {/* n=50 标记 */}
            {mark50 > 0.05 ? (
              <g opacity={mark50}>
                <circle cx={px(50)} cy={py(97.04)} r={9} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.8) }} />
                <text x={px(50) - 18} y={py(97.04) - 20} fill={COLORS.gold} fontFamily={FONTS.mono} fontWeight={700} fontSize={26} textAnchor="end">
                  50 人 → 97.04%
                </text>
              </g>
            ) : null}

            {/* n=70 标记 */}
            {mark70 > 0.05 ? (
              <g opacity={mark70}>
                <circle cx={px(70)} cy={py(99.92)} r={9} fill={COLORS.text} />
                <text x={px(70) - 12} y={py(99.92) + 42} fill={COLORS.text} fontFamily={FONTS.mono} fontSize={24} textAnchor="end">
                  70 人 → 99.92%
                </text>
              </g>
            ) : null}
          </svg>

          {showFormula > 0.02 ? (
            <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 100, opacity: showFormula }}>
              <div
                style={{
                  padding: "44px 72px",
                  border: `1px solid ${COLORS.gold}66`,
                  background: `${COLORS.bg}DD`,
                  borderRadius: 14,
                  textAlign: "center",
                  boxShadow: `0 0 50px ${COLORS.gold}22`,
                }}
              >
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted, letterSpacing: "0.14em", marginBottom: 16 }}>
                  组合爆炸 · QUADRATIC PAIRS
                </div>
                <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold, filter: glow(COLORS.gold, 0.7) }}>
                  配对数 = n (n - 1) / 2
                </div>
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.text, marginTop: 22 }}>
                  人数线性增加，两两碰撞的机会按平方狂飙
                </div>
              </div>
            </AbsoluteFill>
          ) : null}
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
