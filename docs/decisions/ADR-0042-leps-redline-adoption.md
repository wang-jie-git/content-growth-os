# ADR-0042：LEPS 红线对照引进（只引条款，不搬架构）

- 状态：Accepted
- 日期：2026-12-17
- 影响范围：写入路径、级联标记、配置治理、预算与熔断、连接器安全、开发排期
- 相关文档：`docs/BLUEPRINT-V1.0.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0017-knowledge-reference-conflict-inspection.md`、`docs/decisions/ADR-0036-workspace-provider-credentials.md`、外部参照 `~/Desktop/leps-architecture/docs/architecture/LEPS-v1.9.md`

## 背景

LEPS（Local Execution & Publishing System，v1.9）是一套面向单商户的本地执行与发布架构规范，核心是十三条红线。CGOS（Content Growth OS）是面向内容增长的多租户平台。两者价值观同源（真实数据、人工审批、可审计、无假执行），但架构形态不同。

本次评估的问题是：能否把 LEPS 引进 CGOS。评估基于对两边代码与文档的实读，不是印象对比。

以下三处 LEPS 主张与 CGOS 已验收地基**直接冲突，不引进**：

| LEPS 主张 | CGOS 现状 | 判断 |
|---|---|---|
| 红线 3：单内核 + 按需 Skills，不提前堆砌硬编码 Agent | 23 个一等 Agent 注册表 + 固定工作流（蓝图核心） | 不搬。推翻它等于推翻 Phase 1 已验收地基 |
| 存储：默认 SQLite (WAL) 单机，明确不做多租户 | PostgreSQL + Redis + Celery，workspace 多租户隔离 | 不搬。形态不同，各用强项 |
| 前端：纯渲染器 + 状态画布 | React SPA 多路由页面 | 不搬 |

因此本 ADR 的立场是：**LEPS 的十三条红线作为 CGOS 的架构审计矩阵逐条对照，只补齐 CGOS 真实缺失的条款，不引入 LEPS 的运行时形态。**

## 对照结论（实测，逐条）

### 已满足——保持不动，不回改

| LEPS 红线 | CGOS 对应实现 |
|---|---|
| 1 单一事实源 | PostgreSQL 为唯一真相源；前端不做第二份业务状态，不写死假数据 |
| 4 关键动作必经审批门禁 | 内容需人工审批后才成 canonical；无假自动发布（Phase 7 验收项） |
| 5 三态可区分、配置异常显式告警 | 明确区分「有数据 / 无数据 / 获取失败」，分析只用真实指标 |
| 10 记忆只沉淀，AI 不得直改 kb | Knowledge Curator 产出 `proposed`，owner 批准后才进知识库 |

### 真实缺口——本 ADR 需要补齐（3 条）

**缺口 1：红线 2「唯一写入口」**
CGOS 现状：业务写入分散在各 domain service，`expected_version` / `op_id` / `op_fingerprint` 实测在 `apps/api/app` 中**零命中**。有局部幂等（内容支柱 by key、编排 idempotency_key），但不存在统一的受控写入口协议。
后果：并发写可能互相覆盖而无检测；重放请求可能产生重复副作用。

**缺口 2：红线 12「外部变化未核对，过期内容不得发出」**
CGOS 现状：`stale` 概念只存在于知识引用层（ADR-0017：知识条目过期 / 引用冲突 inspection）。**不存在业务对象级的级联标记**——品牌 DNA 改版后，已引用旧 DNA 生成的策略、选题、脚本、待发内容不会被标记 `needs_recheck`。
后果（现在就会痛）：Phase 2 品牌 DNA 一旦改版，引用旧版生成的内容没有任何拦截，可能带着过期事实被发布。

**缺口 3：红线 13「配置与库结构先校验后生效」**
CGOS 现状：只有导出包有 `EXPORT_SCHEMA_VERSION`。知识库、Agent 配置、AI 设置等受管对象没有统一的 `schema_version` 校验 + 快照 + 故障回落。
后果：坏配置可以静默生效；出错时没有「最后一份通过校验的快照」可回落。

### 部分具备——需要加固，不是新建（3 条）

| LEPS 红线 | CGOS 现状 | 加固方向 |
|---|---|---|
| 6 外部数据不可信 + 凭证不出后端 | 凭证侧已解决（ADR-0036，密钥只在服务端）；输出侧有 schema 校验 | 输入侧「外部文本不得作为指令」的防护未成文，接入外部连接器前需明确 |
| 7 对外执行限速、可熔断、可接管 | 已有搜索子进程熔断（`search_breaker_cooldown_seconds`，连续失败快失败） | 缺 per-连接器开关 + 全局紧急停止。V1.0 手工发布无对外执行面，V1.1 接连接器前必须补 |
| 8 三级模型成本预算 | 只有单级 `AiBudgetConfig`（max_tokens / max_cost_usd，见 `model_routing_schemas.py`） | 补 `per_agent_day` / `global_day` 两级。Agent 密集跑批量任务前必须补 |

