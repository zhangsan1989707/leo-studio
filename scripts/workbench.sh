#!/usr/bin/env bash
# AI风向标 · 创作工作台 管理脚本
# 用法: scripts/workbench.sh {start|stop|restart|status|logs|build|test|open|help}
# 环境变量: WORKBENCH_PORT（默认 4180）

set -u

export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="$ROOT/workbench/.run"
PID_FILE="$RUN_DIR/workbench.pid"
LOG_FILE="$RUN_DIR/workbench.log"
PORT="${WORKBENCH_PORT:-${PORT:-4180}}"
URL="http://127.0.0.1:$PORT"

is_alive() { [[ -n "${1:-}" ]] && kill -0 "$1" 2>/dev/null; }
read_pid() { [[ -f "$PID_FILE" ]] && tr -d '[:space:]' <"$PID_FILE" || true; }
port_pids() { lsof -ti tcp:"$PORT" -sTCP:LISTEN 2>/dev/null || true; }
pid_cmd() { ps -o command= -p "$1" 2>/dev/null || true; }
pid_ppid() { ps -o ppid= -p "$1" 2>/dev/null | tr -d '[:space:]' || true; }
pid_etime() { ps -o etime= -p "$1" 2>/dev/null | tr -d '[:space:]' || true; }

is_workbench_cmd() {
  local cmd="${1:-}"
  [[ "$cmd" == *workbench/server.py* || "$cmd" == *workbench/start.mjs* || "$cmd" == *workbench.server* ]]
}

is_workbench_pid() {
  local p="${1:-}"
  [[ -n "$p" ]] || return 1
  local cmd; cmd="$(pid_cmd "$p")"
  if is_workbench_cmd "$cmd"; then
    return 0
  fi
  # 兼容在 workbench/ 目录下直接启动 `python3 server.py` 或 `node start.mjs`
  if [[ "$cmd" == *server.py* || "$cmd" == *start.mjs* ]]; then
    local cwd; cwd="$(lsof -a -p "$p" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p' | head -n 1)"
    if [[ -z "$cwd" || "$cwd" == "$ROOT"* ]]; then
      return 0
    fi
  fi
  return 1
}

pick_python() {
  if command -v python3.13 >/dev/null 2>&1; then
    command -v python3.13
  elif command -v python3 >/dev/null 2>&1; then
    command -v python3
  else
    return 1
  fi
}

terminate_pid() {
  local target="$1"
  local use_pgid="${2:-0}"
  is_alive "$target" || return 0
  if [[ "$use_pgid" == "1" ]]; then
    kill -TERM -- "-$target" 2>/dev/null || kill -TERM "$target" 2>/dev/null || true
  else
    kill -TERM "$target" 2>/dev/null || true
  fi
  for _ in $(seq 1 20); do
    is_alive "$target" || return 0
    sleep 0.25
  done
  if [[ "$use_pgid" == "1" ]]; then
    kill -KILL -- "-$target" 2>/dev/null || kill -KILL "$target" 2>/dev/null || true
  else
    kill -KILL "$target" 2>/dev/null || true
  fi
}

http_healthy() {
  curl -fsS --max-time 2 -o /dev/null "$URL" 2>/dev/null
}

do_start() {
  local pid; pid="$(read_pid)"
  if is_alive "$pid"; then
    echo "ℹ️  工作台已在运行 (PID=$pid) → $URL"
    return 0
  fi
  rm -f "$PID_FILE"

  local occupied; occupied="$(port_pids)"
  if [[ -n "$occupied" ]]; then
    local p is_wb=0
    for p in $occupied; do
      if is_workbench_pid "$p"; then is_wb=1; fi
    done
    if [[ "$is_wb" == "1" ]]; then
      echo "⚠️  端口 $PORT 已被非本脚本启动的工作台进程占用 (PID: $(echo "$occupied" | tr '\n' ' '))"
      echo "   可直接执行重启接管: scripts/workbench.sh restart"
    else
      echo "❌ 端口 $PORT 已被其他进程占用 (PID: $(echo "$occupied" | tr '\n' ' '))"
      echo "   可换端口启动: WORKBENCH_PORT=4181 scripts/workbench.sh start"
    fi
    return 1
  fi

  command -v node >/dev/null 2>&1 || { echo "❌ 未找到 node"; return 1; }
  pick_python >/dev/null 2>&1 || { echo "❌ 未找到 python3"; return 1; }
  [[ -d "$ROOT/node_modules/esbuild" ]] || { echo "❌ 缺少依赖，请先执行 npm install"; return 1; }

  mkdir -p "$RUN_DIR"
  cd "$ROOT" || return 1

  # 用 setsid 脱离当前终端会话，关闭终端或调用方退出时服务不会被连带杀掉
  WORKBENCH_PORT="$PORT" nohup perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV' \
    node workbench/start.mjs >"$LOG_FILE" 2>&1 </dev/null &
  pid=$!
  echo "$pid" >"$PID_FILE"

  # 等待服务就绪（最多 15 秒）
  for _ in $(seq 1 30); do
    if ! is_alive "$pid"; then
      echo "❌ 启动失败，最近日志如下："
      tail -n 25 "$LOG_FILE" 2>/dev/null || true
      rm -f "$PID_FILE"
      return 1
    fi
    if http_healthy; then
      echo "✅ 工作台已启动 (PID=$pid) → $URL"
      echo "   日志: $LOG_FILE"
      return 0
    fi
    sleep 0.5
  done

  echo "⚠️  进程在运行 (PID=$pid) 但 15 秒内未响应，请查看日志: scripts/workbench.sh logs"
  return 1
}

