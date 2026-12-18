---
name: make-episode
description: 按本项目的标准流程做一期横屏知识短视频（爆款结构、出图模型底图加代码动画、所有数字有测试）。用户说“做下一期”“做一期关于……的视频”“开始第 N 期”时使用。
---

# 做一期视频

先读 `docs/workflow.md`、`docs/structure-guide.md` 和 `docs/styles.md`，参考实现是教学样例 000（`src/episodes/000-monty-hall/`）。

## 两个停下来等用户的地方
1. **选题、风格和分镜**：给出四项打分（钩子、故事线、能模拟、反转）、推荐的画面风格（`docs/styles.md`）和分镜表，等用户确认。
2. **出图**：`npm run new-episode -- <编号>-<短名>` 生成骨架，按 `docs/image-prompts.md` 填好 `episodes/<期>/image-prompts.md`，等用户说图放好了。

其余步骤一路做完，每隔几步用一句话汇报进度。

## 等图的同时
- 网页搜索核实事实，写 notes.md
- 写 `src/lib/<名字>.ts` 和测试：先算出数字，再写进脚本
- 填 script.json（保留 pace），运行 validate 和 timing

## 图到了以后
1. 把图拼成一张总览，检查风格和留白
2. 实现画面（模板只是起点，可以按题目重新设计场景）
3. `npm run check -- <期>` 全部通过
4. `npm run review -- <期>` 逐张看总览图，修到没有问题
5. 运行 `npm run render -- <期>` 一键交付（自动渲染双封面 + 中文配音 `zh-CN-YunxiNeural` + 帧级物理拟音 + 默认 BGM《和乐府 - 千年之后》三轨混音 + `ffprobe` 强校验 `video` 与 `audio` 双流 + 生成抖音/视频号双平台发布物料包），严禁交付无配音或无 BGM 的成片
6. 对照 `docs/publish-checklist.md` 检查
