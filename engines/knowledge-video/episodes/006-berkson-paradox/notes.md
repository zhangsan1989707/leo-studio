# 006 伯克森悖论 / 碰撞偏差（Berkson's Paradox）

| 项目 | 数值/事实 | 来源 |
|---|---|---|
| 提出者与年份 | Joseph Berkson，1946 年 | *Biometrics Bulletin* 1946; 2:47–53 |
| 医院样本数据 | 糖尿病患者胆囊炎 4.86%，对照组 3.28%，普通人群无相关（0%） | Berkson 1946 Table 2 & 4 |
| 代码模拟（200人） | 全人群颜值与性格相关系数 r = 0.08（近乎无关） | `src/lib/berkson-paradox.ts` (seed=1946) |
| 门槛截断（总分≥115） | 筛选后 66 人，相关系数骤变为 r = -0.50（虚假负相关） | `src/lib/berkson-paradox.ts` |
| 双高人群（双≥80） | 全人群仅 10 人（5%），极早脱离单身池 | `src/lib/berkson-paradox.ts` |

注意：模型为示意模拟，画面标注「模拟」。