do_stop() {
  local pid; pid="$(read_pid)"
  local stopped_any=0

  if is_alive "$pid"; then
    terminate_pid "$pid" 1
    stopped_any=1
  fi
  rm -f "$PID_FILE"

  # 兜底：清理占用端口且属于本工作台的进程（包括外部 npm run workbench 或直接启动的 start.mjs / server.py）
  local p ppid
  for p in $(port_pids); do
    if is_workbench_pid "$p"; then
      ppid="$(pid_ppid "$p")"
      if [[ -n "$ppid" ]] && is_alive "$ppid" && is_workbench_pid "$ppid"; then
        terminate_pid "$ppid" 0
      fi
      terminate_pid "$p" 0
      stopped_any=1
    fi
  done

  local remaining; remaining="$(port_pids)"
  if [[ -n "$remaining" ]]; then
    echo "⚠️  端口 $PORT 仍被非本工作台进程占用 (PID: $(echo "$remaining" | tr '\n' ' '))，未强制关闭"
    return 1
  fi

  if [[ "$stopped_any" == "1" ]]; then
    echo "🛑 工作台已停止"
  else
    echo "ℹ️  工作台当前未运行"
  fi
  return 0
}

do_restart() {
  do_stop || return 1
  do_start
}

do_status() {
  local pid; pid="$(read_pid)"
  local occupied; occupied="$(port_pids)"
  local health="未响应"
  if http_healthy; then
    health="健康 (HTTP 200)"
  fi

  if is_alive "$pid"; then
    local etime; etime="$(pid_etime "$pid")"
    echo "🟢 运行中（本脚本托管）"
    echo "   PID:    $pid"
    [[ -n "$etime" ]] && echo "   运行时: $etime"
    echo "   地址:   $URL"
    echo "   健康:   $health"
    echo "   日志:   $LOG_FILE"
    return 0
  fi

  if [[ -n "$occupied" ]]; then
    local p is_wb=0
    for p in $occupied; do
      if is_workbench_pid "$p"; then is_wb=1; fi
    done
    if [[ "$is_wb" == "1" ]]; then
      echo "🟡 运行中（非本脚本启动，可执行 restart 接管）"
    else
      echo "🟠 端口 $PORT 被其他程序占用"
    fi
    echo "   PID:    $(echo "$occupied" | tr '\n' ' ')"
    echo "   地址:   $URL"
    echo "   健康:   $health"
    return 0
  fi

  echo "⚪ 未运行 (端口 $PORT 空闲)"
  return 0
}

do_logs() {
  local lines="${1:-100}"
  if [[ -f "$LOG_FILE" ]]; then
    tail -n "$lines" -f "$LOG_FILE"
  else
    echo "暂无日志文件: $LOG_FILE"
    return 1
  fi
}

do_build() {
  command -v node >/dev/null 2>&1 || { echo "❌ 未找到 node"; return 1; }
  cd "$ROOT" || return 1
  echo "🔨 正在构建工作台前端..."
  node workbench/start.mjs --build-only
}

do_test() {
  local py; py="$(pick_python)" || { echo "❌ 未找到 python3"; return 1; }
  cd "$ROOT" || return 1
  echo "🧪 正在运行工作台冒烟测试 ($py)..."
  "$py" workbench/test_smoke.py
}

do_open() {
  if ! http_healthy; then
    echo "⚠️  工作台似乎未在 $URL 运行，请先执行: scripts/workbench.sh start"
    return 1
  fi
  open "$URL"
  echo "🌐 已在浏览器打开 $URL"
}

print_usage() {
  cat <<EOF
AI风向标 · 创作工作台 管理脚本

用法:
  scripts/workbench.sh <命令> [参数]

命令:
  start         后台启动工作台（默认端口 $PORT）
  stop          停止工作台（同时清理未托管的工作台进程）
  restart       重启工作台
  status        查看运行状态、PID、端口及健康检查
  logs [行数]   实时查看日志（默认最近 100 行）
  build         仅构建前端资源
  test          运行工作台冒烟测试
  open          在浏览器中打开工作台
  help          显示本帮助信息

环境变量:
  WORKBENCH_PORT  自定义端口（默认 4180），例如: WORKBENCH_PORT=4181 scripts/workbench.sh start
EOF
}

interactive_menu() {
  echo "=============================="
  echo " AI风向标 · 创作工作台 管理菜单"
  echo "=============================="
  do_status || true
  echo ""
  echo "1) 启动 (start)"
  echo "2) 停止 (stop)"
  echo "3) 重启 (restart)"
  echo "4) 状态 (status)"
  echo "5) 查看日志 (logs)"
  echo "6) 构建前端 (build)"
  echo "7) 冒烟测试 (test)"
  echo "8) 浏览器打开 (open)"
  echo "0) 退出"
  echo ""
  read -r -p "请选择操作 [0-8]: " choice
  case "$choice" in
    1) do_start ;;
    2) do_stop ;;
    3) do_restart ;;
    4) do_status ;;
    5) do_logs ;;
    6) do_build ;;
    7) do_test ;;
    8) do_open ;;
    0|"") echo "已退出" ;;
    *) echo "无效选项: $choice"; return 2 ;;
  esac
}

case "${1:-}" in
  start)       do_start ;;
  stop)        do_stop ;;
  restart)     do_restart ;;
  status)      do_status ;;
  logs)        do_logs "${2:-100}" ;;
  build)       do_build ;;
  test)        do_test ;;
  open)        do_open ;;
  help|-h|--help) print_usage ;;
  "")
    if [[ -t 0 ]]; then
      interactive_menu
    else
      print_usage
    fi
    ;;
  *)
    echo "❌ 未知命令: $1"
    echo ""
    print_usage
    exit 2
    ;;
esac
