// 003：开场、1943 瓦尔德档案与实测密度图、现代三大幸存者陷阱与冰山模型、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { WALD_FACTS } from "../../lib/survivorship-bias";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p, frame } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const pulse = 0.5 + 0.5 * Math.sin(frame / 10);
  const holes: [number, number][] = [
    [710, 420], [745, 430], [780, 415], [1140, 425], [1180, 418], [1220, 432],
    [955, 340], [968, 490], [952, 540], [964, 585],
  ];
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <g stroke={COLORS.gold} strokeWidth={2.5} fill="none" strokeOpacity={0.55}>
          <path d="M 960 225 C 984 245, 990 315, 988 480 L 976 645 L 944 645 L 932 480 C 930 315, 936 245, 960 225 Z" />
          <path d="M 932 370 L 620 408 L 620 444 L 930 460 Z" />
          <path d="M 988 370 L 1300 408 L 1300 444 L 990 460 Z" />
        </g>
        {holes.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={5 + pulse * 1.5} fill={COLORS.red} style={{ filter: glow(COLORS.red, 0.7) }} />
        ))}
      </svg>
    </AbsoluteFill>
  );
};

export const WaldArchive: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showBars = p("b08", 0.1, 0.5);
  const g1 = p("b08", 0.15, 0.75);
  const g2 = p("b09", 0.05, 0.65);
  const g3 = p("b10", 0.05, 0.65);
  const showQ = p("b12", 0.05, 0.55);

  const rows = [
    { label: "其余部位（机翼等）", val: WALD_FACTS.restHolesPerSqFt, color: COLORS.text, g: g1 },
    { label: "机身（Fuselage）", val: WALD_FACTS.fuselageHolesPerSqFt, color: COLORS.text, g: g2 },
    { label: "油箱系统（Fuel）", val: WALD_FACTS.fuelHolesPerSqFt, color: COLORS.blue, g: g2 },
    { label: "发动机（Engine）", val: WALD_FACTS.engineHolesPerSqFt, color: COLORS.gold, g: g3 },
  ];

  return (
    <AbsoluteFill>
      <Stamp year="1943" place="美国 · 哥伦比亚大学 SRG" at={at("b05", 0.1)} />

      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "STATISTICAL RESEARCH GROUP · COLUMBIA UNIV.", size: 24, gap: 0 },
            { text: "Estimating Plane Vulnerability", size: 54, italic: true, gap: 26 },
            { text: "Based on Damage of Survivors", size: 52, italic: true, gap: 6 },
            { text: "ABRAHAM WALD · 1943", size: 28, gap: 34 },
            { text: "《基于幸存战机弹伤估算脆弱性的方法》", size: 30, sc: true, gap: 28 },
          ]}
        />
      </AbsoluteFill>

      {showBars > 0.02 ? (
        <AbsoluteFill style={{ opacity: showBars }}>
          <div style={{ position: "absolute", left: 300, top: 195, width: 1320 }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.muted, marginBottom: 34 }}>
              返航战机实测弹孔密度（每平方英尺弹孔数 · Wald 1943）
            </div>
            {rows.map((r, idx) => (
              <div key={r.label} style={{ marginBottom: 32 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 10 }}>
                  <span style={{ fontFamily: FONTS.serifSC, fontSize: 32, color: idx === 3 ? COLORS.gold : COLORS.text }}>{r.label}</span>
                  <span style={{ fontFamily: FONTS.mono, fontSize: 38, color: r.color, filter: idx === 3 ? glow(COLORS.gold, 0.5) : undefined }}>
                    {r.val.toFixed(2)}
                  </span>
                </div>
                <div style={{ width: 1320, height: 22, background: `${COLORS.muted}33`, borderRadius: 11, overflow: "hidden" }}>
                  <div
                    style={{
                      width: `${(r.val / 2.0) * 100 * Math.max(0.08, r.g)}%`,
                      height: 22,
                      background: r.color,
                      borderRadius: 11,
                    }}
                  />
                </div>
              </div>
            ))}
            {showQ > 0.05 ? (
              <div style={{ marginTop: 18, textAlign: "center", fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 36, color: COLORS.red, opacity: showQ }}>
                ？ 发动机上消失的弹孔，去哪了 ？
              </div>
            ) : null}
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const ModernMirrors: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const c1 = p("b26", 0.05, 0.5);
  const c2 = p("b28", 0.05, 0.5);
  const c3 = p("b30", 0.05, 0.5);
  const hideCards = p("b32", 0, 0.35);
  const showIceberg = p("b32", 0.1, 0.55);
  const hlDenom = p("b33", 0.05, 0.55);

  const cards = [
    { title: "辍学首富神话", seen: "1% 聚光灯幸存者", hidden: "99% 沉默退场者", op: c1 },
    { title: "明星基金榜单", seen: "仍在运行的赢家", hidden: "亏到清盘被踢出榜单", op: c2 },
    { title: "古建筑更结实", seen: "屹立百年的精品", hidden: "早已倒塌的劣质旧屋", op: c3 },
  ];

  return (
    <AbsoluteFill>
      <AbsoluteFill style={{ opacity: 1 - hideCards, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
        <div style={{ display: "flex", gap: 40 }}>
          {cards.map((c) => (
            <div
              key={c.title}
              style={{
                width: 420,
                padding: "36px 30px",
                border: `1px solid ${COLORS.gold}44`,
                background: `${COLORS.bg}CC`,
                borderRadius: 14,
                opacity: c.op,
              }}
            >
              <div style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 34, color: COLORS.gold }}>{c.title}</div>
              <div style={{ marginTop: 24, fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.text }}>看见：{c.seen}</div>
              <div style={{ marginTop: 14, fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.red }}>藏掉：{c.hidden}</div>
            </div>
          ))}
        </div>
      </AbsoluteFill>

      {showIceberg > 0.02 ? (
        <AbsoluteFill style={{ opacity: showIceberg }}>
          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
            {/* 水面线 */}
            <line x1={260} x2={1660} y1={390} y2={390} stroke={COLORS.blue} strokeWidth={3} strokeDasharray="10 10" />
            {/* 水面之上：可见分子 */}
            <polygon points="960,210 1070,390 850,390" fill={`${COLORS.gold}44`} stroke={COLORS.gold} strokeWidth={3} />
            <text x={960} y={338} fill={COLORS.gold} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={32} textAnchor="middle">
              看得见的分子（幸存者）
            </text>
            {/* 水面之下：沉默分母 */}
            <polygon
              points="850,390 1070,390 1320,700 600,700"
              fill={hlDenom > 0.2 ? `${COLORS.red}33` : `${COLORS.muted}22`}
              stroke={hlDenom > 0.2 ? COLORS.red : COLORS.muted}
              strokeWidth={3}
              style={hlDenom > 0.2 ? { filter: glow(COLORS.red, 0.5) } : undefined}
            />
            <text x={960} y={555} fill={hlDenom > 0.2 ? COLORS.red : COLORS.text} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={44} textAnchor="middle">
              沉默的分母（未飞回来的大多数）
            </text>
          </svg>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const Ending: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p } = useBeatEase();
  const dim = 1 - 0.72 * p("b40", 0, 0.4);
  return (
    <AbsoluteFill style={{ opacity: dim }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <g stroke={COLORS.gold} strokeWidth={2.5} fill="none" strokeOpacity={0.7}>
          <path d="M 960 225 C 984 245, 990 315, 988 480 L 976 645 L 944 645 L 932 480 C 930 315, 936 245, 960 225 Z" />
          <path d="M 932 370 L 620 408 L 620 444 L 930 460 Z" />
          <path d="M 988 370 L 1300 408 L 1300 444 L 990 460 Z" />
          <circle cx={836} cy={398} r={48} style={{ filter: glow(COLORS.gold, 0.8) }} />
          <circle cx={1084} cy={398} r={48} style={{ filter: glow(COLORS.gold, 0.8) }} />
        </g>
      </svg>
    </AbsoluteFill>
  );
};
