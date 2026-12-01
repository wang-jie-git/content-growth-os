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
    "provider_mode": "deployment"
  }
}
```

- 未配置的工作区使用部署默认值；读取接口显式返回 `inherited_models` 与 `limits`，不推测「空字符串 = 默认」。
- 可编辑请求中 `null` / 空字段表示沿用部署值；保存后返回**已经解析的生效值**。
- 因为是 JSONB，写入前由 Pydantic 与服务层双重校验；读取时若历史/手改数据不合法，任务失败并给出明确错误，而不是静默回退。

### 3. 运行时生效

`TaskRunner` 在构建上下文后调用同一个 `resolve_routing(workspace)`：

- `model_tier=default|fast` 对应工作区模型；其它取值在任务执行前失败并记录 `MODEL_TIER_INVALID`；
- 实际 `max_tokens = min(agent_spec, workspace_cap)`，实际 `timeout = min(agent_spec, workspace_timeout)`；
- 每次运行把 `_routing_snapshot` 写入 `agent_tasks.input_json`，保证日后能解释「当时为什么用了这个模型/上限」；
- Provider 连接仍来自部署级设置；工作区选择 `mock` 时只切换适配器，并显式记录在快照与任务 `model_provider` 中。

任务创建接口也会校验 `model_tier`，让无效请求在 202 之前失败，而非排队后才发现。

### 4. 接口

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| `GET` | `/workspaces/{id}/ai-settings/routing` | viewer+ | 返回生效值、继承值与部署上限 |
| `PUT` | `/workspaces/{id}/ai-settings/routing` | owner/admin | 校验并持久化，写 `workspace.ai_routing.updated` 审计 |
| `GET` | `/workspaces/{id}/ai-settings/capabilities` | viewer+ | 已注册/启用 Agent 数量，不做能力夸大 |

所有路径都走既有 `WsCtx`：非成员默认 403，未暴露目标工作区。

### 5. 界面

AI 团队页新增「AI 设置」标签：

- 模型、单次 token/超时（留空表示继承）、执行模式；
- 展示 provider 名称、base URL 与「密钥是否配置」，**永不展示密钥内容**；
- viewer 只读，owner/admin 可保存；保存成功提示「后续 AI 任务将使用新路由」；
- 显式说明 mock 输出不代表真实生成。

## 明确不做

- 不实现工作区自建 provider 凭据、按 Agent 覆盖模型、模型自动降级/负载均衡。这些需要独立的凭据保险箱与成本归因设计，列入 V1.2+。
- 不把本阶段包装成「完整 23-Agent 控制台」；仍以 ADR-0008 的阶段划分为准。
- 不增加按请求计费的估算；模型价格未在本系统登记，显示成本会制造虚假精度。

## 验证

- 后端：322 个测试通过，包含 7 个路由专项测试（默认继承、持久化与审计、上限拒绝、viewer 只读、执行快照、未知 tier、跨工作区隔离）。
- 前端：16 个测试通过；`tsc -b`、`oxlint`、`vite build` 通过；`alembic check` 无新迁移；前后端字段契约检查通过。
