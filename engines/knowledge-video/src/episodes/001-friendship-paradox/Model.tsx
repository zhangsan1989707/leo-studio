// 001：核心视觉模型——5 人派对星形网 + 80 人偏好连接社交网络 + 均匀环网对照
import React, { useMemo } from "react";
import { AbsoluteFill } from "remotion";
import { Tag, useBeatEase } from "../../components";
import { fivePersonParty, simulateSocialNetwork } from "../../lib/friendship-paradox";
import { useTheme } from "../../styles";

// —— 5 人派对模型（b13–b20） ——
export const PartyStage: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, frame } = useBeatEase();
  const party = useMemo(() => fivePersonParty(), []);

  const cx = 960;
  const cy = 445;
  const pts: [number, number][] = [
    [cx, cy],
    [cx - 280, cy - 135],
    [cx + 280, cy - 135],
    [cx - 280, cy + 135],
    [cx + 280, cy + 135],
  ];

  const showNodes = p("b13", 0, 0.4);
  const showEdges = p("b14", 0, 0.5);
  const showAvg = p("b15", 0, 0.4);
  const checkFriends = p("b16", 0.1, 0.8);
  const markFewer = p("b17", 0.1, 0.6);
  const show80 = p("b18", 0, 0.45);
  const countHub = p("b19", 0.1, 0.8);
  const showJump = p("b20", 0, 0.5);
  const pulse = 0.5 + 0.5 * Math.sin(frame / 7);

  return (
    <AbsoluteFill>
      <Tag text="示意模拟 · 5 人派对" opacity={showNodes} />

      {/* 左侧读数：人均朋友数 */}
      <div style={{ position: "absolute", left: 130, top: 155, opacity: showAvg }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted, letterSpacing: "0.08em" }}>按人头平均</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 66, color: COLORS.text, marginTop: 6 }}>
          {party.meanDegree.toFixed(1)} <span style={{ fontSize: 28, color: COLORS.muted }}>个朋友</span>
        </div>
        {showJump > 0.02 ? (
          <div style={{ marginTop: 26, opacity: showJump }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.gold, letterSpacing: "0.08em" }}>按朋友端平均</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 68, color: COLORS.gold, filter: glow(COLORS.gold, 0.6), marginTop: 6 }}>
              {party.friendEndMean.toFixed(1)} <span style={{ fontSize: 28, color: COLORS.muted }}>个朋友</span>
            </div>
          </div>
        ) : null}
      </div>

      {/* 右侧读数：不如朋友占比 */}
      <div style={{ position: "absolute", right: 130, top: 185, textAlign: "right", opacity: show80 }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted }}>不如自己朋友受欢迎</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 74, color: COLORS.blue, filter: glow(COLORS.blue, 0.6), marginTop: 6 }}>
          {party.fewerPct}%
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 26, color: COLORS.muted, marginTop: 4 }}>
          {party.fewerCount} / {party.n} 人
        </div>
      </div>

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        {/* 4 条好友连线 */}
        {party.edges.map(([u, v], idx) => {
          const [x1, y1] = pts[u];
          const [x2, y2] = pts[v];
          const xCur = x1 + (x2 - x1) * showEdges;
          const yCur = y1 + (y2 - y1) * showEdges;
          return (
            <g key={idx} opacity={showEdges}>
              <line
                x1={x1}
                y1={y1}
                x2={xCur}
                y2={yCur}
                stroke={countHub > 0.1 ? COLORS.gold : COLORS.text}
                strokeOpacity={countHub > 0.1 ? 0.85 : 0.38}
                strokeWidth={countHub > 0.1 ? 3.5 : 2}
              />
              {/* b16-b19 指向中心的统计光点 */}
              {checkFriends > 0.05 ? (
                <circle
                  cx={x2 + (x1 - x2) * (((frame * 0.025 + idx * 0.25) % 1))}
                  cy={y2 + (y1 - y2) * (((frame * 0.025 + idx * 0.25) % 1))}
                  r={5}
                  fill={COLORS.gold}
                  opacity={checkFriends * 0.9}
                />
              ) : null}
            </g>
          );
        })}

        {/* 中心社牛反复被计数光环 */}
        {countHub > 0.05 ? (
          <>
            <circle cx={cx} cy={cy} r={54 + pulse * 18} fill="none" stroke={COLORS.gold} strokeWidth={2.5} opacity={countHub * 0.6} />
            <circle cx={cx} cy={cy} r={78 + pulse * 24} fill="none" stroke={COLORS.gold} strokeWidth={1.5} strokeDasharray="6 8" opacity={countHub * 0.45} />
            <text x={cx} y={cy - 86} fill={COLORS.gold} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={28} textAnchor="middle" opacity={countHub}>
              被重复计算 4 次
            </text>
          </>
        ) : null}

        {/* 5 个节点 */}
        {pts.map(([x, y], i) => {
          const isHub = i === 0;
          const r = isHub ? 42 : 28;
          const fill = isHub ? COLORS.gold : markFewer > 0.5 ? COLORS.blue : COLORS.text;
          return (
            <g key={i} opacity={showNodes}>
              <circle cx={x} cy={y} r={r + 10} fill={fill} opacity={isHub ? 0.18 + 0.08 * pulse : 0.12} />
              <circle cx={x} cy={y} r={r} fill={COLORS.bg} stroke={fill} strokeWidth={isHub ? 4 : 3} />
              <text x={x} y={y + 10} fill={fill} fontFamily={FONTS.mono} fontWeight={700} fontSize={isHub ? 32 : 26} textAnchor="middle">
                {party.degrees[i]}
              </text>
              <text
                x={x}
                y={y + (isHub ? 74 : 58)}
                fill={isHub ? COLORS.gold : markFewer > 0.5 ? COLORS.blue : COLORS.muted}
                fontFamily={FONTS.serifSC}
                fontSize={24}
                textAnchor="middle"
              >
                {isHub ? "社牛（4 好友）" : markFewer > 0.5 ? "1 < 4（不如朋友）" : "1 好友"}
              </text>
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};

// —— 80 人真实偏好连接社交网络 + 均匀环网对照（b21–b29） ——
export const NetworkStage: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, lin, frame } = useBeatEase();
  const sim = useMemo(() => simulateSocialNetwork(), []);

  const showNet = p("b21", 0, 0.4);
  const edgeProg = lin("b22", 0.05, 0.92);
  const showMean = p("b23", 0, 0.4);
  const showFriendMean = p("b24", 0, 0.4);
  const showSplit = p("b25", 0, 0.5);
  const highlightHubs = p("b26", 0, 0.5);
  const morphUniform = p("b27", 0.2, 0.95);
  const showZero = p("b28", 0, 0.5);
  const showFormula = p("b29", 0, 0.5);
  const pulse = 0.5 + 0.5 * Math.sin(frame / 8);

  const visibleEdgeCount = Math.round(sim.edges.length * edgeProg);
  const hubSet = useMemo(() => new Set(sim.hubIds), [sim.hubIds]);

  // 均匀 4-正则环网坐标（所有 80 人均匀分布在椭圆环上）
  const ringPos = useMemo(() => {
    const cx = 960;
    const cy = 465;
    return sim.nodes.map((_, i) => {
      const a = (i / sim.n) * Math.PI * 2 - Math.PI / 2;
      return [cx + Math.cos(a) * 350, cy + Math.sin(a) * 235] as [number, number];
    });
  }, [sim.n, sim.nodes]);

  const curPos = (id: number): [number, number] => {
    const n = sim.nodes[id];
    const r = ringPos[id];
    return [n.x + (r[0] - n.x) * morphUniform, n.y + (r[1] - n.y) * morphUniform];
  };

  return (
    <AbsoluteFill>
      <Tag text={morphUniform > 0.5 ? "模拟 · 80 人均匀网络（方差 = 0）" : "模拟 · 80 人偏好连接社交网"} opacity={showNet} />

      {/* 左侧读数面板 */}
      <div style={{ position: "absolute", left: 100, top: 140, opacity: showMean * (1 - showFormula * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted }}>人均朋友数 μ</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.text, marginTop: 4 }}>
          {morphUniform > 0.5 ? "4.00" : sim.meanDegree.toFixed(2)}
        </div>
        <div style={{ marginTop: 22, opacity: showFriendMean }}>
          <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.gold }}>朋友端均值</div>
          <div style={{ fontFamily: FONTS.mono, fontSize: 60, color: COLORS.gold, filter: glow(COLORS.gold, 0.5), marginTop: 4 }}>
            {morphUniform > 0.5 ? "4.00" : sim.friendEndMean.toFixed(2)}
          </div>
        </div>
      </div>

      {/* 右侧读数面板 */}
      <div style={{ position: "absolute", right: 100, top: 175, textAlign: "right", opacity: showSplit * (1 - showFormula * 0.75) }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted }}>不如朋友受欢迎</div>
        <div
          style={{
            fontFamily: FONTS.mono,
            fontSize: 68,
            color: morphUniform > 0.5 ? COLORS.text : COLORS.blue,
            filter: morphUniform > 0.5 ? undefined : glow(COLORS.blue, 0.5),
            marginTop: 4,
          }}
        >
          {morphUniform > 0.5 ? "0%" : `${sim.fewerPct}%`}
        </div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 24, color: COLORS.muted, marginTop: 4 }}>
          {morphUniform > 0.5 ? "0 / 80 人（方差 = 0）" : `${sim.fewerCount} / ${sim.n} 人`}
        </div>
        {highlightHubs > 0.1 && morphUniform < 0.5 ? (
          <div style={{ marginTop: 18, fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.gold, opacity: highlightHubs }}>
            枢纽最高：{sim.maxDegree} 个朋友
          </div>
        ) : null}
      </div>

      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: 1 - showFormula * 0.72 }}>
        {/* 偏好连接边（在变形为均匀网时淡出） */}
        {sim.edges.slice(0, visibleEdgeCount).map(([u, v], idx) => {
          const [x1, y1] = curPos(u);
          const [x2, y2] = curPos(v);
          const isHubEdge = highlightHubs > 0.1 && (hubSet.has(u) || hubSet.has(v));
          return (
            <line
              key={idx}
              x1={x1}
              y1={y1}
              x2={x2}
              y2={y2}
              stroke={isHubEdge ? COLORS.gold : COLORS.text}
              strokeOpacity={(isHubEdge ? 0.36 : 0.14) * (1 - morphUniform)}
              strokeWidth={isHubEdge ? 1.8 : 1.1}
            />
          );
        })}

        {/* 均匀 4-正则环网连线（每人连左右各 2 位，度数恒为 4） */}
        {morphUniform > 0.2
          ? sim.nodes.map((_, i) => {
              const [x1, y1] = ringPos[i];
              const [x2, y2] = ringPos[(i + 1) % sim.n];
              const [x3, y3] = ringPos[(i + 2) % sim.n];
              return (
                <g key={`r${i}`} opacity={morphUniform * 0.4}>
                  <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={COLORS.text} strokeWidth={1.2} />
                  <line x1={x1} y1={y1} x2={x3} y2={y3} stroke={COLORS.text} strokeWidth={0.8} strokeOpacity={0.5} />
                </g>
              );
            })
          : null}

        {/* 80 个节点 */}
        {sim.nodes.map((node) => {
          const [x, y] = curPos(node.id);
          const isHub = !node.fewerThanFriends;
          const baseR = 4.5 + Math.sqrt(node.degree) * 2.5;
          const r = baseR + (6.5 - baseR) * morphUniform;
          let fill = COLORS.text;
          if (morphUniform < 0.5 && showSplit > 0.3) {
            fill = isHub ? COLORS.gold : COLORS.blue;
          }
          const topHub = highlightHubs > 0.2 && hubSet.has(node.id) && morphUniform < 0.5;
          return (
            <g key={node.id} opacity={showNet}>
              {topHub ? (
                <circle cx={x} cy={y} r={r + 8 + pulse * 6} fill="none" stroke={COLORS.gold} strokeWidth={2} opacity={highlightHubs * 0.75} />
              ) : null}
              <circle cx={x} cy={y} r={r} fill={fill} opacity={morphUniform > 0.5 ? 0.85 : isHub ? 0.98 : 0.78} />
            </g>
          );
        })}

        {/* 均匀环中心标注 */}
        {showZero > 0.05 ? (
          <g opacity={showZero}>
            <text x={960} y={455} fill={COLORS.text} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={40} textAnchor="middle">
              每人恰好 4 个朋友
            </text>
            <text x={960} y={505} fill={COLORS.muted} fontFamily={FONTS.mono} fontSize={26} textAnchor="middle">
              σ² = 0  ·  PARADOX = 0%
            </text>
          </g>
        ) : null}
      </svg>

      {/* b29 公式揭晓 */}
      {showFormula > 0.02 ? (
        <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", paddingBottom: 110, opacity: showFormula }}>
          <div
            style={{
              padding: "42px 72px",
              border: `1px solid ${COLORS.gold}66`,
              background: `${COLORS.bg}CC`,
              borderRadius: 12,
              textAlign: "center",
              boxShadow: `0 0 50px ${COLORS.gold}22`,
            }}
          >
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.muted, letterSpacing: "0.14em", marginBottom: 18 }}>
              费尔德恒等式 · FELD (1991)
            </div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold, filter: glow(COLORS.gold, 0.7) }}>
              朋友均值 = μ + σ² / μ
            </div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.text, marginTop: 22 }}>
              只要存在差异（方差 σ² &gt; 0），朋友均值必然大于 μ
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};
