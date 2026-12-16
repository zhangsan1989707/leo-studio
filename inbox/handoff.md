## 执行单 (HANDOFF)

### 1. 目标
配合 `leo-studio` 2.0（阶段 0–5 已全部落地并通过代码回归）完成三项**严格只读 / 本地重启**收尾操作：
1. 重启 `:4180` 本地工作台并执行四平台「一键同步数据」与每日诊断，使刚修复的 `scripts/browser_dashboard_sync.py` 与阶段 4 新打包的「Growth Intelligence · 14天北极星与爆款率」前端卡片生效（修复视频号 `recommend48h` 错映射、修复抖音 `s.play_count` vs `m.view_count` 口径冲突、将头条号 `toutiao` 正式并入当日快照）。
2. 在抖音创作者中心**只读**核查两条播放异常作品（`7717500841699183922`、`7715619360248778025`）是否存在审核、重复内容或限流提示，脱敏写入 `out/analytics/douyin_anomaly_check.json`。

### 2. 文件变更
- `out/analytics/snapshots/YYYY-MM-DD.json`（由工作台一键同步自动刷新）
- `out/analytics/daily_diagnosis.json` & `out/analytics/daily_diagnosis.md`（由 `daily_growth_audit.py` 自动刷新）
- `out/analytics/douyin_anomaly_check.json`（新建/覆盖，仅记录脱敏状态与提示文案，严禁含 Cookie/Token）

### 3. 终端命令
在 `/Users/USER/project/leo-studio` 目录执行：
```bash
npm run workbench:restart
/opt/homebrew/bin/python3.13 scripts/dashboard_sync.py
/opt/homebrew/bin/python3.13 scripts/daily_growth_audit.py
```

### 4. 浏览器 / 桌面操作
1. 如 `dashboard_sync.py` 返回某平台 `auth_required`，提示用户扫码后再重试（绝不绕过验证）。
2. 通过 `ego-browser` 只读打开 `https://creator.douyin.com/creator-micro/content/manage`，定位以下两条作品（严禁点击编辑/删除/隐藏/置顶等任何写操作）：
   - `7717500841699183922`（标题含「12.3万星神器！让AI自己打开网页替你干活」）
   - `7715619360248778025`（标题含「6.2万星神器！本地免费克隆声音配音」）
3. 记录页面上显示的真实播放量、状态标签、以及是否有「不适宜推荐 / 审核中 / 搬运重复 / 仅粉丝可见」等任何异常提示，按如下 JSON 格式写入 `/Users/USER/project/leo-studio/out/analytics/douyin_anomaly_check.json`：
```json
{
  "checkedAtBjt": "YYYY-MM-DD HH:MM:SS",
  "items": [
    {
      "awemeId": "7717500841699183922",
      "title": "...",
      "uiViews": null,
      "statusTag": "...",
      "warningNotice": null
    }
  ]
}
```
4. 完成后关闭临时 TaskSpace，保留用户原窗口不变。

### 5. 验收标准
- `out/analytics/dashboard_registry.json` 中 `douyin`、`wechat_channels`、`wechat_mp`、`toutiao` 四平台均完成同步（头条已入快照）；视频号最新条目 `recommend48h` 为 `null`。
- `out/analytics/douyin_anomaly_check.json` 生成且为合法 JSON，不含任何凭据或 Cookie。
