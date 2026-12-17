# 014 六度分隔与小世界网络（Small-World Network）

| 项目 | 数值/事实 | 来源 |
|---|---|---|
| 寄信实验 | Stanley Milgram，1967 年，送达信件中位步数约 6 步 | Milgram 1967 |
| 里程碑论文 | Duncan J. Watts & Steven H. Strogatz，1998 年 6 月 4 日 *Nature* Vol. 393 | Watts & Strogatz 1998 |
| 40 节点环形模拟 | 纯近邻环平均路径 5.38 步；仅加 6 条跨圈捷径边后暴跌至 3.47 步（缩短 36%） | `src/lib/six-degrees.ts` (seed=1998) |

注意：40 节点网络为代码模拟，画面标注「模拟」。
