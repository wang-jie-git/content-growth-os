# ADR-0035：V1.1 Phase 31 — AI 内容团队 Knowledge & Memory 控制台入口

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：§27.15 AI Team Console、Knowledge & Memory 导航
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.10、§27.15、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、ADR-0016、ADR-0017、ADR-0031、ADR-0032

## 背景

蓝图 §27.15 要求在既有 AI 控制台中加入 Knowledge & Memory 区域，而不是再做一个与领域页面脱节的独立仪表盘。

仓库已经有真实实现：

- 经验库支持创建、编辑、审批、拒绝、软归档、分页、字面检索、有界语义重排与出处/冲突检查；
- `agent_memories` 已支持 working / project / brand / production / growth 五类记忆的审批、过期、归档、作用域隔离和上下文准入；
- AI 内容团队已有 Command Center、任务中心、Agent 团队、工具注册表、评测中心、Skills 库、反馈汇总、用量与成本、AI 设置。

缺口是统一控制台缺少 Knowledge & Memory 入口，用户需要自己记住经验库页面的位置。

## 决策

1. 在 `AiTeamPage` 增加 `Knowledge & Memory` 标签。
2. 该标签复用已有持久化能力：
   - 提供进入经验库的链接，知识条目的详情、审批、归档、字面检索与引用/冲突检查仍在 `/knowledge` 领域页维护；
   - 内嵌 `MemoryPanel`，直接管理五类记忆的新增、批准、拒绝、归档和复评日期。
3. 不新增后端 API、数据库表、字段或迁移，不复制知识/记忆的编辑逻辑，不展示静态示例数据。
4. 权限与工作区隔离继续由现有 API 决定；前端只展示后端允许的操作。
5. 文案明确：引用/冲突检查是只读证据，不自动裁决、不自动批准、不自动移出 AI 上下文；working memory 不进入持久上下文。

## 不在本 ADR 范围

- 在 AI 内容团队内重写经验库 CRUD 或双写审批状态；
- LLM-as-judge 冲突判断、知识图谱、结构化出处外键或自动归档；
- pgvector/ANN 索引、无界语义搜索、live-model 评测；
- 宣称 §27 完整交付或 23 个角色都已完成 live-model 校准。

## 验收与证据

- `AiTeamPage.test.tsx` 检查新标签存在。
- 前端 `tsc -b`、`oxlint`、`vitest` 通过。
- 无 API 契约变化，无 Alembic 迁移。

## 后果

AI 控制台现在覆盖 §27.15 列出的主要导航区域，同时保持领域页为复杂操作的唯一事实入口。这里只补齐导航与复用，不扩大 Agent 自主权限，也不改变人工审批边界。
