# 009 辛普森悖论（Simpson's Paradox）

| 项目 | 数值/事实 | 来源 |
|---|---|---|
| 提出与命名 | Edward H. Simpson，1951 年；1973 年加州大学伯克利分校招生案著名案例 | Wikipedia / Simpson 1951 |
| 真实肾结石临床数据 | Charig et al. (1986) BMJ，每组各 350 名患者（共 700 人） | `src/lib/simpson-paradox.ts` |
| 小结石 (<2cm) | 方案 A 81/87 = 93.1%，方案 B 234/270 = 86.7%（A 胜） | Charig 1986 / Julious & Mullee 1994 |
| 大结石 (≥2cm) | 方案 A 192/263 = 73.0%，方案 B 55/80 = 68.8%（A 胜） | Charig 1986 / Julious & Mullee 1994 |
| 合并总计 | 方案 A 273/350 = 78.0%，方案 B 289/350 = 82.6%（B 反超！） | `src/lib/simpson-paradox.ts` |
| 隐藏权重 | A 接手 75% 大结石重症，B 只接手 23% 大结石重症 | `src/lib/simpson-paradox.ts` |

- 脚本示意数字说明：88 用于说明分层对照时的直观举例。
