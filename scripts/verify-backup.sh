#!/usr/bin/env bash
# 恢复演练 — 证明备份真的能恢复（Phase 9 P9-7）
#
# 不恢复到生产库。恢复到临时库 cgos_restore，逐表比对行数，然后删除临时库。
# 只检查「备份文件能不能读」是不够的：损坏的 dump 也可能通过 pg_restore --list。
#
# 用法：scripts/verify-backup.sh [dump文件]
#   不带参数时使用最新一份备份。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$ROOT/var/backups}"
CONTAINER="${DB_CONTAINER:-cgos-db}"
DB_USER="${DB_USER:-cgos}"
RESTORE_DB="${RESTORE_DB:-cgos_restore}"

DUMP="${1:-$(ls -1t "$BACKUP_DIR"/cgos-*.dump 2>/dev/null | head -1)}"
if [[ -z "${DUMP:-}" || ! -f "$DUMP" ]]; then
  echo "找不到备份文件" >&2
  exit 1
fi
MANIFEST="$DUMP.manifest"
echo "==> 恢复演练：$(basename "$DUMP")"

# 1) 校验文件完整性
EXPECTED_SHA=$(grep -m1 '^# sha256=' "$MANIFEST" 2>/dev/null | cut -d= -f2 || true)
if [[ -n "$EXPECTED_SHA" ]]; then
  ACTUAL_SHA=$(shasum -a 256 "$DUMP" | cut -d' ' -f1)
  if [[ "$EXPECTED_SHA" != "$ACTUAL_SHA" ]]; then
    echo "备份文件校验和与清单不符：文件已损坏" >&2
    exit 1
  fi
  echo "    校验和一致"
fi

# 2) 恢复到一个全新的临时库
docker exec "$CONTAINER" psql -U "$DB_USER" -d postgres -q -c "drop database if exists $RESTORE_DB"
docker exec "$CONTAINER" psql -U "$DB_USER" -d postgres -q -c "create database $RESTORE_DB"
# pg_restore 对 ACL/owner 的警告不算失败；真正的表缺失由下面的比对发现
docker exec -i "$CONTAINER" pg_restore -U "$DB_USER" -d "$RESTORE_DB" --no-owner --no-privileges < "$DUMP" 2>/dev/null || true

# 3) 逐表比对
FAILED=0
CHECKED=0
while IFS='|' read -r table expected; do
  [[ "$table" == \#* || -z "$table" ]] && continue
  actual=$(docker exec "$CONTAINER" psql -U "$DB_USER" -d "$RESTORE_DB" -t -A -c "select count(*) from \"$table\"" 2>/dev/null || echo "MISSING")
  CHECKED=$((CHECKED+1))
  if [[ "$actual" != "$expected" ]]; then
    echo "    差异：$table 期望 $expected 实际 $actual" >&2
    FAILED=$((FAILED+1))
  fi
done < "$MANIFEST"

# 4) 清理
docker exec "$CONTAINER" psql -U "$DB_USER" -d postgres -q -c "drop database if exists $RESTORE_DB"

if [[ "$FAILED" -gt 0 ]]; then
  echo "==> 恢复演练失败：$FAILED / $CHECKED 张表行数不符" >&2
  exit 1
fi
echo "==> 恢复演练通过：$CHECKED 张表行数全部一致"
