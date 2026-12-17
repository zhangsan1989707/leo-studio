// 011：开场、1996 帕隆多论文与双游戏规则、现实棘轮迁移、结尾
import React from "react";
import { AbsoluteFill } from "remotion";
import { PaperDoc, Stamp, useBeatEase } from "../../components";
import { useTheme } from "../../styles";

export const Opening: React.FC = () => {
  const { COLORS, FONTS, glow } = useTheme();
  const { p } = useBeatEase();
  const appear = p("b01", 0, 0.5);
  const fuse = p("b03", 0.05, 0.75);
  return (
    <AbsoluteFill style={{ opacity: appear, alignItems: "center", justifyContent: "center", paddingBottom: 110 }}>
      <div style={{ textAlign: "center" }}>
        <div style={{ fontFamily: FONTS.mono, fontSize: 52, color: COLORS.red }}>游戏 A（必输）  +  游戏 B（必输）</div>
        <div style={{ fontFamily: FONTS.mono, fontSize: 64, color: COLORS.gold, filter: glow(COLORS.gold, 0.8), marginTop: 26, opacity: fuse }}>
          = 交替玩竟稳赢！
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const ParrondoStory: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p, at } = useBeatEase();
  const hidePaper = p("b07", 0, 0.35);
  const showRules = p("b07", 0.08, 0.55);
  return (
    <AbsoluteFill>
      <Stamp year="1996" place="胡安·帕隆多 · 马德里康普顿斯大学" at={at("b05", 0.1)} />
      <AbsoluteFill style={{ opacity: 1 - hidePaper }}>
        <PaperDoc
          enter={at("b05", 0.1)}
          lines={[
            { text: "PHYSICAL REVIEW LETTERS · 1996 / 2000", size: 24, gap: 0 },
            { text: "Parrondo's Paradoxical Games", size: 52, italic: true, gap: 24 },
            { text: "JUAN M. R. PARRONDO · MADRID", size: 28, gap: 32 },
            { text: "《两个必输的博弈，为何交替切换能凭空生出正收益？》", size: 28, sc: true, gap: 26 },
          ]}
        />
      </AbsoluteFill>
      {showRules > 0.02 ? (
        <AbsoluteFill style={{ opacity: showRules, alignItems: "center", justifyContent: "center", paddingBottom: 80 }}>
          <div style={{ display: "flex", gap: 48, width: 1200 }}>
            <div style={{ flex: 1, padding: 34, border: `1px solid ${COLORS.red}66`, borderRadius: 12 }}>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.red }}>游戏 A（均匀小亏）</div>
              <div style={{ fontFamily: FONTS.mono, fontSize: 44, color: COLORS.text, marginTop: 18 }}>胜率 49.5%</div>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 24, color: COLORS.muted, marginTop: 12 }}>每抛一次都在缓慢失血</div>
            </div>
            <div style={{ flex: 1, padding: 34, border: `1px solid ${COLORS.blue}66`, borderRadius: 12 }}>
              <div style={{ fontFamily: FONTS.serifSC, fontSize: 28, color: COLORS.blue }}>游戏 B（3 的倍数陷阱）</div>
              <div style={{ fontFamily: FONTS.mono, fontSize: 34, color: COLORS.text, marginTop: 18 }}>3 的倍数：仅 9.5%</div>
              <div style={{ fontFamily: FONTS.mono, fontSize: 34, color: COLORS.gold, marginTop: 8 }}>其余状态：74.5%</div>
            </div>
          </div>
        </AbsoluteFill>
      ) : null}
    </AbsoluteFill>
  );
};

export const RatchetApps: React.FC = () => {
  const { COLORS, FONTS } = useTheme();
  const { p } = useBeatEase();
  const show = p("b27", 0, 0.5);
  const c2 = p("b30", 0.05, 0.6);
  const c3 = p("b33", 0.05, 0.6);
  return (
    <AbsoluteFill style={{ opacity: show, alignItems: "center", justifyContent: "center", paddingBottom: 90 }}>
      <div style={{ display: "flex", gap: 36, width: 1460 }}>
        {[
          { tag: "分子生物", title: "细胞马达运输", desc: "利用热噪声与开关势阱，单向搬运蛋白质", op: 1 },
          { tag: "资产配置", title: "香农恶魔再平衡", desc: "两只波动资产定期再平衡，榨出额外复利", op: Math.max(0.2, c2) },
          { tag: "个人成长", title: "跨界打破平台期", desc: "用刻意扰动跳出局部陷阱，重启正反馈", op: Math.max(0.2, c3) },
        ].map((item, idx) => (
          <div key={idx} style={{ flex: 1, padding: "36px 30px", border: `1px solid ${COLORS.gold}55`, background: `${COLORS.bg}D8`, borderRadius: 14, opacity: item.op }}>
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
        <path d="M 520 560 L 720 460 L 720 520 L 960 400 L 960 460 L 1220 330 L 1400 240" fill="none" stroke={COLORS.gold} strokeWidth={4} style={{ filter: glow(COLORS.gold, 0.8) }} />
      </svg>
    </AbsoluteFill>
  );
};
