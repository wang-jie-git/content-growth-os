# 部署

## 形态
`docker compose up -d --build`：db / redis / api / worker / web。

## 必须提供
| 变量 | 说明 |
|---|---|
| `POSTGRES_PASSWORD` | 数据库口令 |
| `JWT_SECRET` | 32+ 随机字符 |
| `LLM_API_KEY` / `LLM_BASE_URL` | 真实模型供应商 |
| `CORS_ORIGINS` | 实际前端域名 |

## 步骤
1. `cp .env.example .env` 并填齐上表。
2. `docker compose up -d --build`；api 启动时自动执行 `alembic upgrade head`。
3. 访问 `http://<host>:8080`；`/healthz` 应返回 `status=ok`。
4. 首个用户注册即为该工作区的 owner。

## 备份与恢复
```bash
docker compose exec db pg_dump -U cgos cgos | gzip > cgos-$(date +%F).sql.gz
gunzip -c cgos-2026-11-29.sql.gz | docker compose exec -T db psql -U cgos cgos
```
Phase 9 会把恢复演练纳入发布门。

## 安全清单
- 生产 `APP_ENV=prod`（关闭 /docs 与堆栈回显）。
- 前置反向代理终结 TLS；不要把 Postgres/Redis 端口暴露到公网。
- 密钥只放在服务端环境变量；前端永远拿不到。
