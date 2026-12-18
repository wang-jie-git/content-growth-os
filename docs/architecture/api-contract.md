# API 契约 v1（实际实现）

Base：`/api/v1`。认证：`Authorization: Bearer <access_token>`。工作区：路径 `{workspace_id}`（可选 `X-Workspace-Id` 头，必须与路径一致，否则 403）。

## 响应约定
- 列表：`{"items": [...], "next_cursor": null, "total": n}`
- 分页：所有列表统一接受 `limit`（默认 20、最大 100）与 `offset`（默认 0、最小 0）；`total` 是筛选后的真实条数，`next_cursor` 是下一页的 `offset` 字符串，最后一页为 `null`。超出范围返回 `422`。前端需要完整集合做本地筛选时显式请求 `limit=100`，并在数据超过 100 条时改用服务端筛选/分页。
- 错误：`{"error": {"code": "...", "message": "...", "details": {}}}`
- 长任务：`202 {"task_id","status","poll_url"}`

## 错误码
`VALIDATION_ERROR(422)` `UNAUTHORIZED(401)` `FORBIDDEN(403)` `NOT_FOUND(404)` `CONFLICT(409)` `INVALID_STATE_TRANSITION(409)` `RATE_LIMITED(429)` `AGENT_TOOL_DENIED(403)` `PROVIDER_ERROR(502)` `RATE_LIMITER_UNAVAILABLE(503)` `INTERNAL_ERROR(500)`

## 认证与工作区
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | 建账号 + 自动建工作区（owner），返回令牌对 |
| POST | `/auth/login` | 返回令牌对 |
| POST | `/auth/refresh` | 轮换：旧 refresh 立即失效 |
| POST | `/auth/logout` | 撤销 refresh |
| PATCH | `/auth/me` | 修改个人资料（显示名称）|
| POST | `/auth/password-reset/request` | 申请重置链接；按客户端地址限流；始终返回同一提示，不暴露邮箱是否存在（ADR-0040） |
| POST | `/auth/password-reset/confirm` | 用单次令牌设置新密码；成功后撤销该用户全部 refresh token |
| POST | `/auth/change-password` | 已登录修改密码，需当前密码；成功后撤销该用户全部 refresh token |
| GET | `/auth/me` | 用户 + 所属工作区与角色 |
| GET | `/workspaces` | 我的工作区列表 |
| POST | `/workspaces` | 新建工作区 |
| GET/PATCH | `/workspaces/{id}` | 读取 / 修改（owner·admin） |
| GET | `/workspaces/{id}/members` | 成员列表（admin+，ADR-0024） |
| POST | `/workspaces/{id}/members` | 将已注册账号加入工作区（admin+；body `{email, role}`；201；重复 409） |
| PATCH | `/workspaces/{id}/members/{user_id}` | 修改成员角色（admin+；body `{role}`；owner 不可变更） |
| GET | `/workspaces/{id}/audit-events?entity_type=&action=&limit=&offset=` | 工作区审计日志（admin+） |
| GET | `/workspaces/{id}/export` | 工作区业务数据 JSON 附件（admin+，ADR-0022）；不含凭据、成员邮箱、AI 快照或素材文件字节；写 `workspace.exported` 审计 |

## AI 运行时
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/workspaces/{id}/ai-tasks` | 创建任务；`Idempotency-Key` 头去重；`editor+` |
| GET | `/workspaces/{id}/ai-tasks?status=&agent_key=&task_type=&limit=&offset=` | 任务列表（`agent_key`、`task_type`、`status` 可组合筛选；`total` 为筛选后真实条数；`next_cursor` 为下一页 offset） |
| GET | `/workspaces/{id}/ai-tasks/stats` | 按状态计数 |
| GET | `/workspaces/{id}/ai-tasks/{task_id}` | 任务详情 |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/runs` | 尝试记录（含上下文快照） |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/events` | 生命周期事件 |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/usage` | provider 用量 |
| POST | `/workspaces/{id}/ai-tasks/{task_id}/retry` | 仅 failed；受 max_attempts 限制 |
| POST | `/workspaces/{id}/ai-tasks/{task_id}/cancel` | queued 立即取消；running 协作式取消 |
| GET | `/workspaces/{id}/agents` | Agent 目录；`enabled` 反映工作区级启停（无覆盖记录视为启用） |
| PATCH | `/workspaces/{id}/agents/{agent_key}/enabled` | admin+ 工作区级启停；body `{"enabled": bool}`；系统 Agent 不可停用；切换写审计 |
| GET | `/workspaces/{id}/agents/{agent_key}/schema` | 输出 JSON Schema |
| GET | `/workspaces/{id}/tools` | 工具注册表 |
| POST | `/workspaces/{id}/tools/{tool_key}/policy-check` | 只解释是否允许，不执行 |

## 内容工作室
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/workspaces/{id}/contents/{content_id}/versions/{version_id}/restore` | 恢复旧快照=创建新版本（`201`）；历史版本不改写；`editor+`；无版本 `409` |
| POST | `/workspaces/{id}/contents/{content_id}/ai-action` | 局部 AI 优化提案（`201` 返回 PlanDetail，`awaiting_approval`，批准后才调用模型）；`editor+`；无版本 `409`，分段越界 `422` |
| POST | `/workspaces/{id}/contents/{content_id}/generate-variants` | 生成 2–4 个脚本变体提案，不写版本；采用时再 `POST …/versions`；`editor+`；无版本 `409` |

`ai-action` 请求体：
```json
{"action": "rewrite_section", "target_section_index": 0, "instruction": "更口语"}
```
`action` 允许值：`rewrite_section` `strengthen_hook` `shorten` `add_evidence_placeholder` `change_tone` `rewrite_cta`。
`rewrite_section` 必须带 `target_section_index`（0 基，针对当前版本分段）。
`generate-variants` 请求体：`{"count": 3, "instruction": "可选，最多 800 字"}`，`count` 取 2–4。

## 内容审核闭环（§6.6 / §7.19）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/workspaces/{id}/contents/{content_id}/reviews?decision=&version_id=&limit=&offset=` | 审核记录，按创建时间倒序；`total` 为筛选后真实条数；响应额外含 `summary` |
| POST | `/workspaces/{id}/contents/{content_id}/reviews` | 记录人工审核（`201`，`editor+`）；请求缺省 `version_id` 时绑定当前版本；不会自行改变内容状态 |
| POST | `/workspaces/{id}/contents/{content_id}/script-review` | 为当前版本创建 `content_auditor` 审核提案（`201` 返回 PlanDetail，`awaiting_approval`）；批准计划后才调用模型，`editor+` |

`summary` 字段：`current_version_id`、`latest`（当前版本最新一条审核或 `null`）、`approval_ready`、`approval_blockers[]`。

审核边界：
- 每条审核都绑定一个内容版本；只取**当前版本**的最新结论判断是否可批准。保存任何新版本都会重新打开审核，旧版本审核不能放行新版本。
- `POST …/status {"status":"approved"}` 要求当前版本最新审核的 `decision=approved`，否则 `409`，`error.details.blockers` 给出具体原因。
- `latest` 是 `needs_revision` 或 `rejected` 时禁止批准；记录人工审核本身不会把内容推进到 `approved`。
- AI 审核由 `content_auditor` 的 `script_review` 任务完成：任务输入在运行前固定 `content_id`、`version_id`、脚本 SHA-256；若模型运行期间脚本已更新，结论仍留在任务里，但不会挂到当前版本，也不会放行批准。
- AI 输出 `pass/revise/block` 映射为审核记录 `approved/needs_revision/rejected`；最终批准仍必须由人调用内容状态接口。

