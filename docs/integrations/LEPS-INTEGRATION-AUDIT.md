# LEPS × Content Growth OS × NocoReach 源码审计与集成基线

> 阶段：P0（只读审计，未进入 P1，未改动业务代码，未提交、未部署）  
> 任务书：`LEPS × Content Growth OS × NocoReach 跨系统融合开发任务书 V1.0`  
> 审计日期：2026-12-25  
> 结论标记：`CONFIRMED`=源码确认；`INFERRED`=源码推断；`UNVERIFIED`=尚未确认

---

## 1. 版本基线与仓库状态

| 系统 | 本地实际路径 | 分支 | 实际 HEAD | 版本 | Git 状态 | 与任务书基线 |
|---|---|---|---|---|---|---|
| CGOS | `/Users/mac/内容运营中心/content-growth-os` | `master` | `e39076011792e7ce79813723a14fa3b61cc180c8` | `VERSION=1.0.0-rc14`；`app.core.config.app_version=1.0.0-rc14` | 12 个 tracked 修改 + `apps/api/cgos.db` 未跟踪 | `CONFIRMED` 一致 |
| NocoReach | `/Users/mac/内容运营中心/var/audits/NocoReach` | `main` | `1b07d35695f10d708ab91de2623f334eadcc1d6d` | `package.json=1.0.0-beta.97` | clean（只读审计副本） | `CONFIRMED` 一致 |

`CONFIRMED` 本地未发现已有 NocoReach 部署仓库；审计副本从 `https://github.com/nocobase/NocoReach` 克隆至 `var/audits/NocoReach`，并执行过 `pnpm install --frozen-lockfile` 以同步仓库内 `.agents/skills/`，未改动 tracked 文件。

`UNVERIFIED` 生产/实际部署中的 NocoReach 版本是否与参考基线 `beta.97` 一致；若不同，P1 前必须做部署版本兼容性审计，不得把 `beta.97` 的接口假设套用到旧版本。

### CGOS 用户未提交修改（必须原样保留）

```text
 M apps/api/app/ai/prompts/templates.py
 M apps/api/app/ai/schemas/agent_outputs.py
 M apps/api/app/api/v1/endpoints/content.py
 M apps/api/app/domains/ai_runtime/artifacts.py
 M apps/api/app/domains/content/schemas.py
 M apps/api/app/domains/content/script.py
 M apps/api/app/domains/orchestration/engine.py
 M apps/api/app/tests/test_script_generation_shape.py
 M apps/web/src/pages/content/ContentDetailPage.test.tsx
 M apps/web/src/pages/content/ContentDetailPage.tsx
 M apps/web/src/pages/projects/StrategyTab.tsx
 M scripts/dev-up.sh
?? apps/api/cgos.db
```

`CONFIRMED` 因此本轮**未创建** `feature/leps-growth-integration` 分支，避免切换分支时触动用户脏工作区；分支策略见 `LEPS-INTEGRATION-DECISIONS.md` D-01。NocoReach 审计副本保持 `main` 且 clean，亦未创建 `feature/leps-integration-api`；P1 获准后再从锁定 HEAD 创建两个独立分支。

---

## 2. 实际运行环境与检查结论

| 检查项 | 结果 | 标记 |
|---|---|---|
| CGOS Python 环境 | `apps/api/.venv`（Python 3.11），`uv run pytest --collect-only -q` 成功收集测试 | `CONFIRMED` |
| CGOS 测试数据库 | `127.0.0.1:15532` 未监听；`docker ps` 无 `cgos-db`/`cgos-redis` 容器；pytest 会执行 `DROP/CREATE DATABASE cgos_test`，故未运行 pytest 用例 | `CONFIRMED` |
| CGOS 静态检查 | `cd apps/api && uv run ruff check app` → `All checks passed!`；`python3 scripts/check-api-types.py` → `OK: frontend topic types match the API` | `CONFIRMED` |
| NocoReach 测试环境 | `pnpm exec vitest run tests/logic/comment-language.test.ts tests/nocoreach/strategy-pending.test.ts tests/nocoreach/access-keys-app.test.ts` → 3 files / 26 tests passed | `CONFIRMED` |
| NocoReach 全量检查 | 按任务书与 AGENTS.md 未跑全量 `pnpm check`；focused vitest 足以覆盖 P0 关注的语言/机会状态/API Key 范围 | `CONFIRMED` |

