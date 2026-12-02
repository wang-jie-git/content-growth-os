# ADR-0038：高频 Agent 离线评测套件范围

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：Agent 评测、Evaluation Center、Skill 回归门禁的证据口径
- 相关文档：`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0015-evaluation-regression-comparison.md`、`docs/decisions/ADR-0021-agent-regression-gate.md`、`docs/decisions/ADR-0037-live-model-evaluation-boundary.md`、`docs/architecture/api-contract.md`

## 背景

当前注册表有 25 个 key（23 个业务角色 + `runtime_probe` + `workflow_h_intake`），但注册数量不等于所有角色都已完成独立评测校准。此前内置固定评测套件只有 5 个：`v1/strategy_generate`、`v1/script_review`、`v1/community_insight`、`v1/publishing_readiness`、`v1/audience_insight`。Evaluation Center 和回归比较依赖这些固定套件；如果没有覆盖高频内容生产任务，就容易把「角色已注册」误读成「角色质量已被评测」。

本轮选择补充最贴近日常运营的 7 个任务类型，使用仓库内固定样例与 mock provider，建立可复现的离线回归基线。它不引入 live-model 评测，也不引入 LLM-as-judge。

## 决策

1. 内置固定评测套件从 5 个扩展到 12 个，新增以下 7 个：
   - `v1/script_generate`：脚本生成；
   - `v1/topic_generate`：选题生成；
   - `v1/production_plan`：拍摄方案；
   - `v1/growth_review`：增长复盘；
   - `v1/content_repurpose`：内容改编；
   - `v1/script_variants`：脚本变体；
   - `v1/content_director_proposal`：Director 计划提案。
2. 每个新增套件至少包含 2 个固定用例，并记录套件 SHA-256 与逐用例 SHA-256；评分仍是确定性的 `deterministic-schema-v1`。
3. 新增套件只覆盖 schema 与规则边界，例如字段完整、列表长度、评分范围、禁止虚假承诺、禁止声称自动执行或自动发布。输出夹具均为仓库内人工维护的合成或脱敏样例。
4. 这些评测的 runner/provider/model 仍固定为 `offline_mock` / `mock` / `mock-model`。默认测试不访问真实网络。
5. 本轮不声称 23 个业务角色都已完成真实业务校准，也不把 25 个注册 key 等同于 25 个已评测角色。`workflow_h_intake` 是解析器，不增加业务角色。
6. 未覆盖的 Agent/task 仍需单独 ADR 与真实运行证据；live-model 评测与 LLM-as-judge 的边界继续以 ADR-0037 为准。
7. 新增评测结果不得用于自动批准、自动发布、Agent 版本自动晋升、部署门禁、预算自动调节，或把自动回归拦截从 Skill 绑定扩展到内容任务。

## 对现有能力的影响

- `GET /workspaces/{id}/agent-evaluation-suites` 返回的固定套件列表从 5 个增加到 12 个；前端 Evaluation Center 已从服务端读取套件身份，不需要为本轮新增硬编码映射。
- `POST /workspaces/{id}/agent-evaluations` 的语义不变：仍是一次同步 `offline_mock` 运行，不调用真实 LLM。
- compare 语义不变：只有同一 Agent、同一任务类型、同一套件 SHA、同一 rubric、同一 runner/provider/model 的不同版本结果才可比较；这不是质量 SLA。
- ADR-0021 的自动回归拦截仍仅作用于 Skill 绑定启用，不扩展到内容任务或版本晋升。

## 验收

- 新增 7 个套件文件均加载成功且每个套件至少 2 个用例；
- `test_new_high_frequency_suites_run_offline` 覆盖 7 个高频 Agent/task/suite 组合，结果均为 `offline_mock` 且全部用例通过；
- 固定 fixture 与新增评分断言只使用仓库内合成样例；
- API 契约、ADR-0008 与 ADR-0037 的边界不冲突；
- 门禁：diff check、API 类型契约、ruff、pytest、alembic check、tsc、oxlint、vitest 全部通过。

## 备选方案及未采纳理由

- **一次补齐全部 25 个注册 key 的独立评测**：会产生大量没有真实业务使用验证的套件，制造「全部已校准」的错误印象；未采纳。
- **直接实现 live-model 评测或 LLM-as-judge**：会引入费用、不可复现性、外部依赖和跨工作区数据风险；ADR-0037 已定义边界，本轮不授权实现。
- **只更新文档不加固定套件**：Evaluation Center 仍无法运行高频任务回归基线；未采纳。

## 后续动作

若要把新增套件用于门禁或晋升，必须先写独立 ADR，明确权限、证据门槛、失败路径与人工抽查点。若要把未覆盖 Agent/task 纳入评测，应按业务调用频率与风险分批扩展，并同步更新 ADR-0008 与 API 契约。
