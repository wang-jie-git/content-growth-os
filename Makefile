SHELL := /bin/bash
API := apps/api
WEB := apps/web

.PHONY: help version dev dev-up dev-down api web db-up db-down migrate test lint typecheck contract fmt check e2e

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

version: ## 显示仓库版本、API 版本、前端版本
	@echo "VERSION    $$(cat VERSION)"
	@echo "API        $$(cd $(API) && uv run python -c 'from app.core.config import get_settings; print(get_settings().app_version)')"
	@echo "WEB        $$(node -p "require('./apps/web/package.json').version")"

db-up: ## 启动 PostgreSQL + Redis 容器（首次会拉起镜像）
	docker start cgos-db cgos-redis 2>/dev/null || true
	docker run -d --name cgos-db -e POSTGRES_USER=cgos -e POSTGRES_PASSWORD=cgos_dev_pw \
		-e POSTGRES_DB=cgos -p 15532:5432 docker.m.daocloud.io/library/postgres:16 2>/dev/null || true
	docker run -d --name cgos-redis -p 16379:6379 docker.m.daocloud.io/library/redis:7-alpine 2>/dev/null || true

db-down: ## 停止容器（保留数据卷内容于容器内）
	docker stop cgos-db cgos-redis 2>/dev/null || true

migrate: ## 应用数据库迁移
	cd $(API) && uv run alembic upgrade head

api: ## 启动后端（127.0.0.1:8010）
	cd $(API) && uv run uvicorn app.main:app --host 127.0.0.1 --port 8010 --reload

web: ## 启动前端（127.0.0.1:3081，/api 代理到 8010）
	cd $(WEB) && pnpm dev

dev-up: ## 一条命令拉齐 db + api + web（Docker 掉了会自动重启，失败会说明是哪一环）
	@scripts/dev-up.sh

dev-down: ## 停止 api + web（STOP_DB=1 时连数据库一起停）
	@scripts/dev-down.sh

dev: dev-up ## dev-up 的别名

test: ## 后端测试
	cd $(API) && uv run pytest

contract: ## 前后端字段契约（重命名字段时防止前端静默失效）
	@python3 scripts/check-api-types.py

lint: ## 后端 lint + 前端 lint
	cd $(API) && uv run ruff check app
	cd $(WEB) && pnpm exec oxlint src

typecheck: ## 前端类型检查
	cd $(WEB) && pnpm exec tsc -b

fmt: ## 格式化后端
	cd $(API) && uv run ruff format app

check: lint typecheck contract test ## 质量门：lint + typecheck + 契约 + test
