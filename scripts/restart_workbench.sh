#!/usr/bin/env bash
# AI风向标 · 创作工作台 一键重启脚本
# 用法:
#   bash scripts/restart_workbench.sh              # 快速重启工作台
#   bash scripts/restart_workbench.sh --build      # 先重新构建前端再重启
#   bash scripts/restart_workbench.sh --open       # 重启后自动在浏览器打开
#   bash scripts/restart_workbench.sh --force      # 强制释放被占用的工作台端口后重启
#   bash scripts/restart_workbench.sh -b -o        # 组合参数：构建 + 重启 + 打开浏览器

set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${WORKBENCH_PORT:-${PORT:-4180}}"
DO_BUILD=0
DO_OPEN=0
FORCE_KILL=0

print_help() {
  cat <<EOF
AI风向标 · 创作工作台 一键重启脚本

用法:
  scripts/restart_workbench.sh [选项]

选项:
  -b, --build        重启前先重新构建前端资源
  -o, --open         重启就绪后自动在浏览器打开工作台
  -f, --force        若端口仍被未知进程占用，强制结束并释放端口
  -p, --port <端口>  指定端口（默认 4180，也可用 WORKBENCH_PORT 环境变量）
  -h, --help         显示帮助信息
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    -b|--build) DO_BUILD=1; shift ;;
    -o|--open)  DO_OPEN=1; shift ;;
    -f|--force) FORCE_KILL=1; shift ;;
    -p|--port)
      PORT="${2:-}"
      [[ -n "$PORT" ]] || { echo "❌ --port 需要指定端口号"; exit 2; }
      shift 2
      ;;
    -h|--help)  print_help; exit 0 ;;
    *)
      echo "❌ 未知参数: $1"
      print_help
      exit 2
      ;;
  esac
done

export WORKBENCH_PORT="$PORT"
URL="http://127.0.0.1:$PORT"

echo "🔄 正在重启 AI风向标工作台 (端口 $PORT)..."

# 1. 可选：重新构建前端
if [[ "$DO_BUILD" == "1" ]]; then
  bash "$ROOT/scripts/workbench.sh" build
fi

# 2. 先尝试通过标准脚本优雅停止
if ! bash "$ROOT/scripts/workbench.sh" stop; then
  REMAINING="$(lsof -ti tcp:"$PORT" -sTCP:LISTEN 2>/dev/null || true)"
  if [[ -n "$REMAINING" ]]; then
    if [[ "$FORCE_KILL" == "1" ]]; then
      echo "⚡ 正在强制释放端口 $PORT (PID: $(echo "$REMAINING" | tr '\n' ' '))..."
      for p in $REMAINING; do
        kill -TERM "$p" 2>/dev/null || true
      done
      sleep 1
      STILL="$(lsof -ti tcp:"$PORT" -sTCP:LISTEN 2>/dev/null || true)"
      for p in $STILL; do
        kill -KILL "$p" 2>/dev/null || true
      done
      sleep 0.5
    else
      echo "💡 若确认端口 $PORT 上的是旧工作台进程，可加 --force 强制释放："
      echo "   bash scripts/restart_workbench.sh --force"
      exit 1
    fi
  fi
fi

# 3. 后台启动工作台（setsid 脱离终端，关闭窗口不掉线）
bash "$ROOT/scripts/workbench.sh" start

# 4. 可选：在浏览器中打开
if [[ "$DO_OPEN" == "1" ]]; then
  open "$URL"
  echo "🌐 已在浏览器打开 $URL"
fi
