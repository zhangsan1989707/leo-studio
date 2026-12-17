// 005：开场、1939 冯·米塞斯与 2014 世界杯 32 队实测、密码学生日攻击、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const hitLine = p("b03", 0.1, 0.7);
  const cx = 960;
  const cy = 445;
  const R = 210;
  const pts = Array.from({ length: 23 }, (_, i) => {
    const a = (i / 23) * Math.PI * 2 - Math.PI / 2;
    return [cx + Math.cos(a) * R, cy + Math.sin(a) * R] as [number, number];
  });
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <circle cx={cx} cy={cy} r={R} fill="none" stroke={COLORS.text} strokeOpacity={0.18} strokeWidth={1.5} />
        {hitLine > 0.02 ? (
          <line
            x1={pts[4][0]}
            y1={pts[4][1]}
            x2={pts[4][0] + (pts[15][0] - pts[4][0]) * hitLine}
            y2={pts[4][1] + (pts[15][1] - pts[4][1]) * hitLine}
            stroke={COLORS.gold}
            strokeWidth={4}
            style={{ filter: glow(COLORS.gold, 0.9) }}
          />
        ) : null}
        {pts.map(([x, y], i) => {
          const lit = hitLine > 0.3 && (i === 4 || i === 15);
          return <circle key={i} cx={x} cy={y} r={lit ? 9 : 4.5} fill={lit ? COLORS.gold : COLORS.text} style={lit ? { filter: glow(COLORS.gold, 0.8) } : undefined} />;
        })}
      </svg>
    </AbsoluteFill>
  );
};

export const WorldCupProof: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b07", 0, 0.25);
  const showGrid = p("b07", 0.25, 0.55);
  const lit16 = p("b09", 0.05, 0.75);

  return (
    <AbsoluteFill>
      {1 - hidePaper > 0.01 ? (
        <Stamp year="1939" place="理查德·冯·米塞斯 · 生日问题" at={at("b05", 0.1)} opacity={1 - hidePaper} />
      ) : null}
      {showGrid > 0.01 ? (
        <Stamp year="2014" place="巴西世界杯 · 32 支国家队实测" at={at("b07", 0.25)} opacity={showGrid} />
      ) : null}

      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "REVUE DE LA FACULTÉ DES SCIENCES · 1939", size: 24, gap: 0 },
            { text: "Über Aufteilungs- und", size: 54, italic: true, gap: 26 },
            { text: "Besetzungs-Wahrscheinlichkeiten", size: 46, italic: true, gap: 6 },
            { text: "RICHARD VON MISES · 1939", size: 28, gap: 34 },
            { text: "《生日问题与碰撞概率的首次严格求解》", size: 30, sc: true, gap: 28 },
          ]}
        />
      </AbsoluteFill>

      {showGrid > 0.02 ? (
        <AbsoluteFill style={{ opacity: showGrid, alignItems: "center", justifyContent: "center", paddingBottom: 70 }}>
          <div style={{ textAlign: "center" }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.text, marginBottom: 32 }}>
              2014 世界杯 32 支球队（每队 23 人） · 撞生日球队：<span style={{ fontFamily: FONTS.mono, color: COLORS.gold }}>{Math.round(16 * lit16)} / 32</span>
            </div>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(8, 110px)", gap: 18 }}>
              {Array.from({ length: 32 }, (_, i) => {
                const matched = i < 16 && lit16 > i / 18;
                return (
                  <div
                    key={i}
                    style={{
                      height: 74,
                      borderRadius: 10,
                      border: `1.5px solid ${matched ? COLORS.gold : COLORS.muted}88`,
                      background: matched ? `${COLORS.gold}28` : `${COLORS.bg}CC`,
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontFamily: FONTS.mono,
                      fontSize: 22,
                      color: matched ? COLORS.gold : COLORS.muted,
                      boxShadow: matched ? `0 0 18px ${COLORS.gold}44` : undefined,
                    }}
                  >
                    {matched ? "MATCH" : `#${i + 1}`}
                  </div>
                );
              })}
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const CryptoAttack: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const showCrypto = p("b27", 0, 0.5);
  const collide = p("b29", 0.05, 0.7);
  const showSqrt = p("b30", 0.05, 0.6);
  const show256 = p("b31", 0.05, 0.6);

  return (
    <AbsoluteFill style={{ opacity: showCrypto }}>
      <div style={{ position: "absolute", left: 260, top: 210, width: 1400, textAlign: "center" }}>
        <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted, letterSpacing: "0.14em" }}>
          密码学应用 · 生日攻击（BIRTHDAY ATTACK）
        </div>

        <div style={{ display: "flex", justifyContent: "center", alignItems: "center", gap: 60, marginTop: 48 }}>
          <div style={{ width: 380, padding: "28px 24px", border: `1px solid ${COLORS.text}44`, borderRadius: 12 }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.muted }}>单向暴力破解</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.text, marginTop: 10 }}>
              {show256 > 0.2 ? "2²⁵⁶" : "N"}
            </div>
          </div>

          <div style={{ fontFamily: FONTS.mono, fontSize: 48, color: COLORS.gold, opacity: Math.max(collide, showSqrt) }}>→</div>

          <div
            style={{
              width: 380,
              padding: "28px 24px",
              border: `2px solid ${COLORS.gold}`,
              background: `${COLORS.gold}18`,
              borderRadius: 12,
              opacity: Math.max(0.25, showSqrt),
              boxShadow: showSqrt > 0.3 ? `0 0 36px ${COLORS.gold}44` : undefined,
            }}
          >
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.gold }}>生日攻击碰撞复杂度</div>
            <div style={{ fontFamily: FONTS.mono, fontSize: 56, color: COLORS.gold, filter: glow(COLORS.gold, 0.6), marginTop: 10 }}>
              {show256 > 0.2 ? "2¹²⁸" : "√N"}
            </div>
          </div>
        </div>

        {showSqrt > 0.2 ? (
          <div style={{ marginTop: 52, fontFamily: FONTS.serifSC, fontSize: 34, color: COLORS.text }}>
            安全强度直接开根号减半 → 现代加密被迫将密钥长度翻倍
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};

export const Ending: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p } = useBeatEase();
  const dim = 1 - 0.72 * p("b40", 0, 0.4);
  const cx = 960;
  const cy = 445;
  const R = 210;
  const pts = Array.from({ length: 23 }, (_, i) => {
    const a = (i / 23) * Math.PI * 2 - Math.PI / 2;
    return [cx + Math.cos(a) * R, cy + Math.sin(a) * R] as [number, number];
  });
  return (
    <AbsoluteFill style={{ opacity: dim }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <circle cx={cx} cy={cy} r={R} fill="none" stroke={COLORS.text} strokeOpacity={0.2} />
        <line x1={pts[3][0]} y1={pts[3][1]} x2={pts[14][0]} y2={pts[14][1]} stroke={COLORS.gold} strokeWidth={4} style={{ filter: glow(COLORS.gold, 0.9) }} />
        {pts.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={i === 3 || i === 14 ? 9 : 4} fill={i === 3 || i === 14 ? COLORS.gold : COLORS.text} />
        ))}
      </svg>
    </AbsoluteFill>
  );
};
