# 发布前检查清单

- [ ] `npm run check -- <期>` 全部通过
- [ ] `npm test` 全部通过
- [ ] `npm run review -- <期>` 的总览图逐张看过：没有重叠、出界、挡字幕，金句卡没有挡住正在演示的图表
- [ ] **标题**是在问观众（从 script.json 的 `title` / `title_options` 中选）
- [ ] **封面**缩到 1/4 大小，主标题仍然看得清
- [ ] 模拟数据在画面上标了“模拟”或“示意模拟”；真实数据标了来源
- [ ] notes.md 里每一条都有可查的来源
- [ ] `src/theme/index.ts` 的 `CHANNEL_NAME` 已换成你的频道名
- [ ] **上传版没有音轨**：`ffprobe -v error -show_entries stream=codec_type out/<期>/<期>.mp4` 只看到一条 video
- [ ] 发布时在平台曲库里加 BGM（不要把有版权的音乐渲染进视频）
- [ ] 发布 48 小时后记录播放、完播率、观众在第几秒划走，用来调整下一期
