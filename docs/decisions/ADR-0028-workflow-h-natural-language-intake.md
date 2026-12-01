# ADR-0028：受约束的 Workflow H 自然语言指令入口

- 状态：已接受，V1.1 Phase 24
- 日期：2026-12-02
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.6 / §27.15、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0013-ai-director-command-center.md`、`docs/decisions/ADR-0027-dynamic-plan-and-execute.md`、`docs/architecture/api-contract.md`

## 背景

ADR-0013 让 Director 只能从服务端封闭动作目录创建计划，ADR-0027 让服务端可以基于真实项目事实生成只读动态草案。两者仍要求操作者先选动作或模式，无法直接输入“帮我审一下这条脚本并给出返修建议”这类目标。

直接让模型生成任务图会带来不可复核的拓扑、伪造依赖、未经授权的写操作、预算失控以及批准内容漂移等问题。因此 Workflow H 只新增**自然语言解析与预览**，解析结果必须展示给操作者，再由操作者确认创建普通 `awaiting_approval` 计划。

## 决策

### 1. 真实模型解析，但只生成结构化意图

- `POST /director/workflow-h-previews` 由 `editor+` 发起，经过 AI 请求限流、工作区模型路由、工作区预算校验和用量记录。
- 解析使用专用任务类型 `workflow_h_intent` 与严格的 `WorkflowHIntentDraft` Schema。模型仅可输出 `kind`、`action`、`dynamic_mode`、`objective`、`reason`、`missing_fields`；Schema 禁止额外字段。
- 模型不能提交 `workflow_key`、Agent、拓扑、依赖、步骤、UUID、审批或发布标志。
- 解析本身创建一个可审计的 `AgentTask`，但**不创建业务计划或业务任务**；响应以 `creates_business_plan=false`、`creates_business_tasks=false` 明示这一点。

### 2. 封闭结果类型与动作目录

`kind` 仅允许：

- `action`：映射到 `director.ACTIONS` 中已登记的动作；未知动作返回 `422`，不尝试相近动作；
- `dynamic`：由服务端 `build_draft` 生成模式受限的动态草案，提交给操作者审阅；
- `clarification`：缺少项目、内容或明确指令时必须请操作者补充；
- `blocked`：发布、自动批准、修改权限、任意拓扑、无界循环等越权或无法安全表达的目标。

动作目录对模型只暴露 `action`、标签、是否需要项目和内容；不暴露工作流键。需要项目的动作必须在请求中显式提供 `project_id`。需要内容引用的动作必须显式提供 `project_id + content_id`；系统绝不从自然语言描述、搜索或“最新内容”推断目标。

### 3. 双层人工门禁与绑定令牌

1. **解析预览**：只读。动态结果展示服务端生成的步骤、目的、依赖、preflight 与警告；动作结果展示动作、目标和理由。
2. **显式确认**：操作者调用 `/workflow-h-confirmations/actions` 或 `/workflow-h-confirmations/dynamic`，只创建 `awaiting_approval` 计划。
3. **计划审批**：仍须调用既有计划批准接口。确认不会启动执行、写入业务产物、批准内容或发布。

绑定令牌为 SHA-256，覆盖操作者审阅的指令、显式项目/内容、动作或动态模式、服务端草案 ID、目标及（内容动作）当前脚本版本。确认时重新计算并校验：

- 换项目、换内容、换动作、换模式、换草案或改目标均返回 `409`；
- 内容动作的当前脚本版本在预览后变化返回 `409`，必须重新解析；
- 动态草案因项目事实变化而过期时，`draft_id` 校验返回 `409`；
- 归档项目、跨项目内容及跨工作区引用返回 `404/409`，不静默回退。

### 4. 权限、预算与审计

- `viewer` 不能发起模型解析（避免消耗预算），预览和确认都需要 `editor+`。
- 解析复用 `create_task` 的预算与路由钩子；预算不足返回 `409 AI_BUDGET_EXCEEDED`，且不创建任务。
- 响应 `preview_task` 返回任务 ID、状态、Provider、模型、token 与可核验成本。
- 每次成功预览写 `director.workflow_h_previewed` 审计事件，包括结果类型、动作/模式、草案 ID、绑定摘要和 `business_plan_created=false`。

## 明确不做

- 模型自主规划任意 DAG、任意模板上传、无限循环或自动 Revision Loop；
- 自然语言直接批准、发布、改内容状态、改权限、改预算；
- 隐式选择“最新内容”或根据语义猜测目标 UUID；
- 多轮无人值守对话、自动返修或自动回归拦截；
- 模型自行挑选未登记 Agent/工具；
- 不由 `workflow_h_intake` 增加业务角色：它只解析意图，不执行业务动作；
- 将解析成功宣传为计划执行成功。

这些能力仍需独立 ADR、迁移、测试与校准；本 ADR 只覆盖上述受约束入口。

## 测试

`apps/api/app/tests/test_phase28_workflow_h.py` 覆盖：

- 正常动作解析只新增解析任务、不新增计划，并写审计；
- 未知动作 fail closed；
- 内容动作缺少内容时不能猜测最新内容；
- 动态结果来自服务端草案且步骤形状受限；
- 确认只生成 `awaiting_approval` 计划、不自动执行；
- 换项目/动作、动态模式改绑返回 `409`；
- 内容版本变化后确认返回 `409`；
- viewer 返回 `403` 且不新增任务；
- 预算门禁拒绝解析。

前端 `apps/web/src/pages/ai-team/WorkflowH.test.tsx` 覆盖请求只重放预览绑定、不提交步骤或工作流键，以及 viewer 隐藏模型解析入口。当前测试使用注入的 mock provider；真实 Provider 的指令分类准确率仍需在试运营数据上另行评测，不能由单元测试推定。
