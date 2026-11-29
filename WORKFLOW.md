# 内容工作流契约

本文件是**后端状态机的唯一权威描述**。`apps/api/app/workflows/definitions.py` 必须与本文件一致，不一致即为 bug。

## 内容项目 Content Project

```
planning → active → paused → active
planning → active | archived
active   → paused | completed | archived
paused   → active | archived
completed→ archived
```

非法转移返回 `409 INVALID_STATE_TRANSITION`。

## 选题 Topic

```
idea → researched → selected → converted
```

旁支/终态：`rejected`、`archived`。

| 当前 | 允许到达 |
|---|---|
| idea | researched, selected（研究可跳过）, rejected, archived |
| researched | selected, rejected, archived |
| selected | converted, rejected, archived |
| converted | （终态） |
| rejected | （终态） |
| archived | （终态） |

## 内容 Content

```
draft → ready → in_production → production_ready → review → approved → scheduled → published → analyzed → archived
review → revision_requested → draft
approved → scheduled | published（允许手工发布）
scheduled → approved（重新排期或实质修改需要重新审批）
published → analyzed
非 published/analyzed 状态 → archived
```

- `published` / `analyzed` 的历史**不可物理删除**。
- `failure` / `cancelled` 是任务状态，不是内容状态。

## AI 任务 AiTask

```
queued → running → succeeded
running → failed
queued | running → cancelled
failed → queued（重试，生成新的 attempt 记录）
```

- 首次尝试后最多 2 次重试（可配置）。
- 超时按 `failed` 处理，错误码 `TIMEOUT`。

## 铁律

1. 只有后端领域服务能执行状态转移。
2. AI Agent 只能**建议**转移，不能直接应用。
3. 内容审批要求存在当前 content_version，且审计通过，或有记录在案的 override 理由。
4. V1 发布必须由人操作；无自主发布。
5. 每次转移写入 `audit_events`。
6. 转移函数校验：当前状态、目标状态、角色、必需数据、乐观并发（updated_at）。
