# LEPS × CGOS × NocoReach 安全检查清单（P0）

> 本清单只记录风险与处置建议，**不输出任何密钥内容**，不删除用户文件，不改写 Git 历史。  
> 结论标记：`CONFIRMED` / `INFERRED` / `UNVERIFIED`

---

## 1. CGOS 已跟踪备份文件的凭据暴露风险

`CONFIRMED` 文件：`apps/api/.env.bak-20261217-141141-pre-connector-key`  
`CONFIRMED` Git 跟踪状态：被 Git 跟踪，来自提交 `fe6cffc Let operators configure connectors, credentials and location`。  
`CONFIRMED` 键名（仅列键名，绝不列值）：`APP_ENV`、`DATABASE_URL`、`JWT_SECRET`、`TASK_EXECUTION`、`REDIS_URL`、`LLM_PROVIDER`、`LLM_BASE_URL`、`LLM_API_KEY`、`LLM_DEFAULT_MODEL`、`CORS_ORIGINS`、`SEARCH_PROVIDER`、`WIGOLO_SEARCH_BACKEND`、`TAVILY_API_KEY`。  
`CONFIRMED` 文件内容含真实形态的开发凭据（LLM API key、Tavily API key、dev JWT secret、dev DB 密码等）。

`CONFIRMED` `.gitignore` 当前仅覆盖 `.env`、`.env.local`，并显式 `!.env.example`，**未覆盖 `.env.bak-*`**。

### 建议处置（需管理员批准，本轮未执行）

| 步骤 | 操作 | 备注 |
|---|---|---|
| 1 | 轮换 `LLM_API_KEY`、`TAVILY_API_KEY`、`JWT_SECRET`、`DATABASE_URL` 中对应开发凭据，并检查是否复用于其他环境 | 凭据可能已在历史中暴露 |
| 2 | `git rm --cached apps/api/.env.bak-20261217-141141-pre-connector-key`（保留本地文件） | 从跟踪移除，不删除用户文件 |
| 3 | 在 `.gitignore` 增加 `.env.bak-*`、`.env.*.bak`、`*.env.bak` 等备份匹配 | 防止再次跟踪 |
| 4 | 检查 `git log -S` / `git log --all -- apps/api/.env.bak-*` 与历史 blob | 确认暴露范围 |
| 5 | 如确有真实生产凭据泄露，制定历史清理/强制轮换方案 | 不擅自改写 Git 历史 |

`UNVERIFIED` 这些开发凭据是否仍在运行环境中有效或被复用。

---

## 2. 凭据存储与传输边界

| 项 | 现状 | 标记 | 要求 |
|---|---|---|---|
| CGOS Connector 密钥 | `connector_secrets.encrypted_api_key`，由 `encrypt_api_key`/`decrypt_api_key` 加解密；`Workspace.settings` 不存明文密钥 | `CONFIRMED` | P1 复用，禁止新建明文配置 |
| CGOS API Key 不进入前端 | 后端加密存储，前端仅通过 `/workspaces/{id}/connectors` 管理启停/URL | `CONFIRMED` | 保持 |
| NocoReach scoped API Key | `x-api-key` 请求头；个人/组织密钥，默认 90 天、最长 365 天；权限 = 身份权限 ∩ 密钥范围 | `CONFIRMED` | P1 由 CGOS 服务端持有，不进入前端 |
| 密钥轮换与撤销 | NocoReach 轮换立即失效；撤销组织密钥会禁用服务身份并清理业务角色 | `CONFIRMED` | 制定轮换 SOP 与告警 |
| 服务间传输 | 任务书要求 HTTPS | `CONFIRMED`（要求） | 部署时验证 HTTPS + 证书 |
| 数据库不开放公网 | 任务书要求数据库独立且不开放公网 | `CONFIRMED`（要求） | P6 部署核查 |
| 日志脱敏 | `INFERRED` 集成客户端错误日志不得打印 `x-api-key`/Authorization/请求体敏感字段 | `INFERRED` | P1 加日志脱敏测试 |

---

## 3. 身份与权限边界

`CONFIRMED`：
- CGOS：`get_workspace_context` 校验路径 `workspace_id` 与 `X-Workspace-Id` 一致；`WorkspaceContext.require(minimum)` 分级 `viewer < editor < admin < owner`；Connector 更新需 `admin`，`try` 需 `editor`。
- NocoReach：`requireAccess` + `runtime.legacy.db.access.run`；业务角色 `nr.admin`/`nr.member`；`ADMIN_ONLY` 表控制管理动作；系统管理员保留业务访问但 scoped key 仍受范围约束；管理端点 `/api/nocoreachKeys*` 要求交互登录（`interactiveOnly`），不允许用 API key 管理 API key。
- 通用 `/api/nocoreach/:resource/:action` 带 `x-api-key` 时要求有效 scoped key 且 `scope.permissions !== null`；OAuth callback 类 public action 禁止 API key。

