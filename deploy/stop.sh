#!/usr/bin/env bash
# ============================================================
# chaoxing-fanya 服务终止脚本（Linux / macOS / Git Bash）
# 用法:
#   ./stop.sh            终止本项目占用 5000 端口的服务进程
#   ./stop.sh 8080       终止占用指定端口的服务进程
#   ./stop.sh --force    跳过命令行校验，按端口直接终止（慎用）
# 只终止命令行中含 app.py 的进程，避免误杀其他程序。
# ============================================================
set -euo pipefail
PORT="5000"
FORCE=""
for arg in "$@"; do
  case "$arg" in
    --force) FORCE=1 ;;
    *) PORT="$arg" ;;
  esac
done

# ---------- 按端口收集 PID（lsof / ss / netstat 三级回退） ----------
PIDS=""
if command -v lsof >/dev/null 2>&1; then
  PIDS="$(lsof -ti tcp:"$PORT" -sTCP:LISTEN 2>/dev/null || true)"
fi
if [[ -z "$PIDS" ]] && command -v ss >/dev/null 2>&1; then
  PIDS="$(ss -ltnp "sport = :$PORT" 2>/dev/null | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u || true)"
fi
if [[ -z "$PIDS" ]] && command -v netstat >/dev/null 2>&1; then
  PIDS="$(netstat -ano 2>/dev/null | grep ":$PORT" | grep -i LISTENING | awk '{print $NF}' | sort -u || true)"
fi
if [[ -z "$PIDS" ]]; then
  echo "端口 $PORT 上没有监听中的服务，无需终止。"
  exit 0
fi

# ---------- 逐个校验命令行并终止 ----------
EXIT=0
for pid in $PIDS; do
  CMDLINE=""
  if command -v ps >/dev/null 2>&1 && ps -p "$pid" -o command= >/dev/null 2>&1; then
    CMDLINE="$(ps -p "$pid" -o command= 2>/dev/null || true)"
  elif command -v wmic >/dev/null 2>&1; then
    CMDLINE="$(wmic process where "ProcessId=$pid" get CommandLine /value 2>/dev/null | grep '^CommandLine=' | cut -d= -f2- || true)"
  elif command -v powershell >/dev/null 2>&1; then
    CMDLINE="$(powershell -NoProfile -Command "(Get-CimInstance Win32_Process -Filter 'ProcessId=$pid').CommandLine" 2>/dev/null || true)"
  fi

  if [[ -n "$CMDLINE" && "$CMDLINE" != *"app.py"* && -z "$FORCE" ]]; then
    echo "[跳过] PID $pid 的命令行不含 app.py，疑似其他程序: $CMDLINE"
    echo "       确认无误后可用 --force 强制终止。"
    EXIT=1
    continue
  fi

  if kill "$pid" 2>/dev/null; then
    echo "[已终止] PID $pid ($CMDLINE)"
    sleep 1
    kill -9 "$pid" 2>/dev/null || true
  elif command -v taskkill >/dev/null 2>&1; then
    taskkill //PID "$pid" //F >/dev/null 2>&1 && echo "[已终止] PID $pid ($CMDLINE)" || { echo "[失败] PID $pid"; EXIT=1; }
  else
    echo "[失败] PID $pid 无法终止"
    EXIT=1
  fi
done
exit $EXIT
