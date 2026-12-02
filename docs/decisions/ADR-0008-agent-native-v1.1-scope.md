# ADR-0008：§27 Agent Native 完整能力的 V1.1+ 范围边界

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：AI Agent 编排、Agent 能力管理、评测、反馈与控制台
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27、`docs/product/mvp-scope.md`、`docs/decisions/ADR-0002-canonical-task-model.md`

## 背景

蓝图 §27 描述了完整的 Agent Native 目标态：多角色协作、动态任务规划、质检返修、Skills 库、评测与反馈闭环，以及统一的 AI 控制台。它也是 §27.16 所列 Phase 9 之前逐步演进的方向。§27.3 的完整团队为 23 个角色；V1.1 已注册 23 个业务角色，另有 `runtime_probe` 系统自检与 Workflow H 的 `workflow_h_intake` 解析器，并实现了有界动态 Plan-and-Execute（ADR-0027）与受约束自然语言入口（ADR-0028）。注册角色不等于皆已通过真实业务校准；开放式自主规划与超过两轮、无人工抽查点或无显式 opt-in 的无人值守循环仍未交付。

如果不显式划分版本边界，容易出现两种错误：

1. 把「已有可用的内容生产闭环」误称为「§27 完整交付」；
2. 为了补齐角色和控制台，反而拖慢远山如账号的试运营。

同时，`docs/product/mvp-scope.md` 已声明：蓝图是设计基线，本文件与 ADR 是仓库实际执行口径。已交付的审核闭环仍属于 V1.0；§27 中依赖 Skills、评测和动态编排的完整系统不属于 V1.0。

## 决策

**将 §27 的完整 23-Agent Agent Native 系统定义为 V1.1+ 范围，不纳入当前 V1.0 基线的完成定义。**

V1.0 保留以下能力：

- 固定 `WORKFLOWS` 模板、计划人工批准后执行、任务状态与失败/跳过原因可见；
- V1.0 基线的 11 个 Agent，包括 `content_auditor`，并已把脚本审核接入版本绑定的审核记录；V1.1 在此之上扩展至 23 个业务角色；
- 人工审批门禁、审计日志、`ai_tasks` 作为任务的唯一事实源；
- 已有的工作流入口和 Agent 团队/任务中心页面。

以下能力明确延期到 V1.1+：

| 范围 | 延期内容 | 不在 V1.0 中伪造的替代 |
|---|---|---|
| 角色与协作 | 补齐 §27.3 全部 23 个角色，新增独立 `content_director` 及 §27 列出的专职角色 | 不把固定工作流中的某一步包装成独立 Agent |
| 动态编排 | 开放式自主规划、任意 DAG、超过 2 轮的返修循环、无限自主循环 | Phase 23 只允许从已登记只读步骤生成 2–5 步草案，必须人工批准；Phase 30 仅对 `script_revision_loop` 开放最多 2 轮，自动续轮需显式 opt-in 且受预算/证据闸门限制，终点必为人工抽查 |
| Skills | `agent_skills`、`agent_skill_bindings` 与可版本化 Skill 包 | 不将 prompt 模板宣称为 Skill 系统 |
| 版本与评测 | `agent_versions`、`agent_evaluations`、固定评测集、离线基线与版本对比；Phase 1 已落地不可变版本快照与离线执行 API（见下方进度） | 不把单次任务成功率当作评测 |
| 反馈 | `agent_feedback` 与反馈驱动改进闭环 | 不在无持久化模型时展示「已学习」 |
| 控制台 | AI Command Center、Skills Library、Evaluation Center、AI Settings，以及模型路由配置的完整 UI | 不以现有任务中心三标签冒充完整 §27 控制台 |
| 数据模型 | 上述能力所需的表、字段、迁移与 ADR 登记 | 不在 V1.0 预先建没有读写路径的空表 |

现有 `reviews` 表及审核 API 属于 V1.0 内容质量门禁，**不是** §27 的 Agent 评测系统。`reviews` 记录的是某条内容版本的审核结论；`agent_evaluations` 将来评估的是 Agent 在评测集上的表现，两者不能混用。

## 实施顺序（V1.1+）