---

## 3. CGOS 模块结构与可复用能力

### 3.1 Workspace 身份、角色与权限

`CONFIRMED` 核心文件：

- `apps/api/app/core/dependencies.py`：JWT Bearer 认证；`get_workspace_context` 校验路径 `workspace_id` 与 `X-Workspace-Id` 一致，校验 `WorkspaceMember` 与 `Workspace` 存在。
- `apps/api/app/domains/identity/models.py`：`User`、`Workspace`（`settings` JSONB）、`WorkspaceMember`（`owner/admin/editor/viewer`）、`RefreshToken`、`PasswordResetToken`、`AuditEvent`、`WorkspaceProviderConnection`。
- `WorkspaceContext.require(minimum)`：`ROLE_RANK = viewer < editor < admin < owner`。
- `apps/api/app/domains/identity/service.py`：注册、登录、刷新轮换、登出、密码重置；多数写操作记录 `AuditEvent`。

`CONFIRMED` 权限约束：`ROLE_RANK` 与 `get_workspace_context` 已可承载 P1 跨系统身份映射的服务端授权，不允许信任请求体里的 `workspace_id`/`brand_id`/`project_id`。

### 3.2 Connector 机制（复用基础）

`CONFIRMED` 核心文件：

| 文件 | 已确认能力 |
|---|---|
| `apps/api/app/domains/connectors/registry.py` | `CONNECTORS` 白名单 + `ConnectorSpec(key,label,kind,read_only,default_enabled=False,default_base_url)`；当前仅 `web_search`、`weather`、`fx_rates`、`android_agent`、`smart_trade_workbench` |
| `apps/api/app/domains/connectors/config.py` | `workspaces.settings.connectors` 存启停/base_url/location；`connector_secrets` 独立表存 `encrypted_api_key`；`encrypt_api_key`/`decrypt_api_key` 来自 `domains/identity/workspace_provider.py`；`save` 要求 `spec_for(key)` 存在；空字符串表示删除密钥；`base_url` 必须 http(s) |
| `apps/api/app/domains/connectors/policy.py` | 三道门依次：部署级 `connectors_kill_switch` → workspace 启用配置 → 进程内 `CircuitBreaker`（失败阈值 3，冷却 `connector_breaker_cooldown_seconds`，默认 300s）；错误码 `CONNECTORS_KILL_SWITCH`、`CONNECTOR_UNKNOWN`、`CONNECTOR_DISABLED`、`CONNECTOR_BREAKER_OPEN`；阻断外部连接不影响本地功能 |
| `apps/api/app/api/v1/endpoints/connectors.py` | Router prefix `/workspaces/{workspace_id}/connectors`；更新 Connector 需 `admin`；`try` 需 `editor` |

`CONFIRMED` 文档与代码不一致项：任务书 §6.2 写“优先复用 CGOS 现有 Connector `nocoreach`”，但 `CONNECTORS` **没有** `nocoreach`。正确做法是 P1 在 `registry.py` 新增 `ConnectorSpec("nocoreach", ...)` 并默认关闭，然后复用 `config.py` + `policy.py`，而不是假设它已存在。

`CONFIRMED` 安全约束：`Workspace.settings` 不存明文密钥；密钥独立加密表保存。

### 3.3 Topic / Content 状态机与领域服务

`CONFIRMED` 核心文件：

- `apps/api/app/domains/topics/service.py`：
  - `create_topic(db, workspace_id, project_id, user_id, data, source="manual")`：校验项目归属与归档状态、标题非空、`fingerprint` 去重、pillar 归属；创建 `status="idea"`、`source=source`；写 `audit.record(..., action="topic.created")`；`db.commit()`。支持 `source_refs`、`evidence_notes`。
  - `patch_topic` / `change_status` / `to_content` 均调用 `workflows.engine.transition`，写 `AuditEvent`。
  - `persist_batch` 另有标题级去重与 fingerprint 去重。
