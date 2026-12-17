# 011 帕隆多悖论（Parrondo's Paradox）

| 项目 | 数值/事实 | 来源 |
|---|---|---|
| 提出者与年份 | 西班牙物理学家 Juan Parrondo，1996 年（受布朗棘轮启发） | Wikipedia / Parrondo 1996 |
| 游戏 A 规则 | 偏心硬币，胜率 49.5%，单玩必输 | `src/lib/parrondo-paradox.ts` |
| 游戏 B 规则 | 资金为 3 的倍数时用差硬币（胜率 9.5%），否则用好硬币（胜率 74.5%），单玩必输 | `src/lib/parrondo-paradox.ts` |
| 400 组×120 步模拟 | 单玩 A 均值 -1.20，单玩 B 均值 -1.29，随机交替 A+B 均值反升至 +0.62 | `src/lib/parrondo-paradox.ts` (seed=1996) |

注意：三条曲线为 400 组代码模拟均值，画面标注「模拟」。