1. **先闭环评测基线**：固定评测集、评分 rubric、离线运行与版本对比；先建立 `agent_versions` / `agent_evaluations`，不先做控制台。
2. **再补 Skills**：定义可复用 Skill 契约、绑定与权限，明确 Skill 变更对 Agent 版本的影响。
3. **再做反馈**：把人工反馈与评测结果关联，先能解释，再讨论自动优化。
4. **先做有界返修，再扩角色与动态编排**：Phase 6 先开放固定拓扑、1 轮、逐轮人工批准的返修，Phase 30 扩展为最多 2 轮且自动续轮必须显式 opt-in；Phase 23 开放确定性、只读、快照化并人工批准的动态草案；超过 2 轮的循环、任意动态 DAG 与自主审批仍不开放（Workflow H 已在 ADR-0028 落地为受限入口）。
5. **控制台随能力落地**：只为已经持久化、可审计的能力提供 UI，避免空壳入口。

## 实施进度（2026-12-01）

**V1.1 Phase 1 — 可复现的评测基线：后端已落地；查看与运行入口由 Phase 4B 控制台提供。**

- 迁移 `c78902c25388` 新增 `agent_versions`、`agent_evaluations`；均为工作区隔离，评测记录仅允许 `runner=offline_mock` / `provider=mock`。
- 内置固定套件 `v1/strategy_generate`、`v1/script_review`，评分 rubric 为 `deterministic-schema-v1`；persist 套件 SHA-256 与逐用例哈希。
- API：套件目录、版本列表/详情、评测创建/列表/详情（详见 `docs/architecture/api-contract.md`）。
- 该基线验证 prompt、schema、上下文装配与夹具输出的确定性回归，**不衡量真实模型质量，不审批内容**。版本对比的前端与跨版本基线 UI 仍属后续工作。
- Phase 1 后由 Phase 4B 补齐 Evaluation Center 的查看、运行与用例明细；仍未交付跨版本趋势图、live-model 评测、LLM-as-judge、动态编排与 23-Agent 扩展。

**V1.1 Phase 2 — 版本化 Skills：后端已落地；查看与管理入口由 Phase 4B Skills 库提供。**

- 按 ADR-0009 迁移 `0545aa4af170` 新增 `agent_skills`、`agent_skill_bindings`；Skill 版本不可变，哈希由服务端计算，绑定为 Agent 的 Skill 允许列表。
- API：目录、Skill 创建/列表/详情、绑定创建/列表/启停；`admin+` 写入、`viewer+` 读取，全部工作区隔离（详见 `docs/architecture/api-contract.md`）。
- 运行时只加载启用绑定，任务记录 `_skill_snapshot`；启用 Skill 的键、版本与哈希进入 `agent_versions` 指纹，离线评测按版本快照复核绑定。
- Phase 4B 补齐 Skills Library 的目录、版本详情、创建与绑定启停入口；仍未交付 Skill 市场、任意插件/MCP、独立 live-model 评测或动态编排。Skill 不授予工具或业务写入权限，不能审批/发布内容。

**V1.1 Phase 3 — 反馈闭环：后端与任务详情反馈表单已落地；汇总入口由 Phase 4B 提供。**

- 按 ADR-0010 迁移 `930c9744e96c` 新增 `agent_feedback`；反馈按工作区隔离，每个用户对同一任务只有一条记录，仅允许对已结束任务写入。
- API：任务反馈 upsert/读取、按 Agent 与版本汇总；`editor+` 写入、`viewer+` 读取（详见 `docs/architecture/api-contract.md`）。
- 运行时任务记录实际执行的 `_agent_version_id` 与版本指纹；反馈归因由服务端解析，客户端不能指定 `agent_version_id`。
- 任务详情页提供反馈表单，明确提示反馈不会训练模型、修改提示词或审批内容。
- Phase 4B 补齐反馈汇总控制台；仍未交付自动 prompt/Skill 优化、在线学习、自动版本晋升、动态编排与 23-Agent 扩展。`useful_rate` 仅是观察值，不是评测得分或质量门禁。

**V1.1 Phase 4A — 版本化工作流快照与人工返修：后端与项目页入口已落地。**