- `apps/api/app/domains/topics/models.py`：`Topic` 含 `source`、`source_refs`、`evidence_notes`、`fingerprint`、`status`、`created_by` 等。
- `apps/api/app/workflows/definitions.py`：`TOPIC_TRANSITIONS`、`CONTENT_TRANSITIONS`、`TASK_TRANSITIONS`、`PROJECT_TRANSITIONS` 统一定义；`CONTENT_HISTORY_PROTECTED={"published","analyzed"}`。
- `apps/api/app/workflows/engine.py`：`can_transition`、`transition`；仅领域 Service 调用；写 `AuditEvent(action=f"{entity}.transition")`；非法转移抛 `InvalidStateTransition`。
- `apps/api/app/domains/content/service.py`：`create_from_topic` 要求 topic `status="selected"`，防重复 Content，写 `ContentVersion` v1，并把 topic 从 `selected` 转到 `converted`；`create_version`、`restore_version`、`change_status` 走状态机。
- `apps/api/app/domains/content/models.py`：`Content` 状态约束与 `ContentVersion` 版本行。
- `apps/api/app/domains/ai_runtime/models.py` / `service.py`：`AgentTask` Canonical 任务记录，`status IN ('queued','running','succeeded','failed','cancelled')`，`uq_agent_tasks_workspace_idem` 部分唯一索引保证 workspace 内幂等键唯一；`AgentTaskRun`、`AgentEvent`、`AgentToolRun`、`AgentUsageRecord`、`AgentMemory`；`create_task`、`retry`、`request_cancel`。

`CONFIRMED` P3 必须复用 `create_topic(..., source=...)`，不得直接 ORM 建 Topic；一个 Opportunity 对应一个 Topic 的去重与并发控制需在 P3 集成层用幂等键/唯一约束保证。

### 3.4 API、分页、错误、限流与迁移

`CONFIRMED`：

- `apps/api/app/api/v1/router.py`：Flat `include_router`，统一挂在 `/api/v1`；已挂 20+ router（含 `connectors.router`）。
- `apps/api/app/api/envelopes.py`：`Page(items,next_cursor,total)`，`page()` helper。
- `apps/api/app/api/pagination.py`：`limit` 默认 20、最大 100，`offset` 默认 0，`Pagination.slice()` / `next_cursor()`。
- `apps/api/app/core/errors.py`：统一错误结构 `{"error":{"code","message","details"}}`；`AppError` 子类含 `Unauthorized`、`Forbidden`、`NotFound`、`Conflict`、`InvalidStateTransition`、`RateLimited`、`ProviderError` 等。
- `apps/api/app/core/rate_limit.py`：Redis 固定窗口限流，Redis 故障 fail closed（`RATE_LIMITER_UNAVAILABLE` 503），429 带 `Retry-After`。
- `apps/api/app/domains/audit.py`：`AuditEvent` 记录 `workspace_id`、`actor_user_id`、`actor_kind`、`action`、`entity_type`、`entity_id`、`metadata_`。
- `apps/api/alembic/versions/`：30 个迁移，单头 `0a7f3c2d9e41_add_project_market_locale_buyer_type.py`；`d91f3c2a7b55_add_connector_secrets.py` 建立密钥表，`4ba3834b9d8e_unique_idempotency_key.py` 建立幂等唯一索引。

### 3.5 前端路由与菜单

`CONFIRMED` `apps/web/src/app/router.tsx` 使用 `createBrowserRouter` 静态子路由；`apps/web/src/app/layouts/AppShell.tsx` 的 `NAV_ITEMS` 集中定义中文菜单。任务书 §12 的 `/growth*`、`/growth/opportunities`、`/growth/research`、`/growth/executions`、`/growth/sources`、`/growth/integration` **目前均不存在**；`apps/web/src/features/` 目录不存在，前端页面在 `apps/web/src/pages/`，公共组件在 `apps/web/src/components/`。P2 起需按实际目录结构新增页面与菜单项。

### 3.6 测试组织

`CONFIRMED` `apps/api/app/tests/conftest.py`：测试库 `cgos_test` at `127.0.0.1:15532`；session 级 autouse fixture 会 `DROP DATABASE IF EXISTS "cgos_test"` 后重建；`APP_ENV=test`、`LLM_PROVIDER=mock`、`SEARCH_PROVIDER=none`、`EMBEDDING_BACKEND=disabled`、rate limit 置 0；`db` fixture 使用 PostgreSQL。

