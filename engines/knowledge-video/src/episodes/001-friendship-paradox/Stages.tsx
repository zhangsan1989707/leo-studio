// 001：开头、1991 费尔德文献与真实统计、2011 脸书全网尺度、2010 哈佛流感预警、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, Tag, useBeatEase } from "../../components";
import { HISTORICAL_FACTS } from "../../lib/friendship-paradox";
import { useTheme } from "../../styles";

// —— 开头（b01–b03）：一颗孤星，遥望右侧热闹相连的星群 ——
export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p, frame } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const pulse = 0.5 + 0.5 * Math.sin(frame / 10);
  const cluster: [number, number, number][] = [
    [1160, 410, 14],
    [1040, 330, 8],
    [1290, 335, 9],
    [1340, 465, 10],
    [1220, 540, 9],
    [1070, 510, 8],
    [1175, 270, 7],
  ];
  const edges: [number, number][] = [
    [0, 1], [0, 2], [0, 3], [0, 4], [0, 5], [0, 6],
    [1, 6], [2, 6], [2, 3], [3, 4], [4, 5], [1, 5],
  ];
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        {/* 孤星到星群的微弱连线 */}
        <line x1={640} y1={450} x2={1040} y2={330} stroke={COLORS.blue} strokeWidth={1.5} strokeDasharray="6 8" strokeOpacity={0.45} />
        <line x1={640} y1={450} x2={1070} y2={510} stroke={COLORS.blue} strokeWidth={1.5} strokeDasharray="6 8" strokeOpacity={0.35} />
        {/* 热闹星群内部连线 */}
        {edges.map(([a, b], i) => (
          <line key={i} x1={cluster[a][0]} y1={cluster[a][1]} x2={cluster[b][0]} y2={cluster[b][1]} stroke={COLORS.gold} strokeWidth={2} strokeOpacity={0.4 + 0.15 * pulse} />
        ))}
        {/* 孤星 */}
        <circle cx={640} cy={450} r={22 + pulse * 6} fill={COLORS.blue} opacity={0.18} />
        <circle cx={640} cy={450} r={10} fill={COLORS.blue} style={{ filter: glow(COLORS.blue, 0.8) }} />
        {/* 热闹星群节点 */}
        {cluster.map(([x, y, r], i) => (
          <g key={i}>
            <circle cx={x} cy={y} r={r + 10 + pulse * 4} fill={COLORS.gold} opacity={0.14} />
            <circle cx={x} cy={y} r={r} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.7) }} />
          </g>
        ))}
      </svg>
    </AbsoluteFill>
  );
};

