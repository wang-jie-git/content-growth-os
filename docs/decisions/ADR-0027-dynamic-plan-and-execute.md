# ADR-0027：有界动态 Plan-and-Execute

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：AI Director、工作流编排、计划审批、Agent 控制面
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.6、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0011-workflow-versions-and-revisions.md`、`docs/decisions/ADR-0013-director-command-center.md`

## 背景

ADR-0013 的 Director 只能从封闭动作目录中选择一个已登记工作流。固定拓扑可审计，但无法依据项目当前是否有已批准品牌、已批准策略、选题、内容或发布数据，决定下一步应做哪几项准备。此前仓库把动态 Plan-and-Execute 列为 V1.1+ 未交付能力。

直接让模型生成任意 DAG 会引入四个问题：步骤及依赖不可复现；模型可能伪造上游产出；步骤可能把只读分析变成写入、审批或发布；草案在批准前变化，导致批准的拓扑与实际执行不一致。本次只开放一个受约束的动态规划切片，不改变人工审批边界。

## 决策

### 1. 确定性草案，而非模型生成任意 DAG

- 服务端根据真实项目状态、已批准品牌画像、最新策略、选题数、内容数、已发布数和选题批次数生成草案；不调用模型。
- 草案版本为 `v2`，模式限定为 `auto`、`content`、`growth`。
- 动态步骤只能使用服务端登记在 `DYNAMIC_STEP_AGENTS` 中的只读任务类型，共 13 种：`research`、`strategy`、`audience`、`trend`、`competitor`、`topics`、`calendar`、`experiment`、`visual`、`quality`、`diagnose`、`growth`、`knowledge`。
- 一个草案必须包含 2–5 个步骤；重复步骤、未知步骤、缺失依赖与依赖环均返回 `422`。被停用的 Agent 不发明替代品，其步骤及失去依赖的后续步骤会被移除；剩余不足两步则整体失败关闭。
- 动态计划不写内容、不改变内容状态、不审批、不发布；这些动作继续走既有人工接口。

### 2. 草案只读、可过期

- `POST /director/dynamic-drafts` 是只读推导：不创建计划、任务、模板快照或业务数据，`viewer+` 可查看。
- `draft_id` 为 SHA-256，包含模式、草案版本、筛选前与筛选后的全部步骤、目的和依赖；项目状态、策略批准状态、选题/内容/发布计数或启用 Agent 导致的拓扑变化都会使旧草案失效。
- 创建计划时重新生成草案；`draft_id` 不匹配返回 `409`，调用方必须刷新，不得静默采用新的拓扑。
- `POST` 仅用于避免把目标说明和模式放进 URL，不表示副作用。

### 3. 真实 preflight 与人工批准

- 草案逐步骤检查已登记 Agent 的工具可用性，返回 `ready` / `blocked`、缺失工具与警告；`blocked` 草案可只读查看，但创建计划返回 `422`。
- 整体计划通过 `POST /director/dynamic-proposals` 创建，`editor+`；服务端在创建前固化 `agent_workflow_versions` 快照，并将计划保存为 `awaiting_approval`、全部节点为 `pending`、无 `ai_tasks`。
- 人工调用既有 `POST /plans/{plan_id}/approve` 后才进入现有 DAG 执行器；执行、失败、跳过、取消、预算与审计继续复用既有事实源。
- 审计记录 `director.dynamic_proposal_created`，包含 `draft_id`、模式、步骤键、模板 ID、研究步骤选择、真实 preflight 与警告。
- `POST /director/dynamic-nodes` 可把草案中的一个独立步骤保存为单步待批准计划；只有无上游依赖的步骤可以这样做。`research` 依赖仅可通过显式 `include_research=false` 移除；其他依赖返回 `422`，避免伪称上游产出已存在。审计为 `director.dynamic_node_created`。

### 4. 兼容固定工作流

`engine.create_plan(..., template=...)` 允许传入经 `_snapshot_for_template` 验证的派生模板，并要求模板键与 `workflow_key` 一致。固定 `WORKFLOWS` 路径不改变。Director 原有 `POST /director/proposals` 的封闭动作仍保留。

## 明确不做

- 开放式自主规划、任意用户上传 DAG 或模板；
- 自然语言 Workflow H 入口；
- 超过一轮的无人值守 Revision Loop；现有单轮 opt-in 返修仍要求逐轮人工决定与抽查；
- 自动写内容、自动审批、自动发布；
- 模型驱动的任务图规划或模型自行选择未登记工具；
- 多 Agent 并行规划、跨项目调度、预算自平衡与自动回归拦截；
- live-model 评测与 LLM-as-judge。

这些能力不能由本 ADR 推定授权；仍需独立 ADR、迁移与测试。

## 测试与已知边界

- `apps/api/app/tests/test_phase27_dynamic_planning.py` 覆盖草案只读性、模式差异、停用 Agent 后 fail-closed、`draft_id` 模式绑定、过期 `409`、preflight `422`、模板快照与审批前无任务、单步依赖拒绝、viewer 权限和审计。
- 前端测试覆盖草案展示、创建整体/单步计划及 viewer 隐藏写入口。
- 动态批准计划的节点结果取决于 Agent 的真实 schema 与工具；mock 测试环境缺少某些诊断 fixture 时，节点会按真实执行路径失败，测试不会伪造成功。因此“计划创建成功”与“全部步骤执行成功”是两个独立事实。
- 确定性规则不等于完整动态智能；它只解决“基于当前项目事实选择已登记的只读下一步”，不衡量规划质量。后续若引入模型规划，必须保留草案校验、快照、过期和人工批准四项约束。
