# ADR-0004 — Schema 与蓝图对齐（撤销此前的自行发挥）

- 状态：已接受（用户决策 2026-11-29，「A. 严格对齐蓝图」）
- 触发：用户质疑「我怎么感觉有偏离」，逐表核对后确认存在实质偏离

## 背景

Phase 2–5 开发中，我为了让功能跑通，改动了若干蓝图已定义的字段，**没有走 ADR 流程**
（违反 `AGENTS.md` §1「实现与本文件冲突时，停止编码并提议 ADR」）。核对结果：

| 表 | 偏离 |
|---|---|
| `brand_profiles` | 用 `status` 三态替代蓝图的 `approved BOOLEAN` |
| Brand DNA | 缺 `identity` 为必填的原始语义；多了 `brand_name`、`unknowns` |
| `topics` | 蓝图 10 个业务字段中 6 个被改名，并丢了 `audience_pain`、`cta`、`source_refs` |

最严重的是 `topics`：`premise`（前提假设）被并进 `angle`，`audience_pain`（受众痛点）直接消失。
字段少一个，AI 就少一个必须回答的问题，产物质量会无声下降。

## 决策

**Schema 以 `BLUEPRINT-V1.0.md` §7 为准。** 蓝图没给的字段，只能以「附加列」存在，
并必须在本文件与 `docs/product/mvp-scope.md` 登记理由。

### 已执行的变更（迁移 `c6fb4fe147cd`）

1. `topics` 字段改回蓝图命名：
   `premise` / `audience_pain` / `content_goal` / `hook_idea` / `key_points` /
   `evidence_notes` / `cta` / `score` / `source_refs`；
   `title` 加宽到 VARCHAR(300)、`format` 收到 VARCHAR(40)（蓝图规格）。
2. `brand_profiles` 恢复蓝图的 `approved BOOLEAN`，由 `status` 派生，二者永远一致。
3. Brand DNA 严格为蓝图的 12 个 section；`brand_name` 回归 Brand 实体，`unknowns` 移出 DNA。

数据搬迁在删除旧列**之前**完成，10 条选题与 13 个品牌档案全部保留。

### 保留的附加列（不违反蓝图，逐条说明）

| 表 | 附加列 | 理由 |
|---|---|---|
| 全部业务表 | `workspace_id` | 蓝图 §4 要求每条查询带 workspace 作用域；冗余可让隔离检查不必回表父表 |
| `topics` | `scores` / `scores_override` / `score_total` / `score_rationale` | 蓝图只有一个 `score`。拆开是为了让「模型评分」与「人工调整」互不覆盖；`score` 作为投影对外返回 |
| `topics` | `fingerprint` / `duplicate_of_id` / `similarity` | 去重需要，蓝图未定义 |
| `topics` | `strategy_id` / `plan_id` / `task_id` / `selected_at` / `converted_at` / `notes` | 可追溯与流转时间 |
| `content_versions` | `source` / `task_id` | 哪个 Agent 哪次任务产出的 |
| `project_strategies` | `checks` / `sources` / `plan_id` / `approved_by` / `approved_at` | 确定性检查结果、来源台账、审批痕迹 |
| `content_pillars` | `key` / `objective_code` / `strategy_id` | AI 需要用稳定标识引用支柱 |
| `brands` | `facts` | 访谈收集的原始事实 |
| `content_projects` | `success_metrics` | 蓝图 project 无此字段，但 §7.7 strategy 有；项目层提前收集便于策略引用 |
| `content_projects` | `market` / `locale` / `buyer_type` | 内贸/外贸双模式需要结构化市场、语言与买家类型；为空时保持国内默认行为（ADR-0043） |
| `users` / `workspaces` | `last_login_at` / `settings` | 运维必需 |

### 明确不做的事

- **不**为了「看起来和蓝图一样」而删除有用的附加列。
- **不**再新增蓝图外字段而不写在这里。

## 后果

- ✅ 现在读 schema 能和蓝图逐行对上；`contents` 与 `content_versions` 的蓝图字段 100% 齐备。
- ✅ 选题重新拥有 `audience_pain` 与 `cta`，这两个字段会被强制出现在 AI 输出里。
- ⚠️ 旧数据里 `audience_pain` 为空（无历史来源），会在下一次生成时补齐。
- ⚠️ 前端与 API 的字段名已同步改名，这是一次破坏性变更（仅内部使用，无外部消费者）。
