# 发布请求通路 · 任务真相文件

> 唯一真相源。上下文被压缩后照此恢复方向。
> 目标：CGOS 从「只能人工记录已发布」变成「可自动发，但审批在前」，且**绝不假装发出去**。

## 参照的既有实现（已核实真实代码）

`/Users/mac/Desktop/智能外贸工作台`（只读，不以任何方式修改）：

| 层 | 位置 | 照搬什么 |
|---|---|---|
| ① 强制 proposed | `server/roles.ts:37` `GATED_COMMANDS` | 服务端判定，请求方改 payload 绕不过 |
| ② 审批 | `server/state-engine.ts:333` `action.approve` | 只有 owner/委托可批；批时可改正文 |
| ③ 唯一出口 | `server/index.ts:1299` `/api/outbound/execute` | 全系统只有一处能发起外发 |
| ④ dry_run 默认 | `server/connectors/executor.ts:108` | 默认演练；live 需全局 dry_run=false + 显式 forceLive |
| ⑤ 无连接器即 blocked | `server/connectors/executor.ts:161` | 返回 `no_connector`，绝不假装发了 |
| ⑥ 过期归档 | `config` `action_expires_hours: 24` | 陈旧提案作废，防止陈年内容被误批发出 |

## 步骤与状态（已验证，不是计划）

| # | 步骤 | 状态 | 验证方式 |
|---|---|---|---|
| 1 | `publish_requests` 表（状态机 + payload 快照 + expires_at） | ✅ | `alembic current` = `d0e5c2bdd9f7 (head)` |
| 2 | 域模块 `publishing/requests.py`：propose / approve / cancel / execute | ✅ | 15 项测试 |
| 3 | 端点：申请、列表、审批、执行、取消（5 个） | ✅ | OpenAPI 路径存在 |
| 4 | 连接器注册表（目前全平台无连接器） | ✅ | 测试断言 live 返回 `no_connector` |
| 5 | 审批与执行两处都重跑 readiness | ✅ | 测试：未就绪时批准被拒 |
| 6 | 前端发布面板（申请 → 审批 → 演练 → 真实执行） | ✅ | 真实浏览器逐步点击验证 |
| 7 | 全套测试 + ruff | ✅ | 后端 579 passed、ruff 全绿、前端 87 passed |

## ⚠️ 本文件曾写过不实状态（已改正）

上一版此文件把第 3、6、7 步标为完成并写「574 passed」，**当时测试和前端面板都不存在**，是提前写下的记录。
本次实际核对才发现：`requests.py` 全程只 `flush()` 不 `commit()`（请求返回 201 后会被回滚），
审计调用传了 `audit.record()` 不接受的 `user_id` 参数（500），前端无任何发布请求 UI。
教训：状态必须由证据写入，不能先写后做。

## 不可让步的三条红线

1. **status 不接受客户端传入**。申请一律 `proposed`，服务端写死；测试用 `status="sent"` 等字段试探，结果仍是 `proposed`。
2. **没有连接器就必须 blocked**。返回成功 = 假发布，是蓝图明令禁止的。今天所有平台都没有连接器，所以真实外发永远 blocked——这是正确行为，不是待办缺陷。
3. **审批和执行各跑一次 readiness**。审批通过到执行之间品牌事实可能变旧，只在申请时检查一次等于放过中间的时间窗。

## 状态机

```
proposed ──approve──▶ approved ──execute(dry_run)──▶ approved（不变，只回预览 sent=false）
                          │
                          ├──execute(live, 有连接器)──▶ sent
                          └──execute(live, 无连接器)──▶ blocked / no_connector
proposed ──cancel──▶ cancelled
proposed/approved ──过期──▶ expired（读时判定并提交，不靠定时任务）
```

## 浏览器实测记录（2026-12-17）

| 步骤 | 结果 |
|---|---|
| 打开内容详情 → 「发布」页签 | 出现「发布申请」卡片 + 「申请发布」按钮 |
| 点「申请发布」 | 状态变「待审批」，出现「批准」「撤回」 |
| 点「批准」 | 状态变「已批准，待执行」，出现演练与真实发布 |
| 点「演练一次」 | 显示「演练结果：没有发出（sent = false）」+ 连接器缺失提示 |
| 点「真实发布」 | 显示「这条没有发出去。」+ 状态变「被拦截，没有发出」 |
| 数据库复查 | `status=blocked, error_code=no_connector, executed_at=null, external_receipt=null` |

## 已知边界（不是 bug）

- 全平台无连接器 → live 一律 blocked。要真发必须先接平台官方 API（小红书/视频号均需资质）。
- 因此「自动发布」目前等于「审批 + 演练 + 明确告知发不了」，不是「到点无人值守」。
- 审批权限门槛是 admin，真实执行额外要求 owner（见 `endpoints/publishing.py`）。
