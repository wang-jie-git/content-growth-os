# 远山如 · 内容运营中心（Content Growth OS）

> 独立 AI 内容运营系统。让内容生产成为系统，让增长复盘成为闭环。
> 蓝图：`docs/BLUEPRINT-V1.0.md` ｜ 本仓库执行口径：`docs/product/mvp-scope.md`

**状态：Phase 0 ✅ / Phase 1 ✅**（证据见 `docs/EVIDENCE-phase0-1.md`）

## 它现在能做什么

- 注册账号 → 自动创建工作区（owner）→ 登录，刷新令牌轮换。
- 工作区内一切操作有租户边界：跨工作区访问返回 404，不泄露存在性。
- 发起一次 **真实模型** 的受控任务（Agnes / agnes-3.0-flash），并完整追踪：
  上下文装配了哪些章节 → 发给模型什么 → 模型返回什么 → 是否通过 schema 校验（不通过会做一次有界修复）→ token / 耗时 / 供应商请求 ID → 生命周期事件 → 每次尝试记录。
- 失败可重试（有次数上限），运行中可取消。
- Agent 目录与工具注册表可见；受限工具（发布、删除）对 Agent 永久拒绝，且策略检查接口只解释不执行。
- 尚未交付的页面（品牌、项目、内容、日历、资产、分析）在导航里**明确标注 Phase**，不会伪装成可用功能。

## 快速开始

```bash
cp .env.example apps/api/.env     # 填 LLM_API_KEY 与新的 JWT_SECRET
make db-up && make migrate        # PostgreSQL 16 (15532) + Redis (16379)
make api                          # http://127.0.0.1:8010  (/docs)
make web                          # http://127.0.0.1:3081
make check                        # ruff + tsc + pytest
```

## 结构

```
apps/api    FastAPI + SQLAlchemy 2 + Alembic + Celery(就位)
  app/core        配置 / 安全 / 日志 / 错误 / 依赖
  app/domains     identity（用户·工作区·审计）· ai_runtime（任务·注册表·用量·记忆）
  app/ai          providers（适配器）· agents 注册表 · schemas · prompts · orchestration
  app/workflows   显式状态机（task / project / topic / content）
apps/web    React 19 + Vite + Tailwind v4 + TanStack Query
docs       蓝图、架构、ADR、runbook、证据
```

## 不做什么

- 不依赖、不调用、不复制 ONE 的任何代码或数据。
- 不让 AI 自主发布、审批、删除、改权限。
- 不用假数据、假图表、假集成冒充完成度。

工程约束见 `AGENTS.md`；工作流契约见 `WORKFLOW.md`；Agent 契约见 `AI_TEAM.md`。
