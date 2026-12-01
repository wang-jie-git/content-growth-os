# ADR-0023：API 请求限流（Redis 共享固定窗口）

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：登录/注册/刷新、AI 任务创建、运维配置
- 相关文档：`docs/BLUEPRINT-AUDIT-2026-12.md`、`docs/EVIDENCE-phase10.md`

## 背景

`rate_limit_auth_per_minute` 与 `rate_limit_ai_per_minute` 此前只是配置声明，API 本身没有限流。只依赖部署网关会让自托管、直连 API 和多个副本之间的保护不一致；进程内计数器也会被多副本绕过。蓝图 §27 还要求对 AI 调用控制速率与成本。

## 决策

1. **位置**：在 API 内执行。认证接口在读取请求体之后、数据库认证之前计数；AI 任务创建在完成工作区权限检查后、预算检查与任务落库之前计数。
2. **存储**：Redis `INCR` + 首次请求 `EXPIRE` 的 60 秒固定窗口，键为 `cgos:ratelimit:<scope>:<identity>:<window>`。所有副本共享同一个预算，API 重启不清零。
3. **作用域**：
   - `auth`：按代理解析出的客户端地址（`request.client.host`）计；登录前没有可信账号身份，按邮箱会让攻击者轮换邮箱绕过。
   - `ai`：按 `workspace_id:user_id` 计；同一工作区的不同成员不会互相占用预算，独立工作区之间隔离。
4. **配置**：复用已有两个 `*_per_minute` 设置；正整数启用，`0` 显式关闭（本地调试/测试），不要用 `0` 作为生产值。
5. **失败语义**：超限返回既有错误结构 `429 RATE_LIMITED`，`details` 含 scope、limit、`retry_after_seconds`，并附 `Retry-After` 响应头。Redis 不可用时 **fail closed** 返回 `503 RATE_LIMITER_UNAVAILABLE`，不会静默放行。
6. **客户端 IP 的真实性**：API 当前只信任 `request.client.host`。生产部署必须位于可信反向代理后，由其覆盖 `X-Forwarded-For` / `X-Real-IP`，再把代理解析后的地址交给 ASGI server；**不直接信任用户自带的转发头**，否则可伪造地址绕过认证限流。
7. **测试**：使用内存 Redis double 验证窗口、scope 隔离、429/Retry-After、Redis 故障 fail closed 与 `0` 关闭；测试环境默认置 0，避免共享开发 Redis 污染结果。

## 明确不做

- 不是令牌桶/滑动窗口；固定窗口允许窗口边界短时双倍突发，当前规模可接受。
- 不替代 AI 预算闸门（ADR-0020）——限流控制频率，预算控制金额；两者都必须保留。
- 不实现按 IP 的 AI 限流、分布式公平队列或验证码；需要时另立 ADR。
