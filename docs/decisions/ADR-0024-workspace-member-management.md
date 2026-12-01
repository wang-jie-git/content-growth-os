# ADR-0024：工作区成员管理与角色边界（§6.12）

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：设置页「团队与权限」、工作区成员 API、审计日志
- 相关文档：`docs/architecture/api-contract.md`、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`

## 背景

蓝图要求多工作区与角色隔离，但此前只有注册时自动创建 owner 与创建新工作区，没有把其他已注册账号纳入现有工作区的正式入口；成员列表还把邮箱暴露给任意成员。团队协作因此只能靠直接改库，且无法留下可追溯的角色变更记录。本 ADR 固化当前交付的成员管理边界，避免把「成员管理」误解为「邀请、账号生命周期与 SSO」。

## 决策

### 1. 只管理已注册账号的成员关系

- `GET /api/v1/workspaces/{workspace_id}/members` 返回成员列表，需要 `admin+`；邮箱只对 owner/admin 可见。
- `POST /api/v1/workspaces/{workspace_id}/members` 以 `{"email": "...", "role": "editor"}` 把**已注册且启用**的账号加入当前工作区，成功 `201`；不存在或停用的账号分别返回 `404`/`422`，不发送邀请邮件，也不创建账号。
- `PATCH /api/v1/workspaces/{workspace_id}/members/{user_id}` 修改成员角色，body `{"role": "viewer"}`。
- 复用现有 `workspace_members` 表，不新增迁移。

### 2. 角色与授权边界

- 可分配角色为 `admin`、`editor`、`viewer`；`owner` 不通过这两个接口分配或变更。
- 列表、添加与改角色均要求调用者是 `owner` 或 `admin`；非工作区成员得到 `404`，成员但权限不足得到 `403`。
- 只有 `owner` 能授予 `admin` 角色或变更现有 `admin` 的角色；`admin` 只能添加/调整 `editor` 与 `viewer`，不能通过接口自我提权或创建同级管理员。
- 重复添加已有成员返回 `409`；角色值非法返回 `422 VALIDATION_ERROR`。
- 不提供移除成员、转让 owner 或修改 owner 角色。

### 3. 审计

每次成功添加或改角色写工作区审计：

- `member.added`，记录目标用户 ID、邮箱、分配角色；
- `member.role_changed`，记录目标用户 ID、邮箱、原角色与新角色。

审计不记录密码、令牌或其他凭据。失败请求不写成功审计。

## 明确不做

- 邮件邀请、待接受邀请、自动创建账号、找回密码或账号停用；
- 移除成员、owner 转让、多 owner；
- SSO、SCIM、外部目录同步与企业级组织层级；
- 细粒度资源级权限或按 Agent 的成员授权。

## 后果

- 团队协作可用，且所有角色变更可追溯；未注册用户仍需先自行注册，再由 owner/admin 添加。
- 成员管理仍是「工作区级角色」而非完整企业 IAM；上述明确不做项如需交付，必须另立 ADR 定义邀请生命周期、所有权转移与身份源边界。
