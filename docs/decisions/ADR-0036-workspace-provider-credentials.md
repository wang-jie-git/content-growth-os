# ADR-0036：V1.1 Phase 36 — 工作区自建 OpenAI-compatible Provider 凭据

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：AI Settings、TaskRunner、Provider 工厂、工作区隔离、审计
- 相关文档：`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0018-workspace-model-routing.md`、`docs/decisions/ADR-0026-ai-provider-fallback.md`、`docs/decisions/ADR-0007-non-blueprint-tables.md`、`docs/architecture/api-contract.md`

## 背景

ADR-0018 明确把 Provider 连接与 API key 归部署环境所有，工作区只能选择模型层级和一次运行上限。随着 V1.1 控制面落地，日常运营场景需要一个保守的扩展：某些工作区已有自己的 OpenAI-compatible 端点与密钥，希望在 `AI Settings` 中配置，并让该工作区的 AI 任务使用自己的连接，而不是部署级共享连接。

这个能力不能通过把 key 写进 `workspaces.settings` 实现：该字段是普通 JSONB，很多读接口会回传，容易把机密带进 API 响应、审计 metadata 或前端缓存。也不允许工作区任意填写公网地址后立即获得调用能力，否则会引入 SSRF、密钥泄露和跨工作区使用风险。

## 决策

### 1. 范围

- 只支持 `openai_compatible`；不支持 `mock`、`demo_adapter` 或任意厂商专有协议。
- 工作区可配置自己的 base URL、API key、`default` / `fast` 模型与启用开关。
- 工作区连接只在 `provider_mode=deployment` 时参与；显式 `mock` 模式仍使用 mock provider，工作区连接被忽略。
- 注入 provider 的离线评测路径不受影响，绝不替换注入实例。
- 不自动批准、不自动发布，不改变人工审批门禁和内容状态机。

### 2. 存储与加密

新增 `workspace_provider_connections` 表，每个工作区唯一一行：

- `workspace_id` 唯一且外键级联；
- `provider` 当前只允许 `openai_compatible`；
- `base_url` / `default_model` / `fast_model` / `enabled` 为可查询列；
- `encrypted_api_key` 存 Fernet 密文，不明文落库；
- `created_by` / `updated_by` 记录操作者。

部署环境必须配置：

- `WORKSPACE_PROVIDER_SECRET_KEY`：用于派生 Fernet key 的部署级密钥；
- `WORKSPACE_PROVIDER_ALLOWED_HOSTS`：允许的工作区 Provider 主机名清单（逗号分隔）。

生产环境若缺少上述任一配置，保存和启用工作区 Provider 全部失败关闭。

### 3. API 边界

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/workspaces/{id}/ai-settings/provider-connection` | viewer+ | 返回生效连接状态；不返回 key，也不返回掩码片段 |
| PUT | `/workspaces/{id}/ai-settings/provider-connection` | owner/admin | 保存连接；空 `api_key` 表示保留旧 key |
| DELETE | `/workspaces/{id}/ai-settings/provider-connection` | owner/admin | 删除本工作区连接并回退部署 provider |

GET 响应只暴露：provider、base URL、has_api_key、模型、enabled、source、can_edit。审计只记录 source/base URL/has key 的变化，不记录 API key 或密文。

### 4. URL 与主机安全

- 只允许 `http`/`https`，生产必须为 `https`。
- URL 不允许 userinfo、query、fragment 或 `..` 路径段。
- 未配置 host allowlist 时，生产禁止保存/使用工作区 Provider。
- allowlist 为空时，dev/test 可配置任意主机，便于本地测试；但生产必须白名单。

### 5. 运行时与 fallback

`TaskRunner` 在已有 workspace routing 解析之后读取工作区连接：

- `provider_mode=mock`：不读取、不解密工作区 key；
- `provider_mode=deployment` 且连接 enabled：使用工作区连接；
- 无连接或未启用：沿用部署 Provider（ADR-0018 行为不变）；
- workspace provider 的失败不会切换到 ADR-0026 部署级 fallback，避免把某个工作区的数据静默发到另一个部署端点；
- 每次运行把 `provider_source` 写入 `_routing_snapshot`，便于用量和审计归因；
- provider 工厂对 workspace 连接不做缓存，密钥轮换在下次任务立即生效。

### 6. 明确不做

- 不开放无限 provider 协议、不开放任意 URL 白名单自动放行；
- 不为工作区提供部署 key 的读写能力；
- 不把工作区 key 暴露到前端、审计日志、错误栈或任务快照；
- 不扩展 ADR-0026 fallback 给工作区连接；
- 不宣称这是完整的 §27.8 自主 Agent 能力；它只是保守的凭据闭环。

## 验证

- 后端新增专项测试覆盖：GET 不泄密、owner/admin 权限、跨工作区隔离、加密落库、空 key 保留、URL 校验、运行时使用 workspace provider、workspace provider 不走部署 fallback。
- 全量门禁：pytest、ruff、alembic check、前后端类型契约检查、tsc、oxlint、vitest。
- 未通过门禁不得合并。

## 对现有文档的影响

- ADR-0007 增补登记本表为 §27.8 所需非蓝图扩展。
- ADR-0008 的 V1.1 进度中把「工作区自建 Provider 凭据未交付」改为已按 ADR-0036 落地，并保留上述边界。
- API contract 增加三个 provider-connection 端点。
