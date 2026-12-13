#!/bin/zsh
# ego-lite X daily scan via agy (no mouse). Installed by hang 2026-12-13.
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
cd "$HOME/project/kepu-video" || exit 1
mkdir -p "$HOME/project/kepu-video/public/x-scan"
echo "=== $(date '+%Y-%m-%d %H:%M:%S') ego X scan start ===" >> "$HOME/project/kepu-video/public/x-scan/ego-scan.log"
"$HOME/.local/bin/agy" -p "读取 ~/project/kepu-video/public/x-scan/ego-test-prompt-2026-12-13.md 并严格按其中规则执行今天的 X 只读扫描，结果写入 ~/project/kepu-video/public/x-scan/$(date +%Y-%m-%d).md，写完读回确认并报告条数。只读，不点赞不转发不回复不关注不私信；ego-browser 不可用或 X 未登录就停下报告，不要改用其他浏览器。" --dangerously-skip-permissions --print-timeout 30m >> "$HOME/project/kepu-video/public/x-scan/ego-scan.log" 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S') ego X scan done exit=$? ===" >> "$HOME/project/kepu-video/public/x-scan/ego-scan.log"
