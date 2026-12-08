#!/usr/bin/env bash
# AI风向标 · 创作工作台 启停脚本
# 用法: scripts/workbench.sh {start|stop|restart|status|logs}
# 环境变量: WORKBENCH_PORT（默认 4180）

set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="$ROOT/workbench/.run"
PID_FILE="$RUN_DIR/workbench.pid"
LOG_FILE="$RUN_DIR/workbench.log"
PORT="${WORKBENCH_PORT:-${PORT:-4180}}"
URL="http://127.0.0.1:$PORT"

is_alive() { [[ -n "${1:-}" ]] && kill -0 "$1" 2>/dev/null; }
read_pid() { [[ -f "$PID_FILE" ]] && cat "$PID_FILE" || true; }
port_pids() { lsof -ti tcp:"$PORT" -sTCP:LISTEN 2>/dev/null || true; }

do_start() {
  local pid; pid="$(read_pid)"
  if is_alive "$pid"; then
    echo "ℹ️  工作台已在运行 (PID=$pid) → $URL"; return 0
  fi
  rm -f "$PID_FILE"
  if [[ -n "$(port_pids)" ]]; then
    echo "❌ 端口 $PORT 已被其他进程占用 (PID: $(port_pids | tr '\n' ' '))"
    echo "   可换端口: WORKBENCH_PORT=4180 scripts/workbench.sh start"; return 1
  fi
  command -v node >/dev/null || { echo "❌ 未找到 node"; return 1; }
  command -v python3 >/dev/null || { echo "❌ 未找到 python3"; return 1; }
  [[ -d "$ROOT/node_modules/esbuild" ]] || { echo "❌ 缺少依赖，请先执行 npm install"; return 1; }

  mkdir -p "$RUN_DIR"
  cd "$ROOT" || return 1
  # 用 setsid 脱离当前终端会话，关闭终端或调用方退出时服务不会被连带杀掉
  WORKBENCH_PORT="$PORT" nohup perl -MPOSIX -e 'POSIX::setsid(); exec @ARGV' \
    node workbench/start.mjs >"$LOG_FILE" 2>&1 </dev/null &
  echo $! >"$PID_FILE"
  pid=$!

  # 等待服务就绪（最多 15 秒）
  for _ in $(seq 1 30); do
    if ! is_alive "$pid"; then
      echo "❌ 启动失败，日志如下："; tail -n 20 "$LOG_FILE"; rm -f "$PID_FILE"; return 1
    fi
    if curl -fs -o /dev/null "$URL" 2>/dev/null; then
      echo "✅ 工作台已启动 (PID=$pid) → $URL"
      echo "   日志: workbench/.run/workbench.log"; return 0
    fi
    sleep 0.5
  done
  echo "⚠️  进程在运行但 15 秒内未响应，请查看日志: scripts/workbench.sh logs"
}

do_stop() {
  local pid; pid="$(read_pid)"
  if is_alive "$pid"; then
    kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
    for _ in $(seq 1 20); do is_alive "$pid" || break; sleep 0.25; done
    is_alive "$pid" && (kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null)
  fi
  rm -f "$PID_FILE"

  # 兜底：清理仍占用端口且属于本工作台的 python 后端，避免孤儿进程
  local p cmd
  for p in $(port_pids); do
    cmd="$(ps -o command= -p "$p" 2>/dev/null || true)"
    if [[ "$cmd" == *workbench/server.py* ]]; then
      kill -TERM "$p" 2>/dev/null; sleep 0.5; is_alive "$p" && kill -KILL "$p" 2>/dev/null
    fi
  done

  if [[ -n "$(port_pids)" ]]; then
    echo "⚠️  端口 $PORT 仍被占用（非本工作台进程，未处理）"; return 1
  fi
  echo "🛑 工作台已停止"
}

do_status() {
  local pid; pid="$(read_pid)"
  if is_alive "$pid"; then
    echo "🟢 运行中 (PID=$pid) → $URL"
  elif [[ -n "$(port_pids)" ]]; then
    echo "🟡 端口 $PORT 被占用，但不是由本脚本启动 (PID: $(port_pids | tr '\n' ' '))"
  else
    echo "⚪ 未运行"
  fi
}

case "${1:-}" in
  start)   do_start ;;
  stop)    do_stop ;;
  restart) do_stop; do_start ;;
  status)  do_status ;;
  logs)    [[ -f "$LOG_FILE" ]] && tail -n 100 -f "$LOG_FILE" || echo "暂无日志" ;;
  *) echo "用法: $0 {start|stop|restart|status|logs}"; exit 2 ;;
esac
