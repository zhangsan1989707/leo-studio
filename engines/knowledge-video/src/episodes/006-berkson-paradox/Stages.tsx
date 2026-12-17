// 006：开场、1946 伯克森医院研究、职场/相亲迁移、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const slash = p("b03", 0.05, 0.75);
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        {Array.from({ length: 48 }, (_, i) => {
          const x = 560 + ((i * 173) % 800);
          const y = 220 + ((i * 257) % 480);
          const above = (x - 560) / 800 + (700 - y) / 480 >= 1.05;
          return (
            <circle
              key={i}
              cx={x}
              cy={y}
              r={above && slash > 0.3 ? 8 : 5.5}
              fill={above && slash > 0.3 ? COLORS.gold : COLORS.text}
              fillOpacity={!above && slash > 0.3 ? 0.16 : 0.78}
            />
          );
        })}
        {slash > 0.02 ? (
          <line
            x1={600}
            y1={230}
            x2={600 + 720 * slash}
            y2={230 + 460 * slash}
            stroke={COLORS.red}
            strokeWidth={5}
            style={{ filter: glow(COLORS.red, 0.85) }}
          />
        ) : null}
      </svg>
    </AbsoluteFill>
  );
};

export const HospitalStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b06", 0, 0.35);
  const showBars = p("b06", 0.08, 0.5);
  const showPop = p("b08", 0.08, 0.6);

  return (
    <AbsoluteFill>
      <Stamp year="1946" place="约瑟夫·伯克森 · 梅奥诊所统计学家" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "BIOMETRICS BULLETIN · VOL. 2 · 1946", size: 24, gap: 0 },
            { text: "Limitations of the Application", size: 52, italic: true, gap: 24 },
            { text: "of Fourfold Table Analysis to Hospital Data", size: 38, italic: true, gap: 8 },
            { text: "JOSEPH BERKSON · MAYO CLINIC", size: 28, gap: 32 },
            { text: "《住院样本如何制造出并不存在的疾病关联》", size: 30, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>

      {showBars > 0.02 ? (
        <AbsoluteFill style={{ opacity: showBars, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ width: 1120 }}>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 30, color: COLORS.muted, marginBottom: 30, textAlign: "center" }}>
              1946 梅奥诊所住院统计 vs 全社会真实普查
            </div>
            <div style={{ display: "flex", gap: 48, justifyContent: "center" }}>
              <div style={{ flex: 1, padding: 34, border: `1px solid ${COLORS.red}66`, borderRadius: 12, background: `${COLORS.bg}CC` }}>
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.red }}>医院内部样本（已筛选）</div>
                <div style={{ fontFamily: FONTS.mono, fontSize: 48, color: COLORS.text, marginTop: 18 }}>糖尿病组：4.86%</div>
                <div style={{ fontFamily: FONTS.mono, fontSize: 38, color: COLORS.muted, marginTop: 10 }}>对照组：3.28%</div>
              </div>
              <div
                style={{
                  flex: 1,
                  padding: 34,
                  border: `1px solid ${COLORS.gold}88`,
                  borderRadius: 12,
                  background: `${COLORS.gold}14`,
                  opacity: Math.max(0.2, showPop),
                }}
              >
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.gold }}>全社会随机普查（无门槛）</div>
                <div style={{ fontFamily: FONTS.mono, fontSize: 54, color: COLORS.gold, marginTop: 18 }}>相关性：0%</div>
                <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.text, marginTop: 10 }}>两种病本来完全独立</div>
              </div>
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const RealWorldTransfer: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b33", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "亲密关系", title: "好看的都花心？", desc: "长相平庸又脾气差的，早被你划掉了", op: 1 },
          { tag: "名企招聘", title: "名校生情商低？", desc: "双低候选人连简历初筛都进不来", op: Math.max(0.2, c2) },
          { tag: "影视口碑", title: "经典都不赚钱？", desc: "能进影史榜单的，必占叫好或叫座其一", op: Math.max(0.2, c3) },
        ].map((item, idx) => (
          <div
            key={idx}
            style={{
              flex: 1,
              padding: "36px 30px",
              border: `1px solid ${COLORS.gold}55`,
              background: `${COLORS.bg}D8`,
              borderRadius: 14,
              opacity: item.op,
            }}
          >
            <div style={{ fontFamily: FONTS.mono, fontSize: 22, color: COLORS.gold }}>{item.tag}</div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 36, color: COLORS.text, marginTop: 14 }}>{item.title}</div>
            <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted, marginTop: 16, lineHeight: 1.5 }}>{item.desc}</div>
          </div>
        ))}
      </div>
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
        <line x1={620} y1={240} x2={1300} y2={680} stroke={COLORS.gold} strokeWidth={3} strokeDasharray="8 8" style={{ filter: glow(COLORS.gold, 0.7) }} />
      </svg>
    </AbsoluteFill>
  );
};