人工审核请求体：
```json
{"decision": "approved", "review_type": "quality", "version_id": "<可选，缺省为当前版本>", "score": 4.2, "findings": ["钩子清楚"], "notes": "人工确认"}
```
`decision` 允许值：`approved` `needs_revision` `rejected`；`review_type` 允许值：`brand` `quality` `factuality` `safety` `user`；`score` 为 `0–5`（可选）；`findings` 最多 50 条字符串。

## 工作流模板与人工返修（V1.1 Phase 4A）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/workspaces/{id}/plans/{plan_id}` | 计划详情；含 `workflow_template` 摘要与只读 `revision_suggestion`；`viewer+` |
| POST | `/workspaces/{id}/plans/{plan_id}/revisions` | 按最新审核结论人工发起一轮返修（`200`）；`editor+`；请求体 `{"note": "可选，最多 1000 字"}`；不可返修返回 `409` |

- `plan.workflow_template_id`、`plan.workflow_template_sha256` 与 `workflow_template{id,workflow_key,version,content_sha256,source}` 标识计划创建时绑定的不可变快照。模板在工作区内按内容 SHA 复用；执行前模板缺失、哈希不一致或拓扑非法时拒绝继续，不回退到最新代码模板。
- 模板只能由服务端已登记的 `WORKFLOWS` 或 ADR-0027 的受控动态草案快照产生；客户端不能提交或覆盖模板 ID、SHA、步骤。不提供模板上传或任意拓扑编辑 API。
- `revision_suggestion` 字段：`eligible`、`verdict`（`pass/revise/block/pending`）、`rounds_used`、`max_rounds`（旧模板为 `3`，有界循环模板为 `1`）、`next_round`、`reason`、`content_id`、`content_status`、`latest_revision_node`、`latest_revision_node_id`，以及可选的 `loop`。
- `loop` 字段（仅 `script_revision_loop`）：`enabled`、`stage`（`initial_review/revision_decision/revision/re_review/awaiting_next_cycle/human_spot_check/stopped/cancelled/failed`）、`round`、`max_rounds`、`awaiting_decision`、`last_verdict`、`automatic_revision`、`stop_reason`。`automatic_revision` 仅在该计划审批时显式预授权最多 2 轮返修时为 `true`。它由服务端计算，前端不能自行推断。
- 仅当计划已 `succeeded`、最新审核结论为 `revise`、审核针对当前脚本版本、内容仍可编辑且未达上限时 `eligible=true`。`block/pass`、内容已批准/发布、审核后有新版本、上一轮返修尚未重新质检或达到上限时均为 `false`，并在 `reason` 说明原因。
- 返修是**人工批准动作**：一次调用向已结束的计划追加一个 `script_action` 节点，并要求 `script_writer` 产出新脚本版本；计划目标和 `content_id` 不变。返修产出仍是 `draft`，不会批准、发布或跳过审核。
- 同一审核结论只能发起一次返修；重复请求返回 `409`。当前**不会自动重跑审核**，返修后必须重新质检新版本才能进入下一轮；最多 3 轮。用户 `note` 只写入审计，不进入模型指令；模型仅接收服务端审核证据。
- 该能力不包含自动 Revision Loop 或 23-Agent 完整团队；动态规划与受约束 Workflow H 已分别由 ADR-0027 / ADR-0028 约束落地，完整 Agent Native 仍属 V1.1+ 路线（见 ADR-0008 / ADR-0011）。

### 有界审核返修循环（V1.1 Phase 6，ADR-0014）

- Director 动作 `script_revision_loop` 映射到服务端登记的固定模板 `review → revision → re_review`，opt-in 时最多追加固定第 2 轮 `review-r2 → revision-r2 → re_review-r2`；仅接受 `content_id` 明确引用，不接收客户端拓扑或轮次。
- 首轮审核须为 `revise` 才令 `eligible=true`，计划为 `paused`、`loop.stage=revision_decision`；此时没有返修任务。人工调用 `POST /plans/{id}/revisions` 后才写入批准标记并推进唯一一轮 `script_action`；重复调用返回 `409`。
- 返修产出的新 AI 草稿由 `re_review` 精确复查；若返修未产出新版本，复查节点失败，绝不复用旧版本审核。默认（未 opt-in）复查结束后计划再次 `paused`（`loop.stage=awaiting_next_cycle`），继续返修必须人工另建计划。
- 显式 opt-in（`auto_revise=true`）时，审批人在批准**当前这份**已审核计划时预批准**恰好一轮**返修：首审 `revise` 后自动执行 `script_action`，然后强制 `re_review`，结束时 `loop.stage=human_spot_check`、`loop.automatic_revision=true`、`stop_reason=null`。不会被自动批准、发布，也不会进入第 2 轮；非 opt-in 循环仍逐轮人工决定。
- 计划状态 `paused` 是人工门禁，不是完成；复查后不会自动继续、自动批准或发布。viewer 可读详情，但不能请求返修（`403`）。循环模板不允许 `max_rounds > 1`。

## Workflow H 自然语言入口（V1.1 Phase 24，ADR-0028）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/workspaces/{id}/director/workflow-h-previews` | 解析自然语言为封闭动作/服务端动态草案/澄清/阻断；`editor+`；调用模型并记录预算/用量；不创建业务计划或任务 |
| POST | `/workspaces/{id}/director/workflow-h-confirmations/actions` | 按预览令牌确认动作，只创建 `awaiting_approval` 计划（`201`）；`editor+` |
| POST | `/workspaces/{id}/director/workflow-h-confirmations/dynamic` | 按草案令牌确认服务端动态拓扑，只创建 `awaiting_approval` 计划（`201`）；`editor+` |

预览请求体：`{"instruction": "...", "project_id": "<UUID>", "content_id": "<UUID>"}`。`project_id` 与 `content_id` 只在操作者显式选择时发送；内容动作必须同时提供两者。预览响应包括 `kind`、`action`、`dynamic_mode`、`objective`、`reason`、`missing_fields`、`draft_id`、`steps`、`warnings`、`binding_sha256`、`content_version_id`、`preview_task`，并固定声明 `creates_business_plan=false`、`creates_business_tasks=false`、`requires_human_confirmation=true`、`requires_plan_approval=true`。

确认请求必须原样回放预览中的指令、项目/内容、动作或模式、目标、`binding_sha256`，并携带 `draft_id`（动态）或 `content_version_id`（内容动作）。`binding_sha256` 不匹配、内容当前版本变化、草案过期或引用被改绑时返回 `409`；未知动作返回 `422`；viewer 返回 `403`。确认本身不启动执行，计划仍须走既有 `POST /plans/{id}/approve`。

## 内贸/外贸项目与 Workbench 只读连接器（ADR-0043）

项目创建/更新/输出增加可空字段 `market`（`domestic` / `asia` / `africa` / `latam` / `middle_east` / `global`）、`locale`（如 `zh-CN` / `en-US` / `ar-SA` / `es-ES` / `pt-BR`）与 `buyer_type`（`b2b_importer` / `distributor` / `retailer` / `end_consumer` / `other`）。`primary_platform` 允许外贸平台 `tiktok`、`facebook`、`youtube`、`instagram`、`reddit`、`linkedin`、`website`，并保留原国内平台与 `other`。未指定 locale/market 时保持简体中文默认行为；无真实平台连接器时发布准备继续返回 `blocked/no_connector`。