- 按 ADR-0011 迁移 `3d320673298e` 新增 `agent_workflow_versions`，并在计划上绑定不可变模板 ID 与 SHA；工作区隔离、模板漂移失败关闭。
- `GET /plans/{plan_id}` 返回模板摘要与只读返修建议；`POST /plans/{plan_id}/revisions` 由 `editor+` 人工批准一轮返修，最多 3 轮。每次返修都产出新草稿版本，**不会**自动批准、发布或重新质检。
- 同一审核结论只能发起一次返修；继续返修必须先重新审核新版本。项目页展示模板版本、SHA 前缀、返修资格与原因。
- 该阶段未交付开放式动态编排、写手—质检自动 Revision Loop、自然语言 Workflow H、23-Agent 角色补齐、AI Command Center；这些后续已分别由 Phase 16、23 等增补，任意 DAG 与模板上传仍不开放。


**V1.1 Phase 5 — AI Director 受控计划提案与 Command Center：已落地。**

- 按 ADR-0013 增加 `POST /workspaces/{id}/director/proposals`：从封闭动作枚举选择服务端已登记工作流，创建绑定模板快照的 `awaiting_approval` 计划；不新增表或迁移。
- 提案不调用模型、不产生 `ai_tasks`、不批准或执行业务动作；批准仍走既有计划审批门禁。
- AI 内容团队新增 Command Center：创建提案、查看近期计划与待处理审批，并跳转既有计划详情处理。
- 该阶段未交付动态任务图、并行分支自动规划、自动 Revision Loop、Workflow H、23-Agent 团队、AI Settings 与 Knowledge & Memory 管理台；其中动态任务图已由 Phase 23 以有界形式增补，其余分项仍在后续。

**V1.1 Phase 6 — 有界审核返修循环：已落地，仍不是无人值守 Revision Loop。**

- 按 ADR-0014 增加服务端登记的 `script_revision_loop` 模板（`review` → 人工决定 → `revision` → `re_review`）；迁移 `0f1e2d3c4b5a` 只为 `agent_task_nodes` 增加 `metadata_json` 人工批准标记，不新增表。
- 审核结论不会触发返修；`editor+` 调用现有 `POST /plans/{id}/revisions` 才会推进唯一一轮返修。返修产出新草稿版本，复查绑定该版本；复查后计划停在 `paused`，不自动追加第二轮、不自动批准或发布。
- 计划详情 `revision_suggestion.loop` 返回服务端阶段、轮次、上限、最近结论与停止原因；项目页只展示该状态并保留人工批准入口。
- 仍未交付：开放式动态 DAG、并行规划、超过 2 轮的循环、23-Agent 完整团队。Workflow H 见 ADR-0028；Phase 30 不授权任何自动批准或发布。

**V1.1 Phase 7 — 跨版本回归证据：已落地，仍不是自动回归门禁。**

- 按 ADR-0015 增加只读比较接口 `GET /agent-evaluations/{baseline_id}/compare/{candidate_id}`，不新增表或迁移。只比较同 Agent、同任务类型、同套件 SHA、同 rubric、同 runner/provider/model 的两次不同不可变版本的成功评测。
- 返回逐用例、逐检查项的 `unchanged` / `improved` / `regressed` / `added` / `removed` 证据；任何检查项从通过变为失败都明确标记退化，平均分不能掩盖它。
- 同一版本、失败/运行中、口径漂移、套件哈希缺失或跨工作区记录均拒绝比较。比较不重新运行 provider、不改版本、不写审计，**不阻断发布/部署、不晋升 Agent、不自动回滚**。
- 仍未交付：自动化回归拦截、live-model 评测、LLM-as-judge、模型路由、动态编排、Workflow H 与 23-Agent 团队。以上均为 Phase 7 当时状态；其中自动回归拦截、模型路由与 23-Agent 团队已由后续 Phase 15/10/16 补齐，动态编排部分由 Phase 23 增补。

**V1.1 Phase 8 — 知识库编辑、详情与归档闭环：已落地，仍不是完整 §27.15 Knowledge & Memory 管理台。**

