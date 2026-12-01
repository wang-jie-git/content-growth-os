# ADR-0017：V1.1 阶段 9 — 知识引用完整性与冲突检查

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：知识详情页、知识上下文取用、出处展示
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.10（"memory is not truth: stale or conflicting memory must be surfaced"）/ §7.22、`docs/decisions/ADR-0005-knowledge-scope.md`、`docs/decisions/ADR-0016-knowledge-memory-admin.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`

## 背景

ADR-0005 要求每条 AI 产出的知识带出处（`source_type` + `source_ids`），ADR-0016 补齐了编辑与归档。但当前存在三个可见性问题：

1. `source_ids` 是 JSON 字符串数组，没有外键；来源被删除、ID 写错或指向别的工作区时，界面仍把它当作有效出处展示。
2. 取用只按「已批准 + 未过期」过滤，过期知识从上下文消失，但没有任何地方说明**哪条新知识取代了它**；蓝图明确要求 stale memory 被显式呈现，而不是静默消失。
3. 同一作用域、同一分类下可能同时存在互相矛盾的经验，系统没有发现或提示。

本阶段交付**确定性、可解释的检查**。它不是语义判断，也不是自动裁决。

## 决策

### 1. 只读检查接口

- `GET /workspaces/{id}/knowledge/{item_id}/inspection`（`viewer+`）返回单条知识的：
  - `provenance`：每个来源 ID 的解析结果；
  - `replacement`：是否存在仍在生效、且**显式声明**取代它的知识；
  - `conflicts`：与同作用域生效知识之间的确定性冲突标记；
  - `context_eligible`：当前是否会进入 AI 上下文（已批准、未过期、未归档）。
- 全部检查由服务端在请求时计算，不写数据库、不写审计、不需要迁移。
- 检查结果不改变条目状态，不自动拒绝、归档或批准任何知识。

### 2. 出处解析

来源只按 `source_type` 对应表解析，不猜测跨类型 ID：

| `source_type` | 解析表 | 当前有效状态 |
|---|---|---|
| `insight` | `insights` | `accepted` / `applied` 为「仍支持」；`new` / `dismissed` 标记但不算缺失 |
| `review` | `reviews` | 存在即可解析 |
| `content` | `contents` | 存在即可解析，归档的内容标记 `archived` |
| `manual` | — | 无外部来源，返回 `manual`，不算缺失 |

每个来源返回 `{id, status, title, detail}`，`status` 取值：

- `resolved`：在当前工作区找到对应记录；
- `stale`（仅 insight）：记录存在但未被采纳（`new` / `dismissed`），出处仍可追溯但不再支撑结论；
- `missing`：在当前工作区找不到，视为断链；
- `wrong_type`：出处类型未知，或 ID 不是合法 UUID。由于出处没有外键，无法证明一个 UUID 是否“指向其它类型”，不跨表猜测；
- `cross_workspace`：ID 属于其它工作区。**只报告状态，不返回对方记录的任何标题或字段**，避免泄露；
- `manual`：人工录入无外部出处。

`provenance_summary` 给出 `resolved / total` 与断链数量。非 `manual` 且 `source_ids` 为空的条目标记 `missing_source`：这是历史数据可能存在的读侧发现，不会被自动改写。

### 3. 冲突检测：只报可证明的冲突

`conflicts` 仅在**同工作区、同作用域、同分类、双方均生效（approved 且未过期）**的相互独立知识对之间检查，`< 2` 条时不计算。检测规则是封闭的：

- **数值矛盾**：从正文中抽取「方向词 + 数字 + 单位/百分比」的断言，若两条知识对同一指标给出相反方向（例如「提高」对「降低」）且数字不同，标记 `opposing_direction`。
- 仅当同一指标两侧都明确出现方向与数字时才报告；「可能提高点击率」这种无数值表述不进入冲突。
- 不同单位或不同指标不比较。
- 同一条知识内的多个数字不做两两比较。

结果包含 `rule`、`severity`（`warning`）、证据片段与对方 `id/title`。这是**提示**，不是事实裁决：两条经验可能都在不同条件下成立，最终由人判断。

### 4. 过期与取代关系

- 过期知识若在正文中**显式声明**「取代 / 更新 / supersedes」某条知识的 ID（或以 `supersedes:<uuid>` 形式出现），且目标仍在生效，则返回 `replacement`，指向取代它的知识。
- 没有显式声明时不推断「最近创建的就是替代」；创建时间邻近不等于取代关系。
- `stale`（过期）条目在详情与列表中标注「已过期」，并显示 `replacement`（如有），明确告知"它为什么不进上下文、现在由谁承担"。
- 本阶段**不新增**知识模型字段（如 `supersedes_id`）；显式声明在正文中的约定优先，待出现稳定需求再设计结构化字段。

### 5. 人工核对优先

- 检查结果在界面中展示为「引用与冲突检查」，不显示“已通过质量门禁”之类措辞。
- `replacement` 与 `conflicts` 不自动修改状态、不自动批准替代条目。
- 编辑知识后自动重新审核（ADR-0016）仍然是唯一的内容变更门禁；本阶段不弱化它。

### 6. 上下文取用

- `active_knowledge` 的取用条件不变：仍只取 `approved` 且未过期、在作用域内的知识。
- 本阶段不把冲突知识从上下文中自动剔除：检测是提示，不是信任裁决；剔除需要另立 ADR 并说明误判风险。
- `active_knowledge` 新增返回 `approved_at` 与 `expires_at`，让 Prompt 能标出知识的时间范围，减少把旧经验当现行事实的风险。

## 不在本 ADR 范围

- 语义相似度 / 向量检索 / LLM-as-judge 冲突判断。
- 自动合并、自动归档"旧版本"知识或自动采纳新经验。
- 为出处建立结构化外键表或级联关系；这需要迁移与数据回填，另立 ADR。
- 知识图谱、跨工作区共享出处、敏感信息脱敏之外的访问扩展。
- 完整 §27.15 管理与完整 §27。

## 后果

- 人能在详情页看到出处是否还能解析、过期后是否有显式替代、同分类的生效知识是否存在可证明的数值矛盾。
- 误报的代价被限制为「提示」：不会因为检查结果自动改变任何知识或 AI 上下文。
- 由于 `source_ids` 仍无外键，检查是读侧发现；真正修复断链需要人编辑知识或追溯产生它的工作流。

## 验收

- 详情检查返回每类来源状态；跨工作区来源只返回 `cross_workspace` 状态且响应中不含对方标题。
- 非 manual 且来源为空标记 `missing_source`；manual 不误报。
- 过期知识在显式 `supersedes` 指向时返回替代条目；无显式声明时不推断。
- 数值方向矛盾标记 `opposing_direction`；不同单位/不同指标/无数值表述不误报。
- `viewer` 可读检查；跨工作区检查返回 `404`；检查不写审计。
- Prompt 中的知识包含 `approved_at` / `expires_at`。
- `pytest`、`ruff`、前端测试、`tsc -b`、oxlint、Vite build、API 类型契约与 `alembic check` 通过；无迁移。
