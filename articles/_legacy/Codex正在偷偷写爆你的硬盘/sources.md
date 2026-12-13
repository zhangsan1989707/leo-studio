# Codex 磁盘写入 bug 来源内参

正文不得包含本文件链接和核验备注。

## 主要事实来源

1. GitHub issue #28224
   - 标题，Codex SQLite feedback logs can write ~640 TB/year and rapidly consume SSD endurance
   - URL，https://github.com/openai/codex/issues/28224
   - 关键信息，2026-06-14 opened，报告 21 天约 37TB 写入，估算约 640TB/year，涉及 ~/.codex/logs_2.sqlite、WAL、SHM。2026-06-23 更新称 3 个 PR 合入，两个已在 0.142.0 发布，一个预计 0.143.0 发布，作者称可减少约 85% logs 并关闭 issue。

2. GitHub issue #23722
   - 标题，Retry loop on usage-limit error fills disk: codex-tui.log grew to 67 GB
   - URL，https://github.com/openai/codex/issues/23722
   - 关键信息，usage-limit error 后重试循环导致 codex-tui.log 增长到 67GB，建议日志轮转、硬上限、退避重试。

3. GitHub issue #20563
   - 标题，Heavy I/O activity from idle codex processes
   - URL，https://github.com/openai/codex/issues/20563
   - 关键信息，Linux/aarch64 上多个 idle Codex TUI sessions 仍持续写入，涉及 state_5.sqlite、logs_2.sqlite、codex-tui.log、session JSONL 等。

4. GitHub issue #21007
   - 标题，macOS Desktop UI lag with excessive codex disk writes despite low system resource pressure
   - URL，https://github.com/openai/codex/issues/21007
   - 关键信息，macOS Codex Desktop 卡顿，诊断报告显示约 648 秒写入 2.1GB，路径落到 pwrite，环境为 Codex Desktop 26.429.30905。

5. GitHub issue #29177
   - 标题，Codex Desktop on Windows generates excessive local SQLite I/O and causes system stalls
   - URL，https://github.com/openai/codex/issues/29177
   - 关键信息，Windows 桌面端多个 SQLite、WAL、SHM 文件高频写入，RAM disk workaround 后机器变顺。

## 微信推荐算法写法参考

1. 搜索结果综合参考
   - 公众号推荐流常见内容指标，点击率、完读率、停留、转发、收藏、评论、垂直标签。
   - 没有在正文里宣称官方权重或官方算法细节，只按创作者经验使用。

## 风险控制

- 不把 bug 写成已长期未修，因为 #28224 已有 2026-06-23 修复进展。
- 不建议普通用户直接改 SQLite 数据库，只把 update、退出进程、备份、清理异常大日志作为稳妥动作。
- 正文不放来源链接，避免公众号正文变成内部核验资料。