- 按 ADR-0016 增加详情 `GET`、部分更新 `PATCH` 与软归档接口，不新增表或迁移；`viewer+` 读取、`editor+` 写入，跨工作区 `404`。
- 已批准的标题、正文、分类、置信度、作用域或有效期发生实际变化时，条目自动回到 `proposed` 并清空批准信息，旧审批不会覆盖新文本；未复核内容不进入 Context Builder。
- 经验库支持服务端分页、状态/分类筛选、「仅看当前生效」与详情编辑；"delete" 由保留出处的软归档承担，不提供物理删除。
- 已增补确定性词法检索（`query`，多词 AND、标题命中排序）；它只做字面匹配，不是语义搜索。
- 该阶段仍未交付：向量/语义检索、知识图谱、AI 自动修改或批准、Workspace 级模型路由、AI Settings、实体关系与冲突检测面板。§27.15 与完整 §27 的其余能力仍属 V1.1+ 后续阶段。

**V1.1 Phase 9 — 知识引用与冲突证据：已落地，仍不是语义冲突判断。**

- 按 ADR-0017 增加只读 `GET /knowledge/{id}/inspection`，不新增表或迁移；`viewer+` 可读，跨工作区 `404`，不写审计。
- 按 `source_type` 解析出处为 `resolved / stale / archived / missing / wrong_type / cross_workspace`；跨工作区来源不返回对方标题；非 manual 且无出处明确标记。
- 过期知识只有在其他生效知识正文中显式声明取代时才给出 `replacement`，不按创建时间推断。
- 同作用域、同分类、双方生效的知识若对同一指标给出带数字的相反方向，标记 `opposing_direction` 提示；不自动裁决、不自动移出上下文。
- 经验库详情展示「引用与冲突检查」，Prompt 知识项补充 `approved_at` / `expires_at`。
- 已增补上文所述标题/正文词法检索与上下文排序；向量/语义检索仍未交付。
- 该阶段仍未交付：向量/语义检索、LLM-as-judge 冲突判断、自动合并或归档、结构化出处外键、知识图谱、AI Settings 与 23-Agent 团队；AI Settings 与 23-Agent 团队已分别由 Phase 10、16 补齐。

**V1.1 Phase 4B — AI 控制台的只读/受控入口：已落地，仍不是完整 §27.15 控制台。**