---

## 4. NocoReach 模块结构与真实能力

### 4.1 项目规则与 Skill

`CONFIRMED` `AGENTS.md`：中文回复与中文用户文档；开发说明/changelog/PR/commit/code comments 用英文；`tests/logic/comment-language.test.ts` 会拦截中文注释；PR 语言 workflow 会拦截中文标题/描述/提交信息。使用仓库内 `.agents/skills/`，不混用全局 NocoBase 2 Skills；`pnpm install` 同步 Skills，不改生成缓存；`changelog/unreleased/` 一 PR 一文件，不手改生成的 `CHANGELOG.md`。

`CONFIRMED` 已读 Skill/文档：`AGENTS.md`、`.agents/skills/nocobase-app-development/SKILL.md` 及 `references/{http-api,server-routes,authorization,database-and-data,services-and-jobs}.md`、`.agents/skills/nocobase-app-plugin-agents/SKILL.md`、`docs/DEVELOPMENT.md`、`docs/API-KEYS.zh-CN.md`。

### 4.2 项目身份、Membership 与 Scoped API Key

`CONFIRMED`：

- `server/nocoreach/projects.ts`：Project 存在 `nrSnapshots`：`key='project'` 为 id 1，`key='project:<id>'` 为后续项目；payload 含 `id`（数字）、`name`、`domains[]`、`language`、`description`、`audience`、`market`、`analyticsPropertyId`、`searchConsoleProperty`、`createdAt`；`nrProjects` actions：`list`、`create`、`edit`；`create` admin-only；最多 50 项目，域名唯一，PostgreSQL advisory lock。
- `server/access/roles.ts`、`server/access/service.ts`、`server/access/catalog.ts`、`shared/access-capabilities.ts`、`server/nocoreach/policy.ts`：业务角色 `nr.admin` / `nr.member`，framework permission sets + project membership，`ADMIN_ONLY` 表约束管理动作；系统管理员保留业务访问但 scoped keys 仍受范围约束；`requireAccess` + `runtime.legacy.db.access.run` 执行业务权限检查。
- `server/access/keys.ts`、`docs/API-KEYS.zh-CN.md`、`server/routes/access-keys.ts`：个人/组织 scoped API key，`x-api-key` 头，默认 90 天、最长 365 天；权限 = 身份权限 ∩ 密钥范围；轮换立即失效；撤销组织密钥会禁用服务身份并清理业务角色；管理端点 `/api/nocoreachKeys*` 要求交互登录，不允许用 API key 管理 API key（`interactiveOnly`）。
- `server/routes/nocoreach.ts`：通用兼容路由 `/api/nocoreach/:resource/:action`；资源 `^nr[A-Za-z]{1,40}$`，动作 `^[A-Za-z]{1,40}$`；带 `x-api-key` 时必须解析出有效 scoped key 且 `scope.permissions !== null`，OAuth callback 类 public action 禁止 API key 访问；响应 `{ data }`。

`CONFIRMED` 架构约束：不得把通用 `/api/nocoreach/:resource/:action` 当作 CGOS 集成协议；必须新增受控 LEPS API allowlist。

`CONFIRMED` NocoReach HTTP API 约定（`.agents/skills/nocobase-app-development/references/http-api.md` + `server-routes.md`）：`defineApiRoutes()` 路径不带 `/api`，camelCase 段；响应 `{ data }` / `{ data, meta }`；`describeRoute()` + `apiValidator()`；每路由自行 `auth.required()`；错误用 `ApiError`；`/healthz` 为保留健康检查路径。

### 4.3 Opportunities 真实模型与生命周期

`CONFIRMED` **没有独立 opportunities 表**。机会是 `StrategyState` JSON 里的卡片，经投影计算生成并存储在 `nrSnapshots` payload 中。

