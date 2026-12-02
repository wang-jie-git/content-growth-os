# ADR-0012：V1.1 阶段 4B — AI 控制台只展示已持久化能力

- 状态：Accepted
- 日期：2026-12-01
- 影响范围：AI 内容团队控制台、离线评测、版本化 Skill、反馈汇总
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.15、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、ADR-0009、ADR-0010、ADR-0011

## 背景

Phase 1–3 已分别持久化不可变 Agent 版本、固定离线评测、版本化 Skill 与人工反馈，Phase 4A 已持久化工作流模板与人工返修。这些能力此前主要通过 API 和任务详情中的反馈表单使用，缺少统一的查看入口；§27.15 要求 Evaluation Center 与 Skills Library，但不能以静态卡片或假趋势冒充实现。

## 决策

**Phase 4B 只在 AI 内容团队控制台中展示上述已存在 API 和持久化记录；不新增表，不新增模型能力，不引入自动优化。**

### 1. 控制台导航

- 既有：任务中心、Agent 团队、工具注册表。
- 新增：评测中心、Skills 库、反馈汇总。
- 评测中心与 Skills 库直接读取现有工作区 API；反馈汇总读取 `agent-feedback/summary`。
- 页面只显示加载、失败、空与成功状态；权限以后端响应为准。前端按 `viewer` 隐藏写按钮，仅用于避免误操作，不构成授权。

### 2. 评测中心

- 展示固定套件、不可变 Agent 版本与评测运行列表，并可打开逐用例结果。
- `editor+` 可按当前 Agent 合同运行一次 mock 离线评测；`viewer` 只读。
- 明确标注：这是确定性回归基线，不是线上模型质量、不是内容审批、不是质量晋升门禁。
- 本期不做跨版本差异图、在线模型评测、LLM-as-judge 或自动版本晋升；避免把单次得分画成未经证明的趋势。

### 3. Skills 库

- 展示 Skill 目录、版本、指令、rubric、示例与 Agent 绑定/启停。
- `admin+` 可创建不可变 Skill 版本、创建绑定和启停绑定；`viewer`/`editor` 只读。
- 创建表单只提交指令、schema 名称、结构化 rubric 与输入；服务端生成输出 schema 与哈希，客户端不得提供哈希。
- Skill 不授予工具、审批、发布或业务写入权限；创建后不会自动绑定或启用。

### 4. 反馈汇总

- 按 Agent 与不可变版本展示反馈总数、有用/无用计数、有用率、结果和标签分布。
- `useful_rate` 是人工观察值，不是评测得分或晋级条件；无版本快照的旧任务单独标注，不拼入版本趋势。
- 本页不提供反馈删除、自动训练、prompt 改写或 Skill 自动生成。

## 不在本 ADR 范围

- AI Command Center / AI Director 自然语言入口、动态计划审批与动作卡片。
- AI Settings 的模型/路由/预算/保留策略编辑器；当前真实模型与 provider 配置仍由服务端部署配置管理。
- Knowledge & Memory 的管理台、Agent 角色扩充、23-Agent 团队、自动 Revision Loop、Workflow H。
- 跨版本质量趋势、回归自动拦截、在线评测与模型路由自动切换。
- 任意插件的 Skill 市场、MCP/工具扩展或 Skill 代码执行。

## 后果

- 运营者首次可在同一控制台查看「哪个不可变版本跑过什么基线、启用了哪些 Skill、实际任务的人工反馈如何」，且每项都有持久化记录与工作区隔离。
- 该阶段交付时仍不能据此声称 §27.15 已全部交付；AI Command Center、AI Settings、Knowledge & Memory 与版本比较/趋势分别由后续 Phase 13/10/31/14 增补，完整 §27 的边界仍以 ADR-0008 为准。
- 后续若要新增跨版本比较或自动拦截，必须单独 ADR 定义比较口径、评分边界与晋升规则。

## 验收与证据

- 控制台实际调用已登记的受鉴权 API，不包含硬编码指标或示例数据。
- 评测运行结果与用例明细可在刷新后从数据库重新读取。
- Skill 创建/绑定/启停受服务端 `admin+` 校验并写审计；前端只读角色不显示写入口。
- 反馈汇总与服务端 `viewer+` 作用域一致，旧无版本任务不伪造版本标签。
- 2026-12-01 实测：新建测试工作区以 `editor` 运行 `v1/strategy_generate`，页面展示 `2/2` 用例通过、`average_score=100.0`，逐用例检查可见；刷新后从评测 API 重读。
- 同工作区以 `owner` 通过 Skills 库创建 `hook-pattern-analysis` v1，页面显示服务端计算的 `content_sha256`；未自动绑定 Agent。
- 前端单元测试 `3 passed`（评测请求体只含服务端允许字段、未知套件不猜测、只读 Skills 页不渲染创建入口）；`tsc -b` 通过；oxlint 0 error、23 warning（均为既有规则位置，本次新增文件无 warning）；API 类型契约通过；`alembic check` 无待生成变更。