- 按 ADR-0012 在 AI 内容团队加入评测中心、Skills 库与反馈汇总；不新增表，不新增 API。
- 评测中心展示固定套件、不可变版本、运行记录与逐用例检查；`editor+` 可运行 mock 离线回归基线，明确不衡量线上模型质量。
- Skills 库展示目录、不可变版本、rubric、示例与绑定；`admin+` 可创建版本、绑定与启停，其余角色只读。
- 反馈汇总按 Agent 与版本展示有用率、结果与标签；值只作观察证据，不参与自动晋升。
- **V1.1 Phase 10 — Workspace 级模型路由与 AI Settings：已落地（ADR-0018）。** `TaskRunner` 实际使用工作区 `default/fast` 模型与收窄后的 token/超时上限；AI 团队页「AI 设置」可读写，密钥和 base URL 仍由部署环境独占。
- **V1.1 Phase 11 — AI 用量与成本归因：已落地（ADR-0019）。** 每次实际 provider 调用按工作区、模型、Agent、层级记录 token/延迟；`LLM_PRICING_JSON` 显式提供价格时才估算成本，未配置价格显示为「未计价」而非 $0。控制台可按模型/Agent 查看近 7/30/90 天用量。
- **V1.1 Phase 12 — 按 Agent 覆盖模型：已落地（ADR-0018 增补）。** 工作区 owner/admin 可在 AI 设置中把单个已注册 Agent 切到 `fast` 或固定到 `default`；优先级为任务显式层级 > Agent 覆盖 > 工作区默认。Agent 覆盖只允许切换已登记的 `default/fast` 层级并收紧 token/超时，不能修改 provider、base URL 或凭据；执行快照与用量记录实际层级和来源。
- **V1.1 Phase 13 — AI 预算闸门：已落地（ADR-0020）。** 工作区可按周期配置 token 与估算成本上限；任务创建和 TaskRunner 双点拦截；成本预算使用真实用量和精确价格表，未计价模型或历史成本不可核实时拒绝执行。预算是执行闸门，不是账单，也不是自动降级。
- **V1.1 Phase 14 — 跨版本趋势时间线：已落地（ADR-0015 补充）。** Evaluation Center 只在同一 Agent、同一任务类型、同一套件 SHA、同一 rubric、同一 runner/provider/model 的已完成评测之间呈现只读时间线；复用 Phase 7 的 compare API，不新增后端 API、不新增表、不写审计，不构成自动回归拦截或版本晋升。
- **V1.1 Phase 15 — 自动回归拦截：已落地（ADR-0021）。** 这是保守的 Skill 绑定启用门禁，只拦截 `enabled=true` 的绑定创建和重新启用；`regressed` 或证据不可核实时拒绝。它不拦截内容任务、不自动回滚、不自动晋升、不部署，也不改变 ADR-0015 的只读 compare 语义。
- **V1.1 Phase 16 — §27.3 的 23 个业务角色：注册、契约与固定工作流均已落地。** `AGENTS` 含 23 个 §27.3 业务角色与 `runtime_probe` 系统自检；每个角色有严格输出 Schema 与版本化提示词。服务端登记 25 个固定工作流，覆盖除 `brand_strategist` 外的全部业务角色（品牌策略走访谈/画像接口）；Director 有 22 个封闭动作，仍需人工批准。新增 3 个离线评测套件（社区反馈、发布就绪、受众洞察），但仍是 `offline_mock`，不衡量真实模型质量。
- **V1.1 Phase 18 — Agent 工作区级启停与审计：已落地。** `GET /agents` 对无覆盖记录的 Agent 默认显示启用；owner/admin 可通过 `PATCH /agents/{agent_key}/enabled` 停用或启用业务 Agent，任务创建服务端会拒绝停用 Agent，系统自检 Agent 不可停用，每次切换写审计。启停控制的是固定工作流与动态草案步骤是否可发起，不改变注册、权限审批或既有计划的执行边界。
- **V1.1 Phase 19 — API 请求限流：已落地（ADR-0023）。** 认证接口按客户端地址、AI 任务创建按工作区+用户，经 Redis 共享固定窗口限流；429 带 `Retry-After`，Redis 不可用 fail closed 503。不声称已实现网关级 DDoS 防护。
- **V1.1 Phase 20 — 工作区成员管理与角色边界：已落地（ADR-0024）。** owner/admin 可通过设置页或 `GET/POST/PATCH /workspaces/{id}/members` 管理已注册账号的成员关系与 editor/viewer/admin 角色，每次变更写审计；owner 角色不可通过接口变更，admin 不能授予或调整 admin。不支持邮件邀请、成员移除、owner 转让、SSO/SCIM。
- **V1.1 Phase 30 — 有界两轮自动返修：已落地（ADR-0034，迁移 `b7c3e1a2d4f6`）。** 取代 Phase 17 的单轮上限。 用户仅可对 `script_revision_loop` 提交 `auto_revise=true`；创建时按 `script_writer` 实际工作区预算预检并记录 `auto_revision_estimate`，不足即 `409 AI_BUDGET_EXCEEDED`，不生成计划。计划审批时刷新计划级 `auto_revision_at` 作为审批证明，节点 `auto_approved` 标记单独无效。首审 `revise` 后自动执行第 1 轮 `script_action`；仅当复查仍为 `revise`、未达 2 轮且预算/证据可核实时才创建第 2 轮。`pass`、达到 2 轮、预算不足或证据缺失都会停在 `human_spot_check`。不自动批准或发布；非 opt-in 循环仍逐轮人工决定。
- **Director 控制面可用性增补：** Command Center 对需要内容引用的动作使用所选项目的内容下拉，要求明确选择，项目变更即清空选择；`director_brief` 不再伪造项目或内容绑定。成功响应的 `detail_url` 指向 Director 计划列表，响应也不再需要调用方猜测 `project_id`。运行态自检由编辑者显式发起真实 `runtime_probe`，只在成功后展示证据，并计入用量与预算；不在生命周期钩子中自动调用模型。`GET /ai-tasks` 支持 `task_type` 与 `agent_key`/`status` 组合筛选。这些均不扩张为开放式动态规划。
- **V1.1 Phase 21 — S3 兼容素材存储：已落地（ADR-0025）。** `STORAGE_BACKEND=local|s3` 由统一存储门面切换；S3 使用 15 分钟预签名 PUT/GET URL、`HeadObject` 完成确认与启动 `HeadBucket` fail-closed 校验，素材下载走 `download-url` 接口。
- **V1.1 Phase 22 — AI Provider 有界自动降级：已落地（ADR-0026）。** 主 Provider 出现可重试故障时，可在部署级配置的备用端点上重试一次；注入 Provider、不可重试错误与取消不切换，备用失败即终态。默认关闭，工作区不可编辑凭据。
- **V1.1 Phase 23 — 有界动态 Plan-and-Execute：已落地（ADR-0027）。** `POST /director/dynamic-drafts` 基于真实品牌/策略/选题/内容/发布事实，以确定性规则生成 2–5 个只读步骤的草案；工具 preflight、依赖校验和 `draft_id` 过期均 fail closed。`POST /director/dynamic-proposals` 与 `/dynamic-nodes` 只创建绑定模板快照的 `awaiting_approval` 计划，人工批准后才交由现有 DAG 执行。草案不写计划、任务或业务数据。
- **V1.1 Phase 24 — 受约束 Workflow H 自然语言入口：已落地（ADR-0028）。** `POST /director/workflow-h-previews` 以专用 `workflow_h_intent` 任务调用真实模型，仅分类为封闭动作、服务端动态草案、澄清或阻断；预览不创建业务计划/任务。操作者显式确认后只创建 `awaiting_approval` 计划，项目与内容必须显式绑定，令牌覆盖动作/模式/目标/草案及内容版本，改绑或过期返回 `409`；仍须人工批准，不自动执行。解析受 `editor+`、限流、工作区路由、预算、用量与审计约束。
- **V1.1 Phase 25 — 知识检索引用追踪：已落地（ADR-0029）。** Agent 的 Prompt `## memory` 与任务运行快照共享同一份最多 8 条的引用摘要，任务详情显示知识标题、作用域、分类、置信度、批准时间、有效期与遗漏数；检索窗口耗尽时明确标识遗漏数未知。该能力仍基于确定性字面检索，只证明知识已提供给模型，不声称模型采纳或因果归因。
- **V1.1 Phase 26 — 知识检索质量回归集：已落地（ADR-0030）。** 固定 known queries 与真实 PostgreSQL 黄金语料，覆盖关键词 AND、标题优先排序、批准/过期/归档过滤、跨品牌隔离、非法超限查询 fail closed 与字面通配符；作为 pytest 发布门禁的一部分。它只证明确定性字面检索，不是语义检索或 live-model 评测，不新增表或迁移。
- **V1.1 Phase 27 — 五类记忆独立生命周期：已落地（ADR-0031）。** 复用 `agent_memories`，落地 working/project/brand/production/growth 五类记忆的服务、审批、复评过期、作用域隔离、审计与经验库控制台；持久记忆仅以已批准、未过期条目进入 Agent 上下文，working 不进入持久上下文。不新增迁移，仍不包含向量/语义检索。
- **V1.1 Phase 28 — 有界语义重排与显式向量回填：已落地（ADR-0032）。** 知识与四类持久记忆新增部署级可选的 JSONB 向量列；检索先执行原有作用域/批准/有效期/关键词过滤，再只对最多 100 条已授权候选做 Python 余弦重排。语义只在关键词命中数相同时参与排序，引用轨迹只有在实际存向量参与时才标记 `hybrid`。向量仅由 admin+ 的显式回填或运维脚本生成，列表读取与审批不触发外部模型调用；默认 `disabled`，`hash` 只用于离线测试。**这不等于 pgvector/ANN 索引、无界语义搜索或 live-model 质量评测**。
- V1.1 Phase 29 — 跨 Agent 引用判断证据与汇总：已落地（ADR-0033）。只采集人工对运行快照引用的 used / not_used / uncertain 判断，按 Agent / 版本汇总为观察值；不推断模型因果采纳，不做训练、质量门禁或自动优化。
- **V1.1 Phase 30 — `script_revision_loop` 有界两轮返修：已落地（ADR-0034）。** 只在 `script_revision_loop` 开放第 2 轮，自动续轮必须显式 opt-in、有完整复查证据、未达 2 轮且通过预算闸门；所有终点停在人工抽查，不自动批准、不自动发布。超过 2 轮或其他工作流复用仍需单独 ADR。
- **V1.1 Phase 31 — AI 内容团队 Knowledge & Memory 入口：已落地（ADR-0035）。** AI 内容团队新增 `Knowledge & Memory` 标签，复用现有经验库入口与五类记忆面板；不新增 API、表或前端假数据。经验条目的详情、审批、归档、引用与冲突检查仍在经验库页面维护，避免统一控制台与领域页重复编辑。
- **V1.1 后续边界裁决 — live-model 评测 / LLM-as-judge：已定义边界，能力仍未交付（ADR-0037）。** 默认关闭；本轮不新增 API、表、字段或迁移。未来实现必须显式 opt-in、记录真实用量与成本、与 mock 基线严格隔离，且 judge 结果只能作为人工参考，不得成为部署门禁或自动晋升依据。
- 仍未交付：**模型自主规划、任意 DAG/模板上传、超过两轮/无人工抽查点/无显式 opt-in 的无人值守 Revision Loop、live-model 评测/LLM-as-judge（边界见 ADR-0037，仍未实现）、pgvector/ANN 向量索引、自动回归拦截扩展到内容任务或版本晋升、预算自动调节**。Workflow H 只提供受约束的意图入口，不等于完整自主 Agent Native；人工审批、只读步骤白名单与固定执行事实源仍是当前边界。
- **V1.1 Phase 36 — 工作区自建 Provider 凭据：已落地（ADR-0036）。** 仅 OpenAI-compatible、host allowlist/https、加密存储、只读暴露、审计，workspace fallback 默认关闭。
- **V1.1 Phase 37 — 新增评测套件的控制台运行链路：已落地。** `EvaluationCenter` 不再用前端硬编码的关键字映射推断 `task_type`，而是透传服务端 `GET /agent-evaluation-suites` 返回的完整套件身份；因此 `v1/community_insight`、`v1/publishing_readiness`、`v1/audience_insight` 也可从控制台发起离线评测。仍使用固定套件与 mock provider，不代表 live-model 质量。
- **V1.1 Phase 38 — 回归门禁证据选择可审计：已落地。** AI Settings 的基线/对照评测 ID 从手填改为从当前工作区 `succeeded` 评测列表中选择，并展示时间、Agent、套件与通过数；门禁摘要显示实际生效的评测 ID。拦截范围仍严格限于 Skill 绑定启用，不拦截内容任务、不自动回滚、不晋升或部署。
- **V1.1 Phase 39 — 高频 Agent 离线评测套件扩展：已落地（ADR-0038）。** 固定套件从 5 个扩展到 12 个，新增脚本生成、选题生成、拍摄方案、增长复盘、内容改编、脚本变体与 Director 提案 7 个高频任务。所有套件仍使用仓库内合成夹具、mock provider 与确定性 rubric，只建立离线回归基线，不衡量 live-model 质量；不自动批准、发布、晋升或部署。未覆盖的 Agent/task 仍需单独 ADR 与真实运行证据。
- **V1.1 Phase 40 — 高频评测套件前端覆盖：已落地。** Evaluation Center 继续使用服务端返回的套件生成下拉项，没有前端硬编码套件映射；前端测试覆盖新增高频套件标识与服务端身份透传，确认 `v1/script_generate`、`v1/topic_generate`、`v1/production_plan`、`v1/growth_review`、`v1/content_repurpose`、`v1/script_variants`、`v1/content_director_proposal` 可沿用统一运行链路。本轮只补可见性与请求体测试，不新增 live-model / LLM-as-judge 能力。
- **V1.1 Phase 41 — 中高风险 Agent 离线评测套件扩展：已落地（ADR-0039）。** 固定套件从 12 个扩展到 16 个，新增研究简报、诊断、知识沉淀与 AI 质量审计。新增 task 使用评测服务显式注入的固定夹具，不加入 `MockProvider._fixture_for()`；`diagnosis` 生产/动态计划缺少全局 fixture 时仍诚实失败。套件只验证证据边界、字段完整性、人工审批提示与确定性 rubric，不衡量 live-model 质量；不自动批准、发布、晋升或部署。
- **V1.1 Phase 42 — 评测套件控制台分组展示：已落地。** Evaluation Center 仍从服务端读取 16 个套件身份，只按 task type 做显示分组：核心内容生产、洞察与证据边界、质量与发布边界、编排与提案；未知套件进入“其他离线套件”，不会被丢弃。分组不改变请求体、套件身份或门禁语义，不新增 live-model / LLM-as-judge 能力。
- **V1.1 Phase 43 — AI Command Center 证据链只读总览：已落地。** Command Center 汇总工作区内最近成功离线评测、regression gate 当前摘要与已启用 Skill 绑定；仅复用现有 API，不新增表、字段、权限或拦截范围。界面明确提示门禁只作用于 Skill 绑定启用，不拦截内容任务、不是部署门禁、不自动晋升，也不代表线上模型质量。
- **V1.1 Phase 44 — 证据链同身份对照提示：已落地。** 证据链总览为每条成功离线评测标注同一 Agent、任务类型、套件 SHA、rubric、runner/provider/model 下可对照的不同版本数量；没有对照时明确说明同一版本重复运行不算新基线。只复用已加载列表，不调用 compare API，不扩展门禁范围。
- **V1.1 Phase 45 — AI 控制台只读审计边界：已落地。** Knowledge & Memory、反馈汇总、用量与成本三处统一展示只读审计链路：分别明确上下文引用不等于采纳、人工反馈不等于质量分、未计价不等于 $0。只复用现有数据与页面，不新增 API、表、权限、自动限流、预算调节或晋升动作。
- **V1.1 Phase 46 — Agent 覆盖矩阵：已落地。** AI 内容团队新增只读覆盖矩阵，汇总注册表 Agent、成功离线评测、人工反馈、引用判断与近 30 天真实调用；明确区分业务角色与系统/解析 key，并把证据层级分为离线基线、观察证据、仅注册。该矩阵不把注册冒充完成，不新增 API、表、权限、live-model 评测或自动晋升。

