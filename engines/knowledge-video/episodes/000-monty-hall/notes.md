# 000 三扇门，你会换吗？——事实核对（教学样例）

| 内容 | 数值 / 说法 | 来源 |
|---|---|---|
| 1990 年专栏 | 读者来信提出三门问题，专栏作家玛丽莲·沃斯·莎凡特在 1990 年 9 月 9 日的周末杂志问答专栏里回答“换” | Wikipedia: Monty Hall problem |
| 约一万封来信 | 她收到约一万封来信，大多数认为她错了（各来源说法在“近一万”到“一万多”之间，视频写“约一万”） | 同上；Scientific American 博客 |
| 1975 年 | 统计学家 Steve Selvin 在 *The American Statistician* 第 29 卷第 1 期（1975 年 2 月）发表来信 “A Problem in Probability”；同年 8 月的后续信件首次使用 “Monty Hall problem” 一名 | Wikipedia: Steve Selvin |
| 名字来源 | 电视游戏节目 *Let's Make a Deal* 的主持人 Monty Hall | 同上 |
| 1991 年 | 《纽约时报》1991 年 7 月 21 日头版：John Tierney, “Behind Monty Hall's Doors: Puzzle, Debate and Answer?” | NYT 原文 |
| 课堂实验 | 她建议老师带学生做实验，实验结果支持换门 | Wikipedia: Monty Hall problem |
| 1000 局模拟 | 坚持赢 345 局，换门赢 655 局（固定种子 3） | `src/lib/monty-hall.ts`，画面标“模拟” |
| 随手开门 | 主持人随手开门、只统计开到羊的 654 局：坚持 48%，换门 52% | 同上 |
| 1/3 与 2/3 | 第一次选中车的概率 1/3；标准版换门获胜概率 2/3 | 概率计算 |

## 注意
- 1000 局与随手开门都是模拟，画面标“模拟”；信封堆是示意，画面标“示意”。
- 结论成立的前提是“主持人知道车在哪、一定开羊门”。视频里必须说出这个前提（b16、b28）。
- 不写“近千名博士来信”之类各来源不一致的数字。
