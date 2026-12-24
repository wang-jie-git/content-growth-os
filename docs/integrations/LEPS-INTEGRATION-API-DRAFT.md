# LEPS × CGOS × NocoReach 集成 API 草案（P0 Draft，未实现）

> 所有接口均为 P0 设计草案，**不代表已存在**。  
> 最终命名服从双方工程规范；结论标记 `CONFIRMED` / `INFERRED` / `UNVERIFIED`。

---

## 1. 公共约束

| 项 | CGOS 侧 `CONFIRMED` | NocoReach 侧 `CONFIRMED` |
|---|---|---|
| 前缀 | `/api/v1`（Flat `include_router`） | `/api/leps/v1`（`defineApiRoutes()` 声明路径不带 `/api`） |
| 认证 | JWT Bearer + `get_workspace_context` + `WorkspaceContext.require(minimum)` | `x-api-key` scoped key；路由自行 `auth.required()` |
| 授权 | `viewer/editor/admin/owner` | 身份权限 ∩ 密钥范围 + `nr.admin`/`nr.member` + project membership |
| Schema | Pydantic | `describeRoute()` + `apiValidator()`（Zod） |
| 分页 | `limit` 默认 20 最大 100、`offset`、`Page(items,next_cursor,total)` | `{ data, meta }`，camelCase 段 |
| 错误 | `{"error":{"code","message","details"}}` | `ApiError` 统一错误结构 |
| 限流 | Redis 固定窗口，故障 fail closed，429 带 `Retry-After` | 需按 NocoReach 现有 HTTP API 约定配置 |

`CONFIRMED` NocoReach 通用路由 `/api/nocoreach/:resource/:action` 不得作为 CGOS 集成协议；LEPS API 只暴露白名单业务动作。

`CONFIRMED` `/healthz` 为 NocoReach 保留健康检查路径，故任务书 §13 的 `/api/leps/v1/health` 调整为 `/api/leps/v1/healthz`。

---

## 2. NocoReach 侧受控 LEPS API（P1/P2/P4 目标）

建议新增 `server/routes/leps.ts`，全部声明 `security` 明确要求 `x-api-key`，在 handler 内校验 scoped key 与 LEPS allowlist，响应 `{ data }` 或 `{ data, meta }`。

### 2.1 健康检查（R0，P1）

```http
GET /api/leps/v1/healthz
x-api-key: <scoped-nocoreach-key>
```

响应草案：

```json
{
  "data": {
    "status": "ok",
    "apiVersion": "1.0",
    "projectionVersion": "1.0",
    "serverVersion": "1.0.0-beta.97"
  }
}
```

`CONFIRMED` 版本字段来自实际 `package.json`/`nrSnapshots`；`INFERRED` `projectionVersion` 为新契约字段。`UNVERIFIED` 生产部署版本。

### 2.2 项目映射（R0，P1）

```http
GET /api/leps/v1/projects
GET /api/leps/v1/projects/:projectId
x-api-key: <scoped-nocoreach-key>
```

响应 `data` 映射自 `nrSnapshots` payload（`CONFIRMED` 字段）：`id`（数字）、`name`、`domains`、`language`、`description`、`audience`、`market`、`analyticsPropertyId`、`searchConsoleProperty`、`createdAt`。不得返回 `nrSnapshots` 内部行对象。

### 2.3 增长机会（R0，P2）

```http
GET /api/leps/v1/opportunities?projectId=1&cursor=<opaque>&limit=20&status=pending&updatedAfter=<ISO-8601>
GET /api/leps/v1/opportunities/:opportunityId?projectId=1
x-api-key: <scoped-nocoreach-key>
```

`CONFIRMED` 机会不是独立表；服务端须基于 `StrategyState`、`rowsFor(state)`、`opportunityState(row,state)` 生成稳定投影，字段包含：

| 字段 | 来源 / 标记 |
|---|---|
| `opportunityId` | `Opportunity.id` `CONFIRMED` |
| `projectId` | `nrSnapshots` project payload `CONFIRMED` |
| `title`, `summary`, `category`, `priority`, `confidence` | `Opportunity` 字段 `CONFIRMED` |
| `externalStatus` | `opportunityState(row,state).state` → `pending/task/archived` `CONFIRMED` |
| `archiveReason` | `ignored/expired/replaced/cooled` `CONFIRMED` |
| `reviewAt`, `reviewStatus` | `mergeCards` 计算 / `opportunityMeta[id].status` `CONFIRMED` |
| `evidenceRefs` | 按 `signalIds` 引用 `batch.evidence.signals.items` `CONFIRMED` |
| `evidenceIncomplete` | 当 `signalIds` 无法解析到证据时为 true `INFERRED` |
| `strategyRevision` | `StrategyState.revision` `CONFIRMED` |
| `sourceUrls`, `sourceLabels` | `Opportunity.sources` / `signal` 中的 URL `CONFIRMED` |
| `occurredAt`, `updatedAt`, `firstSeenAt` | `Opportunity` / `opportunityMeta` 时间字段 `CONFIRMED` |

`INFERRED` `cursor` 应编码 `strategyRevision` + 卡片序号 + 投影版本，保证增量同步与对账；不能用数据库物理行 offset。

### 2.4 任务查询（R0，P4）

```http
GET /api/leps/v1/tasks/:taskId?projectId=1
GET /api/leps/v1/tasks?projectId=1&cursor=<opaque>&limit=20
x-api-key: <scoped-nocoreach-key>
```

