import { describe, expect, it } from "vitest";
import script from "../../episodes/001-friendship-paradox/script.json";
import {
  fivePersonParty,
  HISTORICAL_FACTS,
  SIM_CONFIG,
  simulateSocialNetwork,
  simulateUniformNetwork,
} from "./friendship-paradox";

describe("001-friendship-paradox 数值与脚本一致性", () => {
  const party = fivePersonParty();
  const sim = simulateSocialNetwork();
  const uniform = simulateUniformNetwork();

  it("5 人派对模型计算精确", () => {
    expect(party.n).toBe(5);
    expect(party.meanDegree).toBeCloseTo(1.6, 6);
    expect(party.friendEndMean).toBeCloseTo(2.5, 6);
    expect(party.fewerCount).toBe(4);
    expect(party.fewerPct).toBe(80);
  });

  it("80 人偏好连接模拟满足理论恒等式 μ + σ²/μ = ⟨k²⟩/⟨k⟩", () => {
    expect(sim.n).toBe(SIM_CONFIG.n);
    expect(sim.edges.length).toBe(158);
    expect(sim.meanDegree).toBeCloseTo(3.95, 2);
    expect(sim.friendEndMean).toBeCloseTo(sim.meanDegree + sim.variance / sim.meanDegree, 9);
    expect(sim.friendEndMean).toBeCloseTo(7.86, 2);
    expect(sim.fewerCount).toBe(67);
    expect(sim.moreCount).toBe(13);
    expect(sim.fewerCount + sim.equalCount + sim.moreCount).toBe(sim.n);
    expect(sim.fewerPct).toBe(84);
    expect(sim.maxDegree).toBe(30);
  });

  it("方差为 0 的均匀网络中悖论彻底消失", () => {
    expect(uniform.variance).toBe(0);
    expect(uniform.friendEndMean).toBe(uniform.meanDegree);
    expect(uniform.fewerCount).toBe(0);
    expect(uniform.fewerPct).toBe(0);
  });

  it("script.json 中的所有核心数字与计算及文献一致", () => {
    const text = script.beats.flatMap((b) => b.lines).join("\n");
    // 5 人派对
    expect(text).toContain("1.6");
    expect(text).toContain("2.5");
    expect(text).toContain("80%");
    // 80 人模拟
    expect(text).toContain(String(sim.n));
    expect(text).toContain(String(sim.edges.length));
    expect(text).toContain(sim.meanDegree.toFixed(2));
    expect(text).toContain(sim.friendEndMean.toFixed(2));
    expect(text).toContain(String(sim.fewerCount));
    expect(text).toContain(String(sim.moreCount));
    expect(text).toContain(`${sim.fewerPct}%`);
    // 历史文献核实数字
    expect(text).toContain(String(HISTORICAL_FACTS.feldYear));
    expect(text).toContain(String(HISTORICAL_FACTS.feldTotalGirls));
    expect(text).toContain(String(HISTORICAL_FACTS.feldFewer));
    expect(text).toContain(String(HISTORICAL_FACTS.feldMore));
    expect(text).toContain(String(HISTORICAL_FACTS.feldSame));
    expect(text).toContain(String(HISTORICAL_FACTS.facebookYear));
    expect(text).toContain("7.21");
    expect(text).toContain(String(HISTORICAL_FACTS.facebookFewerPct));
    expect(text).toContain(String(HISTORICAL_FACTS.facebookMedianFewerPct));
    expect(text).toContain(String(HISTORICAL_FACTS.harvardFluYear));
    expect(text).toContain(String(HISTORICAL_FACTS.harvardStudents));
    expect(text).toContain(String(HISTORICAL_FACTS.harvardLeadDays));
  });
});
