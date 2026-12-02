# ADR-0037：live-model 评测与 LLM-as-judge 的受控边界

- 状态：Accepted（仅界定边界，不授权实现）
- 日期：2026-12-02
- 影响范围：Agent 评测、Evaluation Center、AI Settings、Provider 路由、用量与成本、审计
- 相关文档：`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0015-evaluation-regression-comparison.md`、`docs/decisions/ADR-0018-workspace-model-routing.md`、`docs/decisions/ADR-0019-usage-cost-attribution.md`、`docs/decisions/ADR-0020-ai-budget-gate.md`、`docs/decisions/ADR-0021-agent-regression-gate.md`、`docs/decisions/ADR-0036-workspace-provider-credentials.md`

## 背景

当前 `agent_evaluations` 只接受 `runner=offline_mock`、`provider=mock`、`model=mock-model`。ADR-0015 的 compare 也要求基线与对照使用完全相同的 runner、provider、model；这保证了固定套件、确定性 rubric 与 prompt/schema 版本的可复现性，但它明确不是线上模型质量评价。

随着工作区模型路由（ADR-0018）、真实用量与成本归因（ADR-0019）、预算闸门（ADR-0020）、回归门禁（ADR-0021）和工作区自建 Provider（ADR-0036）落地，运营侧会出现两个后续诉求：

1. 用真实模型跑同一套固定评测，观察不同模型配置下的 schema 遵循与任务完成度；
2. 用另一个模型对开放式输出做主观评分，即 LLM-as-judge。

这两个能力都会引入费用、外部服务波动、提示注入、结果不可复现和跨工作区数据泄漏风险。若直接复用现有 `agent_evaluations` 记录并把 judge 分数混入 compare，会把离线回归证据伪装成线上质量结论，也会污染 Skill 绑定回归门禁。因此先定义边界，再决定是否实现。

## 决策

### 1. 当前状态：未实现，默认关闭

本 ADR 只定义边界，不新增 API、表、字段、迁移或前端开关。现有评测仍只能是：

- 固定套件；
- `offline_mock` runner；
- mock provider；
- 确定性 rubric；
- 只读回归证据。

任何 live-model 评测或 LLM-as-judge 实现都必须先有单独实现 ADR、迁移与门禁，并通过本 ADR 的验收条件。不得借功能开关静默上线。

### 2. 两个能力必须分开记录，不能混用

未来若实现，必须区分两类完全不同的证据：

| 能力 | 判定方式 | 用途 | 不得用于 |
|---|---|---|---|
| `live_model_suite` | 固定套件 + 真实模型输出 + 确定性 schema/check 评分 | 观察真实模型在固定任务上的结构与规则遵循 | 不得称为人工质检结论；不得自动晋升 |
| `llm_judge` | 评审模型按显式 rubric 给出主观分数/意见 | 人工参考、案例复盘、提示词改进的候选证据 | 不得作为部署门禁、内容审批、版本自动晋升或预算自动调节依据 |

`llm_judge` 不得覆盖 `live_model_suite` 的确定性检查结果。judge 分数只能作为附加字段展示，不能替代 `passed/failed` 或 compare 的 `check` 级状态。

### 3. 严格隔离比较口径

未来即使加入真实模型评测，也不能与 offline_mock 结果放在同一张趋势图或 compare 中。比较只允许在完全相同的口径内进行：

- 同一 workspace；
- 同一 agent_key；
- 同一 task_type；
- 同一 suite_key 与 suite_sha256；
- 同一 rubric 版本；
- 同一 runner；
- 同一 provider；
- 同一 model；
- 同一 provider_source（deployment / workspace）；
- 同一 judge 配置（若启用 judge）；
- 必须对应不同 agent_version。

当前 `EvaluationCreateIn` 不接受 runner/provider/model；未来如果扩展，必须由服务端根据显式、可审计的配置解析，不能由客户端随意传入任意端点或密钥。workspace provider 启用时，必须遵守 ADR-0036 的 allowlist、https、加密存储与“不切换部署 fallback”规则。

### 4. 显式 opt-in 与权限

- live-model 评测默认关闭；部署级 feature flag 未开启时，API 必须返回明确错误，不静默回退 mock。
- 工作区 owner/admin 才能启用 live-model 评测或 judge 配置；editor 最多只能运行已启用的评测；viewer 只读。
- 运行前必须在界面和 API 响应中明确显示：将调用真实模型、可能产生费用、结果不是内容审批也不是线上质量 SLA。
- 工作区自建 Provider 只能使用本工作区已保存且 enabled 的连接；不得借用部署密钥，也不得跨工作区复用连接。
- 生产环境禁止在 UI 中直接输入任意 provider URL 或 judge URL；必须走 ADR-0036 的 host allowlist。

