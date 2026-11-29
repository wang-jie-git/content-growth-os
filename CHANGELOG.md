# Changelog

## [0.1.0] — 2026-11-29

### Added
- 独立仓库 `content-growth-os`，Phase 0 全量地基。
- 后端：FastAPI 工厂、配置、JSON 日志、统一错误信封、`/healthz`。
- 数据：Alembic 初始迁移，14 张表（identity / ai_runtime）。
- 认证：注册、登录、刷新令牌轮换、登出、Argon2id。
- 工作区：CRUD、成员、workspace 作用域校验（越权返回 404，不泄露存在性）。
- AI 运行时：Provider Adapter（OpenAI 兼容，首个真实 provider = Agnes）、Agent Registry、Tool Registry + 策略门、Context Builder、任务运行器（schema 校验 + 一次修复 + 有界重试 + 取消）。
- 任务追踪：`agent_tasks` / `agent_task_runs` / `agent_events` / `agent_usage_records`，前端任务中心与任务详情页可见上下文、事件、尝试记录、token 与耗时。
- 前端：登录/注册、工作台、AI 团队（任务/Agent/工具）、任务详情、设置。深色工作室视觉，未交付页面明确标注 Phase 而非留空。
- 测试：18 项（认证与轮换、工作区隔离、任务 allowlist、任务生命周期与幂等、工具拒绝、状态机全量转移）。

### Fixed
- 刷新令牌把 `sub` 当作 `jti` 写库，导致第二次调用登录时唯一约束冲突（由测试发现）。

### Known limitations
- 仅 2 个 Agent 可执行；其余 21 个角色只有契约，按 Phase 2–8 逐个实现。
- `TASK_EXECUTION=inline` 为默认；Celery 代码路径已就位但未在试点中启用。
- 资产存储、日历、分析、实验等页面尚未交付（标注 Phase）。
