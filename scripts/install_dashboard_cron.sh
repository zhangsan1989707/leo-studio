#!/usr/bin/env bash
# 安装或卸载 macOS launchd 定时任务（每天早上 09:00 自动执行多平台只读快照同步）
# 用法：
#   bash scripts/install_dashboard_cron.sh install [小时，默认 9] [分钟，默认 0]
#   bash scripts/install_dashboard_cron.sh uninstall
#   bash scripts/install_dashboard_cron.sh status

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.kepuvideo.dashboard.sync"
PLIST_PATH="${HOME}/Library/LaunchAgents/${LABEL}.plist"
PYTHON_BIN="/opt/homebrew/bin/python3.13"
if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="$(command -v python3)"
fi
LOG_OUT="${ROOT_DIR}/out/analytics/launchd_stdout.log"
LOG_ERR="${ROOT_DIR}/out/analytics/launchd_stderr.log"

ACTION="${1:-status}"
HOUR="${2:-9}"
MINUTE="${3:-0}"

mkdir -p "${ROOT_DIR}/out/analytics" "${HOME}/Library/LaunchAgents"

case "${ACTION}" in
  install)
    cat > "${PLIST_PATH}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>${LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>${PYTHON_BIN}</string>
    <string>${ROOT_DIR}/scripts/dashboard_sync.py</string>
  </array>
  <key>WorkingDirectory</key>
  <string>${ROOT_DIR}</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key>
    <string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:${HOME}/.local/bin</string>
  </dict>
  <key>StartCalendarInterval</key>
  <dict>
    <key>Hour</key>
    <integer>${HOUR}</integer>
    <key>Minute</key>
    <integer>${MINUTE}</integer>
  </dict>
  <key>StandardOutPath</key>
  <string>${LOG_OUT}</string>
  <key>StandardErrorPath</key>
  <string>${LOG_ERR}</string>
</dict>
</plist>
EOF
    launchctl unload "${PLIST_PATH}" >/dev/null 2>&1 || true
    launchctl load "${PLIST_PATH}"
    echo "✅ 已安装并启动 macOS launchd 每日定时快照（每天 $(printf '%02d:%02d' "${HOUR}" "${MINUTE}") 自动运行）"
    echo "   Plist: ${PLIST_PATH}"
    echo "   日志:  ${ROOT_DIR}/out/analytics/sync.log"
    ;;
  uninstall)
    launchctl unload "${PLIST_PATH}" >/dev/null 2>&1 || true
    rm -f "${PLIST_PATH}"
    echo "🛑 已卸载 ${LABEL}"
    ;;
  status)
    if [[ -f "${PLIST_PATH}" ]]; then
      echo "📄 Plist 已存在: ${PLIST_PATH}"
      launchctl list | grep "${LABEL}" || echo "⚠️ 未加载到 launchctl"
    else
      echo "ℹ️ 尚未安装 launchd 任务。运行以下命令安装（默认每天 09:00）："
      echo "   bash scripts/install_dashboard_cron.sh install"
    fi
    ;;
  *)
    echo "用法: bash scripts/install_dashboard_cron.sh [install|uninstall|status] [hour] [minute]"
    exit 1
    ;;
esac
