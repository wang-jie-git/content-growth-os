# ADR-0031：V1.1 — §27.10 五类记忆的独立生命周期

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：Agent 上下文取用、记忆控制台、审计、知识库页面
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.10、`docs/decisions/ADR-0005-knowledge-scope.md`、`docs/decisions/ADR-0007-non-blueprint-tables.md`、`docs/decisions/ADR-0023-api-rate-limiting.md`、`docs/decisions/ADR-0029-knowledge-retrieval-trace.md`、`docs/decisions/ADR-0030-knowledge-retrieval-quality-gate.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`

## 背景

§27.10 列出五类记忆：Working、Project、Brand、Production、Growth。Phase 1 已建 `agent_memories` 表并带 `memory_type` 枚举，但该表此前没有服务层、接口或控制台，Agent 实际只能取用 `knowledge_items`。这导致：

- 蓝图所说的「五类记忆」只剩下知识和 `category` 的近似映射；
- 临时工作上下文与持久品牌事实没有不同的审批/过期策略；
- 持久记忆缺少「批准后才进入模型、修改后重新审批、到期自动失效」的可验证闭环。

## 决策

### 1. 复用既有表，不新增迁移

`agent_memories` 使用 Phase 1 已创建的表和字段，不新增表、列或迁移。新增服务层 `app/domains/knowledge/memory.py` 是这张表的唯一读写入口。

修复现有表一个问题：`approval_status` 只允许 `proposed/approved/rejected/expired`，没有 `archived`。为避免伪造一个未登记的状态或写迁移，**归档复用 `expired` 作为终态**，审计动作仍为独立的 `memory.archived`，不会把「自然过期」与「人工归档」混为一谈。

### 2. 五类记忆的不同生命周期

| 类型 | 用途 | 创建后状态 | 审批 | 过期/复评 |
|---|---|---|---|---|
| Working | 当前任务的临时上下文 | `approved`，仅服务端内部可用 | 不需要人工批准 | 默认 24 小时，可显式设置 |
| Project | 项目决策、目标、约束与学习 | `proposed` | 人工批准/拒绝 | 批准必须有未来日期 |
| Brand | 已确认的持久品牌事实与风格规则 | `proposed` | 人工批准/拒绝 | 批准必须有未来日期 |
| Production | 器材、场地、清单与重复生产约束 | `proposed` | 人工批准/拒绝 | 批准必须有未来日期 |
| Growth | 经测试的假设与指标关联学习 | `proposed` | 人工批准/拒绝 | 批准必须有未来日期 |

- Working 记忆不进入长期 Agent 上下文，也不能被人工「批准」。过期后不能再作为工作上下文使用。
- 持久记忆必须有未来的复评/过期日期才能被批准；不能存在「已批准但永不复评」的持久记忆。
- 修改已批准的持久记忆会立即退回 `proposed`，并清空 `reviewed_at`；编辑不能静默保留旧批准。
- 到期的已批准持久记忆在列表读取时持久化为 `expired`，并写 `memory.expired` 系统审计。
- 所有创建、编辑、批准、拒绝、归档、过期均写审计事件。

### 3. 作用域与授权

- 作用域仍是 workspace / brand / project 三级继承：项目查询可见「项目 ∪ 所属品牌 ∪ 工作区」，绝不可见兄弟品牌或兄弟项目。
- 创建记忆时校验 `scope_id` 属于当前工作区；跨工作区或不存在的作用域返回 `404`，不泄漏其它工作区是否存在该 ID。
- 读取仅要求工作区成员（`viewer` 可读）；创建、编辑、批准、拒绝、归档要求 `editor+`。
- 当前“经验库”控制台只开放工作区级作用域的创建，避免让人误绑到错误品牌/项目；API 已支持显式品牌/项目作用域，供后续项目工作台接入。

### 4. 检索与 Prompt 的同源事实

Agent 的 `memory` 分区同时包含：

1. 已批准、未过期、作用域合法的 `knowledge_items`；
2. 已批准、未过期、作用域合法的持久记忆（project / brand / production / growth）。

Working 记忆、待批准、已拒绝和已过期记忆都不进入持久上下文。两类来源使用同一份有界引用摘要（最多 8 条，ADR-0029），持久记忆额外标记 `source_type=memory` 与 `memory_type`；历史知识不会被前端当作记忆重标。检索窗口仍为 100 条，缺失数未知时如实展示，不伪造数量。

### 5. 控制台

“经验库”页面新增「持久记忆与临时上下文」面板：

- 按五类筛选；
- 新增工作区级记忆并设定复评日期；
- 批准前填未来复评日期、拒绝、归档；
- 显示类型、审批状态、置信度和复评时间，明确持久记忆批准后才会进入 AI 上下文。

任务详情的来源引用会显示 `memory_type`，不把知识条目伪装成记忆类型。

## 明确不做

- 不新增向量检索、嵌入、语义 rerank 或记忆摘要生成；
- 不开放自然语言编辑、记忆自动合并、自动批准或自动删除；
- 不将记忆写入审批/发布门禁，也不宣称模型实际采纳引用；
- 不将 working memory 注入持久 Agent 上下文；
- 不做模型采纳因果统计；人工引用判断已由 ADR-0033 以观察性证据形式交付，不训练、不晋升、不门禁。

## 验收

- `apps/api/app/tests/test_memory_lifecycle.py`：五类存在性、working 默认 TTL、持久记忆必须未来复评日期、作用域越权拒绝、持久上下文只含已批准未过期记忆、编辑重开审批、软归档与列表可审计；
- `apps/api/app/tests/test_knowledge_retrieval_trace.py`：批准品牌记忆进入任务 Prompt 与引用快照；working/待批准记忆不进入；
- 前端 `MemoryCitations` 测试：显示 `memory_type`，历史知识不冒充记忆；
- 未新增表、列或迁移。
