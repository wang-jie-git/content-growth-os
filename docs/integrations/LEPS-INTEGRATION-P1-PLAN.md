# P1 文件级实施计划（LEPS 集成基础设施，待 P0 确认后执行）

> 本计划仅列文件级改动与验收点；**P0 阶段不实施任何代码**。  
> 前置依赖：P0 报告获人工确认 + Q-01~Q-05 关键决策明确；CGOS 用户未提交修改已由用户自行处理，不 reset/checkout。

---

## 0. 分支与基线

| 仓库 | 锁定基线 | 建议分支 | 规则 |
|---|---|---|---|
| CGOS | `e39076011792e7ce79813723a14fa3b61cc180c8` / `1.0.0-rc14` | `feature/leps-growth-integration` | 独立提交，不触碰用户未提交修改 |
| NocoReach | `1b07d35695f10d708ab91de2623f334eadcc1d6d` / `1.0.0-beta.97` | `feature/leps-integration-api` | 英文注释/提交/PR；`changelog/unreleased/` 一 PR 一文件 |

---

## 1. CGOS 新增文件

| 文件 | 职责 |
|---|---|
| `apps/api/app/domains/growth_integrations/__init__.py` | 包初始化 |
| `apps/api/app/domains/growth_integrations/models.py` | `LepsIdentityMapping`、`ExternalResourceMapping`、`GrowthEventInbox`、`GrowthEventOutbox`、`GrowthSyncCursor`、`GrowthIntegrationAudit`（命名对齐现有 SQLAlchemy Base/TimestampMixin） |
| `apps/api/app/domains/growth_integrations/schemas.py` | 事件信封、映射、连接测试、回调响应 Pydantic 模型 |
| `apps/api/app/domains/growth_integrations/repository.py` | 映射/Inbox/Outbox/Cursor 的精确查询与唯一约束操作 |
| `apps/api/app/domains/growth_integrations/service.py` | 身份映射解析、事件接收与幂等、Outbox 入队、增量拉取对账、审计写入 |
| `apps/api/app/domains/growth_integrations/mappings.py` | Workspace/Brand/ContentProject ↔ NocoReach Project 映射规则与上下文分层组装 |
| `apps/api/app/domains/growth_integrations/events.py` | 事件签名/HMAC、时间戳窗口、nonce 重放保护、事件类型枚举 |
| `apps/api/app/integrations/nocoreach/__init__.py` | 包初始化 |
| `apps/api/app/integrations/nocoreach/client.py` | NocoReach LEPS API HTTP 客户端；超时/重试/分页/错误映射；不散落在业务 Service |
| `apps/api/app/integrations/nocoreach/auth.py` | Workspace scoped key 读取（`config.get_secret`）+ `x-api-key` 注入 + 日志脱敏 |
| `apps/api/app/integrations/nocoreach/mapper.py` | NocoReach `data`/`meta` → CGOS 内部 DTO；版本适配 |
| `apps/api/app/integrations/nocoreach/errors.py` | HTTP/scoped key/业务错误码 → CGOS `AppError`/`PROVIDER_ERROR` 映射 |
| `apps/api/app/api/v1/endpoints/growth_integrations.py` | 连接测试、身份映射管理、Webhook 回调、Outbox 诊断；遵循 `Pagination` 与 `errors.py` |
| `apps/api/alembic/versions/<rev>_leps_growth_integration_infra.py` | 迁移：身份映射唯一约束、ExternalResourceMapping 唯一约束、Inbox/Outbox 幂等键、SyncCursor、审计表 |
| `apps/api/app/tests/test_leps_connector_policy.py` | `nocoreach` Connector 启用/禁用/Kill Switch/熔断/密钥加密 |
| `apps/api/app/tests/test_leps_identity_mapping.py` | 正确/错误 Workspace、无映射/越权 Project、服务端映射优先于请求体 |
| `apps/api/app/tests/test_leps_events.py` | 签名、时间戳、nonce、重复事件、乱序、Dead Letter、增量拉取对账 |
| `apps/api/app/tests/test_leps_tenant_isolation.py` | Workspace A/B 隔离映射、事件、审计、Outbox |

