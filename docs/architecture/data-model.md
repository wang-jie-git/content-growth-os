# 数据模型

迁移：`apps/api/alembic/versions/`。UUID 主键、UTC 时间戳、JSONB 仅用于灵活载荷。

## identity

| 表 | 关键字段 | 说明 |
|---|---|---|
| `users` | email(uniq), password_hash(Argon2id), is_active, last_login_at | 账号 |
| `workspaces` | name, slug(uniq), timezone, settings | 租户边界 |
| `workspace_members` | (workspace_id,user_id) uniq, role∈owner/admin/editor/viewer | 成员与角色 |
| `refresh_tokens` | jti(uniq), expires_at, revoked_at | 刷新令牌轮换 |
| `audit_events` | action, entity_type/id, metadata, actor_user_id/kind | 审计（工作区/转移/审批/发布） |

## ai_runtime

| 表 | 关键字段 | 说明 |
|---|---|---|
| `agent_definitions` | agent_key, version, task_types, allowed_tools, routing_policy, timeout/max_tokens | Agent Registry（工作区级，Phase 2 起写入实例；Phase 1 以代码注册表为准） |
| `agent_tools` | tool_key, risk, schemas | Tool Registry 的持久化镜像 |
| `agent_tasks` | task_type, agent_key/version, prompt_version, status, input/output, error, 模型与 token、attempts | **规范任务**（ADR-0002） |
| `agent_task_runs` | (task_id,attempt) uniq, context_snapshot, prompt_text, raw_output, error_json | 每次尝试 |
| `agent_events` | event_type, payload | 只追加生命周期 |
| `agent_tool_runs` | tool_key, arguments, outcome(ok/denied/error), duration_ms | 工具调用审计 |
| `agent_usage_records` | provider, model, tokens, latency, request_id | 每次 provider 调用 |
| `agent_memories` | memory_type∈working/project/brand/production/growth, approval_status, provenance, confidence, expires_at, embedding/embedding_model | 五类记忆生命周期（ADR-0031）；仅有资格且已显式回填的持久记忆带向量（ADR-0032） |
| `agent_citation_feedback` | workspace/task/citation_id, decision∈used/not_used/uncertain, source_type, agent/version, created_by | 人工引用判断观察证据（ADR-0033）；不做因果采纳或训练 |

## knowledge

| 表 | 关键字段 | 说明 |
|---|---|---|
| `knowledge_items` | scope_type/scope_id, category, status, approved_at/expires_at, embedding/embedding_model | 批准门禁与出处；`embedding` 是可空的检索重排数据，不是对外 API 字段（ADR-0032） |

> ADR-0032 不新增 pgvector 扩展或 ANN 索引：只在最多 100 条已授权候选内做 Python 余弦重排。向量由显式回填生成，读取路径不调用 embedding provider。

## 后续 Phase（已定契约，未建表）
`brands` / `brand_profiles` / `content_projects` / `project_strategies` / `content_pillars` / `topics` / `contents` / `content_versions` / `production_plans` / `production_checklist_items` / `assets` / `publishing_records` / `content_metrics` / `reviews` / `insights` —— 字段以蓝图 §7 为基线，落地时随 Phase 迁移。

`content_projects` 额外登记 `market` / `locale` / `buyer_type`（可空；ADR-0043），用于内贸/外贸项目结构化语言、市场与买家类型；空值保持默认国内行为。

## 规则
- 每条查询带 workspace 作用域（repository 强制）。
- 恢复 = 新版本；已发布/已分析内容不可物理删除。
- 改 schema 必须走 Alembic。