`CONFIRMED` 来源为 `nrTasks` + `nrTaskWork` work/results/runs；返回 playbook 标识、stage、run status、结果摘要、humanOwner 是否已绑定（不返回敏感输入或私有 token）。

### 2.5 受控任务请求（R1+，P4，需先解决 D-05）

```http
POST /api/leps/v1/research-requests
POST /api/leps/v1/execution-requests
x-api-key: <scoped-nocoreach-key>
Idempotency-Key: <uuid>
```

`CONFIRMED` 当前 NocoReach `queueAgentRun` 要求 `w.humanOwnerId`，禁止服务身份伪造人工 owner；这些接口在 P4 前不得承诺直接启动 Runner。设计上仅接受白名单 playbook（如 `keyword-research`、`competitor-compare`、`community-summary`、`change-research`、`content-outline`、`community-reply`），绑定 `projectId` 与最小上下文；若未绑定真实人工 owner，返回明确 `409 HUMAN_OWNER_REQUIRED`，由人工在 NocoReach 原生流程完成绑定/审批后再执行。

---

## 3. CGOS 侧 Webhook / 回调 API（P1，待实现）

```http
POST /api/v1/growth-integrations/events/opportunities
POST /api/v1/growth-integrations/events/tasks
POST /api/v1/growth-integrations/events/metrics
Content-Type: application/json
X-Leps-Event-Id: <uuid>
X-Leps-Timestamp: <unix-seconds>
X-Leps-Nonce: <random>
X-Leps-Signature: <HMAC-SHA256>
```

统一信封（`CONFIRMED` 对齐任务书 §6.5，`INFERRED` 为 CGOS 新端点）：

```json
{
  "event_id": "uuid",
  "event_type": "growth.opportunity.created",
  "schema_version": "1.0",
  "source": "nocoreach",
  "occurred_at": "ISO-8601",
  "project_ref": "external-project-id",
  "correlation_id": "uuid",
  "idempotency_key": "string",
  "data": {}
}
```

实现约束（`INFERRED` 基于 CGOS 现有 `errors.py`/`rate_limit.py`/`AuditEvent`）：
- 先验签 → 时间戳窗口 + nonce 重放保护 → Schema 校验 → Inbox 幂等落库 → 异步处理；
- Webhook 只通知，不作为唯一一致性来源；必须定期增量拉取 `GET /api/leps/v1/opportunities` 对账；
- 只传必要业务字段，禁止传整个数据库对象；
- 回调无权创建 Topic 或改变 Content 状态。

---

## 4. CGOS 侧业务 API（P2/P3/P4，待实现）

| 方法 | 路径 | 角色 | 说明 |
|---|---|---|---|
| `GET` | `/api/v1/growth/opportunities` | viewer | 分页查询本地投影，按 workspace 隔离 |
| `GET` | `/api/v1/growth/opportunities/{id}` | viewer | 详情 + 证据 + 审核状态 |
| `POST` | `/api/v1/growth/opportunities/sync` | editor | 增量拉取并幂等更新本地投影 |
| `POST` | `/api/v1/growth/opportunities/{id}/review` | editor | 接纳/忽略/暂缓；接纳走 P3 `create_topic` |
| `POST` | `/api/v1/growth/execution-requests` | editor/admin | P4 受控任务请求，审批后调用 NocoReach |
| `GET` | `/api/v1/growth/execution-requests/{id}` | viewer | 查看真实 Runner 状态/结果 |

`CONFIRMED` 所有 Topic 创建必须调用 `apps/api/app/domains/topics/service.py:create_topic(..., source="nocoreach", source_refs=..., evidence_notes=...)`，并通过 `source_refs`/映射表 + 幂等键保证同一 Opportunity 不重复建 Topic。

---

## 5. 错误码草案（统一映射）

| 场景 | CGOS 错误码 | NocoReach 侧原因 |
|---|---|---|
| Connector 急停 | `CONNECTORS_KILL_SWITCH` | — |
| Connector 未注册/未启用/熔断 | `CONNECTOR_UNKNOWN` / `CONNECTOR_DISABLED` / `CONNECTOR_BREAKER_OPEN` | — |
| 无效或撤销 scoped key | `PROVIDER_ERROR`（映射 401） | `SCOPED_NOCOREACH_KEY_REQUIRED` / `INVALID_API_KEY` |
| 项目无权限/不在范围内 | `FORBIDDEN` | `PERMISSION_DENIED` |
| 未绑定人工 owner | `CONFLICT` | `HUMAN_OWNER_REQUIRED`（拟新增，对应现有 409 `assignOwnerFirst`） |
| 重复事件/重复接纳 | 幂等返回原资源或 `CONFLICT` | — |
| 外部超时/不可用 | `PROVIDER_ERROR` | 网关超时映射 |

`CONFIRMED` CGOS 错误结构为 `{"error":{"code","message","details"}}`；`INFERRED` 新增错误码需与双方日志和审计对齐。

---

## 6. 未确认的接口假设

1. `UNVERIFIED` NocoReach 生产部署是否支持 `x-api-key` scoped key 与 `/api/nocoreachKeys*` 管理端点。
2. `UNVERIFIED` `StrategyState` 在不同 beta 版本间的 `resultOpportunities`/`opportunityMeta` 兼容范围。
3. `UNVERIFIED` NocoReach 侧是否允许新增独立 LEPS 权限分组，或沿用现有 scoped key `groups` 模型。
4. `UNVERIFIED` P4 人工 owner 绑定是否由 CGOS 发起、NocoReach UI 确认，或两者双向映射。