连接器 `smart_trade_workbench` 以 MCP 只读方式接入智能外贸工作台：仅允许 `wb_state`、`wb_skills_list`、`wb_skill_preview`、`wb_skill_run`；`dispatch_task`、`propose_action`、`wb_skill_install` 和 `*` 在发请求前拒绝。连接器默认关闭，需工作区显式开启并配置 token；失败按 `bad_request` / `unavailable` / `invalid_response` 返回，不产生假成功。Workbench 的审批与发布状态是权威，CGOS 不自动发布。

品牌来源预览：`POST /workspaces/{id}/connectors/smart_trade_workbench/brand-sources`（`viewer+`）调用上述只读 `wb_state`，按产品线的 `brand` 聚合候选品牌；没有品牌字段的产品以产品自身名称作为候选，缺失字段保持为空。响应只返回人工审阅所需字段（产品、内容策略、当前工作区映射），不返回成本价、媒体载荷或正文，并固定声明 `read_only=true`、`requires_human_confirmation=true`。该接口不创建 Brand、不生成 Brand DNA 草稿，也不调用任何 Workbench 写工具；前端只允许“带入新建品牌表单”，创建和 DNA 审批仍由人工完成。

## AI Director 受控提案（V1.1 Phase 5）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/workspaces/{id}/director/actions` | 封闭动作目录；`viewer+`；每项含 `key`、`label`、`workflow_key`、`needs_project`、`needs_content` |
| POST | `/workspaces/{id}/director/proposals` | 创建待批准计划提案（`201`）；`editor+`；见下方请求体 |
| GET | `/workspaces/{id}/director/plans?limit=&offset=` | 工作区全部计划，按创建时间倒序；`viewer+`；`total` 为真实条数 |
| GET | `/workspaces/{id}/director/approvals` | 待处理的计划审批；`viewer+`；最多 50 条 |

请求体：
```json
{"action": "script", "objective": "为下月通勤裤系列写一组脚本", "project_id": "<UUID>", "content_id": "<可选 UUID>", "auto_revise": false}
```

- `action` 只允许 `strategy`、`topics`、`script`、`production`、`growth_review`、`diagnose`、`knowledge`、`script_review`、`script_revision_loop`、`audience`、`calendar`、`experiment`、`experiment_review`、`visual`、`repurpose`、`platform_format`、`community`、`quality_audit`、`trend_research`、`competitor_analysis`、`director_brief`、`strategy_quality_review`（共 22 个）；非法值返回 `422`，`details.allowed_actions` 列出可用动作。
- 除 `director_brief` 外均要求 `project_id`；不属于当前工作区返回 `404`，已归档项目返回 `409`。`director_brief` 是工作区级下一步建议，不需要项目。
- 成功响应含 `plan_id`、`status`、`workflow_key`、模板版本与 SHA、`detail_url`、`project_id`、`auto_revision_at`、`auto_revision_estimate`。`detail_url` 指向该计划在 `/director/plans` 分页列表中的条目（目录本身也是检查计划的入口）；`project_id` 为 `null` 时没有项目页可跳转。
- `auto_revise=true` 仅接受 `script_revision_loop`，否则 `422`。创建时会先按 `script_writer` 的工作区预算预检，并在 `auto_revision_estimate` 记录最多 2 次 writer 调用的上限（当前 8000 tokens）；不足返回 `409 AI_BUDGET_EXCEEDED` 且不生成计划。每次自动续轮前重新检查真实 usage 与价格，不足或无法核实即停在人工抽查。计划响应 `plan.auto_revision_at` 是审批证明：节点上的 `auto_approved` 标记单独无效，且审批时才刷新该时间。
- `script_review`、`script_revision_loop`、`visual`、`repurpose`、`platform_format` 必须提供 `content_id`，且内容必须属于指定项目；服务端把该 ID 直接写入计划目标，计划节点不覆盖它，也不从「最新内容」推断。
- 提案只映射到服务端已登记的 `WORKFLOWS` 并绑定不可变模板快照；客户端不能提交 `workflow_key`、步骤、依赖、Agent、模板 ID 或 SHA。响应 `status=awaiting_approval`。
- **创建提案不调用模型、不产生 `ai_tasks`、不批准或发布**。批准仍调用既有 `POST /plans/{plan_id}/approve`，执行复用既有计划节点和 `ai_tasks`。
- Command Center 的内容动作从所选项目的真实内容列表中选择，切换项目会清空内容选择；空选择不会提交 `content_id`，也不会偷偷绑定最新内容。运行态自检卡片只展示真实的成功 `runtime_probe` 任务；编辑者可在卡片中显式发起一次真实 provider 调用，该调用会计量与受预算闸门约束，不会在 API 启动时自动执行。
- 这是受控提案入口；有界动态草案见下节。任意用户提交的任务图、模型自主规划、Workflow H、无人值守多轮返修与跨项目日程编排仍属 V1.1+ 后续范围。唯一的自动返修是上文所述的显式 opt-in 单轮、强制复查、人工抽查。

## AI Director 有界动态计划（V1.1 Phase 23，ADR-0027）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/workspaces/{id}/director/dynamic-drafts` | 从真实项目事实生成只读草案；`viewer+`；无计划/任务/业务写入 |
| POST | `/workspaces/{id}/director/dynamic-proposals` | 将完整草案固化为待批准计划；`editor+`；`201` |
| POST | `/workspaces/{id}/director/dynamic-nodes` | 将草案中一个无上游依赖的步骤固化为待批准计划；`editor+`；`201` |

草案请求体：
```json
{"project_id": "<UUID>", "mode": "auto"}
```
`mode` 只允许 `auto`、`content`、`growth`。响应包含 `draft_id`、`rationale`、2–5 个 `steps`（键、标签、目的、Agent、任务类型、依赖、逐步骤 preflight 与缺失工具）、整体 `preflight`、`next_action`、真实 `facts`、`warnings`，以及 `read_only=true`、`creates_tasks=false`。项目不属于当前工作区返回 `404`；归档项目、可用 Agent 不足以组成两步计划或非法依赖返回 `409`/`422`。

提案与单步请求体：
```json
{"project_id": "<UUID>", "draft_id": "<64 位 SHA-256>", "objective": "审核并推进下一步", "mode": "auto", "include_research": true}
```
单步请求额外包含 `step_key`。

- `draft_id` 绑定模式、草案版本和步骤拓扑；项目状态、品牌/策略批准状态、选题/内容/发布计数或启用 Agent 变化后旧草案返回 `409`。调用方必须刷新草案，不能静默采用新拓扑。
- 草案 preflight 为 `blocked` 时仍可查看，但创建计划返回 `422` 与缺失工具；工具可用性由真实注册 Agent 的 `unavailable_tools` 判定，不伪造为 `ready`。
- 整体计划只能使用服务端登记的 13 个只读步骤，且不允许客户端提交 `workflow_key`、Agent、任务类型、依赖或模板。创建时固化工作流模板快照；计划为 `awaiting_approval`，节点全为 `pending`，无 `ai_tasks`。
- `include_research=false` 只用于移除草案中的 `research` 步骤；这不会凭空补齐其他依赖。单步计划只在所选步骤无剩余上游依赖时允许，否则返回 `422`。整体计划至少两步。
- 人工审批仍使用既有 `POST /plans/{plan_id}/approve`。创建草案/提案不写内容、不改变内容状态、不审批、不发布；执行与失败/跳过继续使用既有节点、任务和预算事实源。
- 前端“动态草案”页展示项目事实、草案理由、依赖、preflight、缺失工具与警告；viewer 只读，editor+ 才能创建待批准计划。

