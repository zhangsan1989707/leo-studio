# 004 为什么你等公交，总是刚走一辆？（检查悖论 / 等车悖论）核查笔记

- 1966 年：概率学家 William Feller 在《An Introduction to Probability Theory and Its Applications》（Vol. 2）中系统阐述了更新过程里的**检查悖论（Inspection Paradox / Waiting Time Paradox）**。
- 精确公式（`waiting-paradox.ts` 验证）：
  - 若公交平均发车间隔为 $\mu$，间隔标准差为 $\sigma$，则随机到达站台的乘客平均等待时间为：
    $$E[W] = \frac{\mu}{2} + \frac{\sigma^2}{2\mu}$$
  - 严格准点（$\mu=10, \sigma=0$）：平均等 `5.0` 分钟。
  - 交替出现 2 分钟与 18 分钟（均值仍为 `10` 分钟，$\sigma=8$）：随机到达者有 `18 / 20 = 90%` 的概率落进 18 分钟大间隔，平均等待暴涨至 `8.2` 分钟。
  - 完全随机泊松到达（$\sigma = \mu = 10$）：平均等待直接翻倍到 `10.0` 分钟（与发车间隔相等！）。
- 现实印证：
  - 2018 年数据科学家 Jake VanderPlas 分析西雅图 RapidRide 公交真实 GPS 数据，验证了因路况导致的间隔方差使乘客实测等待时间系统性高于 $\mu/2$。
  - 同样机制解释「大学课堂看起来总比教务处公布的平均人数大」（Feld & Grofman 1977）以及「公交车串车效应（Bus Bunching）」。
