// 002：开场、1968 布雷斯文献与 1990 纽约案例、2003 首尔清溪川、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p, frame } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        {/* 高架红灯车龙意象 */}
        {Array.from({ length: 16 }, (_, i) => {
          const x = 220 + i * 95 + ((frame * 0.7) % 95);
          const y = 440 + Math.sin(i * 0.7) * 35;
          return (
            <g key={i}>
              <circle cx={x} cy={y} r={14} fill={COLORS.red} opacity={0.22} />
              <circle cx={x} cy={y} r={5} fill={COLORS.red} style={{ filter: glow(COLORS.red, 0.8) }} />
            </g>
          );
        })}
        <line x1={180} y1={440} x2={1740} y2={440} stroke={COLORS.gold} strokeOpacity={0.25} strokeWidth={2} />
      </svg>
    </AbsoluteFill>
  );
};

export const BraessHistory: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, at, frame } = useBeatEase();
  const hidePaper = p("b08", 0, 0.25);
  const showNYC = p("b08", 0.25, 0.55);
  const close42 = p("b09", 0.1, 0.65);
  const speedUp = p("b10", 0.05, 0.6);

  return (
    <AbsoluteFill>
      {1 - hidePaper > 0.01 ? (
        <Stamp year="1968" place="德国 · 《运筹学》期刊" at={at("b05", 0.1)} opacity={1 - hidePaper} />
      ) : null}
      {showNYC > 0.01 ? (
        <Stamp year="1990" place="美国纽约 · 第 42 街" at={at("b08", 0.25)} opacity={showNYC} />
      ) : null}

      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "UNTERNEHMENSFORSCHUNG · VOL. 12, 1968", size: 24, gap: 0 },
            { text: "Über ein Paradoxon aus der", size: 54, italic: true, gap: 26 },
            { text: "Verkehrsplanung", size: 58, italic: true, gap: 6 },
            { text: "DIETRICH BRAESS · 1968", size: 28, gap: 34 },
            { text: "《论交通规划中的一个悖论》", size: 30, sc: true, gap: 28 },
          ]}
        />
      </AbsoluteFill>

      {showNYC > 0.02 ? (
        <AbsoluteFill style={{ opacity: showNYC }}>
          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
            {/* 曼哈顿网格示意 */}
            {[300, 440, 580].map((y, idx) => (
              <line
                key={y}
                x1={420}
                x2={1500}
                y1={y}
                y2={y}
                stroke={idx === 1 && close42 > 0.3 ? COLORS.red : COLORS.gold}
                strokeWidth={idx === 1 ? 6 : 3}
                strokeDasharray={idx === 1 && close42 > 0.3 ? "14 14" : undefined}
                strokeOpacity={idx === 1 && close42 > 0.3 ? 0.5 : 0.45}
              />
            ))}
            {[560, 820, 1080, 1340].map((x) => (
              <line key={x} x1={x} x2={x} y1={220} y2={660} stroke={COLORS.gold} strokeWidth={2.5} strokeOpacity={0.3} />
            ))}
            {/* 第42街封闭标牌 */}
            {close42 > 0.1 ? (
              <g opacity={close42}>
                <rect x={800} y={405} width={320} height={68} rx={10} fill={COLORS.bg} stroke={COLORS.red} strokeWidth={3} />
                <text x={960} y={450} fill={COLORS.red} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={32} textAnchor="middle">
                  第 42 街 · 封闭禁行
                </text>
              </g>
            ) : null}
            {/* 上下干道流畅车流 */}
            {Array.from({ length: 12 }, (_, i) => {
              const sp = speedUp > 0.2 ? 6.5 : 2.0;
              const x = 420 + ((frame * sp + i * 90) % 1080);
              const y = i % 2 === 0 ? 300 : 580;
              return <circle key={i} cx={x} cy={y} r={6} fill={speedUp > 0.2 ? COLORS.gold : COLORS.blue} style={{ filter: glow(COLORS.gold, 0.5) }} />;
            })}
          </svg>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const SeoulCase: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b31", 0, 0.35);
  const showBars = p("b31", 0.1, 0.5) * (1 - p("b33", 0, 0.35));
  const growBar = p("b32", 0.05, 0.7);
  const showDomains = p("b33", 0.1, 0.55);

  return (
    <AbsoluteFill>
      <Stamp year="2003" place="韩国首尔 · 清溪川改造" at={at("b29", 0.1)} />

      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b30", 0.05)}
          tilt={-1.1}
          lines={[
            { text: "SEOUL METROPOLITAN PROJECT · 2003–2005", size: 24, gap: 0 },
            { text: "Cheonggyecheon Restoration", size: 54, italic: true, gap: 26 },
            { text: "6-Lane Highway Demolished", size: 50, italic: true, gap: 6 },
            { text: "168,000 VEHICLES / DAY REMOVED", size: 28, gap: 34 },
            { text: "拆掉高架还河于城 · 车速不降反升", size: 30, sc: true, gap: 28 },
          ]}
        />
      </AbsoluteFill>

      {showBars > 0.02 ? (
        <AbsoluteFill style={{ opacity: showBars }}>
          <div style={{ position: "absolute", left: 280, top: 240, width: 1360 }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 34, color: COLORS.text, marginBottom: 42 }}>
              清溪川 6 车道高架拆除（原日均 <span style={{ fontFamily: FONTS.mono, color: COLORS.gold }}>16.8 万</span> 辆车）
            </div>
            <div style={{ marginBottom: 44 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.muted, marginBottom: 12 }}>
                <span>拆除前：高架拥堵瓶颈</span>
                <span style={{ fontFamily: FONTS.mono, color: COLORS.red }}>持续缓行</span>
              </div>
              <div style={{ height: 28, width: 1360, background: `${COLORS.muted}33`, borderRadius: 14 }}>
                <div style={{ height: 28, width: "58%", background: COLORS.red, borderRadius: 14 }} />
              </div>
            </div>
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", fontFamily: FONTS.serifSC, fontSize: 32, color: COLORS.text, marginBottom: 12 }}>
                <span>拆除后：周边分流 + 公共交通</span>
                <span style={{ fontFamily: FONTS.mono, color: COLORS.gold, filter: glow(COLORS.gold, 0.5) }}>市中心车速反升</span>
              </div>
              <div style={{ height: 32, width: 1360, background: `${COLORS.muted}33`, borderRadius: 16 }}>
                <div style={{ height: 32, width: `${88 * Math.max(0.15, growBar)}%`, background: `linear-gradient(90deg, ${COLORS.gold}88, ${COLORS.gold})`, borderRadius: 16, boxShadow: `0 0 28px ${COLORS.gold}66` }} />
              </div>
            </div>
          </div>
        </AbsoluteFill>
      ) : null}

      {showDomains > 0.02 ? (
        <AbsoluteFill style={{ opacity: showDomains, alignItems: "center", justifyContent: "center", paddingBottom: 100 }}>
          <div style={{ display: "flex", gap: 48 }}>
            {[
              { title: "城市路网", sub: "多修捷径更堵车" },
              { title: "电力网络", sub: "增设支线反跳闸" },
              { title: "职场赛道", sub: "全员抢近道成内卷" },
            ].map((item) => (
              <div
                key={item.title}
                style={{
                  width: 360,
                  padding: "36px 28px",
                  border: `1px solid ${COLORS.gold}55`,
                  background: `${COLORS.bg}CC`,
                  borderRadius: 14,
                  textAlign: "center",
                }}
              >
                <div style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 36, color: COLORS.gold }}>{item.title}</div>
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.text, marginTop: 14 }}>{item.sub}</div>
              </div>
            ))}
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const Ending: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p, frame } = useBeatEase();
  const dim = 1 - 0.72 * p("b40", 0, 0.4);
  return (
    <AbsoluteFill style={{ opacity: dim }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <path d="M 320 440 Q 960 220 1600 440" fill="none" stroke={COLORS.gold} strokeWidth={3} strokeOpacity={0.55} />
        <path d="M 320 440 Q 960 660 1600 440" fill="none" stroke={COLORS.blue} strokeWidth={3} strokeOpacity={0.55} />
        {Array.from({ length: 10 }, (_, i) => {
          const t = ((frame * 0.008 + i * 0.1) % 1);
          const x = 320 + 1280 * t;
          const yTop = 440 - Math.sin(t * Math.PI) * 110;
          const yBot = 440 + Math.sin(t * Math.PI) * 110;
          return (
            <g key={i}>
              <circle cx={x} cy={yTop} r={5} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.6) }} />
              <circle cx={x} cy={yBot} r={5} fill={COLORS.blue} style={{ filter: glow(COLORS.blue, 0.5) }} />
            </g>
          );
        })}
      </svg>
    </AbsoluteFill>
  );
};
