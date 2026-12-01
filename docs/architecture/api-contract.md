# API 契约 v1（实际实现）

Base：`/api/v1`。认证：`Authorization: Bearer <access_token>`。工作区：路径 `{workspace_id}`（可选 `X-Workspace-Id` 头，必须与路径一致，否则 403）。

## 响应约定
- 列表：`{"items": [...], "next_cursor": null, "total": n}`
- 错误：`{"error": {"code": "...", "message": "...", "details": {}}}`
- 长任务：`202 {"task_id","status","poll_url"}`

## 错误码
`VALIDATION_ERROR(422)` `UNAUTHORIZED(401)` `FORBIDDEN(403)` `NOT_FOUND(404)` `CONFLICT(409)` `INVALID_STATE_TRANSITION(409)` `RATE_LIMITED(429)` `AGENT_TOOL_DENIED(403)` `PROVIDER_ERROR(502)` `INTERNAL_ERROR(500)`

## 认证与工作区
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | 建账号 + 自动建工作区（owner），返回令牌对 |
| POST | `/auth/login` | 返回令牌对 |
| POST | `/auth/refresh` | 轮换：旧 refresh 立即失效 |
| POST | `/auth/logout` | 撤销 refresh |
| GET | `/auth/me` | 用户 + 所属工作区与角色 |
| GET | `/workspaces` | 我的工作区列表 |
| POST | `/workspaces` | 新建工作区 |
| GET/PATCH | `/workspaces/{id}` | 读取 / 修改（owner·admin） |
| GET | `/workspaces/{id}/members` | 成员列表 |

## AI 运行时
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/workspaces/{id}/ai-tasks` | 创建任务；`Idempotency-Key` 头去重；`editor+` |
| GET | `/workspaces/{id}/ai-tasks?status=&agent_key=&limit=` | 任务列表 |
| GET | `/workspaces/{id}/ai-tasks/stats` | 按状态计数 |
| GET | `/workspaces/{id}/ai-tasks/{task_id}` | 任务详情 |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/runs` | 尝试记录（含上下文快照） |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/events` | 生命周期事件 |
| GET | `/workspaces/{id}/ai-tasks/{task_id}/usage` | provider 用量 |
| POST | `/workspaces/{id}/ai-tasks/{task_id}/retry` | 仅 failed；受 max_attempts 限制 |
| POST | `/workspaces/{id}/ai-tasks/{task_id}/cancel` | queued 立即取消；running 协作式取消 |
| GET | `/workspaces/{id}/agents` | Agent 目录 |
| GET | `/workspaces/{id}/agents/{agent_key}/schema` | 输出 JSON Schema |
| GET | `/workspaces/{id}/tools` | 工具注册表 |
| POST | `/workspaces/{id}/tools/{tool_key}/policy-check` | 只解释是否允许，不执行 |

## 内容工作室
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/workspaces/{id}/contents/{content_id}/versions/{version_id}/restore` | 恢复旧快照=创建新版本（`201`）；历史版本不改写；`editor+`；无版本 `409` |
| POST | `/workspaces/{id}/contents/{content_id}/ai-action` | 局部 AI 优化提案（`201` 返回 PlanDetail，`awaiting_approval`，批准后才调用模型）；`editor+`；无版本 `409`，分段越界 `422` |
| POST | `/workspaces/{id}/contents/{content_id}/generate-variants` | 生成 2–4 个脚本变体提案，不写版本；采用时再 `POST …/versions`；`editor+`；无版本 `409` |

`ai-action` 请求体：
```json
{"action": "rewrite_section", "target_section_index": 0, "instruction": "更口语"}
```
`action` 允许值：`rewrite_section` `strengthen_hook` `shorten` `add_evidence_placeholder` `change_tone` `rewrite_cta`。
`rewrite_section` 必须带 `target_section_index`（0 基，针对当前版本分段）。
`generate-variants` 请求体：`{"count": 3, "instruction": "可选，最多 800 字"}`，`count` 取 2–4。

## 运维
`GET /healthz` → `{status, db, provider, env, version}`
