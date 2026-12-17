// 002：4 节点菱形交通网模型（b11–b28）
import React from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const BraessNetworkModel: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, frame } = useBeatEase();

  const showNet = p("b11", 0, 0.45);
  const hlNarrow = p("b13", 0, 0.5) * (1 - p("b14", 0, 0.4));
  const hlHigh = p("b14", 0, 0.5) * (1 - p("b15", 0, 0.4));
  const splitFlow = p("b15", 0, 0.6);
  const show65 = p("b16", 0, 0.45);
  const openShortcut = p("b17", 0.08, 0.75);
  const firstCar = p("b19", 0.05, 0.95);
  const show40 = p("b20", 0, 0.45) * (1 - p("b21", 0, 0.4));
  const rushShortcut = p("b21", 0.1, 0.95);
  const jamRed = p("b22", 0.05, 0.75);
  const show80 = p("b23", 0, 0.45);
  const showCompare = p("b24", 0.05, 0.55) * (1 - p("b25", 0, 0.35));
  const tryBack = p("b25", 0.05, 0.85) * (1 - p("b27", 0, 0.35));
  const showNash = p("b27", 0.1, 0.6);

  // 菱形四节点坐标
  const S: [number, number] = [420, 440];
  const A: [number, number] = [960, 220];
  const B: [number, number] = [960, 660];
  const E: [number, number] = [1500, 440];

  const curTime = show80 > 0.2 ? 80 : show40 > 0.2 ? 40 : show65 > 0.2 ? 65 : 65;
  const timeColor = show80 > 0.2 ? COLORS.red : show40 > 0.2 ? COLORS.gold : COLORS.text;
  const pulse = 0.5 + 0.5 * Math.sin(frame / 7);

  // 车流光点沿线段运动
  const renderCars = (
    p1: [number, number],
    p2: [number, number],
    count: number,
    speed: number,
    color: string,
    opacity: number
  ) => {
    if (opacity <= 0.02 || count <= 0) return null;
    return Array.from({ length: count }, (_, i) => {
      const t = ((frame * speed + i / count) % 1 + 1) % 1;
      const x = p1[0] + (p2[0] - p1[0]) * t;
      const y = p1[1] + (p2[1] - p1[1]) * t;
      return <circle key={i} cx={x} cy={y} r={5.5} fill={color} opacity={opacity} style={{ filter: glow(color, 0.5) }} />;
    });
  };

  // 第一个聪明司机沿 S->A->B->E 飞驰
  const zPos = (t: number): [number, number] => {
    if (t < 0.36) {
      const u = t / 0.36;
      return [S[0] + (A[0] - S[0]) * u, S[1] + (A[1] - S[1]) * u];
    }
    if (t < 0.64) {
      const u = (t - 0.36) / 0.28;
      return [A[0] + (B[0] - A[0]) * u, A[1] + (B[1] - A[1]) * u];
    }
    const u = (t - 0.64) / 0.36;
    return [B[0] + (E[0] - B[0]) * u, B[1] + (E[1] - B[1]) * u];
  };
  const [fcx, fcy] = zPos(firstCar);

  const narrowColor = jamRed > 0.3 ? COLORS.red : hlNarrow > 0.2 ? COLORS.gold : COLORS.text;
  const highColor = hlHigh > 0.2 ? COLORS.blue : COLORS.muted;

  return (
    <AbsoluteFill style={{ opacity: showNet }}>
      <Tag text="示意模拟 · 4000 辆车布雷斯路网" opacity={showNet} />

      {/* 右上角实时通勤时钟 */}
      <div style={{ position: "absolute", right: 110, top: 120, textAlign: "right", opacity: Math.max(show65, show40, show80) * (1 - showNash * 0.7) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted }}>
          {show40 > 0.2 ? "首位抄近道司机" : show80 > 0.2 ? "全城纳什均衡耗时" : "当前每人通勤耗时"}
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 78, color: timeColor, filter: glow(timeColor, 0.6), marginTop: 4 }}>
          {curTime} <span style={{ fontSize: 30, color: COLORS.muted }}>分钟</span>
        </div>
        {show80 > 0.2 ? (
          <div style={{ fontFamily: FONTS.mono, fontSize: 28, color: COLORS.red, marginTop: 4 }}>
            比修路前慢 +15 分钟
          </div>
        ) : show40 > 0.2 ? (
          <div style={{ fontFamily: FONTS.mono, fontSize: 28, color: COLORS.gold, marginTop: 4 }}>
            立省 25 分钟！
          </div>
        ) : null}
      </div>

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showNash * 0.75 }}>
        {/* S -> A 窄路 */}
        <line x1={S[0]} y1={S[1]} x2={A[0]} y2={A[1]} stroke={narrowColor} strokeWidth={jamRed > 0.3 ? 8 : 5} strokeOpacity={0.85} />
        {/* A -> E 高速 */}
        <line x1={A[0]} y1={A[1]} x2={E[0]} y2={E[1]} stroke={highColor} strokeWidth={4} strokeOpacity={0.65 * (1 - rushShortcut * 0.55)} strokeDasharray="12 8" />
        {/* S -> B 高速 */}
        <line x1={S[0]} y1={S[1]} x2={B[0]} y2={B[1]} stroke={highColor} strokeWidth={4} strokeOpacity={0.65 * (1 - rushShortcut * 0.55)} strokeDasharray="12 8" />
        {/* B -> E 窄路 */}
        <line x1={B[0]} y1={B[1]} x2={E[0]} y2={E[1]} stroke={narrowColor} strokeWidth={jamRed > 0.3 ? 8 : 5} strokeOpacity={0.85} />

        {/* 中央捷径 A -> B (0 分钟) */}
        {openShortcut > 0.02 ? (
          <g opacity={openShortcut}>
            <line
              x1={A[0]}
              y1={A[1]}
              x2={A[0]}
              y2={A[1] + (B[1] - A[1]) * openShortcut}
              stroke={jamRed > 0.4 ? COLORS.red : COLORS.gold}
              strokeWidth={7}
              style={{ filter: glow(jamRed > 0.4 ? COLORS.red : COLORS.gold, 0.7) }}
            />
            <text x={A[0] + 28} y={445} fill={COLORS.gold} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={28}>
              新修捷径 · 0 分钟
            </text>
          </g>
        ) : null}

        {/* 路段标注 */}
        <text x={640} y={300} fill={narrowColor} fontFamily={FONTS.mono} fontSize={26} textAnchor="middle">
          {jamRed > 0.3 ? "4000 车 · 40 分钟" : splitFlow > 0.3 ? "2000 车 · 20 分钟" : "窄路：车数 / 100"}
        </text>
        <text x={1280} y={300} fill={highColor} fontFamily={FONTS.mono} fontSize={24} textAnchor="middle">
          宽高速 · 恒定 45 分钟
        </text>
        <text x={640} y={595} fill={highColor} fontFamily={FONTS.mono} fontSize={24} textAnchor="middle">
          宽高速 · 恒定 45 分钟
        </text>
        <text x={1280} y={595} fill={narrowColor} fontFamily={FONTS.mono} fontSize={26} textAnchor="middle">
          {jamRed > 0.3 ? "4000 车 · 40 分钟" : splitFlow > 0.3 ? "2000 车 · 20 分钟" : "窄路：车数 / 100"}
        </text>

        {/* 车流动画 */}
        {renderCars(S, A, jamRed > 0.3 ? 12 : 6, jamRed > 0.3 ? 0.005 : 0.012, jamRed > 0.3 ? COLORS.red : COLORS.gold, splitFlow)}
        {renderCars(A, E, 5, 0.011, COLORS.blue, splitFlow * (1 - rushShortcut))}
        {renderCars(S, B, 5, 0.011, COLORS.blue, splitFlow * (1 - rushShortcut))}
        {renderCars(B, E, jamRed > 0.3 ? 12 : 6, jamRed > 0.3 ? 0.005 : 0.012, jamRed > 0.3 ? COLORS.red : COLORS.gold, splitFlow)}
        {renderCars(A, B, 10, 0.018, jamRed > 0.4 ? COLORS.red : COLORS.gold, rushShortcut)}

        {/* 首位抄近道金车 */}
        {firstCar > 0.02 && rushShortcut < 0.15 ? (
          <g>
            <circle cx={fcx} cy={fcy} r={16 + pulse * 5} fill={COLORS.gold} opacity={0.28} />
            <circle cx={fcx} cy={fcy} r={9} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.9) }} />
          </g>
        ) : null}

        {/* b25-b26 单车尝试改回老路：85 分钟 > 80 分钟 */}
        {tryBack > 0.05 ? (
          <g opacity={tryBack}>
            <rect x={1150} y={240} width={270} height={62} rx={10} fill={COLORS.bg} stroke={COLORS.red} strokeWidth={2} />
            <text x={1285} y={281} fill={COLORS.red} fontFamily={FONTS.mono} fontWeight={700} fontSize={28} textAnchor="middle">
              绕回老路：85 分钟 &gt; 80
            </text>
          </g>
        ) : null}

        {/* 四个节点 */}
        {[
          { pt: S, label: "起点 S", color: COLORS.gold },
          { pt: A, label: "A", color: COLORS.text },
          { pt: B, label: "B", color: COLORS.text },
          { pt: E, label: "终点 E", color: COLORS.gold },
        ].map((nd) => (
          <g key={nd.label}>
            <circle cx={nd.pt[0]} cy={nd.pt[1]} r={38} fill={COLORS.bg} stroke={nd.color} strokeWidth={3.5} />
            <text x={nd.pt[0]} y={nd.pt[1] + 10} fill={nd.color} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={26} textAnchor="middle">
              {nd.label}
            </text>
          </g>
        ))}
      </svg>

      {/* b24 柱状对比浮层 */}
      {showCompare > 0.05 ? (
        <div
          style={{
            position: "absolute",
            left: 110,
            top: 130,
            width: 440,
            padding: "24px 28px",
            background: `${COLORS.bg}DD`,
            border: `1px solid ${COLORS.gold}44`,
            borderRadius: 12,
            opacity: showCompare,
          }}
        >
          <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted, marginBottom: 14 }}>每人通行时间对比</div>
          <div style={{ marginBottom: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", fontFamily: FONTS.mono, fontSize: 24, color: COLORS.text }}>
              <span>修路前</span><span>65 min</span>
            </div>
            <div style={{ height: 14, width: "75%", background: COLORS.blue, borderRadius: 7, marginTop: 6 }} />
          </div>
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", fontFamily: FONTS.mono, fontSize: 24, color: COLORS.red }}>
              <span>修捷径后</span><span>80 min</span>
            </div>
            <div style={{ height: 14, width: "96%", background: COLORS.red, borderRadius: 7, marginTop: 6 }} />
          </div>
        </div>
      ) : null}

      {/* b27-b28 纳什均衡锁死卡片 */}
      {showNash > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 100, opacity: showNash }}>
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
              NASH EQUILIBRIUM · 纳什均衡陷阱
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontWeight: 900, fontSize: 64, color: COLORS.gold, filter: glow(COLORS.gold, 0.7) }}>
              个体最优 ≠ 整体最优
            </div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 30, color: COLORS.text, marginTop: 22 }}>
              65 min（无捷径） → 80 min（全员锁死）
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
