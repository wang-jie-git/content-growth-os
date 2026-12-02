# 系统架构总览

## 形态

**模块化单体**。一个 FastAPI 进程 + 一个 React SPA + PostgreSQL + Redis(Celery)。

```
apps/web (React 19 + Vite + Tailwind v4)
      │  /api/v1/*  (Bearer JWT)
      ▼
apps/api (FastAPI)
  ├─ core/        配置 / 安全 / 日志 / 错误 / 依赖注入
  ├─ api/v1/      路由层：只做校验 + 调用领域服务
  ├─ domains/     领域层：models / schemas / repository / service（独占业务规则）
  ├─ ai/          providers（适配器） / agents / prompts / schemas / context / orchestration
  ├─ workflows/   状态机定义与转移引擎
  ├─ tasks/       Celery app 与长任务
  ├─ storage/     对象存储抽象（本地 / S3 兼容）
  └─ db/          session / base
      ▼
PostgreSQL 16 (15532)    Redis 7 (16379)
```

## 分层规则（不可协商）

| 层 | 可以依赖 | 禁止 |
|---|---|---|
| `api/v1` 路由 | domain service | 直接写 SQL、直接调 provider、直接改状态 |
| `domains/*/service` | repository、workflows、audit、ai service 接口 | 依赖 HTTP 请求对象 |
| `domains/*/repository` | db session | 依赖 service、依赖 fastapi |
| `ai/*` | provider 接口、schemas | 依赖 domain repository 的写方法 |
| 前端 | `lib/api-client.ts` | 判断权限、判断状态转移合法性 |

## 关键横切

- **租户边界**：`workspace_id` 是隔离边界。repository 方法必须显式接收 `workspace_id`，service 从当前登录成员的 workspace 推导，绝不信任请求体里的 workspace_id。
- **状态机**：`workflows/definitions.py` 用显式转移表；`workflows/engine.py` 提供 `transition()`，内部校验当前态 + 目标态 + 角色 + 必需数据 + 乐观并发，并写入 `audit_events`。
- **AI 任务**：`ai_tasks`（任务） + `ai_task_runs`（每次尝试） + `agent_events`（只追加的生命周期事件）。`POST /ai-tasks` 只接受允许名单内的 task_type。
- **Provider 适配**：`ai/providers/base.py` 定义 `generate_structured()` / `generate_text()`，返回 `ProviderResult`。V1 首个真实 provider = OpenAI 兼容（Agnes）。
- **审计**：审批、发布记录、权限变更、恢复、删除都必须写 `audit_events`。

## 并发与幂等

- 转移使用 `updated_at`（或 `version`）乐观锁；冲突返回 `409 CONFLICT`。
- `POST /ai-tasks` 与外部副作用端点支持 `Idempotency-Key` 头。
- Celery worker 不直接改 ORM 状态，一律调用 domain service。

## 管理入口边界

CGOS 当前没有独立系统管理后台。工作区设置、成员与权限、审计日志、数据导出位于 `/settings`；AI 任务、Agent、Skills、评测、用量与 AI Settings 位于 `/ai-team`；部署级密钥只存在于服务端环境变量。NocoBase（`18000/18001`）是独立系统，不属于 CGOS。若未来新增 `/admin` 系统管理台，按 ADR-0041 作为 V1.2+ 蓝图外能力推进。

## 部署

`docker-compose.yml`：`db`(pg16) / `redis` / `api` / `worker` / `web`。
开发可直接用宿主进程 + Docker 起 db/redis（本机当前形态）。