- `shared/strategy-model.ts`：`StrategyState` 含 `resultOpportunities?`、`opportunityMeta?`、`proposals`、`insights?`、`insightHistory?`、`revision`、`goal`、`watch?`。`Opportunity` 字段：`id`、`title`、`observation`、`meaning`、`evidenceText`、`limitation`、`suggestion`、`objective`、`source`、`signalIds?`、`growth?`、`skill?`、`lifecycle?`、`reviewAt?`、`category?`、`priority?`、`priorityReason?`、`confidence?`、`effort?`、`target?`、`newPage?`、`offsite?`、`audience?`、`sources?`、`firstSeenAt?`、`updatedAt?`、`change?`、`resultSource?`、`no?`、`reason?`。`opportunityMeta[id]` 含 `priority?`、`status?`（`pending`/`ignored`）、`reviewedAt?`、`restoredAt?`、`ignoredAt?`。
- `shared/strategy-pending.ts`、`server/nocoreach/opportunity-board.ts`：`rowsFor(state)` 汇总所有批次卡片；`opportunityState(row,state)` 返回 `pending | task | archived`，原因 `ignored | expired | replaced | cooled`；`statuses=['pending','ignored']`；`priorities=['high','medium','low','unrated']`；`categories=['optimize','create','conversion','market','unclassified']`；`mergeCards` 分配/保持 `reviewAt`：window/watch 7 天、persistent 28 天，手动/resultSource 卡片不过期；证据通过 `citedSignals(row)` 按 `signalIds` 从 `batch.evidence.signals.items` 取，而非 opportunity 独立字段。
- `server/nocoreach/opportunity-board.ts` 提供 `allCards`、`assessment`、`mergeCards`、`withoutIgnored`、`newPending`、`number`。
- `server/nocoreach/strategy-service.ts:327`：`nrStrategy` actions：`state`、`handOffPlan`、`reviewOpportunity`、`saveInsights`、`context`、`saveGoal`、`saveProposal`、`approve`、`confirmDirection`、`splitTask`、`decideSignal`、`badges`；全部 `requireAccess` + ACL `loggedIn`。`reviewOpportunity` 仅允许改 `priority`/`status`；`confirmDirection` 可把机会转任务。

`CONFIRMED` 文档与代码不一致项：任务书 §7 假设有稳定可导出的 Opportunities 模型/API；实际只有 `StrategyState` JSON 卡片投影与计算状态，`reviewAt`/`opportunityState` 均为计算字段，无现成导出接口。P2/P1 API Draft 必须定义稳定的投影导出契约与版本字段（`StrategyState.revision` 或 `nrSnapshots` 游标），并明确哪些字段为持久化、哪些为展示计算。

### 4.4 数据源连接器

`CONFIRMED` 核心文件：`server/nocoreach/growth-sources.ts`（`GrowthSources`、`mainKeywords`、`marketVolume`、`marketRival`、`ADS_KEYWORD`）、`server/nocoreach/public-sources.ts`（`PublicSources`、`normalize`、`publicAddress`、`collect`、`starHistory`、`download`；仅允许公开 HTTPS、拒绝私网/凭据/非标端口，网页文本上限 16,000 字，GitHub 仓库 URL 规范化）、`server/nocoreach/collector-connections.ts`（`CollectorConnections`，`xiaohongshu`/`bilibili`，解析 BrowserCollectorConfig）。这些属于 NocoReach 内部数据源能力，不是 CGOS Connector。

### 4.5 Runner 真实任务类型与执行身份

`CONFIRMED` **不存在** 任务书中的 `task_type` 研究/执行枚举；真实机制是 `nrTasks` + playbook + Agent Runner 生命周期。

