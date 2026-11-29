# 本地开发

## 前置
- Python 3.11+ 与 `uv`；Node 22+ 与 `pnpm`；Docker（仅用于 db/redis）。

## 一次性准备
```bash
cp .env.example apps/api/.env    # 填入 LLM_API_KEY 与新的 JWT_SECRET
make db-up                       # 拉起 cgos-db(15532) / cgos-redis(16379)
cd apps/api && uv sync && cd ../.. 
make migrate
```

## 启动
```bash
make api     # 后端 http://127.0.0.1:8010 ，文档 /docs
make web     # 前端 http://127.0.0.1:3081 ，/api 代理到 8010
```
首次打开 → 注册（自动创建你的工作区，角色 owner）→ 工作台「运行时自检」。

## 质量门
```bash
make check   # ruff + tsc + pytest
```

## 测试库
测试使用独立库 `cgos_test`（同一实例），每次会话开始时重建，不会污染开发数据。

## 常见问题
- `provider: openai_compatible` 但任务失败 `PROVIDER_NOT_CONFIGURED`：`.env` 里 `LLM_API_KEY` 为空。
- 端口冲突：3081 / 8010 / 15532 / 16379 为本项目占用。
- 前端依赖安装报 `dsh-memory-...tgz`：说明继承到了 `$HOME/pnpm-workspace.yaml`，本仓库根已用独立 `pnpm-workspace.yaml` + `.npmrc` 隔离。
