# ADR-0020：V1.1 Phase 13 — AI 预算闸门

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：AI 任务创建、TaskRunner、AI Settings、用量与成本归因
- 相关文档：`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0019-usage-cost-attribution.md`、`docs/decisions/ADR-0018-workspace-model-routing.md`、`docs/architecture/api-contract.md`

## 背景

ADR-0019 已让工作区看到真实用量和成本估算，但明确不自动拦截。随着 V1.1 开放按 Agent 模型路由，运营人员需要一个保守的执行闸门，避免工作区在无人确认的情况下持续提交高成本 AI 任务。

预算闸门不能伪装成账单系统：当前价格来自部署配置，历史调用可能未计价，模型名必须精确匹配。把未知价格当作 $0 或在成本不完整时继续放行，会给出虚假的安全感。

## 决策

### 1. 预算是执行闸门，不是计费账本

预算只决定下一次 AI 调用是否允许执行；它不扣款、不生成账单、不自动降级、不改变人工审批门禁。被拒绝时任务创建返回 `409 AI_BUDGET_EXCEEDED`，绕过 API 进入 `TaskRunner` 的执行路径也会失败关闭。

### 2. 配置存在工作区设置中，不新增表

配置保存在 `workspaces.settings.ai_budget`：

```json
{
  "enabled": true,
  "period_days": 30,
  "max_tokens": 10000,
  "max_cost_usd": 1.5
}
```

- `enabled=false` 时完全不拦截；
- `period_days` 默认 30，允许 1–365；
- 启用时至少配置 `max_tokens` 或 `max_cost_usd`；
- `viewer+` 可读；仅 `owner/admin` 可写；
- 每次写入记录审计事件 `workspace.ai_budget.updated`。

### 3. 使用真实用量证据和保守预留

每次判定读取当前工作区、当前时间窗的 `agent_usage_records`：

- 下一次调用的预留额度为 `min(工作区/Agent 路由的 max_tokens, Agent 注册表 max_tokens)`；
- token 预算：`已用 tokens + 预留额度 > max_tokens` 时拒绝；
- 成本预算使用精确模型价格表：
  - 当前模型无精确价格 → 拒绝，代码 `AI_BUDGET_MODEL_UNPRICED`；
  - 时间窗内存在未计价调用 → 拒绝，代码 `AI_BUDGET_COST_UNVERIFIABLE`；
  - 有价格才用 `max(input_price, output_price) * reserved_tokens / 1_000_000` 做保守估算；
- 成本估算结果仍只用于运营观察，不是供应商账单。

拒绝详情中的 `code` 为细粒度原因：`AI_BUDGET_TOKEN_LIMIT`、`AI_BUDGET_MODEL_UNPRICED`、`AI_BUDGET_COST_UNVERIFIABLE`、`AI_BUDGET_COST_LIMIT`。

### 4. 拦截点

- `create_task()`：在任务入队前判定，超限时返回 `409 AI_BUDGET_EXCEEDED`；
- `TaskRunner._execute_once()`：执行前再次判定，防止绕过 API 或从计划/重试路径执行。Runner 内失败记为 provider-style 错误码，不直接把预算异常抛到 HTTP 层。

### 5. API

| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/api/v1/workspaces/{workspace_id}/ai-settings/budget` | viewer+ | 当前工作区预算配置与 `can_edit` |
| PUT | `/api/v1/workspaces/{workspace_id}/ai-settings/budget` | owner/admin | 保存 `workspaces.settings.ai_budget` 并写审计 |

`PUT` 与 `GET` 使用同一响应结构；空白的可选限额经前端映射为 `null`，不会被写成 `0`。

### 6. AI Settings 控制面

AI 团队页的 AI 设置新增「预算闸门」卡片：

- 显示当前状态、周期和限额；
- owner/admin 可启用、关闭并保存；
- viewer 只读；
- 明确说明成本是估算、未计价模型会失败关闭、预算拦截不是自动降级。

## 明确不做

- 不做自动降级、模型自动切换或重试到其他模型；
- 不做供应商账单、发票、对账、实时扣费；
- 不修改审批门禁和人工发布状态机；
- 不把缺失价格当 $0，也不基于模糊匹配借用其它模型价格；
- 不宣称 §27 完整交付；Phase 13 当时只有 11 个已注册 Agent，V1.1 后续注册表已扩展至 25 个 key（23 个业务角色 + runtime_probe + workflow_h_intake），但不代表每个角色都完成 live-model 校准或独立评测。

## 验证

- 后端 Phase 13 预算专项 6 个测试通过；
- `ruff check app`、`pytest`、`alembic check` 通过；
- 前端 `tsc -b`、`oxlint src`、`vitest run`、`vite build` 通过；
- API 契约检查通过。
