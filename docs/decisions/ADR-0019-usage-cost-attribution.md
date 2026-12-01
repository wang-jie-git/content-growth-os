# ADR-0019：V1.1 — AI 用量与成本归因

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：`agent_usage_records`、AI 任务执行、AI 团队控制台、部署配置
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.8 / §27.14、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0018-workspace-model-routing.md`

## 背景

Phase 10 已让每个工作区选择 `default` / `fast` 模型，但控制面仍无法回答三个运营问题：

1. 这个工作区最近在哪些模型上调用最多？
2. 哪个 Agent 消耗了 token 和延迟？
3. 模型路由换成更贵/更便宜的模型后，成本发生了什么变化？

`agent_usage_records` 已逐次记录 provider、model、token、延迟，但这些行没有被工作区级汇总；也没有记录调用所属的 Agent 和层级，输出格式没有逐模型价格。直接把现有 `TaskOut.prompt_tokens` 相加会得到不完整数据：失败调用、修复重试和 provider 未返回 usage 的调用会被静默混在一起。

## 决策

### 1. 记录真实调用证据，不为缺失数据编造零值

`agent_usage_records` 新增：

- `agent_key`：本次调用所属 Agent；
- `model_tier`：本次调用实际使用的 `default` / `fast`；
- `input_cost_usd` / `output_cost_usd`：**仅在部署提供该精确模型的价格时**写入。

调用在执行时立即写入。Agent、层级从该次运行的服务端路由快照取得，不能由客户端伪造。任务未经 provider 实际返回的失败不产生 usage 行。

### 2. 价格是部署配置且显式可选

新增部署配置 `LLM_PRICING_JSON`：

```json
{
  "model-name": {"input_per_million": 2, "output_per_million": 6}
}
```

- 缺省为空：所有调用都显示「未计价」，绝不显示 `$0`；
- 模型名严格精确匹配。不做前缀/模糊匹配，避免把旧模型价格安到未核实的新模型上；
- 负数、非法 JSON、缺字段会在计算成本时明确失败，而不是得到负成本；
- 价格由部署者维护，工作区不可修改，也不进入审计或前端响应中的密钥范围。

这些值仅用于**估算和运营观察**，不是供应商账单、计费账本。自动预算闸门由后续 ADR-0020 在独立执行闸门中推进；自动配额/降级和计费仍未在本 ADR 范围内实现。

### 3. 只读汇总接口

`GET /api/v1/workspaces/{workspace_id}/ai-usage?days=30&group_by=model|agent`

- 权限：`viewer+`；
- `days` 限制 1–365，`group_by` 只接受 `model` / `agent`；
- 按工作区和时间窗口过滤；不读其它工作区的行；
- 返回每组调用数、输入/输出/总 token、已计价成本、未计价调用数、平均延迟；
- 顶层返回 `priced_calls` 与 `cost_complete`。只有调用数 > 0 且所有调用都有价格时，`cost_complete` 才为 `true`。

成本不完整时，界面明确显示「部分未计价」或「未配置价格」，不会把已知的少量成本呈现为完整成本。

### 4. 索引与迁移

迁移 `8f2c1d7a9e40`：

- 增加上述四个可空列；
- 增加 `(workspace_id, created_at)`、`(workspace_id, model, created_at)`、`(workspace_id, agent_key, created_at)` 索引，支撑工作区时间窗汇总。

历史调用的 `agent_key` / `model_tier` 保持 `NULL`，在汇总中显示为 `unknown`；不尝试根据当前 Agent 配置反推历史归属。

### 5. 控制台

AI 团队新增「用量与成本」标签：

- 近 7 / 30 / 90 天；
- 按模型或按 Agent 切换；
- 展示调用、token、成本完整度与延迟；
- 明确标注「估算、非账单、未用于自动限流」。

## 明确不做

- 本 ADR 不做自动预算拦截、自动降级、计费、发票或供应商对账；预算闸门见 ADR-0020。
- 不做 live-model 质量评测；本 ADR 不改变 ADR-0015 的回归证据范围；
- 不做按 Agent 覆盖模型（需要独立的路由优先级与冲突规则，见 ADR-0018 的后续动作）；
- 不伪造历史调用归属：新列对旧数据为空，汇总如实标为 unknown。

## 验证

- 后端 **329 passed**，其中 Phase 15 专项 7 个：价格表可选/精确匹配、空表、真实行汇总、零调用、工作区隔离、参数校验、执行记录层级。
- 前端 **19 passed**；`tsc -b`、`oxlint`、`vite build` 通过。
- `alembic upgrade head` 与 `alembic check` 通过。
