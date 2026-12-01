# ADR-0018：V1.1 — Workspace 级模型路由与 AI Settings

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：AI 任务创建与执行、工作区设置、审计日志、AI 控制台
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.8（模型路由）、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0012-ai-control-surfaces.md`

## 背景

此前 `.env` 同时承担两件不同的事：**部署能力**（provider、API 地址、密钥、允许的最大 token/超时）与**工作区选择**（当前用哪个模型）。`Workspace.settings` 虽然已经存在，但 AI 执行链路完全没有读取它：

- `TaskRunner` 每次调用部署级 `get_provider()` 与 `resolve_model(tier)`；
- 所有工作区共享同一组 `LLM_DEFAULT_MODEL` / `LLM_FAST_MODEL`；
- Agent 页面没有可以安全修改模型的地方，界面只有部署级健康状态。

因此所谓「AI Settings」如果只做界面，会变成不生效的假配置。本 ADR 先落地真实的路由后端，再基于它开放界面。

## 决策

### 1. 职责边界

| 配置 | 所有者 | 工作区可否修改 |
|---|---|---|
| provider 类型、base URL、API key | 部署环境 | 否；响应只返回 `has_api_key` 布尔值 |
| 部署允许的 token / 超时上限 | 部署环境 | 否，只能在下限以上、上限以内收窄 |
| `default` / `fast` 两层模型名 | 工作区 owner/admin | 是 |
| 单次任务 token / 超时上限 | 工作区 owner/admin | 是，留空继承部署值 |
| 单个 Agent 使用 `default` / `fast` 层级 | 工作区 owner/admin | 是；只能选择已注册 Agent，不能改 provider/凭据 |
| `mock` 执行模式 | 工作区 owner/admin | 是；仅限非生产环境，生产直接拒绝 |

理由：让工作区自定义 API 地址或密钥会把机密存储、凭据轮换和 SSRF 风险引入业务库，也会让审计与故障排查失去单一事实源。模型名和预算则是工作区可以独立决策的运行参数。

### 2. 存储

复用 `workspaces.settings`（JSONB），不新增表或迁移：

```json
{
  "ai_routing": {
    "models": {"default": "...", "fast": "..."},
    "max_tokens": 1024,
    "timeout_seconds": 60,
    "provider_mode": "deployment",
    "agent_overrides": {
      "content_auditor": {"tier": "fast"},
      "growth_analyst": {"tier": "fast", "max_tokens": 2048}
    }
  }
}
```

- `agent_overrides` 缺省时所有 Agent 跟随工作区 `default` 层级，因此旧版 JSON 无需迁移。
- `tier` 只允许 `default` / `fast`；键必须是当前 `AGENTS` 中已注册的 Agent。删除 Agent 或手改出未知键时，读取与执行均显式失败，不会静默回退。
- Agent 级 `max_tokens` / `timeout_seconds` 只能低于或等于工作区上限，接口层与解析层双重校验；Agent 级不提供 `provider_mode`、`base_url`、API key 等字段。

- 未配置的工作区使用部署默认值；读取接口显式返回 `inherited_models` 与 `limits`，不推测「空字符串 = 默认」。
- 可编辑请求中 `null` / 空字段表示沿用部署值；保存后返回**已经解析的生效值**。
- 因为是 JSONB，写入前由 Pydantic 与服务层双重校验；读取时若历史/手改数据不合法，任务失败并给出明确错误，而不是静默回退。

### 3. 运行时生效

`TaskRunner` 在构建上下文后调用同一个 `resolve_routing(workspace)`：

- 优先级为**任务显式 `model_tier` > 该 Agent 的 `agent_overrides.tier` > 工作区 `default`**；任务层显式指定时，Agent 级 token/超时收窄也不再套用，避免同一请求同时出现两套覆盖；
- 未显式指定时，实际 `max_tokens = min(agent_spec, workspace_cap, agent_override_cap)`，`timeout` 同理；
- Agent 覆盖不改变 `provider_mode`，provider 连接与密钥仍只归部署环境；
- 每次运行把实际层级、模型、`source`（`task` / `agent` / `default`）与生效上限写入 `_routing_snapshot`；用量记录使用实际层级；
- 任务创建时仍校验显式 `model_tier`；其它取值在执行前失败并记录 `MODEL_TIER_INVALID`，损坏的 Agent 覆盖记录 `MODEL_ROUTING_INVALID`；
- Provider 连接仍来自部署级设置；工作区选择 `mock` 时只切换适配器，并显式记录在快照与任务 `model_provider` 中。

任务创建接口也会校验 `model_tier`，让无效请求在 202 之前失败，而非排队后才发现。

### 4. 接口

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| `GET` | `/workspaces/{id}/ai-settings/routing` | viewer+ | 返回生效值、继承值、部署上限、Agent 覆盖及每个已注册 Agent 的实际路由 |
| `PUT` | `/workspaces/{id}/ai-settings/routing` | owner/admin | 校验并持久化，写 `workspace.ai_routing.updated` 审计 |
| `GET` | `/workspaces/{id}/ai-settings/capabilities` | viewer+ | 已注册/启用 Agent 数量，不做能力夸大 |

所有路径都走既有 `WsCtx`：非成员默认 403，未暴露目标工作区。

### 5. 界面

AI 团队页新增「AI 设置」标签：

- 模型、单次 token/超时（留空表示继承）、执行模式；
- 「按 Agent 覆盖模型」表格：逐个 Agent 选择继承 / 默认模型 / 快速模型，展示实际模型、来源、生效单次上限；
- 展示 provider 名称、base URL 与「密钥是否配置」，**永不展示密钥内容**；
- viewer 只读，owner/admin 可保存；保存成功提示「后续 AI 任务将使用新路由」；
- 显式说明 mock 输出不代表真实生成。

## 明确不做

- 不实现工作区自建 provider 凭据、按 Agent 改 base URL 或 provider、模型自动降级/负载均衡。这些需要独立的凭据保险箱与成本归因设计，列入 V1.2+。
- 本阶段按 Agent 只覆盖 `tier`（界面不编辑 Agent 级 token/超时，但 API 支持收紧）；没有按 Agent 的任意模型名。任意模型名需要额外验证模型在部署 provider 上实际可用。
- 不把本阶段包装成「完整 23-Agent 控制台」；仍以 ADR-0008 的阶段划分为准。
- 不增加按请求计费的估算；模型价格未在本系统登记，显示成本会制造虚假精度。

## 验证

- Phase 10 初版：322 个后端测试、16 个前端测试通过。
- Phase 12（按 Agent 覆盖）：14 个路由专项测试覆盖 Agent 覆盖写入/生效/审计、任务显式层级优先、未知 Agent 拒绝、越界收紧拒绝、禁止 provider 字段、跨工作区隔离、执行快照实际层级、历史脏数据显式失败与 Agent 默认预算展示。
- `tsc -b`、`oxlint`、`vite build` 通过；`alembic check` 无新迁移；前后端字段契约检查通过。完整门禁结果见交付提交。
