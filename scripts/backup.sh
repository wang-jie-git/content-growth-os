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
# -Fc 自定义格式；--no-owner 让恢复到不同角色时不必先建用户
docker exec "$CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" -Fc --no-owner > "$OUT.tmp"
mv "$OUT.tmp" "$OUT"

echo "==> 自检：备份是否可读"
docker exec -i "$CONTAINER" pg_restore --list < "$OUT" > /dev/null

# 表清单 + 行数（恢复后的对照基线）
echo "==> 记录校验清单"
{
  echo "# backup=$STAMP db=$DB_NAME"
  echo "# sha256=$(shasum -a 256 "$OUT" | cut -d' ' -f1)"
  echo "# size=$(stat -f%z "$OUT" 2>/dev/null || stat -c%s "$OUT")"
  docker exec "$CONTAINER" psql -U "$DB_USER" -d "$DB_NAME" -t -A -F'|' -c "
    select c.relname, coalesce(s.n_live_tup, 0)
    from pg_class c
    join pg_namespace n on n.oid = c.relnamespace
    left join pg_stat_user_tables s on s.relid = c.oid
    where n.nspname = 'public' and c.relkind = 'r'
    order by c.relname;"
} > "$OUT.manifest"

TABLES=$(grep -cv '^#' "$OUT.manifest" || true)
echo "==> 完成：$OUT（$TABLES 张表）"
echo "    校验清单：$OUT.manifest"

# 保留最近 14 份
ls -1t "$BACKUP_DIR"/cgos-*.dump 2>/dev/null | tail -n +15 | while read -r old; do
  echo "    清理旧备份：$(basename "$old")"
  rm -f "$old" "$old.manifest"
done
