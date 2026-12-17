# 008 均值回归（Regression to the Mean）

| 项目 | 数值/事实 | 来源 |
|---|---|---|
| 首次命名 | Francis Galton，1886 年，研究父母与子女身高回归 | Galton 1886 |
| 经典空军教官案例 | Daniel Kahneman，1973 年以色列空军飞行教官培训（2002 年诺贝尔经济学奖） | *Thinking, Fast and Slow* |
| 代码模拟（120 名飞行员） | 均值 75 分，两次完全独立降落；高分表扬组下一次平均跌 -14.0 分（92% 退步） | `src/lib/regression-mean.ts` (seed=1973) |
| 低分训斥组 | 下一次平均涨 +14.1 分（86% 进步），全程零因果干预 | `src/lib/regression-mean.ts` |

注意：120 名飞行员两次降落为代码模拟，画面标注「模拟」。
