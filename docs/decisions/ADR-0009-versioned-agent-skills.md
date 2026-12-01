# ADR-0009：版本化 Agent Skills 的范围与绑定模型

- 状态：Accepted（Phase 2 后端已实施，见实施记录）
- 日期：2026-12-01
- 影响范围：Agent 合同、Skill 持久化、Agent 版本指纹、离线评测、AI 任务记录
- 相关文档：`docs/BLUEPRINT-V1.0.md` §27.5 / §27.14、`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/architecture/api-contract.md`

## 背景

ADR-0008 将 V1.1 的第二阶段定义为「定义可复用 Skill 契约、绑定与权限，明确 Skill 变更对 Agent 版本的影响」。蓝图 §27.5 要求 Skill 具备版本化指令、输入/输出 schema、rubric 与示例，可由多个 Agent 复用，独立启停和评测，但**不得授予权限**；§27.14 预留了 `agent_skills`、`agent_skill_bindings`。

Phase 1 已交付不可变 `agent_versions` 和可复现的离线评测。如果此时先引入动态编排或通用插件运行时，Skill 的权限边界、版本追踪和回归依据都尚未定义，风险高于收益。

## 决策

**V1.1 Phase 2 只交付受控、版本化、可绑定的程序性 Skill；Skill 是提示词层的可复用指导，不是工具、代码或权限载体。**

### 1. 持久化模型

| 表 | 职责 |
|---|---|
| `agent_skills` | 工作区内的 Skill 及不可变版本：`skill_key`、`version`、`title`、`instruction`、`input_schema`、`output_schema`、`rubric`、`examples`、`content_sha256`；`(workspace_id, skill_key, version)` 唯一 |
| `agent_skill_bindings` | 把指定 Skill 版本绑定到指定 Agent：`agent_key`、`skill_id`、`enabled`、`created_by`；`(workspace_id, agent_key, skill_id)` 唯一 |

- 两个表都直接带 `workspace_id`，所有查询和写入必须按工作区作用域；跨工作区 ID 一律 `404`。
- Skill 版本**不可原地修改**。修改指令、schema、rubric 或示例必须创建新版本；已存在的版本只能启用/停用绑定。
- `agent_skill_bindings` 是**允许列表**，不是授权列表。它不能扩展 Agent 的 `allowed_tools`、上下文范围、预算或审批策略，也不能绕过 `ai_tasks`、人工审批与内容状态机。
- 不建立 `agent_task_plans`、`agent_task_nodes`、`agent_feedback` 等尚未实现读写路径的未来表。

### 2. Skill 包契约

- 每个 Skill 有稳定的 `skill_key` 与单调版本号 `version`，载荷经规范化 JSON 后计算 SHA-256；客户端不能自行声明哈希。
- 输入/输出 schema 采用 JSON Schema 对象，服务端校验结构，不执行其中的任意代码。Phase 2 不把 Skill 的输出 schema 当作新的 Agent 输出 schema；Agent 输出仍由注册表声明的 Pydantic schema 校验。
- `rubric` 是可读的结构化评分说明；`examples` 是有限数量的输入/输出示例，作为提示词材料而非训练数据。
- V1.1 Phase 2 只内置/登记蓝图 §27.5 已列出的 Skill 键；不开放任意 URL、脚本或 MCP 安装，不支持 Agent 自安装、自扩展、自提权。

### 3. 绑定与执行语义

- 绑定请求必须指定已注册的 `agent_key` 和一个同工作区的 Skill 版本；未知 Agent、未知 Skill、跨工作区 ID 返回 `422`/`404`。
- 只有 `admin+` 可创建 Skill 或修改绑定；`viewer+` 可读取目录与绑定；变更写 `audit_events`。
- `skill_key` 由服务端在后端规范化；`instruction` 是不可信之外的**开发者提供的受控文本**，不包含用户/网页/检索内容，避免把外部文本当成系统指令。
- 运行时只加载已启用绑定，按 `skill_key`、版本排序后附在系统提示词；每个任务在 `input_json._skill_snapshot` 中记录实际加载的 Skill 键、版本与哈希，保证事后可追溯。
- 同一 `agent_key` 可绑定多个 Skill；绑定不能造成任务类型越权，Agent 仍只执行注册表中的 `task_types`。

### 4. 与 `agent_versions` 和评测的关系

- `agent_versions` 的配置指纹和 `config_json.contract` 增加已启用绑定的 `skill_fingerprints`（`skill_key`、`version`、`content_sha256`），因此**绑定集合或 Skill 内容变化会产生新版本**；相同合同继续复用原版本。
- Phase 1 的离线评测继续作为上下文的回归基线；Phase 2 不新增 live-model 评分，也不把 Skill 的存在宣称为质量提升。Skill 的独立评测套件可在后续版本接入，但本阶段必须至少由现有 suite 能对绑定变化进行版本对比。
- 旧 `agent_versions` 的 `config_json` 保持可读；新版本增加 `skill_fingerprints` 字段，不回溯篡改历史快照。

## 实施顺序

1. 迁移新增 `agent_skills`、`agent_skill_bindings`，登记本 ADR。
2. 领域服务与 API：Skill 创建/列表/详情、绑定创建/列表/启停；`admin+` 写入、`viewer+` 读取。
3. 把已启用绑定纳入 `agent_versions` 指纹与离线评测上下文。
4. 测试覆盖版本不可变、重复版本冲突、权限、跨工作区隔离、绑定启停、任务 Skill 快照和版本指纹变化。
5. 更新 API 契约与 ADR-0008 的 V1.1 进度；不提供 Skills Library UI，直至有真实使用和独立评测需求。

## 不在本 ADR 范围

- Skills Library 前端、Skill 市场、任意插件/MCP 安装。
- Agent 自主安装/扩展 Skill、动态调用其他 Agent、Plan-and-Execute、Revision Loop、Workflow H。
- Skill 授予工具或业务写入权限、Skill 输出直接落业务实体、Skill 自动审批/发布。
- Feedback 闭环与自动优化、23-Agent 团队扩展。

## 实施记录（2026-12-01）

- 迁移 `0545aa4af170` 新增 `agent_skills`、`agent_skill_bindings`；`alembic check` 无待生成变更。
- 已实现 Skill 目录、创建/列表/详情、绑定创建/列表/启停 API；`admin+` 写、`viewer+` 读，跨工作区不可见。
- 运行时和离线评测使用同一受控 Skill 提示装配；任务记录 `_skill_snapshot`，版本指纹记录 `skill_fingerprints`。
- 自动化测试覆盖版本冲突、服务端哈希、权限、工作区隔离、启停、运行时快照、版本指纹和绑定漂移拒绝。
- **尚未交付**：Skills Library UI、Skill 独立评测套件、Skill 市场、任意插件/MCP、live-model 质量结论。当前证据只证明确定性离线回归与权限边界。

## 验收门槛

- Skill 包有真实持久化、版本不可变校验和稳定内容哈希；
- 绑定与 Skill 查询/写入全部工作区隔离，跨工作区不可见；
- `admin+` 写、`viewer` 只读有自动化测试；
- 绑定或 Skill 变更可反映到 `agent_versions` 指纹，并能在离线评测记录中追溯；
- 任务执行记录实际启用的 Skill 版本与哈希；
- API 文档与实现一致，错误为 `422`/`404`/`403` 而非静默降级。
