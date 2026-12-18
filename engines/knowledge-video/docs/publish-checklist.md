# 发布前检查清单

- [ ] `npm run check -- <期>` 全部通过
- [ ] `npm test` 全部通过
- [ ] `npm run review -- <期>` 的总览图逐张看过：没有重叠、出界、挡字幕，金句卡没有挡住正在演示的图表
- [ ] **标题**是在问观众（从 script.json 的 `title` / `title_options` 中选）
- [ ] **封面**缩到 1/4 大小，主标题仍然看得清
- [ ] 模拟数据在画面上标了“模拟”或“示意模拟”；真实数据标了来源
- [ ] notes.md 里每一条都有可查的来源
- [ ] `src/theme/index.ts` 的 `CHANNEL_NAME` 已换成你的频道名
- [ ] **成片必须含完整音轨（严禁静音）**：`ffprobe -v error -show_entries stream=codec_type out/<期>/<期>.mp4` 同时包含 `video` 与 `audio` 双流
- [ ] **配音与默认 BGM 核验**：成片已通过 `npm run render -- <期>` 混入中文配音（默认 `zh-CN-YunxiNeural`）、帧级物理音效及默认 BGM《和乐府 - 千年之后》，抽听人声清晰、无截断、无多音字误读、BGM 闪避自然
- [ ] 发布物料包 `douyin_publish_info.txt` 与 `wechat_publish_info.txt` 已生成，发布时无需再在平台曲库叠加第二层 BGM
- [ ] 发布 48 小时后记录播放、完播率、观众在第几秒划走，用来调整下一期
