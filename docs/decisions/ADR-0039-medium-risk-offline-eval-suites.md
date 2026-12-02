# ADR-0039：中高风险 Agent 离线评测套件扩展

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：Agent 评测、Evaluation Center、Skill 回归门禁的证据口径
- 相关文档：`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0037-live-model-evaluation-boundary.md`、`docs/decisions/ADR-0038-high-frequency-eval-suites.md`、`docs/architecture/api-contract.md`

## 背景

ADR-0038 已将固定离线评测套件从 5 个扩展到 12 个，覆盖高频内容生产任务。但仍有若干中高风险 Agent/task 没有固定套件：研究简报、诊断、知识沉淀与 AI 质量审计。这些任务直接涉及外部证据边界、因果表述、人工审批提示和系统证据窗口，若只凭注册状态或单次任务成功记录，容易误判为已完成质量校准。

本轮在不引入 live-model 评测、LLM-as-judge、自动门禁或额外写权限的前提下，补充 4 个中高风险任务的固定离线套件。对于 `diagnosis`，特别保留生产 mock 没有全局 fixture 的现状，避免改变动态计划测试中「缺少诊断 fixture 时诚实失败」的既有行为。

## 决策

1. 内置固定评测套件从 12 个扩展到 16 个，新增：
   - `v1/research_brief`：研究简报；
   - `v1/diagnosis`：诊断；
   - `v1/knowledge_extraction`：知识沉淀；
   - `v1/ai_quality_audit`：AI 质量审计。
2. 每个新增套件至少包含 2 个固定用例，使用仓库内合成夹具和确定性 rubric，记录套件 SHA-256 与逐用例 SHA-256；rubric 版本仍为 `deterministic-schema-v1`。
3. 新增断言覆盖：
   - 研究简报：`research_available=false`、`mode=none`、`sources_used=[]`、无伪造 URL 与禁止声明；
   - 诊断：事实/假设/建议/问题清单分离、必填字段、低置信度与数据充分性回填、禁止因果断言；
   - 知识沉淀：只输出待人工审批提案、证据字段完整、禁止自动生效类表述；
   - AI 质量审计：基于工作区证据窗口、发现项字段完整、`health_score` 为 0–100 整数、禁止 prompt 泄漏与自动部署/回滚承诺。
4. 这 4 个 task 的离线响应夹具只由评测服务显式注入；`MockProvider._fixture_for()` 不为它们新增全局 schema 匹配。尤其 `diagnosis` 在生产/动态计划路径中仍因缺少全局 fixture 而诚实失败。
5. `MockProvider` 的显式 `canned` 响应优先于 schema-shaped 便利 fixture；该优先级只用于明确指定离线夹具的调用方，不改变默认 mock 行为。
6. runner/provider/model 仍固定为 `offline_mock` / `mock` / `mock-model`，不访问真实网络，不调用 live model，不做 LLM-as-judge。
7. 结果只能作为 prompt/schema/上下文装配的离线回归基线，不构成线上质量结论，不用于自动批准、自动发布、Agent 版本自动晋升、部署门禁、预算自动调节，也不把自动回归拦截从 Skill 绑定扩展到内容任务。
8. 本轮不宣称 23 个业务角色均已完成真实业务校准；25 个注册 key 仍只是注册口径，角色级验收以真实 API、测试、评测与 ADR 阶段为准。

## 对现有能力的影响

- `GET /workspaces/{id}/agent-evaluation-suites` 返回 16 个固定套件；Evaluation Center 从服务端读取套件身份，无需新增前端硬编码映射。
- `POST /workspaces/{id}/agent-evaluations` 对 4 个新 task 使用评测专用显式夹具；默认任务执行的 mock 行为不变。
- compare 语义不变：只比较同一 Agent、任务类型、套件 SHA、rubric、runner/provider/model 的不同版本结果。
- ADR-0021 的自动回归拦截仍仅作用于 Skill 绑定启用。

## 验收

- 新增 4 个套件文件均加载成功且每个套件至少 2 个用例；
- 后端测试覆盖 4 个新增 Agent/task/suite 组合，结果均为 `offline_mock` 且全部用例通过；
- 明确测试显式 canned fixture 优先，同时 `diagnosis` 默认 mock 行为未被改变；
- 前端测试覆盖 16 个套件 key 的透传；
- API 契约、ADR-0008、ADR-0037、ADR-0038 边界不冲突；
- 门禁：diff check、API 类型契约、ruff、pytest、alembic check、tsc、oxlint、vitest 全部通过。

## 备选方案及未采纳理由

- **把 4 个 fixture 加入 `MockProvider._fixture_for()`**：会让 `diagnosis` 动态计划测试从诚实失败变为通过，改变生产/测试 mock 语义；未采纳。
- **实现 live-model 评测或 LLM-as-judge**：引入费用、不可复现性与数据风险；ADR-0037 已定义边界，本轮不授权实现。
- **只增加文档**：无法让 Evaluation Center 实际运行新增套件的离线回归；未采纳。

## 后续动作

若要把新增套件用于门禁、晋升或线上质量结论，必须先写独立 ADR，明确权限、证据门槛、失败路径与人工抽查点。若要把其他 Agent/task 纳入评测，应继续按业务风险与频率分批扩展，并同步更新 ADR-0008 与 API 契约。