// —— 1991 费尔德论文 + 146 名中学女生真实数据 + 双向关系悬念（b05–b12） ——
export const FeldStory: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showBars = p("b08", 0.15, 0.55) * (1 - p("b11", 0, 0.35));
  const barGrow1 = p("b09", 0.05, 0.65);
  const barGrow2 = p("b10", 0.05, 0.65);
  const showMutual = p("b11", 0.1, 0.5);

  const items = [
    { label: "不如自己朋友多", val: HISTORICAL_FACTS.feldFewer, color: COLORS.blue, grow: barGrow1 },
    { label: "比自己朋友多", val: HISTORICAL_FACTS.feldMore, color: COLORS.gold, grow: barGrow2 },
    { label: "正好持平", val: HISTORICAL_FACTS.feldSame, color: COLORS.muted, grow: barGrow2 },
  ];

  return (
    <AbsoluteFill>
      <Stamp year="1991" place="美国 · 《社会学期刊》" at={at("b05", 0.1)} />

      {/* b05–b07 文献纸页 */}
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "AMERICAN JOURNAL OF SOCIOLOGY · VOL. 96, NO. 6", size: 24, gap: 0 },
            { text: "Why Your Friends Have More", size: 58, italic: true, gap: 26 },
            { text: "Friends Than You Do", size: 58, italic: true, gap: 6 },
            { text: "SCOTT L. FELD · MAY 1991", size: 28, gap: 34 },
            { text: "《为什么你的朋友比你拥有更多朋友》", size: 30, sc: true, gap: 28 },
          ]}
        />
      </AbsoluteFill>

      {/* b08–b10 146 名中学女生真实统计柱状图 */}
      {showBars > 0.02 ? (
        <AbsoluteFill style={{ opacity: showBars }}>
          <div style={{ position: "absolute", left: 320, top: 210, fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.text }}>
            Marketville 中学真实互为好友网（共 <span style={{ fontFamily: FONTS.mono, color: COLORS.gold }}>{HISTORICAL_FACTS.feldTotalGirls}</span> 人）
          </div>
          {items.map((it, idx) => {
            const w = (it.val / 100) * 900 * Math.max(0.08, it.grow);
            const y = 320 + idx * 145;
            return (
              <div key={it.label} style={{ position: "absolute", left: 320, top: y, width: 1280 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 12 }}>
                  <span style={{ fontFamily: FONTS.serifSC, fontSize: 34, color: COLORS.text }}>{it.label}</span>
                  <span style={{ fontFamily: FONTS.mono, fontSize: 42, color: it.color, filter: glow(it.color, 0.4) }}>{it.val} 人</span>
                </div>
                <div style={{ width: 1280, height: 26, background: `${COLORS.muted}33`, borderRadius: 13, overflow: "hidden" }}>
                  <div style={{ width: w, height: 26, background: it.color, borderRadius: 13, boxShadow: `0 0 24px ${it.color}66` }} />
                </div>
              </div>
            );
          })}
        </AbsoluteFill>
      ) : null}

      {/* b11–b12 双向连线悬念 */}
      {showMutual > 0.02 ? (
        <AbsoluteFill style={{ opacity: showMutual }}>
          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
            <line x1={680} y1={430} x2={1240} y2={430} stroke={COLORS.gold} strokeWidth={4} strokeDasharray="10 10" />
            <circle cx={680} cy={430} r={54} fill={COLORS.bg} stroke={COLORS.blue} strokeWidth={4} />
            <circle cx={1240} cy={430} r={54} fill={COLORS.bg} stroke={COLORS.gold} strokeWidth={4} />
            <text x={680} y={444} fill={COLORS.blue} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={36} textAnchor="middle">你</text>
            <text x={1240} y={444} fill={COLORS.gold} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={36} textAnchor="middle">朋友</text>
            <text x={960} y={390} fill={COLORS.text} fontFamily={FONTS.serifSC} fontSize={30} textAnchor="middle">互为好友 · 完全对称</text>
            <text x={960} y={530} fill={COLORS.gold} fontFamily={FONTS.mono} fontSize={44} textAnchor="middle">？</text>
          </svg>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

// —— 2011 脸书 7.21 亿用户真实尺度（b30–b33） ——
export const FacebookScale: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, at } = useBeatEase();
  const hideDoc = p("b32", 0, 0.3);
  const showBars = p("b32", 0.05, 0.4);
  const growMean = p("b32", 0.1, 0.75);
  const growMed = p("b33", 0.1, 0.75);

  return (
    <AbsoluteFill>
      <Stamp year="2011" place="Facebook 全网社交图谱 · 7.21 亿用户" at={at("b30", 0.1)} />

      <AbsoluteFill style={{ opacity: 1 - hideDoc }}>
        <PaperDoc
          enter={at("b30", 0.1)}
          tilt={-1.2}
          lines={[
            { text: "CORNELL & FACEBOOK DATA TEAM · NOV 2011", size: 24, gap: 0 },
            { text: "The Anatomy of the", size: 58, italic: true, gap: 26 },
            { text: "Facebook Social Graph", size: 58, italic: true, gap: 6 },
            { text: "UGANDER · KARRER · BACKSTROM · MARLOW", size: 26, gap: 34 },
            { text: "7.21 亿活跃用户 · 687 亿条好友关系", size: 30, sc: true, gap: 28 },
          ]}
        />
      </AbsoluteFill>

      {showBars > 0.02 ? (
        <AbsoluteFill style={{ opacity: showBars }}>
          <div style={{ position: "absolute", left: 260, top: 230, width: 1400 }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.muted, marginBottom: 42 }}>
              朋友数低于自己朋友水平的用户占比（7.21 亿实测）
            </div>

            {/* 92.7% 均值对比 */}
            <div style={{ marginBottom: 60 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 14 }}>
                <span style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 38, color: COLORS.text }}>对比朋友的平均值</span>
                <span style={{ fontFamily: FONTS.mono, fontSize: 72, color: COLORS.gold, filter: glow(COLORS.gold, 0.6) }}>
                  {(HISTORICAL_FACTS.facebookFewerPct * growMean).toFixed(1)}%
                </span>
              </div>
              <div style={{ width: 1400, height: 34, background: `${COLORS.muted}33`, borderRadius: 17, overflow: "hidden" }}>
                <div
                  style={{
                    width: `${HISTORICAL_FACTS.facebookFewerPct * growMean}%`,
                    height: 34,
                    background: `linear-gradient(90deg, ${COLORS.gold}88, ${COLORS.gold})`,
                    borderRadius: 17,
                    boxShadow: `0 0 28px ${COLORS.gold}77`,
                  }}
                />
              </div>
            </div>

            {/* 83.6% 中位数对比 */}
            <div style={{ opacity: p("b33", 0, 0.35) }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", marginBottom: 14 }}>
                <span style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 38, color: COLORS.text }}>剔除大 V 改看中位数</span>
                <span style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.blue, filter: glow(COLORS.blue, 0.5) }}>
                  {(HISTORICAL_FACTS.facebookMedianFewerPct * growMed).toFixed(1)}%
                </span>
              </div>
              <div style={{ width: 1400, height: 30, background: `${COLORS.muted}33`, borderRadius: 15, overflow: "hidden" }}>
                <div
                  style={{
                    width: `${HISTORICAL_FACTS.facebookMedianFewerPct * growMed}%`,
                    height: 30,
                    background: `linear-gradient(90deg, ${COLORS.blue}88, ${COLORS.blue})`,
                    borderRadius: 15,
                    boxShadow: `0 0 24px ${COLORS.blue}66`,
                  }}
                />
              </div>
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

