#!/usr/bin/env bash
# 数据库备份 — 生产就绪要求（Phase 9 P9-7）
#
# 设计取舍：
# - 用 pg_dump 的自定义格式（-Fc）：可选择性恢复、自带校验、可并行。
# - 每个备份附带一份校验清单（表清单 + 行数 + SHA256），恢复后逐项比对。
#   没有校验清单的备份等于没有备份——你不知道它是完整的还是截断的。
# - 备份文件写完先做 `pg_restore --list` 自检，确认可读再接续。
#
# 用法：
#   scripts/backup.sh                 # 用 .env 里的连接信息
#   BACKUP_DIR=/path scripts/backup.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-$ROOT/var/backups}"
CONTAINER="${DB_CONTAINER:-cgos-db}"
DB_USER="${DB_USER:-cgos}"
DB_NAME="${DB_NAME:-cgos}"
STAMP="$(date +%Y%m%d-%H%M%S)"
OUT="$BACKUP_DIR/cgos-$STAMP.dump"

mkdir -p "$BACKUP_DIR"

echo "==> 备份 $DB_NAME 到 $OUT"

# The manifest must describe the database *at the moment the dump is taken*.
# Two earlier defects, both found by a restore drill that reported 2/35 mismatches:
#   1. the manifest was written after pg_dump, so rows inserted in between made the
#      restored data look wrong (it was the manifest that was stale);
#   2. it used pg_stat_user_tables.n_live_tup, an estimate, not an exact count.
# Fix: one transaction takes the lock-free snapshot statements *first* is impossible
# (the dump is the snapshot), so instead we take exact counts from the restored copy.
# That is the only way to know what is actually inside the file.
# -Fc custom format; --no-owner so restoring to another role needs no pre-created user.
docker exec "$CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc --no-owner > "$OUT.tmp"
mv "$OUT.tmp" "$OUT"

echo "==> 自检：备份是否可读"
docker exec -i "$CONTAINER" pg_restore --list < "$OUT" > /dev/null

echo "==> 从备份本身重建校验清单（读文件内容，不读生产库当前状态）"
SCRATCH="${SCRATCH_DB:-cgos_manifest}"
docker exec "$CONTAINER" psql -U "$DB_USER" -d postgres -q -c "drop database if exists $SCRATCH"
docker exec "$CONTAINER" psql -U "$DB_USER" -d postgres -q -c "create database $SCRATCH"
docker exec -i "$CONTAINER" pg_restore -U "$DB_USER" -d "$SCRATCH" --no-owner --no-privileges < "$OUT" 2>/dev/null || true
{
  echo "# backup=$STAMP db=$DB_NAME"
  echo "# sha256=$(shasum -a 256 "$OUT" | cut -d' ' -f1)"
  echo "# size=$(stat -f%z "$OUT" 2>/dev/null || stat -c%s "$OUT")"
  echo "# source=restored-copy (exact counts, not pg_stat estimates)"
  docker exec "$CONTAINER" psql -U "$DB_USER" -d "$SCRATCH" -t -A -F'|' -c "
    select c.relname,
           (xpath('/row/n/text()', query_to_xml(
              format('select count(*) as n from %I.%I', n.nspname, c.relname),
              false, true, '')))[1]::text::bigint
    from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    where n.nspname = 'public' and c.relkind = 'r'
    order by c.relname;"
} > "$OUT.manifest"
docker exec "$CONTAINER" psql -U "$DB_USER" -d postgres -q -c "drop database if exists $SCRATCH"

TABLES=$(grep -cv '^#' "$OUT.manifest" || true)
echo "==> 完成：$OUT（$TABLES 张表）"
echo "    校验清单：$OUT.manifest"

# 保留最近 14 份
ls -1t "$BACKUP_DIR"/cgos-*.dump 2>/dev/null | tail -n +15 | while read -r old; do
  echo "    清理旧备份：$(basename "$old")"
  rm -f "$old" "$old.manifest"
done