- `shared/playbook-catalog.ts`：`Playbook.kind='plan' | 'build'`；`research` 类含 `change-research`、`competitor-compare`、`keyword-research`、`community-summary`；`create` 类含 `content-outline`、`community-reply` 等。
- `server/nocoreach/strategy-service.ts`：`confirmDirection` → `createDirectionTask` 创建 `nrTasks` 行，带 `evidence`、`suggestedPlaybook`、`createdBy`（仅 `u.kind !== 'service'` 时设置 human owner）。
- `server/nocoreach/execution/service.ts`：`nrTaskWork.advance` → `TaskService.update` → `updateTask` → `enterFlowStage` → `queueAgentRun`；`queueAgentRun` 第 451 行要求 `w.humanOwnerId`，否则 `409 assignOwnerFirst`；拒绝 active run；`Run.status='queued'`；`capabilitySnapshot` 为 `plan`→`['repo.read']`、`article`→`['article.draft']`、`build`→`['repo.read','repo.write','pr.open']`；调用 `runtime.enqueue(run, tx, w.agentId)`。另有 `queueMergeRun`、`pr.close`、`pr.revert`、`snooze`、`cancel/archive/unarchive`、`restartWithPlaybook`、`recoverResult`、immutable result per run。
- `nrTaskWork` actions：`results`、`result`、`board`、`get`、`numbers`、`advance`、`members`、`list`、`pages`、`pagePlaces`、`articleEdit`；`nrContentIndex`：`createWork`、`list`、`save`；`nrPlaybooks`：`list`、`save`、`copy`、`remove`、`restore`、`draft`；`nrAgent`：`status`、`saveDefault`、`repos`、`saveRepo`、`removeRepo`、`checkRepo`。

`CONFIRMED` 服务身份不能伪装成人工 owner/reviewer；`queueAgentRun` 的 `if (!w.humanOwnerId) fail(...409)` 是硬约束。P4 必须显式设计“CGOS 用户发起 → NocoReach 人工 owner 绑定/审批 → Runner 执行”的链路，且 R4/R5 必须真实人工确认。

---

## 5. 可复用能力 / 缺失能力 / 冲突清单

### 5.1 已确认可复用

| 系统 | 可复用能力 | 位置 |
|---|---|---|
| CGOS | JWT + WorkspaceMember + `require(minimum)` | `core/dependencies.py`、`domains/identity/` |
| CGOS | Connector 启停/base_url/密钥加密/Kill Switch/熔断 | `domains/connectors/{registry,config,policy}.py` |
| CGOS | Topic 创建（含 `source`、`source_refs`、`evidence_notes`）、状态机、AuditEvent | `domains/topics/service.py`、`workflows/` |
| CGOS | Content 创建与版本、AgentTask 幂等键 | `domains/content/`、`domains/ai_runtime/` |
| CGOS | `/api/v1` Flat Router、分页/错误/Redis 限流、Alembic 单头迁移 | `api/`、`core/`、`alembic/` |
| NocoReach | `nrProjects` + `nrSnapshots` 项目模型 | `server/nocoreach/projects.ts` |
| NocoReach | StrategyState + Opportunity 投影与生命周期计算 | `shared/strategy-{model,pending}.ts`、`server/nocoreach/opportunity-board.ts` |
| NocoReach | Scoped API Key + Business Role + Project membership | `server/access/`、`server/routes/access-keys.ts` |
| NocoReach | Playbook + `nrTasks` + Agent Runner 生命周期 | `shared/playbook-catalog.ts`、`server/nocoreach/execution/service.ts` |

### 5.2 已确认缺失或需新增

| 缺失能力 | 归属 | 说明 |
|---|---|---|
| `nocoreach` ConnectorSpec | CGOS | 注册表不存在，需 P1 新增并默认关闭 |
| 跨系统身份/资源映射、Inbox/Outbox、事件签名/重放保护、同步游标 | CGOS | 现有 `AgentTask.idempotency_key` 与 `AuditEvent` 不是跨系统事件基础设施 |
| 增长机会本地投影、审核记录、执行请求模型 | CGOS | 需 P2/P3/P4 新表与 Alembic 迁移 |
| `/growth*` 前端页面和菜单 | CGOS | `router.tsx`/`AppShell.tsx` 无相关路由 |
| 受控 `/leps/v1/*` allowlist API、机会稳定投影导出、任务创建与状态查询 | NocoReach | 现有 `/api/nocoreach/:resource/:action` 不可直接作为集成协议 |
| 服务身份可安全发起/追踪的 Runner 路径 | NocoReach | 原生 `queueAgentRun` 要求 `humanOwnerId`，P4 需设计人工 owner/审批衔接 |
| NocoReach 实际部署版本与运行拓扑确认 | 运维 | 本地仅审计 GitHub 参考副本 |

### 5.3 文档与代码不一致项（均 `CONFIRMED`）