## 2. CGOS 修改文件

| 文件 | 改动 |
|---|---|
| `apps/api/app/domains/connectors/registry.py` | 新增 `ConnectorSpec("nocoreach", ..., kind="api", read_only=False, default_enabled=False, default_base_url=None)` |
| `apps/api/app/api/v1/router.py` | `include_router(growth_integrations.router)` |
| `.gitignore` | 经用户批准后增加 `.env.bak-*` 等备份匹配（安全处置单独批准） |

---

## 3. NocoReach 新增文件

| 文件 | 职责（英文注释） |
|---|---|
| `server/routes/leps.ts` | 受控 LEPS allowlist API 路由：`GET /leps/v1/healthz`、`/leps/v1/projects`、`/leps/v1/projects/:projectId`、`/leps/v1/opportunities`、`/leps/v1/opportunities/:opportunityId`、`/leps/v1/tasks`、`/leps/v1/tasks/:taskId`；全部 `describeRoute()` + `apiValidator()` + `auth.required()` |
| `server/routes/schemas.ts` | Zod 请求/响应 Schema：`LepsProject`、`LepsOpportunity`、`LepsTask`、`LepsHealth`，版本化字段 |
| `server/nocoreach/leps/guard.ts` | scoped key 解析、LEPS 权限分组白名单、项目访问检查、审计日志 |
| `server/nocoreach/leps/projects.ts` | `nrSnapshots` → `LepsProject` 只读投影 |
| `server/nocoreach/leps/opportunities.ts` | `StrategyState` → `LepsOpportunity` 稳定投影；`rowsFor`/`opportunityState`/`citedSignals` 复用；证据缺失标记 |
| `server/nocoreach/leps/tasks.ts` | `nrTasks`/`nrTaskWork` 只读任务状态与结果摘要投影 |
| `server/nocoreach/leps/mapper.ts` | `{ data }` / `{ data, meta }` 组装、分页游标编码、错误映射 |
| `tests/nocoreach/leps-health.test.ts` | 健康检查与 scoped key 认证 |
| `tests/nocoreach/leps-projects.test.ts` | 项目只读投影与越权拒绝 |
| `tests/nocoreach/leps-opportunities.test.ts` | `pending/task/archived`、证据引用、分页与投影版本 |
| `tests/nocoreach/leps-guard.test.ts` | 无效/撤销 key、权限范围、不允许 service 伪装 humanOwner |
| `changelog/unreleased/<pr-slug>.md` | 英文 changelog 条目，一 PR 一文件 |

## 4. NocoReach 修改文件

| 文件 | 改动 |
|---|---|
| `server/routes/index.ts` | 注册 `lepsRoutes` |
| `server/access/catalog.ts`（仅当确认需要独立 LEPS key 分组时） | 增加只读 LEPS 权限分组或复用现有 groups 模型 |
| `docs/API-KEYS.zh-CN.md`（仅当新增分组时） | 补充 LEPS scoped key 用途与轮换说明 |

---

## 5. P1 执行顺序与验收

1. **Connector 层（CGOS）**：注册 `nocoreach` 默认关闭 → 复用 `config.py`/`policy.py` → 连接测试接口 → 单测覆盖 Kill Switch/熔断/密钥加密。
2. **身份映射（CGOS）**：Alembic 迁移 + 映射 Service + 权限校验 → 单测覆盖错误 Workspace/越权 Project/请求体伪造。
3. **NocoReach 受控只读 API**：`leps.ts` + guard + projects/opportunities/tasks 投影 → focused vitest（含 comment-language）。
4. **事件与 Outbox（CGOS）**：HMAC/时间戳/nonce + Inbox/Outbox + 增量对账 → 单测覆盖重复/乱序/重放/网络故障。
5. **联调与审计**：CGOS 连接测试 → 拉取 projects/opportunities → Inbox 事件投递 → 审计链检查。

**P1 验收标准**：CGOS 能安全连接 NocoReach；身份映射准确；密钥安全；事件机制可靠；核心业务不依赖对方可用性；全部测试通过；未进入 P2/P3/P4 业务开发。