- **Agent 数量与能力口径：** 当前注册表共 25 个 key = 23 个业务角色 + `runtime_probe` 系统自检 + `workflow_h_intake` 解析器（解析器不增加业务角色）。这不表示每个角色都已完成 live-model 校准、独立评测或完整控制台能力；角色级验收仍以真实 API、测试、评测与 ADR-0008 阶段为准。
## 验收门槛

V1.1+ 的任一项只有在满足下列条件后才可宣称完成：

- 有真实 API、持久化记录与工作区隔离，不是静态展示或前端占位；
- 有对应测试，覆盖成功、失败、权限和跨工作区隔离；
- AI 产物仍是提案，人工审批与内容状态变更分离；
- 新表/字段通过 Alembic 迁移并登记（必要时新增 ADR）；
- 评测能力能比较至少两个 Agent/提示版本，且结果可追溯；
- 文档、API 契约与实际实现一致，并更新本 ADR 的状态或拆分后续 ADR。

## 对现有文档的影响

- `docs/product/mvp-scope.md` 的偏离表登记本裁决。
- V1.0 的完成声明只可覆盖 §1–§26 的当前实现与已明确接入的 V1.0 增强，不覆盖 §27 完整目标态。
- §27 可作为 V1.1+ 的产品方向，不是当前版本的验收清单。

## 备选方案及未采纳理由

- **在 V1.0 一次性补齐 23 个角色与控制台**：会引入大量没有真实使用验证的 Agent，增加编排和评测债务，且直接延误试运营。
- **完全放弃 §27**：忽略蓝图中已证明有价值的评测与 Skill 方向，也不利于后续维护。
- **只做 UI 占位并标为已交付**：违反 AGENTS.md 的诚实交付原则，未采纳。

## 后续动作

按实施顺序分别创建 ADR 与迁移；每次扩充范围时重新评估 V1.1 与 V1.2 的里程碑，避免把本 ADR 当作「所有 §27 能力一次性授权」。