// —— 2010 哈佛大学流感传感器研究（b34–b39） ——
export const HarvardFlu: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, at } = useBeatEase();
  const hideDoc = p("b35", 0, 0.35);
  const showChart = p("b35", 0.1, 0.45);
  const drawCurves = p("b36", 0.05, 0.85);
  const showLead = p("b37", 0.05, 0.5);

  // 生成两条平滑 S 型累计感染示意曲线（朋友组比随机组整体左移 13.9 天）
  const X0 = 320;
  const X1 = 1600;
  const Y0 = 720;
  const Y1 = 230;
  const sigmoid = (t: number, center: number) => 1 / (1 + Math.exp(-(t - center) * 0.14));
  const buildPath = (center: number, progress: number) => {
    const steps = Math.max(2, Math.round(80 * progress));
    const pts: string[] = [];
    for (let i = 0; i <= steps; i++) {
      const day = (i / 80) * 90;
      const x = X0 + (day / 90) * (X1 - X0);
      const y = Y0 - sigmoid(day, center) * (Y0 - Y1);
      pts.push(`${i === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`);
    }
    return pts.join(" ");
  };

  // 50% 暴发点对应的 x 坐标（朋友组 day=38，随机组 day=51.9，差值 13.9 天）
  const xFriend50 = X0 + (38 / 90) * (X1 - X0);
  const xRand50 = X0 + (51.9 / 90) * (X1 - X0);
  const yMid = (Y0 + Y1) / 2;

  return (
    <AbsoluteFill>
      <Stamp year="2010" place="哈佛大学 · 744 名学生" at={at("b34", 0.1)} />
      {showChart > 0.1 ? <Tag text="示意曲线 · 基于 2009 哈佛实测" opacity={showChart} /> : null}

      <AbsoluteFill style={{ opacity: 1 - hideDoc }}>
        <PaperDoc
          enter={at("b34", 0.1)}
          tilt={1.1}
          lines={[
            { text: "PLOS ONE · SEPTEMBER 15, 2010", size: 24, gap: 0 },
            { text: "Social Network Sensors for", size: 54, italic: true, gap: 26 },
            { text: "Early Detection of Outbreaks", size: 54, italic: true, gap: 6 },
            { text: "N. A. CHRISTAKIS · J. H. FOWLER", size: 28, gap: 34 },
            { text: "《用于疫情早期预警的社交网络传感器》", size: 30, sc: true, gap: 28 },
          ]}
        />
      </AbsoluteFill>

      {showChart > 0.02 ? (
        <svg width={1920} height={1080} style={{ position: "absolute", inset: 0, opacity: showChart }}>
          <line x1={X0} x2={X1} y1={Y0} y2={Y0} stroke={COLORS.muted} strokeWidth={2} />
          <line x1={X0} x2={X0} y1={Y0} y2={Y1} stroke={COLORS.muted} strokeWidth={2} />
          <text x={X1} y={Y0 + 42} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={24} textAnchor="end">流感季推进时间</text>
          <text x={X0 - 18} y={Y1 - 18} fill={COLORS.muted} fontFamily={FONTS.serifSC} fontSize={24}>累计确诊比例</text>

          {/* 朋友组曲线（金色，提前 13.9 天） */}
          <path d={buildPath(38, drawCurves)} fill="none" stroke={COLORS.gold} strokeWidth={5} style={{ filter: glow(COLORS.gold, 0.5) }} />
          {/* 随机组曲线（蓝色，滞后） */}
          <path d={buildPath(51.9, drawCurves)} fill="none" stroke={COLORS.blue} strokeWidth={4} strokeDasharray="10 8" />

          {/* 图例 */}
          <text x={xFriend50 - 20} y={Y1 + 56} fill={COLORS.gold} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={30} textAnchor="end" opacity={drawCurves}>
            朋友组（网络枢纽传感器）
          </text>
          <text x={xRand50 + 50} y={Y0 - 80} fill={COLORS.blue} fontFamily={FONTS.serifSC} fontSize={28} opacity={drawCurves}>
            随机组（普通人群）
          </text>

          {/* 提前 13.9 天双箭头标注 */}
          {showLead > 0.02 ? (
            <g opacity={showLead}>
              <line x1={xFriend50} y1={yMid} x2={xRand50} y2={yMid} stroke={COLORS.gold} strokeWidth={3} />
              <circle cx={xFriend50} cy={yMid} r={8} fill={COLORS.gold} />
              <circle cx={xRand50} cy={yMid} r={8} fill={COLORS.blue} />
              <rect x={(xFriend50 + xRand50) / 2 - 145} y={yMid - 82} width={290} height={58} rx={10} fill={COLORS.bg} stroke={COLORS.gold} strokeWidth={2} />
              <text x={(xFriend50 + xRand50) / 2} y={yMid - 43} fill={COLORS.gold} fontFamily={FONTS.mono} fontWeight={700} fontSize={32} textAnchor="middle">
                提前 {HISTORICAL_FACTS.harvardLeadDays} 天
              </text>
            </g>
          ) : null}
        </svg>
      ) : null}
    </AbsoluteFill>
  );
};

