# 视频号 12/16 与 12/17 快照差异调查报告（`WECHAT_CHANNELS_SNAPSHOT_DIFF.md`）

调查时间：2026-12-17（只读比对 `out/analytics/snapshots/2026-12-16.json` 与 `2026-12-17.json`，未修改任何快照或补造记录）

## 1. 核心数据差异总览

| 指标 | `2026-12-16.json` | `2026-12-17.json` | 净变化 |
|---|---:|---:|---:|
| 同步时间 (`updatedAt`) | `2026-12-16 21:35:21` | `2026-12-17 12:42:32` | +15 小时 |
| 接口返回总作品数 (`account.totalPublished`) | **70** | **52** | **-18** |
| 实际同步入快照条数 (`len(items)`) | **60** | **52** | **-8** |
| 12-16 存在、12-17 消失的作品数 | — | — | **10 条** |
| 12-17 新出现的作品数 | — | — | **2 条** |

**关键修正**：净减少 8 条的实际结构是 **「消失 10 条 + 新增 2 条 = 净变化 -8 条」**，而非单纯末尾截断 8 条。

## 2. 12 月 16 日存在、12 月 17 日消失的 10 条作品明细

| # | `pub_id` (`id`) | 发布时间 (`publishedAt`) | 12-16 播放 | 12-16 点赞 | 标题 (`title`) | 备注特征 |
|---|---|---|---:|---:|---|---|
| 1 | `wx_oid_export/UzFfBgAAxMakKBF2dSPmkszT4DCaXYJyw5U0VcdgqxdgAA2DdA` | `2026-11-25 07:00` | 299 | 0 | GitHub 开源深扒第 1 期：PhotoCraft。纯 Rust、clean-room 重写... | 11 月末开源项目 |
| 2 | `wx_oid_export/UzFfBgAAxMSlRBpXa0LmkszT4DCacIglcEr23bRKgOYlRiz4zA` | `2026-11-24 16:51` | 341 | 0 | HeyGen开源AI视频编辑器：写HTML就能渲染MP4，一个月1.8万星... | 11 月末开源项目 |
| 3 | `wx_oid_export/UzFfBgAAxIurAH9AOW-Zk8zT4DCa0Feu5lb3Ag206pidAL9EPg` | `2026-11-19 10:40` | 368 | 0 | deepseek 底层揭秘 | 11 月中旬 AI 技术 |
| 4 | `wx_oid_export/UzFfBgAAxOGhHAMtLUC1jMzT4DCapPi0NRdtLqco94l4VbzVzg` | `2026-07-08 16:24` | 255 | 0 | 开源项目推荐 | 6–7 月早期 GitHub 开源 |
| 5 | `wx_oid_export/UzFfBgAAxOSheBZYa0uijMzT4DCaSMLqxUXY0jeBy7HrZorpTw` | `2026-07-01 15:15` | 258 | 1 | #GitHub #热榜 #开源项目 | 6–7 月早期 GitHub 开源 |
| 6 | `wx_oid_export/UzFfBgAAxKehHAUEdAWljMzT4DCad9OgRqnLP3-Zg5n2c2o4bA` | `2026-06-26 16:08` | 221 | 0 | #github | 6–7 月早期 GitHub 开源 |
| 7 | `wx_oid_export/UzFfBgAAxKGhOGRlNQjejMzT4DCar7vMMbd5pKjTDZY6r_Yx5w` | `2026-06-22 17:07` | 238 | 1 | #github #开源项目 | 6–7 月早期 GitHub 开源 |
| 8 | `wx_oid_export/UzFfBgAAxKmhCBwET1XfjMzT4DCalipVD1BGUJMKsktwfmqrmw` | `2026-06-21 12:39` | 346 | 0 | #github #开源项目 #分享开源 | 6–7 月早期 GitHub 开源 |
| 9 | `wx_oid_export/UzFfBgAAxPqhIFgNKFXcjMzT4DCaTS6ozBT8lp4ZjqnnbjtSkg` | `2026-06-20 18:03` | 226 | 0 | #github #开源项目 | 6–7 月早期 GitHub 开源 |
| 10 | `wx_oid_export/UzFfBgAAxNGgPHobeGbSjMzT4DCaaH-lDjBQB3Xkqd3tonyXrQ` | `2026-06-19 11:16` | 367 | 1 | #热榜 #github | 6–7 月早期 GitHub 开源 |

