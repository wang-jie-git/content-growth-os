# ADR-0002 — 规范任务模型：以 `agent_tasks` 为唯一事实源

- 状态：已接受
- 日期：2026-11-29
- 关联：蓝图 §7.17/7.18、§27.14（要求实现前用 ADR 定案任务模型）

## 背景

蓝图同时描述了 `ai_tasks` / `ai_task_runs`（§7）与 `agent_task_plans` / `agent_task_nodes` / `agent_events` / `agent_usage_records`（§27.14），并在注释中要求「保留或迁移，不要重复任务事实源；实现前用 ADR 决定规范任务模型」。

## 决策

1. **`agent_tasks` 是唯一的任务事实源**。一个 AI 操作 = 一条 `agent_tasks` 记录，字段覆盖 §7.17 的全部内容（agent、模型、prompt 版本、状态、输入、输出、错误、耗时、token、成本）。
2. **`agent_task_runs`** 保存每次尝试（`attempt` 唯一），蓝图 §7.18 的 `ai_task_runs` 由它实现。
3. **`agent_events`** 为只追加的生命周期日志（queued / started / repair_attempted / succeeded / failed / cancel_requested / retry_requested）。
4. **`agent_usage_records`** 记录每次 provider 调用的 usage 与延迟，支持按 agent 聚合 KPI（§27.19）。
5. 多步编排（§27.6 任务图）落地为 `agent_task_plans` + `agent_task_nodes`，**节点是 `agent_tasks` 的视图汇总**，不是第二份任务记录。Phase 3 引入。
6. 不复建 `ai_tasks` 表；如需兼容旧客户端，只在 API 层做字段映射。

## 后果

- ✅ 一处写路径、一处查询，追踪不会分裂。
- ✅ 重试、取消、修复尝试都能定位到具体 run。
- ⚠️ 编排层需要在节点与任务之间做引用维护（Phase 3 实现）。
