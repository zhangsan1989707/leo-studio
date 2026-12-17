# 013 秘书问题 / 37% 最优停止法则（Secretary Problem）

| 项目 | 数值/事实 | 来源 |
|---|---|---|
| 普及年份 | 1960 年 Martin Gardner 在《科学美国人》专栏引爆（亦称相亲问题/最优停止问题） | Gardner 1960 |
| 精确数学解（n=100） | 跳过前 37 人建立标杆，此后遇破纪录者即选，选中全场第 1 名概率 37.1% | `src/lib/secretary-problem.ts` |
| 渐近极限 | $1/e pprox 36.79\%$（约 37%） | `src/lib/secretary-problem.ts` |

注意：24 人候选人卡片流程为代码示意模拟，画面标注「模拟」。
