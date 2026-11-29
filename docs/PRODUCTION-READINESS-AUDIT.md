# 生产就绪审计报告 — Phase 9（进行中）

审计时间：2026-11-29 · 代码基线：`94cdfb2`
方法：静态扫描（128 个 py 文件 / 15,932 行）+ 运行时探测（真实 HTTP 请求、并发、数据库直查）
原则：**只报告被实际复现的问题**，静态扫描命中的候选逐条人工核实，误报一律剔除。

## 严重度定义

| 级别 | 含义 |
|---|---|
| Critical | 会写入错误数据、或安全问题导致越权 |
| High | 功能不可用、任务永久卡死、用户无法完成流程 |
| Medium | 在特定条件下出错，有绕过办法 |
| Low | 卫生问题，不影响正确性 |

---

## 一、已确认并修复

### C-1 · Critical · 请求 1 条选题，写入 2 条
- **复现**：`generate-plan count=1` → 批准后 `topics` 表出现 2 行。
- **根因**：`persist_batch` 接收 `requested` 参数但**只存进批次记录，从未用于限制写入**。
  模型返回几条就写几条。
- **影响**：用户要求的数量与实际不符；批量生产时会被放大成成本与内容量失控。
- **修复**：循环内按 `requested` 截断，超出部分计入 `duplicates_dropped`。
- **验证**：`test_requested_count_is_enforced_not_just_recorded`；实测 `count=1` → 1 行。

### H-1 · High · 并发批准导致重复执行
- **复现**：两个线程同时 POST `/plans/{id}/approve`，返回 `[200, 409]`，但任务被执行两次。
- **根因**：`approve_plan` 是「读状态 → 判断 → 写状态」，无行锁；`idempotency_key`
  只做应用层查询，**数据库没有唯一约束**。
- **影响**：同一计划被执行两次，产生重复数据与重复计费。
- **修复**：
  1. `approve_plan` 改为条件更新（compare-and-set），只有 `awaiting_approval` 能被抢到；
  2. `agent_tasks` 增加**部分唯一索引** `(workspace_id, idempotency_key) WHERE key IS NOT NULL`；
  3. 创建任务前加 `pg_advisory_xact_lock`，把竞争变成等待而非报错。
- **验证**：实测并发批准 → 1 个任务、1 个批次、1 条选题。

### H-2 · High · 进程崩溃后任务永久卡死，计划无法恢复
- **复现**：手工造一个 `running` 且 `started_at` 为 3 小时前的任务 → 计划详情接口无法回收。
- **根因**：只有 `reconcile_stale_plans`（计划级），**没有任务级回收**。
  `_has_inflight_nodes` 看到 `running` 任务就认为「还在跑」，计划永远等下去。
- **影响**：服务重启/worker 崩溃后，相关计划无声卡住，界面无任何说明。
- **修复**：新增 `recover_orphaned_tasks`，超时（15 分钟，远高于 provider 120s 超时）任务
  标记 `failed` + `WORKER_LOST` + 中文原因，并通知计划重新推进；计划回收器先调它。
- **验证**：`test_phase9_recovery.py` 5 个用例（回收、不误杀、跨租户隔离、调用顺序）。

---

## 二、核实为误报（未修改）

| 扫描命中 | 结论 |
|---|---|
| 12 处 `db.get(...)` 未带 `workspace_id` | **误报**。均为「先经 workspace 校验拿到实体，再取它的关联对象」（如 `current_version(content)`、`resolve_brand(project_id)`），入口已校验。 |
| 4 个列表接口返回 200 | **误报**。跨租户请求返回 `total=0`（空数组），不是数据泄漏；但暴露出「列表接口无法区分空数据与越权」的体验问题，见 M-1。 |
| 3 处「硬编码密钥」 | **误报**。均位于测试文件，是测试用固定值。 |
| 取消任务未生效 | **误报**。`cancel_plan` 实测返回 `cancelled`，节点同步置为 cancelled。 |
| 无重试上限 | **误报**。校验修复 1 次、检索最多 2 次，均有硬上限。 |

## 三、待处理（按计划推进）

| 编号 | 级别 | 问题 | 状态 |
|---|---|---|---|
| M-1 | Medium | 列表接口对越权 workspace 返回 404，但 `total=0` 无法与「确实没数据」区分 | 待评估 |
| M-2 | Medium | `advance()` 中 `if node.task_type == "growth_review" and False:` 为死代码 | 待清理 |
| M-3 | Medium | 取消只在任务开始时检查一次，运行中取消不会中断已在跑的模型调用 | 待评估 |
| L-1 | Low | `README`/`TASKS` 与实际状态需要持续同步 | 持续 |

---

## 四、已核实为健康（正面证据）

- **租户隔离有效**：11 个越权探测，全部 404 / 空集；B 使用 A 的 workspace id 直接 404。
- **重试有硬上限**：校验修复 1 次、检索 2 次，无无限循环。
- **审批门禁完整**：缺 Brand DNA → 409；缺策略 → 409；缺指标 → 409。链路逐级拦截。
- **配置校验严格**：Brand DNA 缺 `identity` 时拒绝批准。
- **Prompt 无装饰符号**：有测试禁止 `✗/✓` 等会让 provider 返回空内容的字符。
