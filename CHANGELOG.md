# Changelog

## [0.3.0] — 2026-11-29

### Added — Phase 3 项目、策略与多 Agent 编排
- `content_projects` / `project_strategies` / `content_pillars` / `agent_task_plans` / `agent_task_nodes` / `agent_approval_requests` 六张表与迁移。
- 项目状态机（planning/active/paused/completed/archived），非法转移 409。
- 策略版本化：单正式版不变量、已批准只读、批准时实体化内容支柱（按 key 幂等，失去的支柱归档而非删除）。
- **有界编排引擎**：固定工作流模板（检索 → 策略 → 质检），节点依赖来自模板而非模型；每个节点是真实 `agent_tasks`，可在任务中心追踪/重试/取消。
- 计划必须人工批准才开始执行；未批准时 `resume` 也不会执行任何步骤。
- 无检索 provider 时，`content_researcher` 所需工具不可用 → 步骤**跳过并写明原因**，下游 prompt 明确告知"上一步已跳过"，禁止假装做过研究。
- 新增 3 个可执行 Agent：`content_researcher`、`content_strategist`、`content_auditor`。
- 跨工件确定性校验：策略受众须与已批准 Brand DNA 一致、绝对化违规词拦截、成功指标必须可观测、支柱必须互不重叠（含示例角度去重）、目标与指标用词一致性提示。
- 项目 UI：概览（下一步清单）、策略（版本/编辑/质检报告/强制批准）、内容支柱、执行计划（节点图 + 追踪入口 + 继续执行）。

### Fixed
- **模型把 JSON 嵌套编码**：Provider 偶发把列表元素编码成 JSON 字符串（`"{\"key\":...}"`），或把枚举字段编码成 `"\"sales\""`。现在在校验前做确定性修复，修复不了才失败。
- **把合法内容当非法拒收**：模型用「建立专业信任」这类自然语言填 `objective` 字段。现保留原话并归一化为 `objective_code`，不再因此让整条策略失败。
- **计划永久挂起**：内联执行时若完成钩子丢失，计划会停在 running。新增心跳 `last_progress_at` + 停滞自动重驱 + 回归测试。

### Changed
- 校验失败会保存**被拒的完整载荷**到 `task.validation_failed` 事件，不再只有最终一次的输出，便于定位真实原因。

## [0.2.0] — 2026-11-29

### Added — Phase 2 品牌中心
- `brands` / `brand_profiles` / `brand_interviews` 三张表与迁移（`f49807b56a1c`）。
- Brand DNA 契约：14 个分区，其中 5 个为核心段落（品牌名 / 定位 / 受众 / 价值主张 / 品牌语气），完整度逐项可查。
- 品牌访谈：8 个问题，任何一条可跳过；跳过会变成 DNA 的「待确认项」而不是被 AI 编造。
- Brand Strategist 生成任务：读取品牌资料 + 访谈回答 + 当前正式版本，产出新草稿版本。
- 版本不变量：同一时刻只有一个「正式版本」；批准新版自动把旧版标为「已被取代」；已批准版本只读；恢复 = 新建版本。
- 审批门：核心段落缺失时需填写理由强制批准，理由写入 `audit_events` 与档案 meta。
- 品牌中心 UI：品牌列表（完整度/版本状态）、品牌详情（访谈 / DNA 编辑 / 版本时间线 / AI 上下文预览 + 草稿与正式版逐段 diff）。
- Context Builder 正式接入 `brand` 分区；上下文快照可证明 Agent 实际读到什么。
- Agent 产出经 artifact sink 落库为领域工件（AI 不直接写业务表）。

### Fixed
- **Provider 严格 schema 缺陷（严重）**：非严格 schema 下 Agnes 会省略带默认值的字段并返回 `null`，pydantic 随即套用空默认值，导致「看起来算出来了、其实空着」的假数据。现改为：所有属性必填且可空 + 落库前 null 归一。真实复测：完整度 4/14 → 13/14，受众与语气由空变为正确内容。回归测试见 `test_schema_strictness.py`。

### Changed
- Mock provider 支持 union（`["string","null"]`）类型，与新的严格 schema 一致。
- 状态徽标支持自定义文案，版本状态显示为「正式版本 / 草稿 / 已被取代」。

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
- 可执行 Agent 仍是 2 个（runtime_probe / brand_strategist）；其余 21 个角色只有契约，按 Phase 3–8 逐个实现。
- `TASK_EXECUTION=inline` 为默认；Celery 代码路径已就位但未在试点中启用。
- 资产存储、日历、分析、实验等页面尚未交付（标注 Phase）。
