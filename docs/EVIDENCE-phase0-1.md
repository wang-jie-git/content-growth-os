# 交付证据 — Phase 0 与 Phase 1

记录时间：2026-11-29（Asia/Shanghai）
环境：macOS，Python 3.11.14，uv 0.9.26，Node 24.11.1，pnpm 12.3.4，Docker 29.2.0

## 1. 基础设施

```
$ docker ps --format '{{.Names}} {{.Status}} {{.Ports}}' | grep cgos
cgos-db     Up ...   0.0.0.0:15532->5432/tcp
cgos-redis  Up ...   0.0.0.0:16379->6379/tcp

$ docker exec cgos-db psql -U cgos -d cgos -c 'select version();'
PostgreSQL 16.15 (Debian 16.15-1.pgdg13+2) on x86_64-pc-linux-gnu
```

使用**独立容器**与独立端口，与机器上已有的 NocoBase 数据库（15432/15433）完全隔离。

## 2. 迁移

```
$ cd apps/api && uv run alembic upgrade head
INFO  [alembic.runtime.migration] Running upgrade  -> 8256993c90e3, phase1 identity and ai runtime

$ docker exec cgos-db psql -U cgos -d cgos -c "\dt"
 public | agent_definitions / agent_events / agent_memories / agent_task_runs /
          agent_tasks / agent_tool_runs / agent_tools / agent_usage_records /
          alembic_version / audit_events / refresh_tokens / users /
          workspace_members / workspaces      (14 rows)
```

## 3. 健康检查

```
$ curl -s http://127.0.0.1:8010/healthz
{"status":"ok","db":"ok","provider":"openai_compatible","env":"dev","version":"0.1.0"}
```

## 4. 真实模型端到端（Phase 1 验收核心）

真实 provider：`agnes-3.0-flash`（OpenAI 兼容协议，结构化 JSON 输出）。

```
POST /api/v1/workspaces/{ws}/ai-tasks  {"task_type":"runtime_probe","input":{"instruction":"主题词：服装店升级实战"}}
→ 202 {"task_id":"2aca26e2-…","status":"succeeded"}

GET  /api/v1/workspaces/{ws}/ai-tasks/{task_id}
status: succeeded
provider: agnes agnes-3.0-flash
latency_ms: 3405
tokens: 528 + 98
output.echo: "服装店升级实战"
output.context_seen: []      ← 模型如实报告未看到章节名，未编造
output.warnings: ["上下文未见明确的 JSON 输出 schema 定义…"]
```

要点：**模型如实报告了它看不到的东西**，没有编造 —— 这正是产品宪法「真实优先」的体现。
浏览器端复现：`/dashboard` → 「发起自检任务」→ 任务详情页可见上下文装配（product_rules / workspace / agent_contract 均已加载）、生命周期事件、尝试记录、token 与耗时。

## 5. 测试

```
$ make check
cd apps/api && uv run ruff check app      → All checks passed!
cd apps/web && pnpm exec oxlint src       → 0 errors（8 条 Fast-Refresh/性能类 warning）
cd apps/web && pnpm exec tsc -b           → 通过
cd apps/api && uv run pytest              → 18 passed
```

| 测试 | 覆盖的验收点 |
|---|---|
| `test_health` | 服务与数据库连通 |
| `test_register_login_refresh` | 注册/登录/刷新轮换，旧 refresh 立即失效（401） |
| `test_wrong_password_is_401` | 认证失败不泄露细节 |
| `test_workspace_isolation` | 跨工作区访问返回 404（不泄露存在性）；路径与头不一致返回 403 |
| `test_workspace_rename_requires_admin` | 角色权限 |
| `test_task_type_allowlist` | 非白名单任务类型被拒（422） |
| `test_runtime_probe_task_succeeds_and_is_traceable` | 任务成功、上下文快照、事件链、usage 落库 |
| `test_idempotency_key_returns_same_task` | 幂等键去重 |
| `test_cancel_queued_task` | 取消语义（成功或 409，显式而非静默） |
| `test_tool_denied_for_restricted_and_unlisted` | 受限工具、未授权工具、未注册工具全部拒绝 |
| `test_agents_and_tools_listing` | Agent/工具目录 + 策略检查只解释不执行 |
| `test_retry_flow_and_attempt_bound` | 失败→重试→queued；succeeded→queued 被禁止 |
| `test_valid_and_invalid_transitions` | 四类实体状态机的**全量**合法/非法转移 |

## 6. 浏览器 E2E

9 张截图（注册 → 工作台 → 发起真实任务 → 任务中心 → 任务详情 → Agent 目录 → 工具注册表 → 设置），浏览器控制台 **0 error**。

## 7. 已知限制（不掩盖）

1. 仅 `runtime_probe` 与 `brand_strategist` 两个 Agent 可执行；其余 21 个角色只有契约（`AI_TEAM.md`），按 Phase 逐个实现。
2. `TASK_EXECUTION=inline`；Celery 代码路径已就位但未在试点中启用。
3. 检索/研究类工具（`search_web`）已登记但未配置 provider，调用会被拒绝 —— 这是设计行为，不是缺陷。
4. 前端 8 条 lint warning：Fast Refresh 的「纯组件文件」建议与两处 `setState-in-effect`，将在 Phase 2 重构时一并处理。
5. 尚未做压力测试、备份恢复演练与安全评审（Phase 9）。