## 工作台（Phase 10）
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/workspaces/{id}/dashboard` | 蓝图 §6.1 工作台摘要；按工作区隔离，所有数字来自已保存记录 |

响应字段：`taken_at`；`active_projects[]`（`planning/active/paused`，最多 6 项）；`week{start,published,upcoming_publishes}`（工作区时区周一至周日）；`pipeline`（尚未有发布记录的未归档内容按状态计数）；`post_review`（已有发布记录的内容按 `published/analyzed` 计数）；`next_actions[]`（`overdue_publish` / `needs_review` / `in_production` / `publish_preparation`，含 `content_id`、`title`、`at`）；`recent_contents[]`（最近更新 6 条；`latest_metric_views` 仅来自关联发布记录的单条指标，账号级导出不归因于内容，无单条指标为 `null`）；`insight`（最新的 `new` 洞察，含 `title`、`confidence`、`project_id`，没有则为 `null`）。视图权限为 `viewer+`。

## 版本化 Agent Skills（V1.1 Phase 2，仅后端）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/workspaces/{id}/agent-skill-catalog` | 蓝图 §27.5 登记的全部 Skill 键（当前 25 个）；`viewer+` |
| GET | `/workspaces/{id}/agent-skills?skill_key=&limit=&offset=` | 工作区内的 Skill 版本，按 `skill_key`、版本倒序；`viewer+` |
| POST | `/workspaces/{id}/agent-skills` | 创建一个不可变 Skill 版本（`201`）；`admin+` |
| GET | `/workspaces/{id}/agent-skills/{skill_id}` | Skill 完整契约（指令、schema、rubric、示例）；跨工作区 `404` |
| GET | `/workspaces/{id}/agent-skill-bindings?agent_key=&limit=&offset=` | Agent 的 Skill 允许列表；`viewer+` |
| POST | `/workspaces/{id}/agent-skill-bindings` | 绑定一个 Skill 版本到已注册 Agent（`201`）；`admin+` |
| PATCH | `/workspaces/{id}/agent-skill-bindings/{binding_id}` | 只修改 `enabled`；`admin+`；跨工作区 `404` |

创建 Skill 请求体示例：
```json
{
  "skill_key": "hook-pattern-analysis",
  "version": 1,
  "title": "钩子模式分析",
  "instruction": "先写一句可验证的钩子，再给三段方法。",
  "output_schema_name": "script",
  "input_schema": {"type": "object", "properties": {"topic": {"type": "string"}}},
  "rubric": {"must": ["钩子具体", "不使用空泛口号"], "reject": ["编造数字"]},
  "examples": [{"input": {"topic": "通勤裤"}, "note": "只示意输入"}]
}
```

- `output_schema_name` 只能是 `content_strategy`、`topic_batch`、`script`、`script_review`，其 JSON Schema 由服务端按已注册 Pydantic 输出生成；客户端不能提供或覆盖哈希，`content_sha256` 由服务端计算。
- 同一 `(workspace_id, skill_key, version)` 已存在时返回 `409`；修改内容必须创建新版本。未登记键、未知 schema、代码/`$ref` 扩展、HTML 注入片段或客户端 `content_sha256` 返回 `422`。
- 绑定要求 Agent 存在，且 Skill 输出 schema 与 Agent 的任务类型兼容；不兼容或未知 Agent 返回 `422`，跨工作区 Skill 返回 `404`，重复绑定返回 `409`。绑定不会改变 Agent 的工具、上下文、预算、审批或内容状态。
- 运行时只加载 `enabled=true` 的绑定，按 `skill_key`、版本稳定排序后附在系统提示词中；实际加载的版本和哈希写入 `agent_task.input_json._skill_snapshot`。
- `agent_versions.config_json.contract.skill_fingerprints` 记录启用 Skill 的版本与哈希；绑定启停或新的 Skill 版本会改变 Agent 版本指纹。离线评测严格使用快照中的 Skill 集合，当前绑定已漂移时返回 `422`，不会混用新绑定。

### 跨版本回归比较（V1.1 Phase 7）

- 比较对象必须是当前工作区内的两份 `succeeded` 评测记录，且 `case_count > 0`、`agent_version_id` 不同。同一运行、同一版本、运行中/失败、跨套件或 rubric/模型口径不一致一律 `422`，不会静默挑选最近两次。
- 逐用例按 `case_key`、逐检查项按 `check` 对齐；状态为 `unchanged` / `improved` / `regressed` / `added` / `removed`（顶层汇总为 `unchanged` / `changed` / `regressed`）。任一检查项由通过变为失败即判该用例 `regressed`，不以平均分掩盖退化。
- 响应包含双方不可变版本的 `fingerprint`、通过/失败差值与 `average_score_delta`，以及每个用例的检查项前后状态；用例哈希必须与固定套件一致，否则 `422`。
- 该接口只读取已持久化结果，不重新调用 provider、不修改评测/版本、不写审计；`regressed` 是回归证据，不是部署或发布门禁。

## Agent 反馈（V1.1 Phase 3）

| 方法 | 路径 | 说明 |
|---|---|---|
| PUT | `/workspaces/{id}/ai-tasks/{task_id}/feedback` | 新增或更新当前用户对已结束任务的反馈（`200`）；`editor+` |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/feedback` | 读取该任务全部用户的反馈，按创建时间升序；`viewer+` |
| GET | `/workspaces/{id}/agent-feedback/summary?agent_key=&agent_version_id=&limit=&offset=` | 按 Agent 与不可变版本分组的反馈观察值；`viewer+` |

请求体：
```json
{"rating": "useful", "outcome": "accepted", "tags": ["hook", "brand-fit"], "comment": "钩子具体，但结尾略弱"}
```

- `rating`：`useful` / `not_useful`；`outcome`：`accepted` / `rejected` / `edited` / `reported` / `none`。
- `tags` 最多 10 个，须为小写 kebab-case，服务端去重排序；`comment` 最多 2000 字。
- 只能评价 `succeeded` / `failed` / `cancelled` 的任务；未结束返回 `422`，不存在或跨工作区返回 `404`。
- 同一用户对同一任务只有一条记录，重复 `PUT` 是更新；`agent_key`、`agent_version_id` 由服务端从任务执行快照解析，客户端传入会被拒绝。
- 汇总项：`total`、`useful_count`、`not_useful_count`、`useful_rate`（无评分时为 `null`）、`outcomes[]`、`tags[]`。`agent_version_id=null` 表示无法确认版本的旧任务，单独分组，不能当作特定版本的趋势。
- 反馈是解释性人工证据，**不会**自动训练模型、修改 prompt/Skill、调整模型路由、推进内容状态或替代离线评测与人工审批。

## 引用判断（V1.1 Phase 29 / ADR-0033）

| 方法 | 路径 | 说明 |
|---|---|---|
| PUT | `/workspaces/{id}/ai-tasks/{task_id}/citation-feedback` | upsert 当前用户对运行快照引用的判断（`200`）；`editor+` |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/citation-feedback` | 读取该任务全部引用判断；`viewer+` |
| GET | `/workspaces/{id}/agent-citation-feedback/summary?limit=&offset=` | 按 Agent / 版本分组的引用判断观察值；`viewer+` |