### 实测修正（2026-12-17，动工前复核）

补 P1 前重新核对代码，发现对红线 13 的原判断过宽，据此收窄：

| 原判断 | 实测 | 结论 |
|---|---|---|
| 「受管配置没有校验」 | `AiRoutingConfig` / `AiBudgetConfig` 是 Pydantic 模型，`put_routing` 还额外对照部署上限逐项校验（max_tokens / timeout / 生产环境禁 mock / Agent 覆盖不超工作区上限） | **校验已存在**，不需要再造一层 |
| 「没有快照」 | `put_budget` / `put_routing` 的审计事件已记录 `from` / `to` 全量值 | **事实上有变更痕迹**，但不是一等快照，无法按对象回放 |
| 「只有 export 有 schema_version」 | 成立。`workspaces.settings` 的 `ai_routing` / `ai_budget` / `agent_regression_gate` 都没有版本标记；评测夹具里的 `schema_version` 是被**剥离**而非校验 | **真缺**：版本标记 + 未知版本拒绝 + 可回放快照 |

因此红线 13 的真实工作收窄为三件：给 `workspaces.settings` 的受管键加 `schema_version`；读到未知版本时拒绝静默使用并给出迁移路径；提供可回落的快照。**不新建校验层。**

## 决策

1. **采用条款对照引进，不采用架构移植。** LEPS 十三条红线成为 CGOS 的架构审计矩阵，逐条维护「满足 / 缺口 / 部分」状态。本 ADR 记录首次对照结果，后续新增或修改红线时同步更新。

2. **三条真实缺口纳入开发排期**，按「现在就痛」优先：
   - **P0（立即，Phase 2–7 存量代码加固）**：红线 12 业务对象级 stale 级联。
   - **P1（Phase 5–7 新功能同步落地）**：红线 13 受管配置治理；红线 2 统一写入口规范。
   - **P2（Phase 8 / V1.1 连接器开工前）**：红线 7 连接器开关与急停；红线 8 三级预算。
   - **P3（V1.1 接外部连接器时）**：红线 6 输入侧防护成文。

3. **红线 12 的最小实现范围**（本 ADR 授权，具体设计另开实现任务）：
   - 建立外部事实变更事件（品牌 DNA 改版、平台规则更新、参考账号数据变更）；
   - 沿引用链标记受影响对象 `needs_recheck`，并记录「是哪一次变更导致的」；
   - 审批与发布两处硬拦：未核对不得进入 canonical、不得发出；
   - 核对必须留依据，禁止一键全清，旧标记不物理删除、可回溯。

4. **红线 2 的最小实现范围**：
   - 对高危写（品牌 DNA 版本化、内容状态转移、审批、发布记录）建立统一写入口；
   - 每个写请求携带 `expected_version` + `op_id` + `op_fingerprint` + 审计落账；
   - 单次写请求保证单事务原子性。
   - 不做全量重构：低风险读改操作不强行迁入。

5. **红线 8 的最小实现范围**：在现有 `AiBudgetConfig` 之上增加 `per_agent_day` 与 `global_day` 两级配额，超限置 `failed` 或暂停并告警，**不自动无限重试**。

6. **不引入 LEPS 的运行形态**：不改存储引擎、不改多租户模型、不把 Agent 注册表改成单内核 + Skills、不改前端架构。

7. **LEPS 仓库不动。** `~/Desktop/leps-architecture` 归架构规范维护流程，本 ADR 只引用其条款文本，不修改其内容。

## 明确不做

- 不把 CGOS 的 23 Agent 架构改成 LEPS 的单内核 + Skills 架构；
- 不把 PostgreSQL 换成 SQLite，不取消多租户隔离；
- 不为对齐红线 2 而全量重写所有 domain service 的写入路径；
- 不在本 ADR 中实现级联、写入口、预算或熔断的代码；
- 不声称 CGOS 已完全满足 LEPS 十三条红线——本 ADR 明确记录了 3 条缺口与 3 条部分具备；
- 不把 LEPS 的 `kb/` + `skills/` 文件形态直接搬进 CGOS（CGOS 对应能力是 Knowledge 域与 Agent Registry）。

## 后果

- CGOS 获得一份可审计的架构红线矩阵，缺口显性化并排期，不再是隐性技术债。
- 红线 12 落地后，品牌改版会正确污染下游内容并被拦截——这是当前最实际的收益（Phase 2 已完成的品牌中心会立刻受益）。
- 红线 2 / 13 落地会带来写入路径与配置加载的改造成本，但都限定在高危写与受管配置范围，不扩散到全仓库。
- 红线 7 / 8 挂在 V1.1 连接器里程碑前，避免「先把连接器做出来再补安全」的返工。
- 本 ADR 不改变任何现有对外行为；它约束的是后续开发。
