# ADR-0040：账号密码找回与修改（§6.12）

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：登录页、设置页、账号密码 API、工作区审计日志、SMTP 部署配置
- 相关文档：`docs/decisions/ADR-0024-workspace-member-management.md`、`docs/architecture/api-contract.md`

## 背景

系统已有注册、登录与刷新令牌轮换，但账号只能注册时设置一次密码。用户忘记密码后只能由管理员改库；登录后也没有自助修改密码入口。ADR-0024 明确把“找回密码”排除在工作区成员管理之外，本 ADR 单独定义账号密码生命周期的最小后端与界面边界。

## 决策

1. 新增两个登录态无关接口：
   - `POST /api/v1/auth/password-reset/request`，body `{"email": "..."}`。无论邮箱是否存在、账号是否启用，响应一致；成功命中时生成 30 分钟有效的单次令牌并通过部署级 SMTP 发送重置链接。
   - `POST /api/v1/auth/password-reset/confirm`，body `{"token": "...", "new_password": "..."}`。令牌只能使用一次，过期或重复使用返回 `422 VALIDATION_ERROR`。
2. 新增已登录接口 `POST /api/v1/auth/change-password`，body `{"current_password": "...", "new_password": "..."}`。当前密码错误返回 `401 UNAUTHORIZED`；新旧密码相同返回 `409 CONFLICT`。
3. 数据库新增 `password_reset_tokens` 表，只保存令牌 SHA-256、用户 ID、工作区 ID、过期时间、使用时间和时间戳；不保存明文令牌。新请求会使该用户未使用的旧令牌失效。
4. 密码重置或修改成功后撤销该用户全部未使用 refresh token；前端下次刷新会失败并回到登录页。当前 access token 在自然过期前仍有效，因为项目没有全局 token 黑名单，且本轮不引入会话表。
5. 审计事件均写入用户所属工作区：
   - `account.password_reset_requested`：`metadata={"channel": "email"}`；
   - `account.password_reset`：`metadata={"channel": "password"}`；
   - `account.password_changed`：`metadata={"channel": "password"}`。
   审计不记录令牌、邮件正文或密码哈希。
6. SMTP 配置只来自部署环境变量：`SMTP_HOST`、`SMTP_PORT`、`SMTP_USER`、`SMTP_PASSWORD`、`SMTP_FROM`、`SMTP_USE_TLS`；`PASSWORD_RESET_BASE_URL` 指定前端重置页前缀。dev 未配置 SMTP 时只写服务端日志用于本地调试；prod 未配置则发信失败并返回 `502 PROVIDER_ERROR`。
7. 申请与确认接口复用 ADR-0023 的 Redis 地址级认证限流；修改密码接口使用已登录用户身份，不额外按地址限流。
8. 前端登录页增加“找回密码？”入口，新增 `/reset-password` 页面申请与确认重置；设置页“个人资料”下增加“修改密码”卡片。修改密码与重置密码的新密码均需二次确认，避免误输导致账号无法登录。

## 明确不做

- 不实现 SSO、MFA、账号停用界面、修改登录邮箱、密码强度累积策略或登录失败锁定；
- 不把重置令牌写入审计日志、导出包或前端可见配置；
- 不实现全局 access token 立即吊销，也不引入会话表；
- 不发送欢迎邮件或成员邀请，工作区成员管理边界仍按 ADR-0024 执行。

## 后果

- 忘记密码的账号可由本人通过邮箱自助恢复，管理员不再需要改库；所有密码状态变更可在工作区审计日志中追溯。
- 生产部署必须提供 SMTP，否则重置申请会以 `502 PROVIDER_ERROR` 失败；本地开发在未配置 SMTP 时可从 API 日志取得链接。