请求体：
```json
{"citation_id": "k-1", "decision": "used", "note": "正文采用了配色约束"}
```

- `decision`：`used` / `not_used` / `uncertain`；只允许判断成功运行快照 `memory` 章节中实际存在的引用。
- `citation_title`、`source_type`、`agent_key`、`agent_version_id` 全部由服务端从运行快照与任务解析，客户端传入会被拒绝。
- `used_rate` 是人工标注的观察值，不是模型采纳率、质量分、通过率或自动优化依据；无版本快照的任务单独分组。

## Agent 版本与离线评测（V1.1 Phase 1）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/workspaces/{id}/agent-evaluation-suites` | 内置固定评测套件（当前 16 个）：`v1/strategy_generate`、`v1/script_review`、`v1/script_generate`、`v1/topic_generate`、`v1/production_plan`、`v1/growth_review`、`v1/content_repurpose`、`v1/script_variants`、`v1/content_director_proposal`、`v1/community_insight`、`v1/publishing_readiness`、`v1/audience_insight`、`v1/research_brief`、`v1/diagnosis`、`v1/knowledge_extraction`、`v1/ai_quality_audit`；`viewer+`；均为 `offline_mock` |
| GET | `/workspaces/{id}/agent-versions?agent_key=&task_type=&limit=&offset=` | 工作区内的不可变 Agent 版本快照，`total` 为筛选后真实条数；`viewer+` |
| GET | `/workspaces/{id}/agent-versions/{version_id}` | 版本详情含 `config_json`（prompt/schema/工具/预算快照，不含密钥）；跨工作区 `404` |
| POST | `/workspaces/{id}/agent-evaluations` | 对固定套件跑一次离线基线（`201`）；`editor+`；`agent_key`、`task_type`、`suite_key` |
| GET | `/workspaces/{id}/agent-evaluations?agent_key=&task_type=&agent_version_id=&status=&limit=&offset=` | 评测记录，`total` 为筛选后真实条数；`viewer+` |
| GET | `/workspaces/{id}/agent-evaluations/{evaluation_id}` | 评测详情，含逐用例 `case_results`；跨工作区 `404` |
| GET | `/workspaces/{id}/agent-evaluations/{baseline_id}/compare/{candidate_id}` | V1.1 Phase 7：两次**不同 Agent 版本**、已成功、同 Agent/任务类型/套件 SHA/rubric/runner/provider/model 的离线评测比较；`viewer+`；只读，不构成晋升或部署门禁 |

live-model 评测与 LLM-as-judge 当前未实现，边界见 `docs/decisions/ADR-0037-live-model-evaluation-boundary.md`；不得与 `offline_mock` compare 混用或作为部署/内容审批依据。

创建评测请求体：
```json
{"agent_key":"content_strategist","task_type":"strategy_generate","suite_key":"v1/strategy_generate"}
```
- 每次运行同步执行（`task_execution` 不影响），`runner=offline_mock`、`provider=mock`、`model=mock-model`；不会调用真实 LLM 或网络。
- 结果持久化 `suite_sha256`、`rubric_version`（`deterministic-schema-v1`）以及每个用例的 `case_sha256`；同一 Agent 合同自动复用同一工作区版本，prompt 或 schema 变化产生新版本。
- 这是**可复现的回归基线**，不代表线上模型质量，也不是内容审核/批准。`reviews` 才是版本绑定的内容审核记录。
- 套件与任务类型不匹配、Agent 未注册或 Agent 不支持该任务类型时返回 `422`；套件文件缺失/损坏为 `422`，失败运行仍以 `status=failed` 持久化并返回 `error_message`。

## 列表分页（蓝图 §9）
| 路径 | 筛选参数 |
|---|---|
| `/workspaces/{id}/brands` | `include_archived` |
| `/workspaces/{id}/projects` | `brand_id` |
| `/workspaces/{id}/projects/{project_id}/strategies` | — |
| `/workspaces/{id}/projects/{project_id}/pillars` | `include_archived` |
| `/workspaces/{id}/contents` | `project_id` `status_filter` |
| `/workspaces/{id}/assets` | `asset_type` `project_id` `content_id` `q` |
| `/workspaces/{id}/publish-records` | `content_id` |
| `/workspaces/{id}/knowledge` | `brand_id` `project_id` `status_filter` `category` `active_only` `query` |
| `/workspaces/{id}/insights` | `project_id` `status_filter` |
| `/workspaces/{id}/metrics` | `project_id` `platform` `date_from` `date_to` |

资产 `upload-url` 可提交 `tags`、`source`、`usage_rights_notes`、`content_id`、`project_id`；
完成确认使用 `POST /workspaces/{id}/assets/{asset_id}/complete`，前端资产中心已走通
`upload-url → PUT → complete` 三步流。`PATCH /workspaces/{id}/assets/{asset_id}` 可更新
`tags`、`source`、`usage_rights_notes`、`content_id`、`project_id`；关联对象必须属于当前工作区，
关联内容时自动以其所属项目为准，解除内容关联会同时清空项目关联。
`GET /workspaces/{id}/assets/{asset_id}/download-url`（`viewer+`）返回所选后端的 15 分钟签名下载地址：
本地模式指向 `/api/v1/storage/file`，S3 模式为 `HeadObject` 校验后的预签名 GET URL（ADR-0025）。

除已标注外，以上列表均接受 `limit`/`offset`。内部聚合（分析概览、增长复盘、发布就绪检查、AI 上下文）不套用页面大小，而是读取其所需的完整或明确上限集合。