`CONFIRMED` 红线：
- 不允许信任请求体里的 `workspace_id`/`brand_id`/`project_id` 作为授权依据。
- 不允许 NocoReach 直写 CGOS Topic/Content/审核/发布/知识状态。
- 不允许 CGOS 直写 NocoReach 数据库或绕过原生权限调用 Runner。
- 服务身份不得写入 `humanOwnerId`/人工审批人字段（`queueAgentRun` 已硬校验 `humanOwnerId`）。

---

## 4. 风险等级与审批控制

| 等级 | 操作 | 控制要求 |
|---|---|---|
| R0 | 查询项目/机会/任务状态 | 权限 + 租户隔离 + 审计 |
| R1 | 生成研究报告/分析 | 白名单 playbook + 审计 + 人工 owner |
| R2 | 机会转 Topic | **用户明确接纳**，禁止自动接纳；幂等去重 |
| R3 | 创建/修改内容版本 | CGOS 原生内容流程与审核 |
| R4 | 修改外部网站/资源 | 操作前预览 + 明确审批 + 参数哈希绑定 |
| R5 | 对外发布/不可逆操作 | 真实用户最终确认，审批不可被服务身份代签 |

`CONFIRMED` 审批绑定参数哈希、参数变更即失效、审批记录不可被普通业务操作覆盖（任务书 §10，落地为 P1/P4 设计约束）。

---

## 5. 事件可靠性与重放防护（P1 目标）

- 统一信封 `event_id`、`event_type`、`schema_version`、`source`、`occurred_at`、`project_ref`、`correlation_id`、`idempotency_key`、`data`。
- HMAC-SHA256 签名 + 时间戳窗口 + nonce 重放保护。
- Inbox 幂等落库 + Outbox 可靠发送 + 失败重试 + Dead Letter。
- Webhook 仅通知；增量拉取对账是最终一致性保障。
- `CONFIRMED` CGOS 已有 `AuditEvent`（`workspace_id`/`actor_user_id`/`actor_kind`/`action`/`entity_type`/`entity_id`/`metadata_`）；`INFERRED` 跨系统审计需扩展 actor_kind 或 metadata 字段记录 `source_system`、`event_id`、`correlation_id`。

---

## 6. 租户隔离与测试矩阵（P1 起必须覆盖）

`CONFIRMED` 来源：任务书 §15.1–15.5；CGOS `conftest.py` 测试库 `cgos_test`；NocoReach focused vitest 已通过 26/26。

必须覆盖：
- 正确 Workspace、错误 Workspace、无映射 Project、越权 Project。
- 无效 API Key、被撤销 API Key、禁用 Connector、Kill Switch 开启、熔断状态。
- 首次同步、增量同步、重复事件、乱序、延迟、网络中断、超时、重新同步、外部删除/归档、机会过期。
- 正常接纳、重复点击、并发接纳、越权接纳、无效/过期机会、Topic 创建失败、审计写入失败。
- 正常发起、任务拒绝、失败、超时、取消、权限撤销、重复提交、结果回调重复、CGOS 暂时不可用。
- Workspace A 无法读取 Workspace B 的机会、任务、资源映射、研究结果、审批记录、事件日志。

---

## 7. P0 安全检查结论

| 检查项 | 结果 | 标记 |
|---|---|---|
| 已跟踪 `.env.bak-*` 是否含真实凭据形态 | 是（不输出值）；需轮换 + 移除跟踪 + 检查历史 | `CONFIRMED` |
| `.gitignore` 是否覆盖 `.env.bak-*` | 否 | `CONFIRMED` |
| 是否擅自删除文件或改写历史 | 否 | `CONFIRMED` |
| CGOS Connector 密钥是否明文存 `Workspace.settings` | 否，`connector_secrets` 加密表 | `CONFIRMED` |
| NocoReach 是否可将通用路由直接作为集成协议 | 不可，必须新增受控 allowlist | `CONFIRMED` |
| 服务身份能否绕过人工 owner 启动 Runner | 不能，`queueAgentRun` 硬校验 | `CONFIRMED` |
| 生产部署凭据/HTTPS/网络边界 | 未验证 | `UNVERIFIED` |
