# 升级与版本管理

## 版本来源

本系统统一使用语义化版本，当前版本写在四处，发布时必须一致：

| 位置 | 用途 |
|---|---|
| `VERSION` | 仓库唯一版本声明 |
| `apps/api/pyproject.toml` / `apps/api/uv.lock` | API 包版本 |
| `apps/web/package.json` | 前端构建版本 |
| Git tag `v<版本>` | 发布快照 |

`CHANGELOG.md` 记录每个版本的变更。没有 tag 的提交视为开发中间态，不作为升级基线。

## 查看当前版本

```bash
make version
curl -s http://127.0.0.1:8010/healthz
```

前端登录后可在「设置 → 系统状态」看到：

- API 版本：来自 `/healthz`；
- 前端版本：构建时注入。

## 发布前检查

```bash
make check
cd apps/api && uv run alembic check
git diff --check
```

发布前必须确认：

1. `VERSION`、API 包版本、前端包版本一致；
2. `CHANGELOG.md` 有新版本条目；
3. 数据库迁移已通过 `alembic check`；
4. 没有把 `.env`、API key、密码提交进仓库。

## 发布

```bash
git tag v1.0.0-rc12
git push origin v1.0.0-rc12
```

生产自托管升级：

```bash
# 1. 备份数据库
docker compose exec db pg_dump -U cgos cgos | gzip > cgos-$(date +%F).sql.gz

# 2. 拉取指定版本
git fetch --tags
git checkout v1.0.0-rc12

# 3. 重建并启动；API 启动命令会自动执行 alembic upgrade head
APP_VERSION=1.0.0-rc12 docker compose up -d --build

# 4. 验证版本与健康状态
curl -s http://127.0.0.1:8080/healthz
```

## 回滚

数据库迁移是向前演进的，不要用旧代码强行打开新结构库。回滚顺序：

1. 停止 api/worker/web；
2. 从备份恢复 PostgreSQL；
3. `git checkout v<上一版本>`；
4. `APP_VERSION=<上一版本> docker compose up -d --build`；
5. 再次检查 `/healthz` 与「设置 → 系统状态」。

## 版本规则

- `rcN`：候选发布，允许小范围破坏性调整；
- `1.0.0`：首个稳定基线；
- patch：仅修复，不改 API 与数据库结构；
- minor：新增能力，向前兼容；
- major：不兼容升级，必须写迁移与回滚说明。

不能只靠界面判断版本：界面显示的是构建信息，真正的发布基线以 Git tag + `VERSION` + `CHANGELOG` 为准。
