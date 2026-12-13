# Codex 磁盘写入检查清单

适合在这几种情况下跑一遍。

电脑突然变卡。

Codex 长期开着不关。

刚升级 Codex。

发现 SSD 写入量异常。

## 1. 先确认版本

macOS / Linux / Windows 终端都可以先试。

```bash
codex --version
```

如果是 npm 安装。

```bash
npm list -g @openai/codex --depth=0
npm update -g @openai/codex
```

建议尽量更新到包含日志修复的新版本，再观察写入情况。

## 2. 找到本地日志目录

macOS 常见位置。

```bash
du -sh ~/.codex 2>/dev/null
du -sh ~/.codex/* 2>/dev/null | sort -h
```

Linux 常见位置。

```bash
du -sh ~/.config/codex 2>/dev/null
du -sh ~/.config/codex/* 2>/dev/null | sort -h
```

重点看这些文件。

```text
logs_2.sqlite
logs_2.sqlite-wal
logs_2.sqlite-shm
state_5.sqlite
state_5.sqlite-wal
codex-tui.log
sessions/
archived_sessions/
```

Windows 可以在用户目录下搜索这些关键词。

```text
logs_2.sqlite
codex-tui.log
state_5.sqlite
```

## 3. 看是否有异常大文件

macOS / Linux。

```bash
find ~/.codex ~/.config/codex -type f -size +500M -print 2>/dev/null
```

如果看到了几十 GB 的 codex-tui.log，先退出 Codex，再处理。

不要在 Codex 还运行时乱删。

## 4. 看谁在写磁盘

macOS 可以先打开活动监视器，切到磁盘页，按写入字节排序。

Linux 可以用。

```bash
iotop -oPa
pidstat -d 1 10
lsof | grep -i codex | head
```

Windows 可以用资源监视器或 Process Monitor，筛选 Codex.exe、codex.exe、SQLite、WAL。

## 5. 临时止损顺序

按这个顺序来，别上来就删。

```text
退出所有 Codex 窗口和终端会话
确认没有 codex 进程残留
备份当前项目和重要 session
移动异常大的日志文件到临时目录
重新打开 Codex
观察 10 到 30 分钟
确认无异常后再删除临时备份
```

macOS / Linux 查看进程。

```bash
ps aux | grep -i codex
```

如果只是 codex-tui.log 异常巨大，关闭 Codex 后可以先移动。

```bash
mkdir -p ~/codex-log-backup
mv ~/.codex/log/codex-tui.log ~/codex-log-backup/codex-tui.log.$(date +%Y%m%d-%H%M%S) 2>/dev/null
```

## 6. 团队使用建议

团队统一写进 onboarding。

```text
固定 Codex 最低版本
规定日志目录检查频率
长时间不用就退出
大项目跑完后检查本地日志大小
不要把日志原文直接贴到公开 issue
日志里可能有账号、路径、项目名等敏感信息
```

## 7. 最后提醒

这份清单不是让你每天焦虑。

它更像一次体检。

看一眼，确认没事，然后继续用。
