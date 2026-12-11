#!/usr/bin/env bash
# ============================================================
# chaoxing-fanya Linux / macOS 部署脚本
# 用法:
#   ./deploy.sh              部署并启动服务（前台运行，Ctrl+C 停止）
#   ./deploy.sh --build      强制重新构建前端后再启动
#   ./deploy.sh --skip-deps  跳过依赖安装，直接启动
#   ./deploy.sh --port 8080  换端口启动（macOS 的 5000 常被 AirPlay 接收器占用）
# ============================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

FORCE_BUILD=""
SKIP_DEPS=""
PORT_ARG=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --build) FORCE_BUILD=1; shift ;;
    --skip-deps) SKIP_DEPS=1; shift ;;
    --port)
      [[ $# -ge 2 ]] || { echo "[错误] --port 需要一个端口号"; exit 1; }
      PORT_ARG="$2"; shift 2 ;;
    --port=*) PORT_ARG="${1#--port=}"; shift ;;
    *) echo "[错误] 未知参数: $1"; exit 1 ;;
  esac
done

# 端口合法性由 app.py 校验（非法值会打印中文错误并退出），脚本不重复判断
if [[ -n "$PORT_ARG" ]]; then
  export CHAOXING_PORT="$PORT_ARG"
fi
# 与 app.py 的解析顺序保持一致，仅用于下面几行的提示输出
SERVE_PORT="${CHAOXING_PORT:-${PORT:-5000}}"

# ---------- 1. 定位 Python >= 3.13（优先复用项目 .venv） ----------
check_py() { "$1" -c 'import sys; exit(0 if sys.version_info >= (3,13) else 1)' 2>/dev/null; }
PY=""
if [[ -x ".venv/bin/python" ]] && check_py ".venv/bin/python"; then
  PY=".venv/bin/python"
elif [[ -x ".venv/Scripts/python.exe" ]] && check_py ".venv/Scripts/python.exe"; then
  PY=".venv/Scripts/python.exe"
else
  for candidate in python3.13 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 && check_py "$candidate"; then
      PY="$candidate"
      break
    fi
  done
  if [[ -z "$PY" ]] && command -v py >/dev/null 2>&1 && py -3 -c 'import sys; exit(0 if sys.version_info >= (3,13) else 1)' 2>/dev/null; then
    PY="py -3"
  fi
fi
if [[ -z "$PY" ]]; then
  echo "[错误] 未找到 Python 3.13+。"
  if [[ "$(uname)" == "Darwin" ]]; then
    echo "       macOS 安装: brew install python@3.13"
  else
    echo "       Linux 安装示例: sudo apt install python3.13 python3.13-venv"
  fi
  exit 1
fi
echo "[1/4] 使用 Python: $($PY -c 'import sys; print(sys.executable)')"

# ---------- 2. 虚拟环境与依赖（Windows 布局为 Scripts/，Unix 为 bin/） ----------
VENV_PY=".venv/bin/python"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*) VENV_PY=".venv/Scripts/python.exe" ;;
esac
if [[ "$PY" == .venv/* ]]; then
  echo "[2/4] 复用已有虚拟环境 .venv"
else
  if [[ -x "$VENV_PY" ]]; then
    if check_py "$VENV_PY"; then
      PY="$VENV_PY"
      echo "[2/4] 复用已有虚拟环境 .venv"
    else
      echo "[错误] .venv 里的 Python 版本低于 3.13，请删除 .venv 目录后重跑脚本"
      exit 1
    fi
  else
    echo "[2/4] 创建虚拟环境 .venv ..."
    "$PY" -m venv .venv
    PY="$VENV_PY"
  fi
fi
if [[ -z "$SKIP_DEPS" ]]; then
  echo "[2/4] 安装后端依赖 ..."
  "$PY" -m pip install --upgrade pip -q
  "$PY" -m pip install -r requirements.txt -q
else
  echo "[2/4] 跳过依赖安装"
fi

# ---------- 3. 前端构建 ----------
if [[ -f "web/dist/index.html" && -z "$FORCE_BUILD" ]]; then
  echo "[3/4] 使用已有前端产物 web/dist（加 --build 可强制重建）"
else
  if ! command -v npm >/dev/null 2>&1; then
    if [[ -f "web/dist/index.html" ]]; then
      echo "[警告] 未找到 npm，但 web/dist 已存在，继续使用旧产物"
    else
      echo "[错误] 未找到 npm 且 web/dist 不存在，无法提供前端页面"
      echo "       请先安装 Node.js: https://nodejs.org/"
      exit 1
    fi
  else
    echo "[3/4] 构建前端 ..."
    ( cd web
      if [[ ! -d node_modules ]]; then
        npm ci || npm install
      fi
      npm run build
    )
  fi
fi

# ---------- 4. 启动服务 ----------
echo "[4/4] 启动服务: http://localhost:${SERVE_PORT} （Ctrl+C 停止）"
echo "       后台运行: CHAOXING_PORT=${SERVE_PORT} nohup $PY app.py > server.log 2>&1 &"
exec "$PY" app.py
