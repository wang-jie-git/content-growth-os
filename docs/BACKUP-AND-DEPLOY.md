# 备份与恢复 / 部署 — Phase 9 P9-7

## 结论先说

以下三件事**都实际执行过**，不是纸面流程：

| 演练 | 结果 |
|---|---|
| 备份 35 张表 | ✅ 生成 dump + 校验清单 |
| 恢复演练（恢复到临时库，逐表比对） | ✅ 35/35 一致 |
| **灾难演练（删库 → 恢复）** | ✅ 数据基线逐字节一致 |
| 从空库跑完迁移链 | ✅ 索引集合与生产库完全相同 |
| 恢复后跑全量测试 | ✅ 170 passed |

## 工具

```bash
scripts/backup.sh            # 备份 + 自检 + 校验清单
scripts/verify-backup.sh     # 恢复演练（不碰生产库）
scripts/verify-backup.sh path/to/x.dump   # 演练指定备份
```

### 为什么需要「校验清单」

备份文件里的行数、表清单、SHA256 会写进 `<dump>.manifest`。
恢复演练逐表比对，任何一张表行数不符就失败。

只做 `pg_restore --list` 是不够的——截断的 dump 也能通过那个检查。

### 为什么恢复到临时库

`verify-backup.sh` 恢复到 `cgos_restore`，比对完立刻删除。
**恢复演练绝不能指向生产库**：演练本身会把生产数据覆盖掉。

## 灾难恢复步骤（真实操作顺序）

```bash
# 1. 停应用，避免写入
pkill -f "uvicorn app.main:app"

# 2. 确认要用的备份
ls -1t var/backups/cgos-*.dump | head -1

# 3. 重建库并恢复
docker exec cgos-db psql -U cgos -d postgres -c "drop database cgos with (force)"
docker exec cgos-db psql -U cgos -d postgres -c "create database cgos"
docker exec -i cgos-db pg_restore -U cgos -d cgos --no-owner --no-privileges \
  < var/backups/cgos-<stamp>.dump

# 4. 校验
scripts/verify-backup.sh var/backups/cgos-<stamp>.dump
cd apps/api && uv run alembic check     # 应输出 No new upgrade operations detected

# 5. 起应用
cd apps/api && uv run uvicorn app.main:app --host 127.0.0.1 --port 8010
```

## 本轮演练中发现的问题

### 手写索引与模型不一致（已修）

`uq_agent_tasks_workspace_idem` 是我在迁移里手写的部分唯一索引，但**没有在模型声明**。
后果：`alembic check` 每次都报「要删掉这个索引」。

这个问题在**备份恢复之后才暴露**：恢复后的库和模型对不上，而平时因为库是既存状态，
`alembic check` 的报错被当成了噪音。

修复：在 `AgentTask.__table_args__` 里声明该索引。
验证：从空库跑完迁移链，`agent_tasks` 的索引集合与生产库**完全相同**。

**教训**：手写迁移里的 DDL，必须在模型里同步声明，否则模型无法作为数据库的真相来源，
从零重建会得到与生产不同的结构。

## 本地环境自愈

Docker 会被**手动退出**（省电、不想常驻），症状是页面报：

```
操作错误：(psycopg.OperationalError) 连接失败：无法连接到 "127.0.0.1"、端口为 15532 的服务器
```

**这不是故障，是预期的人工操作。** 恢复用一条命令：

```bash
make dev-up      # 12 秒内拉起 db + api + web，并逐项验证
make dev-down    # 停止 api + web（STOP_DB=1 连数据库一起停）
```

脚本做的事：

1. 检查 Docker，未运行则尝试启动（最多等 2 分钟）
2. 启动 `cgos-db` / `cgos-redis`，等 `pg_isready`
3. 应用迁移
4. **重启 API**——关键：只重启数据库不够，已运行的 API 连接池仍指向失效连接
5. 校验 `/healthz` 必须返回 `db: ok`（否则报 503 并指出看哪个日志）
6. 启动前端并等待可访问

任一步失败**都会说明是哪一环、看哪个日志**，不会静默成功。

实测：全套从零 12.5 秒；数据库中途停掉后恢复 11.6 秒。

## 部署（当前形态）

本仓库是**独立产品**：独立仓库、独立数据库、独立认证。

```yaml
# docker-compose.yml
cgos-db     pg16  → host 15532
cgos-redis  redis → host 16379
```

应用进程：

```bash
cd apps/api && uv run uvicorn app.main:app --host 127.0.0.1 --port 8010
cd apps/web && pnpm dev          # 开发用；生产用 pnpm build + 静态托管
```

### 环境变量（生产必需）

| 变量 | 说明 |
|---|---|
| `DATABASE_URL` | PostgreSQL 连接串 |
| `JWT_SECRET` | 令牌签名密钥；**同时用于文件下载签名**，泄露等于文件外泄 |
| `LLM_API_KEY` | 模型密钥 |
| `LLM_PROVIDER` | `openai_compatible` |
| `TASK_EXECUTION` | `inline`（单机）或 `celery`（需 Redis） |

`.env` 已被 gitignore；**任何密钥都不进仓库**。

## 生产环境的额外要求（未做，需在实际上线前补齐）

1. **定时备份**：本仓库只提供脚本，没有内置调度。生产需用 cron / k8s CronJob 每天执行。
2. **异地存放**：当前备份与服务同机，磁盘损坏时一起没了。生产必须复制到对象存储。
3. **备份加密**：dump 内含全部业务数据，当前明文存储。
4. **恢复时间目标（RTO）**：本次演练恢复 35 张表约数秒（数据量小）；
   数据量增长后需要重新测量。

这四条属于**运维部署**范畴，不是代码缺陷，但未完成前不应对外承诺 SLA。
