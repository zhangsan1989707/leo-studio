# 012 谢林隔离模型（Schelling's Segregation Model）

| 项目 | 数值/事实 | 来源 |
|---|---|---|
| 提出者与年份 | Thomas C. Schelling，1971 年（2005 年诺贝尔经济学奖） | *Journal of Mathematical Sociology* 1971, 1:143–186 |
| 核心临界阈值 | 仅需周围约 1/3（34%）为同类，即触发全局剧烈隔离 | Schelling 1971 / Wikipedia |
| 16×16 棋盘代码模拟 | 初始随机分布同类邻居占比 49%，20 轮温和搬家后飙升至 81% | `src/lib/schelling-model.ts` (seed=1971) |

注意：16×16 棋盘演变是代码模拟，画面标注「模拟」。
