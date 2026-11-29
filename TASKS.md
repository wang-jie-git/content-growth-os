# 任务状态

状态取值：`TODO` / `IN_PROGRESS` / `DONE (verified <日期>)` / `BLOCKED`。
只有当验收标准有证据（测试输出、截图、命令回显）时才可标记 DONE。

## Phase 0 — 仓库、宪法与本地环境
| # | 任务 | 状态 |
|---|---|---|
| 0.1 | 独立仓库初始化（不依赖 ONE） | DONE (2026-11-29) |
| 0.2 | 宪法/架构/路线图/任务/AI 团队/工作流文档 | DONE (2026-11-29) |
| 0.3 | monorepo 布局（apps/web + apps/api） | DONE (2026-11-29) |
| 0.4 | .env.example / .gitignore / Makefile / docker-compose | DONE (2026-11-29) |
| 0.5 | lint / test / typecheck 命令 | DONE (2026-11-29) |
| 0.6 | PostgreSQL + Redis 独立容器 | DONE (2026-11-29) |
| 0.7 | 健康检查 `/healthz` | DONE (2026-11-29) |

## Phase 1 — 平台地基 + AI 运行时地基
| # | 任务 | 状态 |
|---|---|---|
| 1.1 | FastAPI 工厂、配置、结构化日志、统一错误格式 | DONE (2026-11-29) |
| 1.2 | SQLAlchemy 2 + Alembic 初始迁移（14 表） | DONE (2026-11-29) |
| 1.3 | 注册/登录/刷新轮换/登出 + Argon2id | DONE (2026-11-29) |
| 1.4 | 工作区与成员、workspace 作用域依赖 | DONE (2026-11-29) |
| 1.5 | 审计事件（workspace 创建/修改、状态转移） | DONE (2026-11-29) |
| 1.6 | Provider Adapter（OpenAI 兼容）+ 模型路由层 | DONE (2026-11-29) |
| 1.7 | Agent Registry（2 个可执行 Agent，23 个角色契约在 AI_TEAM.md） | DONE (2026-11-29) |
| 1.8 | Tool Registry + 策略门（拒绝默认） | DONE (2026-11-29) |
| 1.9 | 规范任务模型 agent_tasks / runs / events / usage | DONE (2026-11-29) |
| 1.10 | Context Builder（分区 + 优先级 + 快照） | DONE (2026-11-29) |
| 1.11 | 任务运行器：schema 校验 + 一次修复 + 重试 + 取消 | DONE (2026-11-29) |
| 1.12 | 前端：登录/工作台/AI 团队/任务详情/设置 | DONE (2026-11-29) |
| 1.13 | 真实 provider 端到端验证（agnes-3.0-flash） | DONE (2026-11-29) |

## Phase 2 — 品牌中心 + 品牌 Agent（下一步）
| # | 任务 | 状态 |
|---|---|---|
| 2.1 | brands / brand_profiles 模型与迁移 | TODO |
| 2.2 | Brand Strategist 访谈与 DNA 生成任务 | TODO |
| 2.3 | 版本化、审批、恢复（恢复=新版本） | TODO |
| 2.4 | 品牌中心 UI（资料编辑 / 访谈向导 / DNA 审批） | TODO |
| 2.5 | 工作流 A 验收 | TODO |

## Phase 3–9
见 `docs/product/mvp-scope.md`，按顺序逐段展开。
