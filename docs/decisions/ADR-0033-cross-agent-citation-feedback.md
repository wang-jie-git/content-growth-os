# ADR-0033：跨 Agent 引用判断证据与汇总

- 状态：Accepted
- 日期：2026-12-02
- 关联：蓝图 §27.10；ADR-0008 Phase 29；ADR-0029；ADR-0030；ADR-0031；ADR-0032

## 背景

知识检索与持久记忆已经能把“进入本次任务上下文的引用”写入任务运行快照。但累积的证据只能回答“哪些资料被放入上下文”，无法回答运营人员在查看输出后认为“哪条引用真正有用/被采用”。此前 ADR-0029、ADR-0030、ADR-0031 都把跨 Agent 引用采纳明确列为未交付，原因是如果直接称“采纳率”，很容易被误解为模型因果归因或自动学习信号。

## 裁决

交付“人工引用判断”（human citation judgement），不交付“模型采纳推断”：

1. 用户在已结束任务详情里，针对**实际运行快照中已经展示的引用**标注 `used` / `not_used` / `uncertain`，可附说明。
2. 服务端从任务和成功的 `agent_task_runs.context_snapshot` 核验引用 ID，不接受客户端编造的引用；Agent、版本、来源类型也由服务端解析。
3. 判断按工作区 + 任务 + 引用 + 用户 upsert，写审计事件：
   `agent_citation_feedback.created` / `agent_citation_feedback.updated`。
4. 汇总按 Agent 与不可变 Agent 版本分组，给出 used / not_used / uncertain 计数与 `used_rate`。
5. `used_rate` 只是**观察性人工证据**：表示人工标注为 used 的比例，不是模型采纳率、质量分、通过率、回归门禁、训练标签或 prompt 优化依据。
6. 不做 LLM-as-judge，不做引用与输出句子的逐条因果归因，不做自动学习/自动晋升，不把判断写入内容审批/发布门禁。

## 数据模型

新增 `agent_citation_feedback`：

- 唯一约束：`workspace_id + task_id + citation_id + created_by`
- 检查约束：`decision IN ('used','not_used','uncertain')`、`source_type IN ('knowledge','memory')`
- 外键：workspace、task、agent version（可空）、created_by
- 索引：workspace/agent、workspace/citation、workspace/task，以及外键列索引

迁移：`apps/api/alembic/versions/9c71c227bf86_add_citation_feedback.py`。

## API

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| PUT | `/workspaces/{id}/ai-tasks/{task_id}/citation-feedback` | editor+ | upsert 当前用户对快照引用的判断 |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/citation-feedback` | viewer+ | 读取该任务全部判断 |
| GET | `/workspaces/{id}/agent-citation-feedback/summary?limit=&offset=` | viewer+ | 按 Agent / 版本分组的人工判断观察值 |

请求体只接受 `citation_id`、`decision`、`note`；`citation_title`、`source_type`、`agent_key`、`agent_version_id` 均为服务端字段。

## 前端

- 任务详情的引用列表逐条显示 used / not_used / uncertain 选择和说明；editor+ 可保存，viewer 只读。
- “反馈汇总”页新增“引用判断汇总”，展示 Agent / 版本、计数与人工 used 观察值，并重复提示这不是质量分或因果采纳率。
- `MemoryCitations` 文案从“字面关键词匹配，不是语义搜索”更新为“有界检索；是否进入上下文可核验，但不代表实际采纳”，并显示 `lexical / hybrid / lexical_semantic_unavailable`。

## 明确不做

- 不调用模型判断自己是否采纳了引用；
- 不把 `used_rate` 接到自动回归、预算、发布或晋升门禁；
- 不训练模型、不自动改 prompt/Skill、不生成自动优化建议；
- 不声称已经完成“模型采纳因果归因”或完整 §27；
- 不引入新的 provider、embedding provider、pgvector/ANN 或 live-model 评测。

## 验收

- 后端测试覆盖成功、重复 upsert、审计、非法引用、未结束任务/无成功运行、跨工作区、viewer 写入拒绝、按 Agent/版本汇总。
- 前端测试覆盖引用文案、检索模式标签与汇总页观察性证据声明。
- 全量后端 pytest、ruff、alembic check、前端 Vitest/Oxlint/tsc、API 类型契约检查通过。
