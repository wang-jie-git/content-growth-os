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
| `brand_interviews` | ❌ **未登记** |
| `refresh_tokens` | ❌ **未登记** |
| `topic_batches` | ❌ **未登记** |
| `agent_approval_requests` | ❌ **未登记** |
| `agent_tools` `agent_tool_runs` | ❌ **未登记** |
| `agent_definitions` | ❌ **未登记** |
| `agent_memories` | ❌ **未登记** |

**这是真实缺口**：仓库宪法 §4 要求「schema 权威是蓝图 §7，非蓝图表必须登记 ADR」。
8 张表没有登记——不是数据错误，是**文档债务**。见下节处理。

---

## 三、API 契约（蓝图 §8）

> **2026-12-01 复核更新**：下文「6 项功能缺失」已过期。内容局部 AI 改写、
> 多版本变体、版本恢复、分析概览（含筛选）、单条指标手工录入、Insights 编辑
> 均已实现并有测试；§27.3 的 23-Agent 是 V1.0 升级目标而非 MVP 基线，
> 当前注册 11 个 Agent。设置页已补个人资料编辑与工作区审计日志。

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

### 真实缺失（**6 项**）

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

## 五、AI Agent（蓝图 §10）

蓝图 10 个角色，实现 **11 个**（多一个 `runtime_probe` 自检 Agent）。

| 蓝图角色 | 实现 |
|---|---|
| Brand Strategist | ✅ |
| Content Strategist | ✅ |
| Researcher | ✅ |
| Topic Planner | ✅ |
| Script Writer | ✅ |
| Production Director | ✅ |
| Content Auditor | ✅ |
| Growth Analyst | ✅ |
| Content Director | 由编排层承担，未单独建 Agent |
| Diagnostician | ✅ |
| — | `knowledge_curator`（ADR-0005 新增） |

**Context Builder 优先级**、品牌 DNA 注入、知识作用域过滤均已验证（Phase 9 P9-3）。

---

## 六、本轮发现并修复的缺陷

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

## 七、结论

| 维度 | 状态 |
|---|---|
| 页面导航 | ✅ 完整 |
| 状态机 | ✅ 与蓝图逐条一致 |
| AI 不越权 | ✅ 确认 |
| 数据 schema | ⚠️ 8 张表未登记 ADR（文档债务） |
| API 契约 | ✅ 原 6 项缺失已补齐（2026-12-01 复核） |
| 分页 | ✅ 列表接口已分页；内容/品牌/项目/资产/任务页已接分页控件 |
| 资产元数据 | ✅ 上传时可填写标签、使用权/备注并关联内容；素材卡片可编辑标签/使用权/关联，内容自动同步所属项目 |
| 设置页 | ✅ 个人资料编辑 + 工作区审计日志（admin+） |

**核心链路（品牌 → 策略 → 选题 → 内容 → 脚本）完整可用。**
缺口集中在「内容编辑的精细化操作」和「分析概览」，属于**V1.1 范围**，
不影响当前主流程。