## 经验库（ADR-0016）
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/workspaces/{id}/knowledge/{item_id}` | 详情；`viewer+`，跨工作区 `404` |
| PATCH | `/workspaces/{id}/knowledge/{item_id}` | 部分更新 `title` `body` `category` `confidence` `scope_type` `scope_id` `expires_at`；`editor+` |
| POST | `/workspaces/{id}/knowledge/{item_id}/archive` | 软归档，保留记录与出处；`editor+` |
| GET | `/workspaces/{id}/knowledge/{item_id}/inspection` | 只读引用/冲突检查；`viewer+`，跨工作区 `404` |

- `PATCH` 不允许修改 `status`、`source_type`、`source_ids`、`approved_*` 或 `created_by`；审批仍走 `/status`。
- 已批准条目修改任一会影响内容的字段（含 `expires_at`）后自动回到 `proposed`，清空批准信息，不再进入 AI 上下文，直到再次人工批准。字段未实际变化时不改状态、不写审计。
- `expires_at: null` 显式表示取消有效期；字段缺省表示保持不变。
- `GET /knowledge?active_only=true` 仅返回 `approved` 且未过期的条目，用于展示「当前真正进入 AI 上下文」的经验，不绕过审批。
- `query` 是确定性的字面检索：对 `title` / `body` 做大小写不敏感的关键词匹配，多个空格分隔词按 AND（每个词都须命中标题或正文），`%`、`_`、`\` 按普通字符匹配；结果按标题命中数降序。空 `query` 保持原有全量列表路径。
- 检索最多接受 8 个词、单词 80 字符、总长 200 字符；超出时返回空列表与 `total=0`，不退化为全量。检索仍叠加状态、作用域与 `active_only` 过滤，且不新增索引或迁移。
- Prompt 上下文：显式 `user_instruction` 作为严格检索条件；普通任务描述只用于排序标题命中，不会因缺少文字重合而丢弃合法已批准知识。ADR-0032 启用且已显式回填向量时，仅在同关键词命中数时用已存向量做有界语义重排；不扩大权限、作用域、批准或显式关键词过滤范围。
- 记忆控制（ADR-0031）：`GET/POST /workspaces/{id}/memories`、`PATCH /workspaces/{id}/memories/{memory_id}`、`POST .../status`、`POST .../archive`。五类 `memory_type` 中 `working` 为 24 小时默认 TTL、无需人工批准且不进入持久上下文；其余四类新建为 `proposed`，批准必须有未来 `expires_at`，编辑已批准内容会退回 `proposed`。作用域同知识库（workspace / brand / project），读取要求工作区成员，写入要求 `editor+`。审计记录创建、编辑、批准、拒绝、归档与系统过期。归档复用 `expired` 状态，但审计动作独立。
- 引用追踪（ADR-0029 / ADR-0032）：Agent 的 Prompt `## memory` 分区与运行快照 `context_snapshot.sections[].summary`（`key=memory`）使用同一份有界视图：`items[]`（最多 8 条；知识项含 `id` `title` `scope_type` `category` `confidence` `source_type` `approved_at` `expires_at`；已批准持久记忆以 `source_type=memory` 且额外带 `memory_type` 进入同一视图）、`total_available`（本次评估窗口内观察到的有效条目数）、`not_included`、`truncated`、`ranking_query`（最多 40 字符）、`retrieval`。检索窗口（最多 100 条）耗尽时 `truncated=true`、`not_included=null`，不伪造遗漏数。`retrieval=hybrid` / `mode=keyword_plus_semantic` 只在至少一条已存向量实际参与比较时出现；`lexical` 表示纯词法，`lexical_semantic_unavailable` 表示 provider 传输故障已回退词法。该信息只证明知识已提供给模型，不是模型实际采纳或因果归因。
- `embedding_status`（ADR-0032）：知识/记忆列表与详情只返回 `ready|missing|stale|unavailable|not_eligible`，不返回原始向量；`GET /workspaces/{id}/knowledge-embeddings/status` 返回部署后端、模型、候选数量与状态统计。`POST /workspaces/{id}/knowledge-embeddings/backfill`（`admin+`）显式回填最多 100 条已批准未过期候选并写审计；GET/审批/编辑不隐式调用外部嵌入模型。`EMBEDDING_BACKEND=disabled` 为默认词法模式，`hash` 仅用于离线测试。
- 这不提供 pgvector/ANN 索引、无界语义搜索、知识图谱或 LLM 相关性裁决；它们仍留在后续清单。
- 不提供物理删除；"delete" 由归档承担，以保证历史出处可追溯。编辑写 `knowledge.updated`（记录字段名与前后值），归档写 `knowledge.archived`。
- `inspection` 返回 `provenance`（每项 `resolved/stale/archived/missing/wrong_type/cross_workspace/manual`）、`provenance_summary`、`replacement`、`conflicts` 与 `context_eligible`。跨工作区来源只报 `cross_workspace`，不返回对方标题。检查只读、不写审计、不改变状态，也不自动移出上下文（ADR-0017）。

## 增长分析（Phase 8）
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/workspaces/{id}/metrics/manual` | 手工录入单条内容指标（`201`）；必须关联本工作区的发布记录；平台必须与发布记录一致；同内容+日期+平台+`manual` 覆盖，遗漏字段清空；`editor+`；至少一项数值 |
| GET | `/workspaces/{id}/analytics/overview?project_id=&platform=&date_from=&date_to=` | 指标汇总、序列、充分性 + `published_contents`（已发布内容及其最近单条指标）；日期为闭区间；开始晚于结束 `422` |
| GET | `/workspaces/{id}/analytics?…` | 同上聚合，不含已发布内容列表；支持相同筛选参数 |
| GET | `/workspaces/{id}/metrics?project_id=&platform=&date_from=&date_to=&limit=&offset=` | 原始指标列表（分页） |
| POST | `/workspaces/{id}/insights` | 手工记录一条带证据的洞察（`201`，初始 `new`）；`project_id`/`content_id` 可选且必须属于当前工作区；`editor+` |
| GET | `/workspaces/{id}/insights?project_id=&status_filter=&limit=&offset=` | 洞察列表（分页，`total` 为筛选后真实条数） |
| PATCH | `/workspaces/{id}/insights/{insight_id}` | 人工修订洞察：`title` `facts` `hypotheses` `recommendations` `confidence(low/medium/high)`；不含 `status`；写审计 `insight.edited`；`editor+` |
| POST | `/workspaces/{id}/insights/{id}/status` | 接受/忽略/落地，人工状态决策 |

`metrics/manual` 请求体：
```json
{"publishing_record_id":"…","platform":"douyin","metric_date":"2026-11-29","views":1200,"likes":35,"completion_rate":42.5,"notes":"可选"}
```
响应 `{"metric": MetricOut, "effect": "created" | "updated"}`。只支持单条内容口径；账号级平台导出走 `import-preview → commit`，保持不归因到单条。
`analytics/overview` 响应除聚合字段外含 `filters` 和 `published_contents[]`（`publishing_record_id` `content_id` `project_id` `title` `platform` `published_at` `latest_metric`）。

## 运维
`GET /healthz` → `{status, db, provider, env, version}`

## Workspace AI settings (V1.1, ADR-0018)

| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/api/v1/workspaces/{workspace_id}/ai-settings/routing` | viewer+ | Effective routing, inherited deployment models, deployment caps, provider capability |
| PUT | `/api/v1/workspaces/{workspace_id}/ai-settings/routing` | owner/admin | Persists `workspaces.settings.ai_routing`; writes `workspace.ai_routing.updated` |
| GET | `/api/v1/workspaces/{workspace_id}/ai-settings/provider-connection` | viewer+ | Workspace-owned provider status: provider/base URL/has key/models/enabled/source; never returns secrets |
| PUT | `/api/v1/workspaces/{workspace_id}/ai-settings/provider-connection` | owner/admin | Saves encrypted workspace-owned OpenAI-compatible provider connection and writes audit |
| DELETE | `/api/v1/workspaces/{workspace_id}/ai-settings/provider-connection` | owner/admin | Deletes workspace-owned provider connection and reverts to deployment provider |

| GET | `/api/v1/workspaces/{workspace_id}/ai-settings/capabilities` | viewer+ | Registered/enabled agent counts |

`PUT` body: `{"models":{"default":"...","fast":"..."},"max_tokens":1024|null,"timeout_seconds":60|null,"provider_mode":"deployment"|"mock","agent_overrides":{"content_auditor":{"tier":"fast","max_tokens":512,"timeout_seconds":10}}}`. `null` bounds inherit deployment limits; Agent caps may only tighten the workspace cap. Unknown Agent keys return `404`; provider/base URL fields inside an Agent override return `422`. `GET` returns `agent_overrides` plus `agent_routing` for every registered Agent (`tier`, `model`, `source`, effective `max_tokens`, `timeout_seconds`). Task `model_tier` overrides the Agent tier; otherwise Agent tier overrides workspace default. `GET /agents` exposes `default_max_tokens` and `default_timeout_seconds` so the UI can show the actual per-Agent ceiling. API keys are never returned; only `provider.has_api_key` is exposed. Task creation validates `model_tier` before queueing, and `TaskRunner` records `_routing_snapshot` on every attempt.