// —— 结尾（b44–b45）：回到月夜星空，孤星与星群温柔连成一体 ——
export const Ending: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p, frame } = useBeatEase();
  const connect = p("b44", 0.1, 0.9);
  const dimEnd = 1 - 0.72 * p("b45", 0, 0.4);
  const pulse = 0.5 + 0.5 * Math.sin(frame / 10);
  const nodes: [number, number][] = [
    [960, 440],
    [760, 360],
    [1160, 360],
    [820, 560],
    [1100, 560],
    [960, 290],
  ];
  return (
    <AbsoluteFill style={{ opacity: dimEnd }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        {nodes.slice(1).map(([x, y], i) => (
          <line
            key={i}
            x1={960}
            y1={440}
            x2={960 + (x - 960) * connect}
            y2={440 + (y - 440) * connect}
            stroke={COLORS.gold}
            strokeWidth={2.5}
            strokeOpacity={0.55 * connect}
          />
        ))}
        {nodes.map(([x, y], i) => (
          <g key={i}>
            <circle cx={x} cy={y} r={(i === 0 ? 22 : 12) + pulse * 5} fill={COLORS.gold} opacity={0.2} />
            <circle cx={x} cy={y} r={i === 0 ? 12 : 8} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.8) }} />
          </g>
        ))}
      </svg>
    </AbsoluteFill>
  );
};
