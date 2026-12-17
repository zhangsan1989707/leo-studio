# 010 凯利公式与遍历性悖论（Kelly Criterion & Ergodicity）

| 项目 | 数值/事实 | 来源 |
|---|---|---|
| 论文出处 | John L. Kelly Jr., 1956, *Bell System Technical Journal*, "A New Interpretation of Information Rate" | Kelly 1956 |
| 硬币局设定 | 50% 概率 +50%，50% 概率 -40%；单次算术期望 +5% | `src/lib/kelly-criterion.ts` |
| 满仓一赢一输 | $1.5 	imes 0.6 = 0.90$（每两轮净亏 10%） | `src/lib/kelly-criterion.ts` |
| 60 轮模拟结果 | 理论算术均值从 100 飙至 1867.9；满仓路径跌至 1.71；500 名满仓者中 56% 跌破本金 10% | `src/lib/kelly-criterion.ts` (seed=1956) |
| 凯利最优仓位 | $f^* = 0.5/0.4 - 0.5/0.5 = 25\%$，同种子 60 轮稳健增至 116.15 | `src/lib/kelly-criterion.ts` |

注意：60 轮与 500 人路径为代码模拟，画面标注「模拟」。

- 脚本示意数字说明：1000 用于举例说明筹码/玩家规模对比。
