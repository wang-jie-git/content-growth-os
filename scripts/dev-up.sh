#!/usr/bin/env bash
# 一条命令把开发环境拉起来，并且能自愈（Phase 9 运维）
#
# 为什么需要它：Docker 会被手动退出（省电、或不想它常驻），表现为页面报
#   「连接失败：无法连接到 127.0.0.1:15532」
# 只重启数据库还不够 —— 已运行的 API 连接池会一直指向失效连接，必须重启 API。
# 这不是崩溃，是预期的人工操作；脚本把「重新拉起」变成一条命令。
# 这个脚本把「诊断 → 修复 → 验证」拼成一步，失败时说清是哪一环。
#
# 用法：
#   make dev-up          # 拉起 db + api + web
#   scripts/dev-up.sh --no-web
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API_DIR="$ROOT/apps/api"
WEB_DIR="$ROOT/apps/web"
API_PORT="${API_PORT:-8010}"
WEB_PORT="${WEB_PORT:-3081}"
START_WEB=1
[[ "${1:-}" == "--no-web" ]] && START_WEB=0

say() { printf '\033[36m==>\033[0m %s\n' "$*"; }
ok()  { printf '\033[32m  ✓\033[0m %s\n' "$*"; }
bad() { printf '\033[31m  ✗\033[0m %s\n' "$*" >&2; }

fail() {
  bad "$1"
  [[ -n "${2:-}" ]] && printf '    %s\n' "$2" >&2
  exit 1
}

# ---------------------------------------------------------------- Docker
say "检查 Docker"
if ! docker info >/dev/null 2>&1; then
  say "  Docker 未运行，尝试启动 Docker Desktop"
  open -a Docker >/dev/null 2>&1 || fail "无法启动 Docker Desktop" "请手动打开 Docker，然后重试"
  for _ in $(seq 1 60); do
    docker info >/dev/null 2>&1 && break
    sleep 2
  done
  docker info >/dev/null 2>&1 || fail "Docker 在 2 分钟内没有就绪" "打开 Docker Desktop 看是否有报错"
fi
ok "Docker 运行中"

# ---------------------------------------------------------------- 数据库容器
say "启动数据库容器"
docker start cgos-db cgos-redis >/dev/null 2>&1 || true
for _ in $(seq 1 30); do
  docker exec cgos-db pg_isready -U cgos >/dev/null 2>&1 && break
  sleep 1
done
docker exec cgos-db pg_isready -U cgos >/dev/null 2>&1 \
  || fail "PostgreSQL 未就绪" "查看：docker logs cgos-db --tail 30"
ok "PostgreSQL 就绪（端口 15532）"

# ---------------------------------------------------------------- 迁移
say "应用数据库迁移"
(cd "$API_DIR" && uv run alembic upgrade head >/tmp/cgos-migrate.log 2>&1) \
  || fail "迁移失败" "查看 /tmp/cgos-migrate.log"
ok "迁移已是最新"

# ---------------------------------------------------------------- API
say "启动 API"
if lsof -ti :"$API_PORT" >/dev/null 2>&1; then
  # 重启而不是复用：数据库重启后，旧进程的连接池会一直报连接失败
  say "  端口 $API_PORT 已被占用，重启以重建连接池"
  pkill -f "uvicorn app.main:app --host 127.0.0.1 --port ${API_PORT}" >/dev/null 2>&1 || true
  for _ in $(seq 1 20); do
    lsof -ti :"$API_PORT" >/dev/null 2>&1 || break
    sleep 1
  done
fi
(cd "$API_DIR" && exec nohup uv run uvicorn app.main:app --host 127.0.0.1 --port "$API_PORT" \
  >/tmp/cgos-api.log 2>&1) </dev/null >/dev/null 2>&1 &
disown 2>/dev/null || true
for _ in $(seq 1 30); do
  curl -sf "http://127.0.0.1:$API_PORT/healthz" >/dev/null 2>&1 && break
  sleep 1
done
HEALTH="$(curl -s "http://127.0.0.1:$API_PORT/healthz" 2>/dev/null || true)"
[[ -n "$HEALTH" ]] || fail "API 未响应" "查看 /tmp/cgos-api.log"
[[ "$HEALTH" == *'"db":"ok"'* ]] || fail "API 起来了但数据库不可用" "$HEALTH"
ok "API 正常（http://127.0.0.1:${API_PORT}）"
ok "数据库连通"

# ---------------------------------------------------------------- Web
if [[ "$START_WEB" == "1" ]]; then
  say "启动前端"
  if lsof -ti :"$WEB_PORT" >/dev/null 2>&1; then
    ok "前端已在运行（http://127.0.0.1:$WEB_PORT）"
  else
    (cd "$WEB_DIR" && exec nohup pnpm dev >/tmp/cgos-web.log 2>&1) </dev/null >/dev/null 2>&1 &
    disown 2>/dev/null || true
    for _ in $(seq 1 45); do
      curl -sf "http://127.0.0.1:$WEB_PORT/" >/dev/null 2>&1 && break
      sleep 1
    done
    curl -sf "http://127.0.0.1:$WEB_PORT/" >/dev/null 2>&1 \
      || fail "前端未就绪" "查看 /tmp/cgos-web.log"
    ok "前端正常（http://127.0.0.1:$WEB_PORT）"
  fi
fi

printf '\n\033[32m环境就绪\033[0m  http://127.0.0.1:%s\n' "$WEB_PORT"
printf '  日志：/tmp/cgos-api.log  /tmp/cgos-web.log\n'
printf '  停止：make dev-down\n'
