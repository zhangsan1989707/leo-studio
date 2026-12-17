// 004：开场、1966 费勒文献、串车效应动画、西雅图实测与日常检查悖论、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, glow } = useTheme();
  const { p, frame } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const tailX = 1120 + frame * 3.2;
  return (
    <AbsoluteFill style={{ opacity: appear }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <line x1={240} x2={1680} y1={520} y2={520} stroke={COLORS.muted} strokeWidth={2} strokeOpacity={0.45} />
        {/* 站台剪影 */}
        <line x1={620} x2={620} y1={340} y2={520} stroke={COLORS.gold} strokeWidth={4} />
        <rect x={580} y={340} width={80} height={44} rx={8} fill={COLORS.bg} stroke={COLORS.gold} strokeWidth={3} />
        {/* 刚开走的红色尾灯 */}
        <circle cx={Math.min(1760, tailX)} cy={495} r={20} fill={COLORS.red} opacity={0.28} />
        <circle cx={Math.min(1760, tailX)} cy={495} r={8} fill={COLORS.red} style={{ filter: glow(COLORS.red, 0.9) }} />
      </svg>
    </AbsoluteFill>
  );
};

export const FellerArchive: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b08", 0, 0.35);
  const showStretch = p("b08", 0.1, 0.55);
  const deform = p("b09", 0.05, 0.75);

  return (
    <AbsoluteFill>
      <Stamp year="1966" place="威廉·费勒 · 概率论经典教材" at={at("b05", 0.1)} />

      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "WILEY SERIES IN PROBABILITY · VOL. II, 1966", size: 24, gap: 0 },
            { text: "An Introduction to Probability", size: 50, italic: true, gap: 26 },
            { text: "Theory and Its Applications", size: 50, italic: true, gap: 6 },
            { text: "WILLIAM FELLER · 1966", size: 28, gap: 34 },
            { text: "更新过程与检查悖论（The Inspection Paradox）", size: 30, sc: true, gap: 28 },
          ]}
        />
      </AbsoluteFill>

      {showStretch > 0.02 ? (
        <AbsoluteFill style={{ opacity: showStretch }}>
          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
            <line x1={320} x2={1600} y1={450} y2={450} stroke={COLORS.muted} strokeWidth={3} />
            {[0, 0.33, 0.66, 1].map((u, i) => {
              const target = i === 1 ? 0.14 : i === 2 ? 0.84 : u;
              const x = 320 + 1280 * (u + (target - u) * deform);
              return <circle key={i} cx={x} cy={450} r={14} fill={COLORS.gold} />;
            })}
            <text x={960} y={380} fill={COLORS.gold} fontFamily={FONTS.serifSC} fontSize={34} textAnchor="middle" opacity={deform}>
              只要间隔不均，长空档就会吃掉你的等待时间
            </text>
          </svg>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const BunchingAndLife: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p, at } = useBeatEase();
  const showLoop = p("b26", 0, 0.45) * (1 - p("b30", 0, 0.35));
  const catchUp = p("b27", 0.05, 0.95) * 0.5 + p("b28", 0.05, 0.95) * 0.5;
  const collide = p("b29", 0.05, 0.65);

  const show2018 = p("b30", 0.05, 0.5) * (1 - p("b31", 0, 0.35));
  const showCards = p("b31", 0.08, 0.5);
  const hlCard1 = p("b32", 0.05, 0.5);
  const hlCard2 = p("b34", 0.05, 0.5);

  // 两辆公交在圆形环线上追赶串车
  const ang1 = -Math.PI / 2 + catchUp * 1.1;
  const ang2 = -Math.PI / 2 - 1.55 + catchUp * 2.55;
  const cx = 960;
  const cy = 445;
  const R = 195;

  return (
    <AbsoluteFill>
      {showLoop > 0.02 ? (
        <AbsoluteFill style={{ opacity: showLoop }}>
          <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
            <circle cx={cx} cy={cy} r={R} fill="none" stroke={COLORS.muted} strokeWidth={4} strokeDasharray="10 10" />
            {/* 1 号前车（蓝色，变慢） */}
            <circle cx={cx + Math.cos(ang1) * R} cy={cy + Math.sin(ang1) * R} r={22} fill={COLORS.blue} style={{ filter: glow(COLORS.blue, 0.7) }} />
            {/* 2 号后车（金色，追上） */}
            <circle cx={cx + Math.cos(ang2) * R} cy={cy + Math.sin(ang2) * R} r={22} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.8) }} />
            <text x={cx} y={cy + 10} fill={collide > 0.3 ? COLORS.red : COLORS.text} fontFamily={FONTS.serifSC} fontWeight={700} fontSize={36} textAnchor="middle">
              {collide > 0.3 ? "两车串车重叠 · 后方真空" : "公交串车正反馈"}
            </text>
          </svg>
        </AbsoluteFill>
      ) : null}

      {show2018 > 0.02 ? (
        <AbsoluteFill style={{ opacity: show2018 }}>
          <Stamp year="2018" place="西雅图 RapidRide · GPS 实测" at={at("b30", 0.08)} />
          <PaperDoc
            enter={at("b30", 0.08)}
            tilt={-1.0}
            lines={[
              { text: "JAKE VANDERPLAS · SEATTLE TRANSIT ANALYSIS", size: 24, gap: 0 },
              { text: "The Waiting Time Paradox", size: 56, italic: true, gap: 26 },
              { text: "in Real GPS Bus Data", size: 54, italic: true, gap: 6 },
              { text: "REAL-WORLD VARIANCE > SCHEDULE", size: 28, gap: 34 },
              { text: "西雅图公交 GPS 实测证实：真实等待远超半个间隔", size: 30, sc: true, gap: 28 },
            ]}
          />
        </AbsoluteFill>
      ) : null}

      {showCards > 0.02 ? (
        <AbsoluteFill style={{ opacity: showCards, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
          <div style={{ display: "flex", gap: 48 }}>
            <div style={{ width: 520, padding: "40px 36px", border: `1px solid ${hlCard1 > 0.3 ? COLORS.gold : COLORS.muted}66`, background: `${COLORS.bg}CC`, borderRadius: 14 }}>
              <div style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 36, color: COLORS.gold }}>大学课堂人数错觉</div>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.text, marginTop: 18 }}>教务处均值 30 人，但学生体感 60 人</div>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted, marginTop: 12 }}>大班人多，你落进大班的概率天然更高</div>
            </div>
            <div style={{ width: 520, padding: "40px 36px", border: `1px solid ${hlCard2 > 0.3 ? COLORS.gold : COLORS.muted}66`, background: `${COLORS.bg}CC`, borderRadius: 14 }}>
              <div style={{ fontFamily: FONTS.serifSC, fontWeight: 700, fontSize: 36, color: COLORS.blue }}>超市排队与堵车体感</div>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 26, color: COLORS.text, marginTop: 18 }}>总觉得隔壁队伍更快、红灯特别长</div>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 22, color: COLORS.muted, marginTop: 12 }}>长等待窗口天生占据更多时间面积</div>
            </div>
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
  const headX = 360 + Math.min(540, frame * 4.5);
  return (
    <AbsoluteFill style={{ opacity: dim }}>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        <line x1={260} x2={1660} y1={520} y2={520} stroke={COLORS.gold} strokeOpacity={0.35} strokeWidth={2} />
        <circle cx={headX} cy={495} r={26} fill={COLORS.gold} opacity={0.25} />
        <circle cx={headX} cy={495} r={10} fill={COLORS.gold} style={{ filter: glow(COLORS.gold, 0.9) }} />
      </svg>
    </AbsoluteFill>
  );
};