1. 任务书 §6.2 说已有 `nocoreach` Connector；实际 CGOS `CONNECTORS` 无此项。
2. 任务书 §7 假设 Opportunities 为稳定可导出模型/API；实际为 `StrategyState` JSON 卡片投影，无独立表与导出接口。
3. 任务书 §9 的研究/执行任务业务意图不等于 NocoReach 真实 `task_type`；实际是 playbook + `nrTasks` + Agent run。
4. 任务书 §13 建议 `/api/leps/v1/health`、`/opportunities` 等 snake_case 路径；NocoReach 约定 camelCase 段且 `/healthz` 保留，最终契约见 `LEPS-INTEGRATION-API-DRAFT.md`。
5. 任务书 §12 前端 `/growth*` 路由不存在，且实际前端目录是 `pages/` 而非 `features/`。

### 5.4 兼容性风险

| 风险 | 等级 | 说明 |
|---|---|---|
| CGOS 工作区脏，无法安全切分支 | 高 | 12 个用户修改 + 未跟踪 db；禁止 reset/checkout |
| NocoReach 部署版本未知 | 高 | 可能与 beta.97 参考基线不同 |
| StrategyState JSON 结构漂移 | 中/高 | 机会字段与生命周期为计算投影，需快照版本与字段兼容层 |
| 服务身份无法直接启动 Runner | 高 | `humanOwnerId` 硬门槛，必须人工衔接 |
| NocoReach scoped key 生命周期与轮换 | 中 | 90 天默认、365 天上限；组织密钥撤销会禁用服务身份 |
| CGOS 跟踪含凭据形态备份文件 | 高 | 见 `LEPS-INTEGRATION-SECURITY-CHECKLIST.md` |

---

## 6. 建议新增 / 修改文件（P0 建议，尚未实施）

### CGOS 建议新增

- `apps/api/app/domains/growth_integrations/{models.py,schemas.py,repository.py,service.py,mappings.py,events.py}`
- `apps/api/app/integrations/nocoreach/{client.py,auth.py,mapper.py,errors.py}`
- `apps/api/app/api/v1/endpoints/growth_integrations.py`
- `apps/api/alembic/versions/`：身份映射、机会投影、审核、执行请求、事件 Inbox/Outbox、审计、同步游标迁移
- `apps/api/app/tests/`：身份/权限/Kill Switch/熔断/幂等/乱序/租户隔离测试
- `apps/web/src/pages/growth/*` 与 `apps/web/src/app/router.tsx`、`AppShell.tsx` 菜单项（P2 起）

### CGOS 建议修改

- `apps/api/app/domains/connectors/registry.py`：新增 `nocoreach` ConnectorSpec（默认关闭）
- `apps/api/app/api/v1/router.py`：挂载 `growth_integrations.router`
- `.gitignore`：覆盖 `.env.bak-*`（需用户批准后执行，见安全检查清单）

### NocoReach 建议新增

- `server/routes/leps.ts`、`server/routes/index.ts` 注册、`server/routes/schemas.ts`
- `server/nocoreach/leps/{guard.ts,opportunities.ts,projects.ts,tasks.ts,mapper.ts}`
- `tests/nocoreach/leps*.test.ts`
- `changelog/unreleased/` 一 PR 一文件（英文）

### NocoReach 建议修改

- `server/routes/index.ts`：登记 `lepsRoutes`
- 可能的 `server/access/keys.ts` 或 scoped key 授权文档补充（仅当确认需要独立 LEPS 权限分组时）

---

## 7. 尚未确认的问题（进入 P1 前需人工确认）

1. CGOS 12 个未提交修改如何保留并创建 `feature/leps-growth-integration` 分支：建议先由用户提交或暂存到独立补丁，P0 不动。
2. NocoReach 实际部署位置与版本是否等于 `beta.97` / `1b07d356…`。
3. NocoReach scoped API Key 的责任人、轮换周期、组织密钥与服务身份的权限分组边界。
4. P4 中“CGOS 用户 → NocoReach 人工 owner”的具体审批与责任映射（服务身份不得伪装人工）。
5. `.env.bak-20261217-141141-pre-connector-key` 中开发凭据是否已在其他环境复用，是否需要轮换与历史清理。
