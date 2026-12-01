# 蓝图对照审计 — V1.0

审计时间：2026-12-01
方法：逐节读 `docs/BLUEPRINT-V1.0.md`（2121 行），与代码/数据库/运行中的接口对账。
**每一条结论都来自实际命令输出**，不是凭记忆。

---

## 一、导航与页面（蓝图 §6）

蓝图定义 9 个主入口 + 2 个详情页（内容创作、生产）。

| 蓝图 | 实现 | 状态 |
|---|---|---|
| 工作台 `/dashboard` | ✅ | 有 |
| 品牌中心 `/brands` + `/brands/:id` | ✅ | 有 |
| 内容项目 `/projects` + `/projects/:id` | ✅ | 有 |
| 内容创作 `/contents/:id` | ✅ | 有 |
| 内容日历 `/calendar` | ✅ | 有 |
| 资产中心 `/assets` | ✅ | 有；上传时可填写标签与使用权/备注，并走 `upload-url → PUT → complete` |
| 增长分析 `/analytics` | ✅ | 有 |
| AI 内容团队 `/ai-team` | ✅ | 有 |
| 设置 `/settings` | ✅ | 有 |
| 生产 `/production/:id` | 并入内容详情「拍摄方案」页签 | ✅ 等价 |

**结论：页面完整。** `/production` 合并进内容详情是合理简化，蓝图本身允许 MVP 灵活。

---

## 二、数据库 schema（蓝图 §7）

蓝图定义 **21 张表**；数据库实际 **35 张**。

### 重命名（有 ADR）

| 蓝图 | 实际 | 依据 |
|---|---|---|
| `ai_tasks` | `agent_tasks` | ADR-0002 |
| `ai_task_runs` | `agent_task_runs` | ADR-0002 |

### 非蓝图新增（需 ADR 登记）

| 表 | 是否登记 |
|---|---|
| `agent_events` `agent_usage_records` `agent_task_nodes` `agent_task_plans` | ✅ ADR-0002 |
| `knowledge_items` | ✅ ADR-0005 |
| `brand_interviews` `refresh_tokens` `topic_batches` `agent_approval_requests` `agent_tools` `agent_tool_runs` `agent_definitions` `agent_memories` `agent_feedback` `agent_workflow_versions` | ✅ ADR-0007 |
| `agent_versions` `agent_evaluations` `agent_skills` `agent_skill_bindings` | ✅ ADR-0007 扩展 / ADR-0009 / ADR-0012 |

**文档债务已清**：仓库宪法 §4 要求非蓝图表登记 ADR；本轮复核确认
ADR-0007 已覆盖原先未登记的 8 张表，后续评测、Skills 与反馈表也都有对应 ADR。

---

## 三、API 契约（蓝图 §8）

> **2026-12-01 复核更新**：下文「6 项功能缺失」已过期。内容局部 AI 改写、
> 多版本变体、版本恢复、分析概览（含筛选）、单条指标手工录入、Insights 编辑
> 均已实现并有测试；§27.3 的 23 个业务 Agent 已在 V1.1 注册并接入固定工作流或有界动态草案，
> 另有 `runtime_probe` 系统自检，共注册 24 个。完整团队不等于自主执行：
> 开放式 Plan-and-Execute、live-model 评测等仍按 ADR-0008 演进；有界动态草案见 ADR-0027，受约束 Workflow H 自然语言入口见 ADR-0028。
> 设置页已补个人资料编辑、工作区审计日志、业务数据导出与已注册账号的团队管理。

蓝图 **85 个端点**，实现 **108 个**（用 OpenAPI 实际导出比对）。

### 路径不同但功能等价（**非缺陷**）

| 蓝图 | 实际 | 说明 |
|---|---|---|
| `POST /topics/{id}/select` `reject` | `POST /topics/{id}/status` | 统一状态机端点，服务层校验合法转移 |
| `POST /contents/{id}/submit-review` `approve` `archive` | `POST /contents/{id}/status` | 同上 |
| `GET /publishing-records` | `GET /publish-records` | 命名差异 |
| `GET /projects/{id}/strategy` | 包含在 `GET /projects/{id}` 里 | 减少往返 |
| `DELETE /pillars/{id}` | `PATCH /pillars/{id}` | 软归档，蓝图要求的就是 soft archive |
| `GET /me` | `GET /auth/me` | 命名差异 |

