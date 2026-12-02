# ADR-0021：V1.1 Phase 15 — 自动回归拦截（Skill 绑定启用门禁）

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：Skill 绑定启用、AI Settings、离线评测比较证据
- 相关文档：`docs/decisions/ADR-0015-evaluation-regression-comparison.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/architecture/api-contract.md`

## 背景

ADR-0015 已提供同一口径下的只读离线回归比较：`unchanged`、`changed`、`regressed`。阶段 14 的跨版本趋势时间线明确只是证据展示，不是门禁。运营侧仍需要一个保守的自动拦截点，避免把已经出现 check 退化的 Skill 绑定重新启用。

必须避免三种误读：

1. 把离线 compare 结果当成线上质量评价或自动晋升依据；
2. 把 Skill 绑定启用门禁扩展成内容发布、任务执行或部署门禁；
3. 在证据不可核实时静默放行。

## 决策

### 1. 拦截范围严格限定

自动回归拦截只作用于：

- `POST /agent-skill-bindings`（`enabled=true` 时）；
- `PATCH /agent-skill-bindings/{id}`（从 `enabled=false` 改为 `enabled=true` 时）。

`enabled=false` 创建绑定不受拦截。内容任务、策略生成、发布、回滚、晋升、部署均不受此门禁控制。

### 2. 复用只读 compare 证据

门禁直接调用 `compare_evaluations()` 的现有结果，不新增表、不新增 migration、不重写判定逻辑：

- `regressed` → 拒绝启用，返回 `409 AGENT_REGRESSION_BLOCKED`；
- `unchanged` / `changed` → 允许；
- compare 证据不可核实（不存在、跨工作区、版本不同、套件/rubric 不同口径等）→ 失败关闭，返回 `409 AGENT_REGRESSION_BLOCKED` 或细粒度 `code`；
- 证据 Agent 与绑定 Agent 不一致 → 失败关闭；
- 未启用门禁或 `agent_key` 不匹配 → 放行，不做 compare。

ADR-0015 的语义保持不变：compare 结果本身仍是只读离线回归证据，不是部署门禁。本 ADR 只是在工作区明确启用后，把这份证据用于 Skill 绑定启用决策。

### 3. 配置存在工作区设置中

配置保存在 `workspaces.settings.agent_regression_gate`：

```json
{
  "enabled": true,
  "agent_key": "content_strategist",
  "baseline_evaluation_id": "...",
  "candidate_evaluation_id": "..."
}
```

- `agent_key` 为空表示适用于所有 Agent；
- 启用时必须配置两个不同的已完成评测 ID；
- `viewer+` 可读；仅 `owner/admin` 可写；
- 写入审计事件 `workspace.agent_regression_gate.updated`；
- 拒绝绑定启用时写审计事件 `agent.skill.binding.regression_blocked`。

### 4. API

| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/api/v1/workspaces/{workspace_id}/ai-settings/regression-gate` | viewer+ | 当前工作区回归门禁配置、读出的 compare 状态与版本上下文、`can_edit` |
| PUT | `/api/v1/workspaces/{workspace_id}/ai-settings/regression-gate` | owner/admin | 保存 `workspaces.settings.agent_regression_gate` 并写审计 |

### 5. AI Settings 控制面

AI 团队页 AI 设置新增「自动回归拦截」卡片：

- 可启用/关闭；
- 可选择适用 Agent（留空表示所有 Agent）；
- 可填写基线与对照评测 ID；
- 显示上次比较状态、基线/对照版本 ID；
- 明确标注：只用于 Skill 绑定启用门禁，不拦截内容任务，不自动回滚、晋升或部署，不是线上质量评价。

## 明确不做

- 不修改 ADR-0015 的只读 compare 语义；
- 不把 compare 结果用于部署、发布、内容状态机或自动晋升；
- 不自动回滚、不自动返修、不自动切换模型；
- 不宣称 §27 完整交付；Phase 15 当时只有 11 个已注册 Agent，V1.1 后续注册表已扩展至 25 个 key（23 个业务角色 + runtime_probe + workflow_h_intake），但不代表每个角色都完成 live-model 校准或独立评测；
- 不新增表或 migration；
- 不给普通 `editor` 写门禁配置的权限。

## 验证

- 后端 Phase 15 自动回归拦截专项测试通过；
- 后端全量测试、`ruff`、`alembic check` 通过；
- 前端 `tsc -b`、`oxlint src`、`vitest run`、`vite build` 通过；
- API 契约检查通过；
- MOAT 改前与改后均通过。
