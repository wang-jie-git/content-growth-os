# ADR-0034：`script_revision_loop` 有界两轮返修

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：计划编排、脚本审核、自动返修、人工抽查、预算闸门、Command Center
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.6、ADR-0008、ADR-0014、ADR-0020、ADR-0033

## 背景

ADR-0014 交付了 `review → revision → re_review` 的单轮人工返修循环。实际使用中，首轮返修后复查仍可能要求修改，但继续返修只能另建计划，导致审核证据、轮次与内容版本之间的联系断裂。

本次只放宽 **一个固定模板** 的轮次上限，不把循环变成任意 DAG 或无限自主循环。自动化仍以人类批准具体计划为前提，且永远停在人工抽查点。

## 决策

### 1. 仅适用于 `script_revision_loop`

- 服务端模板仍固定为 `review → revision → re_review`（第 1 轮）及 `review-r2 → revision-r2 → re_review-r2`（第 2 轮）。
- 每个计划最多 2 轮；第 2 轮节点只在第 1 轮复查结论**仍为 `revise`**、自动额度仍存在且预算闸门通过时创建。
- `review-r2` 等节点使用独立的审核记录；不覆盖第 1 轮的结论、证据或内容版本。
- 模板校验拒绝 `max_rounds > 2`。客户端不能提交步骤、依赖、Agent、模板或轮次。

### 2. 显式 opt-in 与停止条件

- `auto_revise=true` 仅接受 `script_revision_loop`；非该动作返回 `422`。未 opt-in 的循环每轮返修都必须人工批准，人工最多可开启 2 轮。
- opt-in 在计划创建时由 `editor+` 提出，在计划审批时写入新的 `auto_revision_at` 证明；旧节点上的标记不能单独授权执行。
- 自动 continuation 只在以下条件全部满足时发生：
  - 当前复查完整且结论为 `revise`；
  - 尚未达到 2 轮；
  - 计划在审批时已显式 opt-in；
  - `script_writer` 的工作区预算和价格均能核实且允许下一次调用。
- 任一审核 `pass` 即停止；2 轮用完即停止；预算不足、价格无法核实或证据缺失时 fail-closed 停止。
- 终点统一为 `paused` + `human_spot_check`，并记录非空 `stop_reason`。预算停止写 `plan.loop.automatic_stopped`（`stop_reason=budget`）。
- **不会**自动批准、发布或将内容状态改为已批准；人工抽查、批准与发布仍走既有端点。

### 3. 预算

- 计划创建时的预检使用 `script_writer` 的最大调用预留；响应中的 `auto_revision_estimate` 表示最多 2 次 writer 调用的上限（当前为 8000 tokens），不是实际消耗。
- 每次自动 continuation 前重新读取工作区预算和真实 usage；无法核实成本时不猜测放行。
- 第 1 轮正常完成后，若实际用量加下一次预留超过上限，直接停在人工抽查，不创建第 2 轮节点。

### 4. 人工抽查接口

- 继续使用 `GET /plans/{id}` 的 `revision_suggestion.loop` 检查 `round`、`max_rounds`、`stage`、`stop_reason` 和 `eligible`。
- 人工批准第 2 轮使用既有 `POST /plans/{id}/revisions`；达到 2/2 后再次调用返回 `409`。
- 计划明细与 Command Center 文案必须显示“最多 2 轮”“停在人工抽查”“不会自动批准或发布”，不得暗示无限返修或自主发布。

## 不在本 ADR 范围

- 任意 Agent 的通用返修循环、动态任务图、并行多分支或超过 2 轮。
- 自动通过审核、自动批准内容、自动发布或自动修改已发布内容。
- 前端自行推断轮次、放行预算或合并审批。

## 后果

- 返修、复查和内容版本在单个计划内可追溯，最多两轮不会无限消耗模型调用。
- 只要预算、证据或审批任一条件不成立，系统停在人工端点，而不是悄悄继续。
- 未来若要扩大轮次或复用到其他工作流，必须新增 ADR，重新定义预算、停止条件与审计证据。

## 验收门槛

- opt-in 且连续 `revise` 时恰好生成 3 个首轮任务和 3 个第二轮任务，最终停在 2/2 人工抽查。
- 首轮复查 `pass` 时不创建 `review-r2`。
- 真实 usage 加下一次预留超过预算时不创建任何第二轮节点。
- 非 opt-in 计划不会自动续轮；人工最多开启第 2 轮，第 3 次请求被拒绝。
- 临时模拟用完两轮后计划状态为 `paused`，内容仍为 `draft`，不存在自动批准或发布。