**判断**：统一状态机端点是**更好的设计**——它把「合法转移」的裁决放在服务层，
而不是靠一堆动作端点各自实现。蓝图允许这种实现方式。

### 历史缺口清单（实现状态见本节顶部的复核更新）

| 缺口 | 蓝图章节 | 影响 |
|---|---|---|
| **内容 AI 动作**（改写选中、加强钩子、缩短、加证据占位、换语气） | §6.6 | 内容编辑器只能整篇重生成，不能局部改 |
| **内容多版本生成（variants）** | §6.6 | 一次只能出一个版本，没法比较 |
| **内容版本回滚** | §6.6 | 有版本历史和 diff，但**不能回滚到旧版** |
| `GET /analytics/overview` | §6.10 | 有 `/analytics`，缺按时间/项目/平台筛选的概览 |
| `PATCH /insights/{id}` | §8 | 有 status 变更，缺内容编辑 |

**其中前两项影响最大**：蓝图画的内容编辑器是「选一段 → 让 AI 改这一段」，
现在是「整篇重来」。对 40-60 秒的短视频脚本，整篇重生成会丢掉已经改好的段落。

---

## 四、状态机（蓝图 §11）

逐条比对，**三个状态机与蓝图完全一致**：

```
项目  planning → active → paused → completed → archived          ✅
选题  idea → researched → selected → converted（+rejected/archived） ✅
内容  draft → ready → in_production → production_ready → review
      → approved → scheduled → published → analyzed → archived    ✅
      分支 review → revision_requested → draft                     ✅
```

附加约束也已落实：

- ✅ 非法转移返回 409 `INVALID_STATE_TRANSITION`
- ✅ 状态只经领域服务变更
- ✅ **AI 不直接改状态**（`grep` 确认 `app/ai/` 里没有任何 set_status）
- ✅ 发布需要人工操作，无自主发布

---

## 五、设置与数据导出（蓝图 §6.12）

设置页的「团队与权限」支持 owner/admin 把**已注册账号**加入工作区并调整 editor/viewer/admin 角色（ADR-0024）；成员列表与邮箱仅 admin+ 可见，每次变更写 `member.added` / `member.role_changed` 审计。不提供邮件邀请、成员移除、owner 转让或 SSO。

设置页已提供工作区级业务数据 JSON 导出（ADR-0022）：owner/admin 可从设置页或 `GET /workspaces/{id}/export` 下载品牌、项目、选题、内容版本、拍摄、素材元数据、发布记录、指标、洞察、审核与知识库；显式排除凭据、成员邮箱、AI 任务快照和素材文件字节，每次导出写审计。该快照不替代 PostgreSQL 整库备份。

## 六、AI Agent（蓝图 §10 / §27.3）

蓝图 §10 的 10 个 MVP 角色已全部覆盖；§27.3 的 23 个业务角色已在
`apps/api/app/ai/agent_registry.py` 注册，另有一个 `runtime_probe` 系统自检 Agent，
共 **24 个注册项**。自动化测试 `test_phase18_agent_roster.py` 校验 23 个业务角色无一缺漏。

工作区级 Agent 启停已落地：admin+ 可在 Agent 团队页停用/启用业务 Agent，停用后该工作区的新任务创建会被服务端拒绝，切换写入审计；系统自检 Agent 不可停用。Phase 23（ADR-0027）已交付**有界**动态 Plan-and-Execute：从已登记的只读步骤生成 2–5 步草案，草案只读、`draft_id` 过期失效，创建计划后仍需人工批准。开放式自主规划、无人值守多轮返修与自然语言 Workflow H 仍属 V1.1+ 后续范围。

| §27.3 角色 | 状态 |
|---|---|
| `content_director` | ✅ 独立 Agent + 受控计划提案（人工批准） |
| `brand_strategist` | ✅ 品牌访谈/画像接口 |
| `content_strategist` `audience_insight_agent` `trend_researcher` `competitor_analyst` `content_researcher` | ✅ |
| `topic_planner` `calendar_planner` `experiment_planner` | ✅ |
| `script_writer` `visual_director` `production_director` `repurposing_editor` | ✅ |
| `content_auditor` `platform_format_advisor` `publishing_checklist_agent` `ai_quality_auditor` | ✅ |
| `community_insight_agent` `growth_analyst` `diagnostician` `experiment_evaluator` | ✅ |
| `knowledge_curator`（ADR-0005） | ✅ |
| `runtime_probe`（非业务角色） | ✅ 系统自检 |

