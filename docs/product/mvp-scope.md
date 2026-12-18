# MVP 范围裁决（本仓库实际执行口径）

> 蓝图 `docs/BLUEPRINT-V1.0.md` 是设计基线；本文件是**本仓库的取舍**。冲突时以本文件为准，并在此记录理由。

## 与蓝图的刻意偏离

| # | 蓝图 | 本仓库 | 理由 |
|---|---|---|---|
| 1 | Celery + Redis 跑全部 AI 任务 | 保留 Celery 架构位，但 V1 默认 `TASK_EXECUTION=inline`（FastAPI BackgroundTasks） | 单机 30 天试点无需 broker；代码按 Celery 任务函数书写，切换只改配置 |
| 2 | MinIO / S3 资产存储 | `storage/` 抽象，V1 用本地磁盘实现 + 签名路由 | 试点阶段资产量小；接口与 S3 一致，后续替换不动业务代码 |
| 3 | shadcn/ui | Tailwind v4 + 自建极简组件层 | 减少依赖体积与版本漂移；视觉方向见 §14 自建更可控 |
| 4 | 前端 TipTap 富文本 | 结构化分节字段（标题/钩子/分段/字幕/配文/话题/CTA） | 脚本本质是结构化，不是富文本；便于版本 diff 与 AI 定点改写 |
| 5 | 23 个 Agent 全部一等 UI | 全部登记进 Agent Registry；Phase 2–8 逐步接入 UI 入口 | 注册表完整、入口按 Phase 增补（蓝图 §27.3 尾注允许） |
| 6 | 向量检索 | V1 只做 PostgreSQL 结构化 + 全文检索 | 蓝图 §27.10 明确「先结构化过滤」，向量仅在必要时引入 |
| 7 | §27 完整 23-Agent Agent Native（动态编排、Skills、评测与控制台） | 作为 V1.1+ 演进范围，不纳入当前 V1.0 基线 | 当前先交付固定工作流 + 人工审批的可用闭环；边界与验收见 `docs/decisions/ADR-0008-agent-native-v1.1-scope.md` |

## Schema 附加列登记（ADR-0004）

蓝图 §7 是 schema 的唯一权威。以下附加列经登记后保留，逐条理由见 `docs/decisions/ADR-0004-schema-alignment.md`：

`workspace_id`（全部业务表）· `topics.{scores, scores_override, score_total, score_rationale, fingerprint, duplicate_of_id, similarity, strategy_id, plan_id, task_id, selected_at, converted_at, notes}` ·
`content_versions.{source, task_id}` · `project_strategies.{checks, sources, plan_id, approved_by, approved_at}` ·
`content_pillars.{key, objective_code, strategy_id}` · `brands.facts` · `content_projects.{success_metrics, market, locale, buyer_type}` ·
`users.last_login_at` · `workspaces.settings`

> 新增蓝图外字段前，先在本文件与 ADR 登记；否则视为违反 `AGENTS.md` §1。

## Phase 与验收（按蓝图 §27.16）

| Phase | 交付 | 验收证据 |
|---|---|---|
| 0 | 仓库、宪法文档、前后端脚手架、db/redis、健康检查、lint/test 脚本 | `make dev` 干净启动；`/healthz` 200 |
| 1 | Auth、Workspace、成员与作用域、审计、Provider Adapter、Agent Registry、Tool Registry、AI Task 模型、Context Builder 接口、Task Center 基础 UI | 真实 provider 跑通一个测试 Agent，输出落库、trace 可见、重试/取消可用、受限工具被拒 |
| 2 | Brand Center + Brand Strategist / Knowledge Curator / Auditor；工作流 A | 访谈→DNA 草稿→缺字段说明→版本→人工审批后才成为 canonical |
| 3 | Project / Strategy / Pillars + Content Strategist + Director 编排；工作流 B | 多 Agent 策略流程产出任务图、证据、持久产物、审批门 |
| 4 | Topic Engine + Trend Researcher / Competitor Analyst / Calendar Planner；工作流 C | 批量选题可溯源到策略；研究 vs 头脑风暴明确区分；评分可编辑 |
| 5 | Content Studio + Script Writer / Visual Director / Repurposing Editor / Auditor；工作流 D | 选题→可开拍包（脚本+分镜+变体+审计+版本+人工接受） |
| 6 | Production + 批量拍摄；工作流 E | 多条内容可编组为实际拍摄场次并跟踪 |
| 7 | Calendar / Assets / Platform Advisor / Publishing Readiness；工作流 F | 发布准备完备可审计；手工发布结果被记录；无假自动发布 |
| 8 | Analytics / Diagnostician / Experiment / Community / Knowledge Curator；工作流 G | 分析只用真实指标；实验可追踪；经验可沉淀为已批准知识 |
| 9 | 评测套件、安全、pilot 就绪 | 无高危未决项；每日运营无需开发者介入；备份恢复演练通过 |

## 本轮交付目标

**Phase 0 完成并留证**，然后进入 **Phase 1**。Phase 1 完成前不触碰品牌/项目/内容等业务域。