### 12 月 17 日新出现的 2 条作品（关键佐证）
1. `wx_oid_export/UzFfBgAAxNyldFAqah_FkszT4DCa15SbgKKiX7DRlid866zyJQ`（`2026-12-17 12:00`，18 播）— 新发布作品《为什么你总觉得朋友比你受欢迎？》。
2. `wx_oid_export/UzFfAgtgekIEAQAAAAAAQs8VvARMsQAAAAstQy6ubaLX4KHWvLEZgBPEr6NMNUglDPKNzNPgMJo9J80vikDYlptBG-i7_Kv-`（`2026-02-15 08:30`，427 播）— **早期旧作品重新浮出水面**（12-16 时因排在第 60 位之后被分页截断，12-17 因总数降至 52 条而被纳入前 3 页）。

## 3. 同步脚本分页、过滤与会话日志核查

- **代码证据（`scripts/browser_dashboard_sync.py` L668–682 `syncWechatChannels`）**：
  - 调用同源接口 `POST /cgi-bin/mmfinderassistant-bin/post/post_list`，固定参数：`pageSize: 20`，`currentPage: 1..3`（**硬上限 60 条**），`onlyMediaType: 0`，`tabType: 0`。
  - `if (pageNo === 1) totalCount = Number(d.totalCount || 0)`；当单页返回 `list.length < 20` 时提前终止循环。
- **日志与状态核查**：`2026-12-17 12:42:32` 同步成功返回 `status="ok"`，完整抓完 3 页共 52 条（与接口第 1 页返回的 `d.totalCount = 52` 完全一致），**不存在登录过期、接口报错或中途截断**。

## 4. 原因分级判定

### 4.1 已确认原因（Confirmed）
1. **视频号后台接口返回的 `d.totalCount` 在 12-16 21:35 至 12-17 12:42 之间真实从 `70` 下降至 `52`**（净减少 18 条；扣除 12-17 新发 1 条，实际从列表消失约 19 条，其中 10 条原本位于 12-16 的前 60 条快照内，另约 9 条原本位于第 61–70 条）。
2. **已排除同步故障、授权失效或分页截断**：12-17 同步抓满全部 52 条（连带把此前被 60 条上限截断的 `2026-02-15` 旧作品也拉回来了），且脚本请求参数未发生任何变化。
3. **现存架构隐患（已确认）**：`syncWechatChannels` 硬编码 `pageNo <= 3`（最多 60 条），一旦未来公开作品超过 60 条，早期作品会再次被静默截断。

### 4.2 可能原因（Probable — 均需负责人核实）
- **账号侧主动隐藏（设为私密/仅自己可见）或删除了早期 GitHub/开源/DeepSeek 主题视频**：10 条消失作品呈现出极强的主题聚集性（全部为 6–7 月与 11 月的 GitHub 开源/DeepSeek 视频，播放量集中在 221–368 且几乎 0 点赞），高度符合账号聚焦「现象背面」科普定位时清理或隐藏离题旧作品的操作。
- 亦不排除视频号平台侧对部分早期低互动/搬运疑似作品做了下架或仅自己可见处理。

### 4.3 未知原因（`unresolved`）
- **具体每一条消失作品在视频号后台的当前真实状态（已删除 vs 设为私密/隐藏 vs 平台下架）**：由于只读快照接口 `tabType: 0` 仅返回公开列表且未记录状态变更原因，当前无法从代码或快照确认，正式标记为 **`unresolved_snapshot_diff`**。

## 5. 数据保护与后续处理建议

1. **双快照完整保留**：严禁以 12-17 的 52 条覆盖或抹除 12-16 的 60 条记录；S1.3 迁移时按 `ingestion_batches` 完整导入两日快照，10 条消失作品在 `content_publications` 中保留历史记录及 12-16 快照，不伪造删除标记。
2. **人工核验**：请负责人确认是否曾将上述 10 条 GitHub/开源旧视频设为私密或删除；若需核实，可在视频号助手后台查看「仅自己可见/回收站」。
3. **S1.3/后续优化**：放宽 `syncWechatChannels` 分页上限（依据 `totalCount` 动态翻页而非硬编码 `pageNo <= 3`），避免超过 60 条后再次静默截断历史作品。