**注册 ≠ 自主执行**：角色运行仍由服务端登记的工作流或 Phase 23 的有界动态草案触发，计划均需人工审批；
动态草案只可组合已登记的只读步骤，不接收客户端拓扑，不自动写内容、审批或发布。
模型自主规划、自然语言 Workflow H、live-model 评测与 LLM-as-judge
仍属于 ADR-0008 所述 V1.1+ 后续范围。每个注册 Agent 均有严格输出 Schema、
版本化提示词和工具白名单，详见 `apps/api/app/ai/tool_registry.py`。

**Context Builder 优先级**、品牌 DNA 注入、知识作用域过滤均已验证（Phase 9 P9-3）。

---

### API 限流（ADR-0023）

认证接口（注册/登录/刷新）按客户端地址、AI 任务创建按 `workspace_id:user_id`，
通过 Redis 共享 60 秒固定窗口执行 `rate_limit_auth_per_minute` / `rate_limit_ai_per_minute`。
超限返回 `429 RATE_LIMITED` 与 `Retry-After`；Redis 不可用时 fail closed 返回
`503 RATE_LIMITER_UNAVAILABLE`，不会静默放行。网关仍应提供连接级/DDoS 防护；
API 不信任用户自带的转发头，生产必须由可信代理覆盖客户端地址。

## 七、本轮发现并修复的缺陷

### 分页参数完全未生效（High）

蓝图 §9 要求 `limit` 默认 20、最大 100。实测：

```
limit=2 → 返回 30 条   ← 参数被忽略
limit=500 → 200         ← 没有上限
```

根因：列表接口声明了 `Page` 信封，但 `list_topics` 不接收 `limit`，
`total=len(items)` 用的是**本页条数**而不是总数。

数据量小时完全看不出来；一旦某个项目积累几百条选题，页面会一次拉全量。

**修复**：新增 `app/api/pagination.py` 共享依赖（`limit` 1–100、`offset`），
topics 接口接入；`total` 改为独立的 `count_topics()` 精确计数。

验证：

```
limit=5   → 本页 5 条  | total=30 | next=5
limit=20  → 本页 20 条 | total=30 | next=20
limit=100 → 本页 30 条 | total=30 | next=None
limit=500 → 422
```

---

## 八、结论

| 维度 | 状态 |
|---|---|
| 页面导航 | ✅ 完整 |
| 状态机 | ✅ 与蓝图逐条一致 |
| AI 不越权 | ✅ 确认 |
| 数据 schema | ✅ 非蓝图表已由 ADR-0007 及后续 ADR 登记 |
| API 契约 | ✅ 原 6 项缺失已补齐（2026-12-01 复核） |
| 分页 | ✅ 列表接口已分页；内容/品牌/项目/资产/任务页已接分页控件 |
| 资产元数据 | ✅ 上传时可填写标签、使用权/备注并关联内容；素材卡片可编辑标签/使用权/关联，内容自动同步所属项目 |
| 设置页 | ✅ 个人资料编辑 + 工作区审计日志（admin+）+ 业务数据导出（admin+）+ 团队与权限：添加已注册账号、调整 editor/viewer/admin 角色（admin+，ADR-0024） |

**核心链路（品牌 → 策略 → 选题 → 内容 → 脚本）完整可用。**
原审计列出的编辑器局部 AI 动作、变体、版本恢复、分析概览与 Insights 编辑
已补齐；Phase 23 还补齐了有界动态 Plan-and-Execute（ADR-0027）。仍属后续的是
开放式动态编排、Workflow H、live-model 评测/LLM-as-judge、工作区自建凭据、
向量/语义检索，以及邮件邀请/成员移除/owner 转让等 V1.1+ 能力。
素材存储已支持本地磁盘或 S3 兼容对象存储（ADR-0025），但本机尚未对真实 S3/MinIO 做端到端验收。
AI Provider 已支持部署级、单次、仅针对可重试故障的备用端点降级（ADR-0026），默认关闭；
本机未做真实双 endpoint 故障演练，工作区仍不能自建 provider 凭据。