### 5. 成本、预算与用量

每一次真实模型调用，包括 judge 调用，都必须写入 `agent_usage_records`，并带真实 agent_key、model、provider 与成本信息：

- 价格仍来自部署级 `LLM_PRICING_JSON` 精确匹配；未计价模型不得显示 `$0`。
- 启用成本预算时，若当前模型或 judge 模型未计价，或时间窗内存在未计价调用，评测必须 fail closed。
- 运行前必须估算最大调用数与最大 token 消耗；judge 不得无界 fan-out。
- 取消、超时、失败调用不得伪造成功评分；已发生的真实调用仍必须按实际用量记账。
- 预算闸门只拦截执行，不自动降级到更便宜模型，也不自动切换 provider。

### 6. 数据、隐私与审计

- 固定评测套件只能使用仓库内人工维护的合成或脱敏样例；不得把真实用户内容悄悄写入套件。
- 若未来支持“指定业务内容参与评测”，必须由工作区内 editor+ 显式选择，并在记录中标注数据Scope、内容版本与审批来源。
- judge 输入不得包含 API key、内部错误栈、跨工作区知识或未授权内容。
- 每次 live 评测与 judge 调用必须写审计事件，至少记录 workspace、agent、suite SHA、runner、provider、model、provider_source、judge 配置指纹、成本摘要与操作者；不得记录密钥或完整敏感 prompt。
- 审计与结果表不得暴露给其它 workspace；跨 workspace 查询必须返回不可见或 404。

### 7. 结果展示与人工边界

Evaluation Center 若未来开放 live 评测，必须分区展示：

- “离线回归基线”：现有 `offline_mock` 结果，仍是确定性回归证据；
- “真实模型观察”：明确标注 provider/model/provider_source 与费用状态；
- “LLM judge 意见”：明确标注评审模型、rubric、提示指纹与主观性。

所有结果都必须标注“不是内容审批、不是自动发布、不是部署门禁、不是线上质量 SLA”。不得出现“已通过质量门禁”“已自动晋升”“建议自动发布”等表述。

### 8. 不得扩展现有门禁

未经新的 ADR，不得把 live-model 或 judge 结果接入：

- 内容状态机或发布流程；
- Skill 绑定自动回归门禁（ADR-0021 当前只消费 offline compare）；
- Agent 版本自动晋升/回滚；
- 预算自动调节；
- 自动批准或自动发布；
- 超过两轮的无人值守返修循环。

ADR-0015 的 compare 仍只表达受约束的离线回归证据；本 ADR 不改变它的语义。

## 实现前置条件

未来实现 live-model 评测或 LLM-as-judge 前，必须满足：

1. 有独立实现 ADR，明确数据模型、API、迁移、UI 与 feature flag；
2. schema 变更走 Alembic，并在 ADR-0007 登记非蓝图表/字段；
3. 新测试覆盖成功、失败、权限、跨工作区隔离、取消、预算拦截、未计价成本、provider 失败、judge 失败与不可比较口径；
4. 默认 pytest 不访问真实网络；live 集成测试必须显式 opt-in 且使用测试端点；
5. API 契约、前后端类型、ruff、pytest、tsc、oxlint、vitest、alembic check 全部通过；
6. ADR-0008 的进度条目更新后才能宣称对应能力已交付。

## 明确不做

- 当前不实现 live-model 评测；
- 当前不实现 LLM-as-judge；
- 当前不新增表、字段、API 或前端开关；
- 不把 mock 基线改名为 live 评测；
- 不把 judge 分数当作确定性评分或门禁；
- 不开放任意 provider/judge URL；
- 不自动批准、不自动发布、不自动晋升。

## 对现有文档的影响

- ADR-0008 继续把 live-model 评测/LLM-as-judge 列为未交付能力，并引用本 ADR 作为边界依据。
- 当前 Evaluation Center 和 AI Settings 不需要变更；现有“离线回归基线，不代表线上模型质量”的提示保持不变。
- ADR-0021 的回归门禁范围保持不变，仍只作用于 Skill 绑定启用。

## 备选方案及未采纳理由

- **直接让评测 API 接受任意 provider/model/judge**：会绕过 workspace 隔离、预算、成本归因和 SSRF 防护，未采纳。
- **把 LLM judge 分数写回现有 `passed/failed`**：会把主观评分伪装成确定性 rubric，未采纳。
- **把 live 结果与 offline_mock 结果放在同一趋势图**：会制造不可比结论，未采纳。
- **现在先实现再说**：会先产生真实费用和不可控外部依赖，却尚无清晰验收口径，未采纳。

## 验证

本 ADR 只登记边界，无代码与 schema 变更。合并前仅执行文档 diff 检查；未来实现的验收按“实现前置条件”逐项执行。
