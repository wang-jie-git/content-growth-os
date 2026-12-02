# ADR-0029：V1.1 — 知识检索引用追踪

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：知识上下文取用、任务运行快照、AI 任务详情
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.10、`docs/decisions/ADR-0005-knowledge-scope.md`、`docs/decisions/ADR-0016-knowledge-memory-admin.md`、`docs/decisions/ADR-0017-knowledge-reference-conflict-inspection.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`

## 背景

蓝图 §27.10 要求用户能在摘要层面看到哪些记忆或来源影响了结果。ADR-0016 已让已批准、未过期、作用域内的知识进入 Agent 上下文，但任务详情此前只显示 `memory` 章节「已加载」，没有逐条来源。

同时，旧实现容易让 Prompt 与运行快照不一致：Prompt 可能包含多项知识，而通用快照摘要再把列表截为八项且不说明截断。仅显示「已加载」会掩盖这一差异；仅显示截断后的列表又会谎称没有其他来源。

## 决策

### 1. 有界、同源的引用视图

`active_knowledge` 返回已批准、未过期、作用域内且按确定性字面规则排序的知识。Agent 运行把结果交给 `retrieval_trace.cite`：

- Prompt 的 `## memory` 分区和 `context_snapshot.sections[memory].summary` 使用同一份引用摘要；
- 最多带入 8 条引用，和实际发送给模型的知识上限一致；请求模型时不会再有无提示的第二次截断；
- 每条引用只包含 `id`、`title`、`scope_type`、`category`、`confidence`、`source_type`、`approved_at`、`expires_at`，不把完整知识正文复制进快照；
- 保留 `total_available`、`not_included` 和 `ranking_query`（最多 40 字符），便于核对排序依据；
- 调用方传入已生成的引用摘要时原样保留，不重新截断，避免 `total_available` 丢失。

### 2. 截断必须诚实

知识检索窗口最多评估 100 条。若窗口恰好被填满，系统无法确认之后是否还有符合条件的数据：

- `truncated=true` 且 `not_included=null`；
- 界面显示「未带入数量未统计」，不伪造遗漏数，也不声称总数完整；
- 未触达窗口上限时，`total_available` 是本次评估窗口内观察到的有效条目数，`not_included = total_available - 已引用条数`；不宣称统计了窗口之外的全部知识。

### 3. 只展示来源可取用性，不做因果归因

任务详情显示已提供给模型的知识标题、作用域、分类、置信度、批准时间与有效期，并明确提示：

> 表示该知识已提供给模型，不表示模型实际采纳或遵循。

这不证明知识导致了某个输出结论，也不替代人工判断。

### 4. 语义边界

- 检索仍为确定性字面匹配（关键词 AND）与标题命中排序，不是向量或语义检索；
- 不新增 LLM 相关性裁决、知识图谱或自动冲突裁决；
- 此 ADR 不新增数据表、数据列或迁移；引用信息随既有 `AgentTaskRun.context_snapshot` 持久化；
- 旧任务快照保留历史数据，不应按新格式重写。

## 明确不做

- 向量嵌入、语义召回、rerank 或知识图谱；
- 声称引用即产出原因，或展示「采纳率」等未经校准的因果指标；
- 在快照中保存完整知识正文或敏感来源内容；
- 自动删除不可引用知识、自动解决 ADR-0017 所列冲突；
- 将引用摘要作为审批或发布门禁。

## 验收

`apps/api/app/tests/test_knowledge_retrieval_trace.py` 覆盖：

- 8 条引用上限、遗漏计数、查询词截断与未带入正文；
- 检索窗口耗尽时遗漏数未知，不伪造总数；
- 普通 `instruction` 只影响排序，不丢弃合法已批准知识；
- `knowledge_extraction` 任务成功后的 Prompt 与快照引用一致，按任务 ID 取对应运行；
- 未进入 Prompt 的知识不出现在引用清单。

`apps/web/src/pages/ai-team/MemoryCitations.test.tsx` 覆盖任务详情引用渲染、旧格式拒绝和窗口耗尽文案。

## 未交付

本轮仍不提供语义检索、模型采纳因果归因、引用与输出句子的逐条归因，或知识质量自动评估。人工引用判断已由 ADR-0033 交付，但不能解释为模型采纳。这些如要推进需独立 ADR 与评测口径。
