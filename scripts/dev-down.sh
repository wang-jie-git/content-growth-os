#!/usr/bin/env bash
# 停止应用进程（默认保留数据库容器，用 STOP_DB=1 一并停止）
set -uo pipefail
API_PORT="${API_PORT:-8010}"
WEB_PORT="${WEB_PORT:-3081}"

printf '\033[36m==>\033[0m 停止应用进程\n'
pkill -f "uvicorn app.main:app --host 127.0.0.1 --port $API_PORT" >/dev/null 2>&1 \
  && printf '\033[32m  ✓\033[0m API 已停止\n' || printf '  API 未在运行\n'
# vite 的实际命令行是 .../vite/bin/vite.js（端口来自 vite 配置，不在参数里），
# 按 "--port" 匹配抓不到它；改为按端口占用者定位后再杀。
WEB_PIDS="$(lsof -ti :"$WEB_PORT" -sTCP:LISTEN 2>/dev/null || true)"
if [[ -n "$WEB_PIDS" ]]; then
  # 同时结束 pnpm 父进程，避免它把 vite 重新拉起
  pkill -f "pnpm dev" >/dev/null 2>&1 || true
  echo "$WEB_PIDS" | xargs kill >/dev/null 2>&1 || true
  sleep 1
  printf '\033[32m  ✓\033[0m 前端已停止\n'
else
  printf '  前端未在运行\n'
fi

if [[ "${STOP_DB:-0}" == "1" ]]; then
  docker stop cgos-db cgos-redis >/dev/null 2>&1 && printf '\033[32m  ✓\033[0m 数据库容器已停止（数据保留）\n'
fi