## Workspace AI usage (V1.1, ADR-0019)

`GET /api/v1/workspaces/{workspace_id}/ai-usage?days=30&group_by=model|agent` (`viewer+`) returns grouped call counts, prompt/completion/total tokens, estimated input/output cost, unpriced call count and average latency. The top level returns `priced_calls` and `cost_complete`; it is `true` only when there is at least one call and every call has a configured exact-model price. Cost is operational evidence, not a supplier bill or an automatic budget gate.

Usage rows expose `model_tier`, `agent_key`, `input_cost_usd` and `output_cost_usd` from `GET /ai-tasks/{task_id}/usage`. The deployment sets optional `LLM_PRICING_JSON={"model":{"input_per_million":2,"output_per_million":6}}`; unlisted models remain unpriced.

## Workspace AI budget gate (V1.1, ADR-0020)

| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/api/v1/workspaces/{workspace_id}/ai-settings/budget` | viewer+ | Current workspace budget config and `can_edit` |
| PUT | `/api/v1/workspaces/{workspace_id}/ai-settings/budget` | owner/admin | Persists `workspaces.settings.ai_budget` and writes `workspace.ai_budget.updated` |

`PUT` body: `{"enabled":true,"period_days":30,"max_tokens":10000,"max_cost_usd":1.5}`. `enabled=false` disables the gate. When enabled, at least one of `max_tokens` / `max_cost_usd` is required. The gate uses real `agent_usage_records` in the configured window and reserves `min(routing.max_tokens, agent.max_tokens)` for the next call. Exceeding a token budget, an unpriced model, unverifiable historical cost, or a projected cost above the limit returns `409 AI_BUDGET_EXCEEDED` with a fine-grained details code. The gate is an execution guard, not billing, billing reconciliation, or automatic downgrade. Task creation and `TaskRunner` both enforce it.

### Cross-version trend timeline (V1.1 Phase 14, ADR-0015 supplement)

Evaluation Center may render a read-only timeline over `GET /agent-evaluations` results, using the existing `GET /agent-evaluations/{baseline_id}/compare/{candidate_id}` endpoint for adjacent points. No new API or persistence is added. Timeline points must be limited to the workspace and the same agent/task type/suite SHA/rubric/runner/provider/model; same-version reruns are reproducibility points and are not cross-version comparisons. The timeline is offline regression evidence, not deployment gating, automatic rollback or promotion.

## Workspace AI regression gate (V1.1 Phase 15, ADR-0021)

| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/api/v1/workspaces/{workspace_id}/ai-settings/regression-gate` | viewer+ | Current workspace regression-gate config, compare status/version context and `can_edit` |
| PUT | `/api/v1/workspaces/{workspace_id}/ai-settings/regression-gate` | owner/admin | Persists `workspaces.settings.agent_regression_gate` and writes `workspace.agent_regression_gate.updated` |

`PUT` body: `{"enabled":true,"agent_key":"content_strategist","baseline_evaluation_id":"...","candidate_evaluation_id":"..."}`. Empty `agent_key` means all Agents. Enabling requires two different evaluation IDs. The gate reuses the read-only `compare_evaluations()` result and only blocks Skill binding enable operations: `regressed` or unverifiable evidence returns `409 AGENT_REGRESSION_BLOCKED`, while `unchanged`/`changed` allows the binding. It does not block content tasks, deployment, promotion, or rollback.

- 按 ADR-0023，`POST /auth/register|login|refresh` 按客户端地址、`POST /workspaces/{id}/ai-tasks` 按 `workspace_id:user_id` 经 Redis 共享 60 秒固定窗口限流；超限 `429 RATE_LIMITED` 并带 `Retry-After`；Redis 故障 go fail closed `503 RATE_LIMITER_UNAVAILABLE`。配置 `0` 仅用于测试/本地调试。

## 失效标记（红线 12，ADR-0042）

| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/api/v1/workspaces/{workspace_id}/stale-marks` | viewer+ | 失效标记列表；`status` 默认 `needs_recheck`，可传 `cleared` 查看历史；支持 `object_type` / `object_id` 过滤 |
| POST | `/api/v1/workspaces/{workspace_id}/stale-marks/{mark_id}/clear` | editor+ | 核对清除；`basis` 必填（1–2000 字），空值返回 `422` |

`object_type` 取值 `project_strategy` / `content`。每条标记带 `event_id` 与 `event_summary`，说明是**哪一次外部变更**导致的失效，而不是只给一个 UUID。

品牌 DNA 批准且版本真正变化时自动级联：标记该品牌下所有 `source_dna_version` 小于新版本、或来源版本未记录的策略与内容。同一版本重复批准不触发；已有未清除标记的对象不重复打标；清除后再次改版会重新打标。

**没有批量清除端点**，这是刻意的：红线 12 禁止一键全清。清除只把 `status` 改为 `cleared` 并保留 `cleared_basis` / `cleared_by` / `cleared_at`，记录不物理删除，失效历史可回溯。

硬拦接线（L12-3 已完成）：
- 策略批准：`POST /projects/{id}/strategies/{sid}/approve` 在有未清除标记时返回 `409`，`details.stale_marks` 列出标记与触发变更摘要；核对清除后可批准。
- 内容批准/排期：`POST /contents/{id}/status` 目标为 `approved` 或 `scheduled` 时同样 `409`。该检查在审核记录检查**之前**执行——基于过期事实做出的审核结论本身无效，先报这条更有用。
- 发布就绪：`GET /contents/{id}/readiness` 新增 `key=stale` 的阻塞检查，`ready` 置 `false`，并回传 `stale_marks`。手工发布前这是系统最后一处能拦住的地方。
- 发布结果登记 `POST /publishing` 不拦：那是在记录已经发生的事实，拦它只会让人不去记录。

前端（L12-5 已完成）：内容列表与日历显示「待核对」金色徽标；内容详情页显示变更摘要、原因与「已核对，解除」输入框，`basis` 为空时前端即拦截不提交。没有批量清除入口。

## 并发覆盖检测（红线 2 最小范围，ADR-0042）

| Method | Path | 字段 | 行为 |
|---|---|---|---|
| PATCH | `/projects/{pid}/strategies/{sid}` | `expected_revision`（可选，`>=0`） | 与当前 `revision` 不符 → `409`，`details` 为 `{expected_revision, current_revision}` |
| PATCH | `/brands/{bid}/profiles/{pid}` | `expected_revision`（可选，`>=0`） | 同上 |

`StrategyOut` / `ProfileOut` 新增 `revision`（从 0 开始，每次原地编辑 +1）。不传 `expected_revision` 时保持旧行为，老客户端不受影响。

范围说明：CGOS 其余写入都是追加式（新版本行 / 状态列），不存在静默覆盖，因此**不加**版本校验。幂等键 `op_id`/`op_fingerprint` 与统一写入口 dispatcher 明确不做，理由见 `docs/task-plans/L2-write-entry-tradeoff.md`。

## 连接器守卫（红线 7，ADR-0042）

三道独立闸门，按顺序检查，任一不过即拒绝，且**均不影响本地读写**：

| 闸门 | 来源 | 拦截码 |
|---|---|---|
| 全局急停 | 部署级 `CONNECTORS_KILL_SWITCH=1`（不依赖数据库） | `CONNECTORS_KILL_SWITCH` |
| 连接器开关 | `workspaces.settings.connectors.<key>.enabled`，**默认关闭** | `CONNECTOR_DISABLED` |
| 熔断器 | 进程内，连续失败 N 次后冷却 `CONNECTOR_BREAKER_COOLDOWN_SECONDS` | `CONNECTOR_BREAKER_OPEN` |

注册表 `domains/connectors/registry.py` 是白名单：未注册的连接器一律 `CONNECTOR_UNKNOWN`，无论 Agent 要求什么。当前注册 `web_search`（默认开启，只读）、`weather` / `fx_rates`（默认关闭，只读）。

`web_search` 仍使用 `ai/research` 里自有的 `_Circuit`：该函数没有 workspace 上下文。迁移到通用熔断器是 L7-4，等第一个真实连接器需要共享状态时再做，避免为迁移而迁移。

## 三级 AI 额度（红线 8，ADR-0042）

`AiBudgetConfig` / `AiBudgetOut` 新增 `per_call_max_usd`、`per_agent_day_usd`、`global_day_usd`，`None` 表示该级不设限，三级独立判定：

| 拦截码 | 含义 |
|---|---|
| `AI_BUDGET_PER_CALL_LIMIT` | 单次调用预留成本超过单次上限 |
| `AI_BUDGET_AGENT_DAY_LIMIT` | 某 Agent 今日累计 + 本次预留超过日上限 |
| `AI_BUDGET_GLOBAL_DAY_LIMIT` | 工作区今日累计 + 本次预留超过日上限 |
| `AI_BUDGET_MODEL_UNPRICED` | 配置了额度但模型无登记价格，拒绝猜测成本 |

启用额度本身不再要求必须配置 `max_tokens` 或 `max_cost_usd`——任一级日额度也算有效上限。

## 只读连接器（红线 7 第二步）

| Method | Path | Role | 说明 |
|---|---|---|---|
| GET | `/workspaces/{ws}/connectors` | viewer+ | 列出注册表 + 生效状态 + 熔断/急停标记 |
| PUT | `/workspaces/{ws}/connectors/{key}` | admin | 开关单个连接器；未注册 → `404` |
| POST | `/workspaces/{ws}/connectors/{key}/try` | editor+ | 试跑一次，返回统一结果结构 |

统一结果：`{connector, ok, error_kind, message, data, source_url, fetched_at}`。`error_kind` 四类：

| kind | 含义 |
|---|---|
| `blocked` | 守卫拒绝（急停 / 未启用 / 熔断 / 未注册），**未发生网络调用** |
| `bad_request` | 参数无法满足（天气缺坐标、货币码不在白名单） |
| `unavailable` | 网络/超时/上游错误 |
| `invalid_response` | 上游有响应但不是可用数据 |

纪律：**缺数据永不补默认值**。天气没返回温度 → `invalid_response` 并注明「不把它当成 0 度」；汇率没返回 rates → 注明「不填 1.0 冒充」。这是 CGOS「无假数据」红线的延续。

实现要点：`runner.run()` 先过 `policy.assert_allowed()` 再调适配器，守卫提前意味着被禁的连接器零网络成本；适配器结果回写熔断器，成功即清零。

## 连接器进入 Agent 上下文

Agent 拿不到「工具返回值」，只拿到上下文段落。`ContextBuilder.build(extra=...)` 是唯一接缝，`domains/connectors/context.py:as_context()` 产出该段：

| 情况 | 段落内容 |
|---|---|
| 成功 | 读数 + `source_url` + `fetched_at`（可引用、可追溯） |
| 失败 | `{unavailable: true, error_kind, reason}`，**不含任何数值字段** |

失败段落里刻意没有值字段：没有可引用的数字，模型就没有可编造的对象。

工具注册表新增 `read_weather` / `read_fx_rates`（`category=connector`, `risk=read`）。注册只表示「Agent 可以被授权询问」，真正取数仍只经 `runner.run()` 一条路径——保证对外只有一个出口。

## 连接器配置（凭据与位置）

| Method | Path | Role | 说明 |
|---|---|---|---|
| GET | `/workspaces/{ws}/connectors` | viewer+ | 含 `base_url` / `has_api_key` / `location` |
| PUT | `/workspaces/{ws}/connectors/{key}` | admin | `enabled` / `base_url` / `api_key` / `location`，字段可省略表示不改 |
| GET | `/workspaces/{ws}/connectors/geocode/search?q=` | viewer+ | 城市名 → 候选坐标列表（无需 key） |

关键约束：

- **API Key 永不出现在响应里**。写入后只返回 `has_api_key: true`；`api_key: ""` 表示删除已存密钥。密钥加密存 `connector_secrets` 表，复用 `WORKSPACE_PROVIDER_SECRET_KEY` 部署密钥（一套密钥管理，不新增第二把）。
- **非保密配置存 `workspaces.settings.connectors.<key>`**（`enabled` / `base_url` / `location`），与 ADR-0036「settings 不得含密钥」一致。
- **位置不猜**：`geocode` 返回候选列表（同一城市名可能对应多个经纬度，实测「杭州」返回浙江与四川两个），由人点选；无候选时明确报错而非给一个随机位置。
- **试跑回退**：天气试跑未传坐标时使用已保存位置；显式坐标优先。

前端：`/settings/connectors` 页面（导航「外部连接器」），仅 owner/admin 可改。

## 天气用起来：日历外景参考

`GET /workspaces/{ws}/connectors/weather/forecast?days=7`（viewer+）

- 取已保存位置，守卫先行：未启用/急停/熔断 → `error_kind=blocked`，页面显示「天气不可用（原因）」，**不渲染一周空白**（空白会读成「都是好天气」）
- 最多 7 天（`MAX_FORECAST_DAYS`），越界 `bad_request`
- 返回 `<date, temp_max_c, temp_min_c, precip_probability_max, weather_code>`，缺项为 `null`，不补默认值

前端 `/calendar` 顶部「未来 7 天 · 外景参考」把规则写在界面上，可被质疑：
| 条件 | 结论 |
|---|---|
| `weather_code ∈ {65,67,82,95,96,99}` | 不宜外景（大雨/雷暴） |
| `precip_probability_max ≥ 50` | 不宜外景 |
| `30 ≤ 概率 < 50` | 谨慎 |
| 其余 | 可拍外景 |

只在日历中存在拍摄日时才请求预报——没人排期的预报是噪音。缓存 30 分钟。

## 日历规划的上下文段（任务 4.7）

`calendar_planner` 此前声明了「策略、支柱、产能、冲突是事实来源」，但 `context_profile` 里**没有任何负载数据**，等于让它在空信息下编日程。现补 `schedule` 段（`ai/orchestration/sections.py:load_schedule_section`）：

| 字段 | 内容 | 来源 |
|---|---|---|
| `scheduled_events` | 未来 30 天内的拍摄/计划发布（最多 100 条） | `contents.planned_shoot_at` / `planned_publish_at` |
| `load_per_day` | 按天统计的负载 `{日期: {shoot: n, publish_planned: n}}` | 同上 |
| `published_last_n_days` | 过去 30 天已发布数量 | `publishing_records.published_at` |
| `backlog` | 已批准/待生产但**没有发布日**的内容（最多 20 条） | `contents.status` + `planned_publish_at is null` |
| `capacity` | `per_week: null`、`source: "unset"`、说明「不得假设一个数字」 | 显式未知 |

纪律：**产能未知就写未知**。工作区没有登记每周产出能力，规划器必须在 `missing_information` 里说明，不得自己假设「一周三条」这种数字。段按 workspace + project 隔离。
