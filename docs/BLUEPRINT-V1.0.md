# 远山如 · Content Growth OS — 完整开发蓝图 V1.0

> 独立产品 / Independent Product / Content Growth Operating System  
> 版本：V1.0 Blueprint | 状态：开发基线 | 首个验证场景：远山如自身账号

## 1. 产品定义

**产品名称：** 远山如 · 内容运营中心  
**英文名称：** Content Growth OS  
**定位：** AI 驱动的品牌内容战略、创作、生产、运营与增长系统。  
**使命：** 让内容生产成为系统，让增长复盘成为闭环。  
**核心承诺：** 用户围绕一个品牌目标，能够完成从策略、选题、脚本、拍摄方案、发布记录到数据复盘的连续工作流。

### V1.0 闭环验收
1. 创建 Workspace 和 Brand。
2. 完成品牌访谈/品牌资料录入，生成、编辑、保存 Brand DNA。
3. 创建 Content Project，设置目标、受众、平台、周期。
4. 生成内容策略、内容支柱和计划。
5. 生成、保存、筛选、选择 Topic。
6. Topic 转为 Content Brief。
7. Brief 生成 Script，支持多版本、编辑、恢复。
8. Script 生成 Production Plan / Shot List。
9. 内容进入生产状态机，支持人工审核和返修。
10. 记录发布信息（平台、发布时间、链接）。
11. 手动录入基础指标。
12. AI 基于真实指标和上下文生成复盘，提出下一轮可执行建议。

## 2. 产品宪法

1. **目标驱动：** 内容必须服务明确的运营目标，不为生成而生成。
2. **品牌优先：** 所有 AI 创作均应读取 Brand DNA、受众和品牌语气。
3. **策略先于创作：** 先明确方向，再进行选题和内容生产。
4. **真实优先：** 不虚构用户经历、产品事实、客户反馈或数据。
5. **人类掌控：** AI 提议与执行；关键方向、对外发布、删除等动作需用户确认。
6. **内容资产化：** 输出可保存、检索、编辑、版本化、关联和复用。
7. **闭环进化：** 发布后的数据/反馈必须回流，形成下一轮优化。
8. **职责清晰：** AI Agent 角色有明确输入、输出和边界，不互相重复。
9. **克制复杂度：** 先验证单一闭环，不为展示技术堆 Agent、框架或自动化。
10. **独立性：** 不依赖 ONE 的代码、数据库、API、组件、Agent、工作流、部署或运行环境。

## 3. 与 ONE 的边界协议

### 必须独立
- 独立 Git repository、项目目录、CI、发布版本、环境变量、域名、部署、日志。
- 独立前端、后端、数据库、文件存储命名空间、认证实现。
- 独立 Agent Registry、Prompt、Workflow、任务执行、AI 配置。
- ONE 不运行、不在线或改版时，Content Growth OS 仍可正常工作。

### 禁止
- import / copy-paste ONE 内部代码作为长期依赖。
- 调用 ONE 私有 API 或读取 ONE 数据库。
- 将 ONE 作为 Content Growth OS 的身份、任务、AI 或存储提供方。
- 将 Content Growth OS 放入 ONE 仓库或作为 ONE 菜单模块。

### 未来可选连接（V1.0 不实现）
- REST API、Webhook、MCP、CSV/JSON 导入导出。
- 连接必须用户主动授权、最小权限、可撤销；双方断开后各自独立运行。

## 4. 技术栈与工程决策

### 推荐栈
- Frontend: React + TypeScript + Vite
- UI: Tailwind CSS + shadcn/ui + Lucide
- Routing: React Router
- Server state: TanStack Query
- Forms: React Hook Form + Zod
- Editor: TipTap（脚本/富文本；MVP可先用轻量 Markdown editor）
- Charts: Recharts
- Backend: Python + FastAPI
- Validation: Pydantic v2
- ORM: SQLAlchemy 2.x
- Migrations: Alembic
- DB: PostgreSQL
- Async jobs: Celery + Redis
- File storage: S3-compatible storage（开发可用 MinIO；部署可用兼容对象存储）
- Auth: JWT access + refresh token；MVP 可先 email/password，之后接 OAuth
- Tests: Pytest + Vitest + Testing Library
- Deployment: Docker Compose
- CI: GitHub Actions

### 架构决策
- **Modular Monolith:** 单一部署单元，内部按领域模块划分，禁止一开始微服务化。
- **Workflow-first:** 工作流状态转移由后端确定性规则控制；AI 不可自行绕过状态或审批。
- **Provider Adapter:** 模型供应商通过统一接口接入，业务代码不直接绑定某家模型 SDK。
- **Async by default for long tasks:** 内容战略、批量选题、脚本、分析等任务走 Celery；短任务可同步。
- **Structured AI outputs:** Agent 输出优先 JSON/Pydantic schema，展示文案只是结果的一部分。
- **Traceability:** 每个 AI task 保存输入摘要、Agent、模型、Prompt 版本、耗时、token/成本（供应商有返回时）、输出和错误。
- **No secrets in frontend:** API keys 只存在服务端环境变量或加密配置，不回传前端。
- **Tenant-ready:** Workspace 是数据隔离边界；所有业务表必须有 workspace_id（或可从父实体严格推导并在查询层验证）。MVP 可单用户，但数据结构不锁死。

## 5. 独立仓库目录结构

建议仓库名：`content-growth-os`

```text
content-growth-os/
├── AGENTS.md
├── CONTENT_OS_CONSTITUTION.md
├── ARCHITECTURE.md
├── ROADMAP.md
├── TASKS.md
├── AI_TEAM.md
├── WORKFLOW.md
├── CHANGELOG.md
├── README.md
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Makefile
├── docs/
│   ├── product/
│   │   ├── product-brief.md
│   │   ├── personas.md
│   │   ├── mvp-scope.md
│   │   └── acceptance-criteria.md
│   ├── architecture/
│   │   ├── system-overview.md
│   │   ├── data-model.md
│   │   ├── api-contract.md
│   │   ├── ai-orchestration.md
│   │   └── security.md
│   ├── decisions/
│   │   └── ADR-0001-modular-monolith.md
│   └── runbooks/
│       ├── local-dev.md
│       └── deployment.md
├── apps/
│   ├── web/
│   │   ├── package.json
│   │   ├── vite.config.ts
│   │   ├── tsconfig.json
│   │   ├── src/
│   │   │   ├── app/
│   │   │   │   ├── router.tsx
│   │   │   │   ├── providers.tsx
│   │   │   │   └── layouts/
│   │   │ │   │   ├── AppShell.tsx
│   │   │ │   │   └── AuthLayout.tsx
│   │   │   ├── pages/
│   │   │   │   ├── dashboard/
│   │   │   │   ├── brands/
│   │   │   │   ├── projects/
│   │   │   │   ├── topics/
│   │   │   │   ├── content/
│   │   │   │   ├── calendar/
│   │   │   │   ├── assets/
│   │   │   │   ├── analytics/
│   │   │   │   ├── ai-team/
│   │   │   │   └── settings/
│   │   │   ├── features/
│   │   │   │   ├── brands/
│   │   │   │   ├── projects/
│   │   │   │   ├── strategy/
│   │   │   │   ├── topics/
│   │   │   │   ├── content/
│   │   │   │   ├── production/
│   │   │   │   ├── publishing/
│   │   │   │   ├── analytics/
│   │   │   │   └── ai-tasks/
│   │   │   ├── components/
│   │   │   │   ├── ui/
│   │   │   │   ├── layout/
│   │   │   │   └── common/
│   │   │   ├── hooks/
│   │   │   ├── lib/
│   │   │   │   ├── api-client.ts
│   │   │   │   ├── auth.ts
│   │   │   │   └── validators/
│   │   │   ├── types/
│   │   │   └── styles/
│   │   └── tests/
│   └── api/
│       ├── pyproject.toml
│       ├── alembic.ini
│       ├── alembic/
│       ├── app/
│       │   ├── main.py
│       │   ├── core/
│       │   │   ├── config.py
│       │   │   ├── security.py
│       │   │   ├── logging.py
│       │   │   ├── errors.py
│       │   │   └── dependencies.py
│       │   ├── api/
│       │ │   ├── v1/
│       │ │ │   ├── router.py
│       │ │ │   └── endpoints/
│       │ ├── domains/
│       │ │   ├── auth/
│       │ │   ├── workspaces/
│       │ │   ├── brands/
│       │ │   ├── projects/
│       │ │   ├── strategy/
│       │ │   ├── topics/
│       │ │   ├── content/
│       │ │   ├── production/
│       │ │   ├── publishing/
│       │ │   ├── analytics/
│       │ │   ├── assets/
│       │ │   ├── ai_tasks/
│       │ │   └── insights/
│       │ │   ├── models.py
│       │ │   ├── schemas.py
│       │ │   ├── repository.py
│       │ │   ├── service.py
│       │ │   └── routes.py
│       │ ├── ai/
│       │ │   ├── providers/
│       │ │   ├── model_router.py
│       │ │   ├── context_builder.py
│       │ │   ├── agent_registry.py
│       │ │   ├── agents/
│       │ │   ├── prompts/
│       │ │   ├── schemas/
│       │ │   ├── orchestration/
│       │ │   └── guardrails/
│       │ ├── workflows/
│       │ │   ├── engine.py
│       │ │   ├── definitions/
│       │ │   ├── transitions.py
│       │ │   └── events.py
│       │ ├── tasks/
│       │ │   ├── celery_app.py
│       │ │   └── jobs/
│       │ ├── storage/
│       │ ├── db/
│       │ │   ├── session.py
│       │ │   └── base.py
│       │ └── tests/
├── packages/
│   └── contracts/
│       ├── api-types.md
│       └── ai-output-schemas/
├── scripts/
│   ├── dev.sh
│   ├── seed_demo.py
│   └── backup_db.sh
└── infra/
    ├── docker/
    └── deployment/
```

> Note: Codex must create the actual directories cleanly. This tree is a target structure, not permission to create empty folders for every domain prematurely. Start with only active modules and expand as tasks require.

## 6. Frontend pages and navigation

### Primary navigation
1. 工作台 Dashboard
2. 品牌中心 Brand Center
3. 内容项目 Projects
4. 内容创作 Content Studio
5. 内容日历 Calendar
6. 资产中心 Asset Library
7. 增长分析 Analytics
8. AI 内容团队 AI Team
9. 设置 Settings

### Page specifications

#### 6.1 Dashboard `/dashboard`
- Summary: active brand/project, target, this week planned/completed, content pipeline counts.
- “Next actions” list: overdue, needs review, production tasks, publish preparation.
- AI insight panel: one grounded recommendation with source/context link.
- Recent content: draft, in production, published, latest metrics.
- MVP dashboard must be actionable; avoid decorative charts without decisions.

#### 6.2 Brand Center `/brands`
- Brand list and create brand.
- Brand profile editor tabs: Basics, Audience, Positioning, Voice, Products/Services, Proof/Assets, Constraints.
- AI Brand Interview wizard (stepwise questions, user can skip).
- Generate Brand DNA; user edits/approves; version history.
- Show missing/weak fields as completion hints; do not block unless essential.

#### 6.3 Brand Detail `/brands/:brandId`
- Brand profile overview, DNA summary, linked projects, brand assets.
- AI context preview: what context will be passed to future agents.
- Brand version history and restore (restore creates new version, never destructive overwrite).

#### 6.4 Projects `/projects`
- Create project; select brand; platform; objective; audience; time range; cadence; deliverables.
- Project status: planning / active / paused / completed / archived.
- Project overview, strategy, pillars, content plan, topic pool, content items, review.

#### 6.5 Project detail `/projects/:projectId`
Tabs: Overview, Strategy, Pillars, Topics, Content, Calendar, Insights.
- Overview: goal, dates, progress, upcoming deliverables.
- Strategy: editable AI proposal.
- Pillars: add/edit/archive.
- Topics: sortable, filterable, score/rationale, convert to brief.
- Content: all drafts/versions.
- Calendar: project schedule.
- Insights: project-specific review.

#### 6.6 Content Studio `/content/:contentId`
- Editor: script/outline/voiceover/CTA/title/caption/hashtags as structured sections.
- Side panel: brand context, project goal, topic brief, AI actions.
- AI action buttons: rewrite selected, strengthen hook, shorten, add evidence placeholder, change tone, generate variants, review.
- Version history, compare, restore.
- Save status and autosave with conflict-safe behavior.
- Never lose user edits due to AI regeneration.

#### 6.7 Production `/production/:contentId`
- Production plan, shot list, locations, props, framing, B-roll, on-screen text, timing, notes.
- Checklist with done/not done.
- Mark production-ready and move through state machine.

#### 6.8 Calendar `/calendar`
- Month/week/list views.
- Filter by brand, project, platform, status.
- Planned date, shoot date, publish date distinct fields.
- Drag/drop scheduling may be deferred; MVP date editing via detail form is acceptable.

#### 6.9 Assets `/assets`
- Upload, preview, search/filter, tag, associate with brand/project/content.
- Asset metadata: type, source, created date, usage rights/notes.
- Storage provider abstraction; MVP no advanced media editing.

#### 6.10 Analytics `/analytics`
- Overview metrics and date filter.
- Published content list, manual metrics form, comparison against account/project baseline.
- AI review: facts, hypotheses, recommendations separated.
- No fake platform integrations or fabricated metric values.

#### 6.11 AI Team `/ai-team`
- Display roles, descriptions, capabilities, current availability/config.
- Agent runs history and task trace.
- MVP configuration is read-only or limited; no arbitrary prompt editing in UI until safe versioning exists.

#### 6.12 Settings `/settings`
- Profile, workspace, model/provider settings, storage, data export, security.
- Provider keys must be masked and never exposed after save.
- API key management can be environment-only for MVP if UI would be unsafe/too much scope.

## 7. Database schema — PostgreSQL baseline

Use UUID primary keys, `created_at`, `updated_at` timestamps, and soft-delete only where justified (`archived_at` for archiveable entities). Use JSONB for flexible AI payloads, but core query/filter fields must be normalized. Store UTC timestamps; user timezone is a workspace preference. All queries must scope by workspace.

### 7.1 workspaces
- id UUID PK
- name VARCHAR(160) NOT NULL
- slug VARCHAR(160) UNIQUE NOT NULL
- timezone VARCHAR(64) DEFAULT 'Asia/Shanghai'
- created_at, updated_at

### 7.2 users
- id UUID PK
- email VARCHAR(255) UNIQUE NOT NULL
- password_hash TEXT NOT NULL
- display_name VARCHAR(160)
- is_active BOOLEAN DEFAULT true
- created_at, updated_at

### 7.3 workspace_members
- id UUID PK
- workspace_id FK workspaces
- user_id FK users
- role VARCHAR(32) CHECK owner/admin/editor/viewer
- unique(workspace_id,user_id)

### 7.4 brands
- id UUID PK
- workspace_id FK
- name VARCHAR(160) NOT NULL
- description TEXT
- industry VARCHAR(120)
- website TEXT
- status VARCHAR(24) DEFAULT active
- created_by FK users
- created_at, updated_at, archived_at
- index(workspace_id,status)

### 7.5 brand_profiles
Versioned snapshots of brand DNA.
- id UUID PK
- brand_id FK
- version INT NOT NULL
- profile_json JSONB NOT NULL
- summary TEXT
- approved BOOLEAN DEFAULT false
- created_by FK users nullable (AI/system)
- created_at
- unique(brand_id,version)

profile_json sections:
`identity`, `positioning`, `audience`, `pain_points`, `value_proposition`, `products_services`, `brand_voice`, `content_style`, `proof_points`, `constraints`, `goals`, `platform_preferences`.

### 7.6 content_projects
- id UUID PK
- workspace_id FK
- brand_id FK
- name VARCHAR(200)
- description TEXT
- objective VARCHAR(80) (awareness, engagement, leads, sales, education, community, other)
- primary_platform VARCHAR(40)
- target_audience JSONB
- start_date DATE nullable
- end_date DATE nullable
- cadence JSONB nullable
- status VARCHAR(24) CHECK planning/active/paused/completed/archived
- created_by FK
- created_at, updated_at, archived_at

### 7.7 project_strategies
- id UUID PK
- project_id FK
- version INT
- strategy_json JSONB NOT NULL
- summary TEXT
- status VARCHAR(24) (draft/approved/superseded)
- created_by FK nullable
- created_at
- unique(project_id,version)

strategy_json:
`goal`, `audience`, `positioning_angle`, `message`, `pillars`, `formats`, `cadence`, `success_metrics`, `risks`, `assumptions`, `research_refs`.

### 7.8 content_pillars
- id UUID PK
- project_id FK
- name VARCHAR(160)
- description TEXT
- objective VARCHAR(80)
- target_audience TEXT
- formats JSONB
- priority INT
- status VARCHAR(24) DEFAULT active
- created_at, updated_at

### 7.9 topics
- id UUID PK
- workspace_id FK
- project_id FK
- pillar_id FK nullable
- title VARCHAR(300) NOT NULL
- premise TEXT
- audience_pain TEXT
- content_goal VARCHAR(80)
- format VARCHAR(40)
- hook_idea TEXT
- key_points JSONB
- evidence_notes JSONB
- CTA TEXT
- score JSONB (scores + explanation; nullable)
- source_refs JSONB
- status VARCHAR(24) CHECK idea/researched/selected/rejected/converted/archived
- created_by FK nullable
- created_at, updated_at
- index(project_id,status)

### 7.10 contents
- id UUID PK
- workspace_id FK
- project_id FK
- topic_id FK nullable
- pillar_id FK nullable
- title VARCHAR(300)
- content_type VARCHAR(40) (short_video, carousel, article, post, live_outline, other)
- platform VARCHAR(40)
- objective VARCHAR(80)
- status VARCHAR(32)
- planned_publish_at TIMESTAMPTZ nullable
- planned_shoot_at TIMESTAMPTZ nullable
- actual_published_at TIMESTAMPTZ nullable
- publish_url TEXT nullable
- current_version_id UUID nullable (set after version table exists; use migration-safe FK)
- created_by FK nullable
- created_at, updated_at, archived_at
- index(workspace_id,project_id,status)
- index(planned_publish_at)

### 7.11 content_versions
- id UUID PK
- content_id FK
- version INT
- content_json JSONB NOT NULL
- plain_text TEXT nullable (search/preview)
- change_summary TEXT nullable
- created_by FK nullable
- created_at
- unique(content_id,version)

content_json schema:
`title`, `hook`, `outline`, `script_sections`, `voiceover`, `on_screen_text`, `caption`, `hashtags`, `cta`, `notes`, `target_duration_seconds`.

### 7.12 production_plans
- id UUID PK
- content_id FK UNIQUE
- version INT
- plan_json JSONB NOT NULL
- status VARCHAR(24) (draft/ready/in_progress/completed)
- created_at, updated_at

plan_json:
`shoot_mode`, `estimated_duration`, `locations`, `props`, `shot_list[]`, `b_roll[]`, `edit_notes`, `subtitle_notes`, `cover_idea`.

### 7.13 production_checklist_items
- id UUID PK
- production_plan_id FK
- label VARCHAR(240)
- details TEXT
- sort_order INT
- is_done BOOLEAN DEFAULT false
- completed_at TIMESTAMPTZ nullable

### 7.14 assets
- id UUID PK
- workspace_id FK
- brand_id FK nullable
- project_id FK nullable
- content_id FK nullable
- filename VARCHAR(255)
- storage_key TEXT NOT NULL
- mime_type VARCHAR(120)
- size_bytes BIGINT
- asset_type VARCHAR(40) (image/video/audio/document/other)
- tags JSONB
- source TEXT nullable
- usage_rights_notes TEXT nullable
- created_by FK nullable
- created_at
- index(workspace_id,asset_type)

### 7.15 publishing_records
- id UUID PK
- content_id FK
- platform VARCHAR(40)
- published_at TIMESTAMPTZ
- post_url TEXT
- account_name VARCHAR(160) nullable
- notes TEXT nullable
- created_by FK nullable
- created_at

### 7.16 content_metrics
- id UUID PK
- publishing_record_id FK
- captured_at TIMESTAMPTZ
- views BIGINT nullable
- impressions BIGINT nullable
- likes BIGINT nullable
- comments BIGINT nullable
- shares BIGINT nullable
- saves BIGINT nullable
- followers_gained BIGINT nullable
- avg_watch_seconds NUMERIC nullable
- completion_rate NUMERIC nullable
- profile_visits BIGINT nullable
- leads BIGINT nullable
- conversions BIGINT nullable
- revenue NUMERIC nullable
- raw_metrics JSONB nullable
- notes TEXT nullable
- created_at
- index(publishing_record_id,captured_at)

### 7.17 ai_tasks
- id UUID PK
- workspace_id FK
- project_id FK nullable
- content_id FK nullable
- task_type VARCHAR(64)
- agent_key VARCHAR(64)
- status VARCHAR(24) (queued/running/succeeded/failed/cancelled)
- input_json JSONB
- output_json JSONB nullable
- error_code VARCHAR(80) nullable
- error_message TEXT nullable
- model_provider VARCHAR(80) nullable
- model_name VARCHAR(120) nullable
- prompt_version VARCHAR(80) nullable
- started_at, finished_at
- duration_ms BIGINT nullable
- token_usage JSONB nullable
- cost_amount NUMERIC nullable
- created_by FK nullable
- created_at, updated_at
- index(workspace_id,status,created_at)

### 7.18 ai_task_runs
- id UUID PK
- task_id FK
- attempt INT
- status VARCHAR(24)
- context_snapshot JSONB nullable (redact secrets)
- output_json JSONB nullable
- error_json JSONB nullable
- started_at, finished_at
- unique(task_id,attempt)

### 7.19 reviews
- id UUID PK
- content_id FK
- version_id FK nullable
- reviewer_user_id FK nullable
- review_type VARCHAR(32) (brand, quality, factuality, safety, user)
- score NUMERIC nullable
- findings JSONB
- decision VARCHAR(24) (approved/needs_revision/rejected)
- notes TEXT nullable
- created_at

### 7.20 insights
- id UUID PK
- workspace_id FK
- project_id FK nullable
- content_id FK nullable
- insight_type VARCHAR(48)
- title VARCHAR(240)
- facts JSONB
- hypotheses JSONB
- recommendations JSONB
- confidence VARCHAR(16)
- source_metrics_ids JSONB
- status VARCHAR(24) (new/accepted/dismissed/applied)
- created_at, updated_at

### 7.21 audit_events
- id UUID PK
- workspace_id FK
- actor_user_id FK nullable
- action VARCHAR(120)
- entity_type VARCHAR(80)
- entity_id UUID nullable
- metadata JSONB
- created_at

### 7.22 MVP database rules
- Foreign keys and cascade behavior explicitly declared.
- Never cascade-delete published history or AI traces accidentally.
- Archive before destructive delete for brand/project/content.
- Every workspace-scoped repository method requires workspace_id.
- Validate workspace membership before access; do not rely on frontend filtering.
- JSONB schema validation happens at service boundary via Pydantic.
- Index foreign keys and commonly filtered columns.
- Use Alembic migrations; never modify production schema manually.

## 8. API contract (REST `/api/v1`)

General:
- JSON request/response.
- UUID IDs.
- Authentication via Bearer access token.
- Workspace scope derived/validated from membership; client-supplied workspace_id alone is not authorization.
- Pagination: `limit` (default 20, max 100), `cursor` or page-based MVP; consistent response shape.
- Errors: `{ "error": { "code": "VALIDATION_ERROR", "message": "...", "details": {} } }`
- Long AI task endpoints return `task_id`; poll task status.

### Auth & workspace
- `POST /auth/register`
- `POST /auth/login`
- `POST /auth/refresh`
- `POST /auth/logout`
- `GET /me`
- `GET /workspaces`
- `POST /workspaces`
- `GET /workspaces/{workspace_id}`
- `PATCH /workspaces/{workspace_id}`

### Brands
- `GET /brands`
- `POST /brands`
- `GET /brands/{brand_id}`
- `PATCH /brands/{brand_id}`
- `POST /brands/{brand_id}/archive`
- `GET /brands/{brand_id}/profiles`
- `POST /brands/{brand_id}/profiles` (create new profile version)
- `POST /brands/{brand_id}/interview` (create/continue interview state)
- `POST /brands/{brand_id}/generate-dna` (async AI task)
- `POST /brands/{brand_id}/profiles/{profile_id}/approve`
- `POST /brands/{brand_id}/profiles/{profile_id}/restore` (creates new version from prior snapshot)

### Projects & strategy
- `GET /projects`
- `POST /projects`
- `GET /projects/{project_id}`
- `PATCH /projects/{project_id}`
- `POST /projects/{project_id}/pause`
- `POST /projects/{project_id}/resume`
- `POST /projects/{project_id}/complete`
- `GET /projects/{project_id}/strategy`
- `POST /projects/{project_id}/strategy/generate` (async)
- `POST /projects/{project_id}/strategy/approve`
- `GET /projects/{project_id}/pillars`
- `POST /projects/{project_id}/pillars`
- `PATCH /pillars/{pillar_id}`
- `DELETE /pillars/{pillar_id}` (soft archive)

### Topics
- `GET /projects/{project_id}/topics?status=&pillar_id=&sort=`
- `POST /projects/{project_id}/topics`
- `POST /projects/{project_id}/topics/generate` (async batch)
- `GET /topics/{topic_id}`
- `PATCH /topics/{topic_id}`
- `POST /topics/{topic_id}/research` (async)
- `POST /topics/{topic_id}/select`
- `POST /topics/{topic_id}/reject`
- `POST /topics/{topic_id}/convert-to-content`

### Content
- `GET /projects/{project_id}/contents`
- `POST /projects/{project_id}/contents`
- `GET /contents/{content_id}`
- `PATCH /contents/{content_id}`
- `POST /contents/{content_id}/generate-script` (async)
- `POST /contents/{content_id}/generate-variants` (async)
- `POST /contents/{content_id}/ai-action` (async; action allowlist)
- `GET /contents/{content_id}/versions`
- `POST /contents/{content_id}/versions/{version_id}/restore`
- `POST /contents/{content_id}/submit-review`
- `POST /contents/{content_id}/approve`
- `POST /contents/{content_id}/request-revision`
- `POST /contents/{content_id}/archive`

### Production
- `GET /contents/{content_id}/production-plan`
- `POST /contents/{content_id}/production-plan/generate` (async)
- `PATCH /contents/{content_id}/production-plan`
- `POST /contents/{content_id}/production-plan/ready`
- `GET /production-plans/{plan_id}/checklist`
- `POST /production-plans/{plan_id}/checklist`
- `PATCH /production-checklist/{item_id}`

### Calendar
- `GET /calendar?from=&to=&brand_id=&project_id=&platform=&status=`
- `PATCH /contents/{content_id}/schedule` (planned shoot/publish dates)

### Assets
- `GET /assets`
- `POST /assets/upload-url` (signed URL flow)
- `POST /assets/complete-upload`
- `GET /assets/{asset_id}`
- `PATCH /assets/{asset_id}`
- `DELETE /assets/{asset_id}` (soft delete)

### Publishing & metrics
- `POST /contents/{content_id}/publishing-records`
- `GET /contents/{content_id}/publishing-records`
- `PATCH /publishing-records/{record_id}`
- `POST /publishing-records/{record_id}/metrics`
- `GET /publishing-records/{record_id}/metrics`
- `GET /analytics/overview?from=&to=&project_id=&platform=`
- `POST /analytics/projects/{project_id}/review` (async)
- `GET /insights`
- `PATCH /insights/{insight_id}` (accept/dismiss/applied)

### AI tasks
- `POST /ai-tasks` (only allowlisted task types)
- `GET /ai-tasks/{task_id}`
- `GET /ai-tasks/{task_id}/runs`
- `POST /ai-tasks/{task_id}/retry`
- `POST /ai-tasks/{task_id}/cancel`

## 9. API response conventions

List:
```json
{
  "items": [],
  "next_cursor": null,
  "total": 0
}
```

AI task accepted:
```json
{
  "task_id": "uuid",
  "status": "queued",
  "poll_url": "/api/v1/ai-tasks/uuid"
}
```

AI task result example:
```json
{
  "task_id": "uuid",
  "status": "succeeded",
  "result": {
    "strategy": {},
    "summary": "..."
  }
}
```

## 10. AI Agent specifications

### Agent principles
- Agent is a bounded role, not an unrestricted autonomous loop.
- Inputs are assembled by Context Builder from authorized workspace, brand, project and entity data.
- Agent output must validate against a Pydantic schema.
- Agent must identify missing evidence and assumptions.
- Agents cannot directly publish, delete, approve, or change workflow state.
- Agents return proposals; domain services execute approved actions.
- Prompt version and model version recorded.
- Tool access least-privilege and allowlisted by agent.
- Timeout, retry, token/cost limits.
- User-facing result includes useful summary and structured result.
- Avoid chain-of-thought disclosure; return concise rationale, evidence and decision factors.

### MVP agents

#### 1. Content Director (`content_director`)
Purpose: orchestrate content tasks and determine which workflow is required.
Input: user request, brand snapshot, project context, current workflow state.
Output schema: `task_plan`, `required_agents`, `steps`, `needs_user_confirmation`, `assumptions`.
Tools: read project/brand/topic/content; create AI tasks through orchestrator only.
Forbidden: arbitrary database writes, publishing, bypassing approval.

#### 2. Brand Strategist (`brand_strategist`)
Purpose: produce or refine Brand DNA and positioning.
Output: identity, positioning, audience, pains, value proposition, voice, style, proof points, constraints, goals, unknowns.
Guardrail: mark unverified claims as unknown; never invent credentials, testimonials or facts.

#### 3. Content Strategist (`content_strategist`)
Purpose: project strategy and content pillars.
Output: objective, audience, message, positioning angles, pillars, formats, cadence, KPIs, risks, assumptions.

#### 4. Researcher (`content_researcher`) — MVP optional/limited
Purpose: organize research when web/research tools are enabled.
Output: claim, source, date, reliability note, implication for content.
Guardrail: separate source facts from interpretation; do not claim research if no source tool ran.

#### 5. Topic Planner (`topic_planner`)
Purpose: generate a diverse list of actionable topics.
Output: topic title, premise, audience pain, objective, pillar, format, hook idea, key points, CTA, novelty score, brand fit score, feasibility score, rationale.
Guardrail: avoid duplicates and over-repetition; scoring is an internal heuristic, not a prediction of viral performance.

#### 6. Script Writer (`script_writer`)
Purpose: create a shootable content script.
Output: title options, hook, script sections, visual cues, on-screen text, caption, hashtags (optional), CTA, target duration, claims needing evidence.
Guardrail: no fabricated first-person experiences; mark placeholders for user facts.

#### 7. Production Director (`production_director`)
Purpose: convert approved script into practical production plan.
Output: shoot mode, location, props, shot list (shot, duration, dialogue, visual, framing, B-roll), edit notes, cover concept.
Guardrail: make plan feasible for a solo creator and phone camera unless user specifies production resources.

#### 8. Content Auditor (`content_auditor`)
Purpose: assess content quality and brand compliance.
Rubric (0–5 each): goal clarity, hook, audience relevance, value, originality, structure, brand fit, factual integrity, CTA, production feasibility.
Output: scores, findings, revision priorities, verdict (pass / revise / block).
Guardrail: factual/safety critical issue can block regardless of total score. Score is advisory; user final approval required.

#### 9. Growth Analyst (`growth_analyst`)
Purpose: analyze performance data.
Output separates `facts`, `hypotheses`, `recommendations`, `confidence`, `next_tests`.
Guardrail: no metric inference without recorded data; small sample warnings; no guarantee of growth.

### Agent output schemas
Create Pydantic schemas under `app/ai/schemas/` for each agent. Each schema includes:
- `schema_version`
- `summary`
- typed structured fields
- `assumptions: list[str]`
- `missing_information: list[str]`
- `warnings: list[str]`

## 11. Workflow state machines

### 11.1 Content project lifecycle
`planning → active → paused → active → completed → archived`
- planning can become active or archived.
- active can pause, complete, or archive.
- paused can resume active or archive.
- completed can archive.
- invalid transitions return 409 `INVALID_STATE_TRANSITION`.

### 11.2 Topic lifecycle
`idea → researched → selected → converted`
Additional terminal/side states: `rejected`, `archived`.
- idea can researched, selected (if research optional), rejected, archived.
- researched can selected, rejected, archived.
- selected can converted, rejected, archived.
- converted is terminal; archived/rejected terminal.

### 11.3 Content lifecycle
`draft → ready → in_production → production_ready → review → approved → scheduled → published → analyzed → archived`
Branches:
- review → revision_requested → draft
- approved → scheduled or published (manual publishing allowed)
- scheduled → approved (reschedule/edit requiring reapproval if substantive change)
- published → analyzed
- any non-published state may be archived if permissions permit
- published/analyzed history cannot be destructively deleted
- failure/cancel are task states, not content states

### 11.4 AI task lifecycle
`queued → running → succeeded`
Branches:
- running → failed
- queued/running → cancelled
- failed → queued via retry (new attempt record)
- retries bounded (default 2 retries after initial attempt; configurable)
- timeout is treated as failed with explicit code.

### State transition rules
- State changes only through domain service.
- Transition function checks current state, target state, role, required data, and audit logs.
- AI agent may recommend transition but cannot directly apply it.
- Content approval requires a current content version and a passed minimum audit or explicit override with logged reason.
- Publishing requires human approval and user action in MVP; no autonomous posting.

## 12. AI orchestration and context

### Context Builder precedence
1. System/product constitution and agent contract.
2. Workspace settings.
3. Approved latest Brand DNA.
4. Project strategy (approved/current).
5. Pillar.
6. Topic brief.
7. Content version/history relevant to task.
8. User request and constraints.
9. Performance insights, only when relevant.

Do not load entire workspace blindly. Context is task-scoped and minimized.

### AI orchestration flow
1. API validates request and ownership.
2. Create AI Task row.
3. Queue task.
4. Orchestrator resolves agent and schema.
5. Context Builder fetches authorized context.
6. Model Router selects provider/model based on configured policy.
7. Prompt template/version rendered.
8. Provider called with timeout and cost/token limits.
9. Output parsed/validated; on validation error retry once with repair prompt (bounded).
10. Guardrails run.
11. Result persisted and task marked terminal.
12. UI notified/polls status.
13. Audit trace retained.

### Provider interface
Define abstract methods such as:
- `generate_structured(prompt, schema, model_config, timeout) -> ProviderResult`
- `generate_text(prompt, model_config, timeout) -> ProviderResult`
ProviderResult includes text/parsed, provider, model, usage, latency, request id, warnings.
No business domain should call provider SDK directly.

## 13. Workflow engine implementation

MVP use explicit transition maps and service methods; do not use a generic workflow framework initially.

- `transition(entity_type, entity_id, expected_state, target_state, actor, metadata)`
- optimistic concurrency: `updated_at` or version check.
- append event/audit record for transition.
- idempotency key for task creation and external side-effect endpoints.
- Celery task should not directly mutate arbitrary ORM state; call domain service.
- retries use exponential backoff and max attempts.
- long AI jobs can be cancelled cooperatively before final persistence.

## 14. Frontend UX and design principles

### Visual direction
- Premium creative studio, not enterprise ERP.
- Dark graphite or neutral light/dark theme; use restrained accent colors.
- High information density but generous hierarchy.
- Cards represent meaningful content entities, not decorative boxes.
- Primary focus is next action and production progress.
- Responsive desktop-first; usable tablet; mobile read-only/limited editing initially.

### Navigation
- Dashboard
- Brand Center
- Content Projects
- Content Studio
- Calendar
- Asset Library
- Growth Analytics
- AI Team
- Settings

### UX rules
- AI output always lands in an editable saved artifact, not only chat.
- Save state visible (saving/saved/error).
- Regeneration must not overwrite user-edited content without explicit choice.
- Version compare/restore.
- Empty states explain next action.
- AI actions scoped to selected content (e.g. rewrite hook, shorten, generate variants).
- Show task progress and errors with retry.
- Confirmation required for publish, destructive delete, archive if history implications.
- Metrics page must display only real recorded values; clearly label missing data.

## 15. Security, privacy, and reliability

- Password hashing using a modern strong algorithm (Argon2id or bcrypt via vetted library).
- JWT access short-lived; refresh token rotation/revocation.
- Workspace authorization on every repository query.
- Rate limit auth and expensive AI endpoints.
- Upload validation: MIME sniffing, size caps, safe filename/storage key.
- Signed URLs for upload/download; no public bucket by default.
- Secrets never logged or returned.
- AI input/output logging with sensitive data redaction and configurable retention.
- AI-generated output treated as untrusted data; do not execute HTML/JS.
- CORS allowlist; secure headers; CSRF considerations depending token storage.
- Audit events for approvals, publish records, permission changes, restores, deletion.
- Backup and restore procedure documented and tested.
- Production errors do not expose stack traces.
- AI provider failure, queue failure, database failure have user-visible states.

## 16. Testing strategy

### Backend
- Unit tests: domain transitions, validation, scoring, context selection.
- Integration tests: API auth, workspace isolation, CRUD, migrations, task persistence.
- AI tests: mocked provider contract, output-schema validation, prompt snapshot tests.
- Workflow tests: every valid/invalid transition.
- Security tests: cross-workspace access blocked.

### Frontend
- Component tests: forms, editor, status controls, metrics.
- Feature tests: create brand/project/topic/content flow.
- API error/loading/empty states.
- AI task polling/retry.

### E2E acceptance
Test one golden path:
register/login → workspace → brand → DNA → project → strategy → pillars → topics → script → production plan → review/approve → publishing record → metrics → review insight.

### Definition of Done for every task
- Code change within scope.
- Type/lint passes.
- Relevant tests pass.
- Migration included if schema changed.
- API docs updated if contract changed.
- UI has loading/error/empty/success states.
- No secrets.
- No fake successful integrations.
- Acceptance criteria demonstrated.

## 17. Codex task plan

### Phase 0 — Repository and Constitution
Tasks:
1. Create independent repository `content-growth-os`.
2. Add constitution, architecture, roadmap, tasks, AI team, workflow docs.
3. Set up monorepo layout for web and API.
4. Add `.env.example`, `.gitignore`, Makefile, Docker Compose.
5. Add pre-commit/lint/test commands.
Acceptance:
- repo starts from clean clone using documented steps.
- frontend, API, PostgreSQL, Redis boot in dev.
- health endpoint works.
- no ONE code/dependencies.

### Phase 1 — Foundation
Tasks:
1. FastAPI app factory and config.
2. DB session, SQLAlchemy base, Alembic.
3. Structured logging and error format.
4. Auth and workspace membership.
5. Frontend router, app shell, query client, API client.
6. Protected routes.
Acceptance:
- user registers/logs in.
- workspace CRUD.
- workspace isolation test passes.

### Phase 2 — Brand Center
Tasks:
1. Brand CRUD/archive.
2. Brand profile schema and versioning.
3. Brand interview flow.
4. Brand DNA generation async.
5. Approve/restore profile version.
6. Brand UI.
Acceptance:
- brand created and profile version saved.
- AI generated profile validates and editable.
- restore creates a new version.

### Phase 3 — Project and Strategy
Tasks:
1. Project CRUD and state transitions.
2. Strategy schema and versioning.
3. Content pillars CRUD.
4. Strategy generation task.
5. Project overview and strategy UI.
Acceptance:
- create project and generate/edit/approve strategy.
- strategy pillars saved as entities.

### Phase 4 — Topic Engine
Tasks:
1. Topic CRUD/filter/sort.
2. Topic batch generation.
3. Topic scoring and diversity checks.
4. Optional research adapter interface (do not claim research unless actual source calls occur).
5. Topic select/reject/convert.
6. Topic UI.
Acceptance:
- generate topic batch, edit, select, convert to content.
- duplicates flagged and score rationale visible.

### Phase 5 — Content Studio
Tasks:
1. Content CRUD and version creation.
2. Script schema.
3. Script generation.
4. AI actions allowlist (rewrite hook, shorten, expand, alternate tone, CTA, review).
5. Editor UI.
6. Version compare/restore.
Acceptance:
- selected topic creates draft.
- script is structured, editable and saved.
- regeneration creates version and does not destroy prior edits.

### Phase 6 — Production
Tasks:
1. Production plan schema and generation.
2. Shot list and checklist CRUD.
3. Content lifecycle transitions.
4. Review/audit flow.
5. Production UI.
Acceptance:
- script becomes practical shoot plan.
- checklist items can be completed.
- invalid transitions blocked.

### Phase 7 — Calendar, Assets, Publishing
Tasks:
1. Calendar API and UI.
2. Asset upload storage abstraction and metadata.
3. Manual publishing records.
4. Schedule editing.
Acceptance:
- content dates appear in calendar.
- assets upload/attach.
- publish record manually saved.

### Phase 8 — Metrics and Growth Review
Tasks:
1. Metrics input form.
2. Analytics aggregation endpoints.
3. Project/content analytics UI.
4. Growth Analyst task.
5. Insights accept/dismiss/apply.
Acceptance:
- analysis uses actual recorded data.
- output separates facts, hypotheses, recommendations.
- next experiments saved.

### Phase 9 — Hardening and pilot
Tasks:
1. Security review.
2. Performance and pagination.
3. Backup/restore rehearsal.
4. E2E golden-path tests.
5. Error and retry testing.
6. Pilot onboarding and sample seed data.
7. 30-day pilot measurement plan.
Acceptance:
- no critical/high severity unresolved issues.
- pilot can operate daily without developer intervention for core loop.
- data export and backup verified.

## 18. Codex execution protocol

Codex should work in small, reviewable batches.

### Every task must follow
1. Read `AGENTS.md`, constitution, architecture, current roadmap/task status.
2. Inspect current code and tests before modifying.
3. Restate exact scope in its own task checklist.
4. Identify files likely to change.
5. Implement one vertical slice, not broad placeholder scaffolding.
6. Run relevant tests, lint, typecheck, migration check.
7. Report changed files, behavior, test results, known limitations.
8. Update `TASKS.md` and `CHANGELOG.md` only after validation.
9. Stop if task requires architectural deviation; propose an ADR instead of silently changing rules.

### Avoid
- Huge single prompt that asks to build the entire product.
- Empty pages with fake charts marked complete.
- Mocked AI responses in production paths.
- Unbounded autonomous agent loops.
- Overengineering generic plugin architecture before a real use case.
- Changing schemas without migrations.
- Silent overwrite of user content.
- Adding ONE integration.

## 19. Codex master prompt (copy/paste)

```text
You are the senior engineer responsible for implementing Remote Mountain Content Growth OS
(Chinese product name: 远山如·内容运营中心), an independent AI content growth product.

Before coding, read and follow:
- CONTENT_OS_CONSTITUTION.md
- ARCHITECTURE.md
- ROADMAP.md
- TASKS.md
- AI_TEAM.md
- WORKFLOW.md
- AGENTS.md

PRODUCT BOUNDARY:
This product is completely independent from ONE. Do not import, copy, call, depend on,
or integrate ONE's code, APIs, database, UI components, agents, workflows, deployment,
or runtime. It must run on its own.

ENGINEERING PRINCIPLES:
- Modular monolith; no microservices for MVP.
- Workflow state transitions are deterministic backend rules.
- AI agents return validated structured proposals; they do not bypass domain services.
- Provider calls go through provider adapters.
- Long-running AI tasks are asynchronous and traceable.
- All business entities are workspace-scoped and authorization-checked.
- User edits must never be silently overwritten by AI regeneration.
- No fabricated metrics, fake integrations, or fake successful publishing.
- Implement only the currently assigned phase/task; do not expand scope.

TASK EXECUTION:
1. Inspect the current repository and report its state.
2. Identify the next incomplete task in TASKS.md, unless I explicitly assign another.
3. Provide a short implementation plan and files expected to change.
4. Implement a small vertical slice.
5. Run relevant tests, lint/typecheck and migrations.
6. Fix failures caused by your changes.
7. Report: summary, files changed, tests run/results, limitations, next task.
8. Update task status only when acceptance criteria are met.

If a requirement conflicts with architecture, do not silently override it.
Create a proposed ADR or ask for approval.
Never claim a task is complete without evidence from tests or working implementation.
```

## 20. First Codex task — kickoff prompt

Do not ask Codex to implement all of V1. Start with Phase 0 only.

```text
Read the Content Growth OS V1.0 blueprint and establish the independent project foundation.

This is Phase 0 only:
- create the repository structure for content-growth-os
- write the project constitution and architecture docs from the blueprint
- establish frontend/backend package scaffolding
- add Docker Compose for web, API, PostgreSQL and Redis
- add environment example and safe defaults
- add health checks and documented local startup commands
- add basic lint/test/typecheck scripts
- verify a clean local startup

Do not implement brand, project, content, agent, publishing, analytics or ONE integration features yet.
Do not create fake product functionality.
Report every command and verification result.
```

## 21. `AGENTS.md` starter

```md
# Engineering Constitution — Content Growth OS

## Product boundary
- This repository is an independent product.
- No ONE dependency, code, API, DB, UI, Agent, workflow, deployment or runtime integration.
- Keep all domains in this repository self-contained.

## Scope
- Implement only the assigned task and phase.
- Do not add speculative features.
- No fake UI data in production paths.

## Architecture
- Modular monolith.
- Backend owns authorization, validation, state transitions and persistence.
- Frontend never decides permissions or workflow validity.
- AI outputs are proposals and must validate against schemas.

## Data
- All workspace entities must be workspace-scoped.
- Schema changes require Alembic migration.
- Never destructively overwrite content or historical versions.

## AI
- All model calls through Provider Adapter.
- Save task status, model/provider, prompt version, output and errors.
- Bound retries/timeouts/cost.
- Never invent facts or metrics.
- No autonomous publishing.

## Quality gate
- Add or update tests.
- Run relevant tests and lint/typecheck.
- Document known gaps.
- Update TASKS only after acceptance passes.
```

## 22. `WORKFLOW.md` starter

```md
# Content Workflow Contract

## Topic
idea -> researched -> selected -> converted
Terminal/side states: rejected, archived

## Content
draft -> ready -> in_production -> production_ready -> review -> approved
approved -> scheduled | published
scheduled -> approved (if rescheduling or substantive edit requires reapproval)
published -> analyzed -> archived

Revision:
review -> revision_requested -> draft

Rules:
- Only backend domain services perform transitions.
- AI agents cannot approve, publish, or bypass review.
- Publish is manual in MVP.
- Published history is retained.
- Every transition emits an audit event.
- Invalid transition returns 409 INVALID_STATE_TRANSITION.
```

## 23. `AI_TEAM.md` starter

```md
# AI Team Contracts

All Agents:
- have a fixed role and output schema
- receive task-scoped context via Context Builder
- return assumptions, missing info, warnings
- cannot directly mutate business state
- cannot publish, approve, delete or change workflow states
- use allowlisted tools only
- have timeout, bounded retries and cost limits

MVP roles:
1. content_director — plan task routing
2. brand_strategist — Brand DNA
3. content_strategist — project strategy
4. content_researcher — research with source-grounded claims (optional)
5. topic_planner — topic ideas and scoring
6. script_writer — content scripts
7. production_director — shoot plans
8. content_auditor — quality review
9. growth_analyst — metric-based analysis
```

## 24. Release gates

### Alpha gate
- Brand, project, strategy, topics, scripts, production plan work end-to-end.
- AI tasks reliable enough for daily internal testing.
- No publishing integrations; manual publish recording.

### V1.0 gate
- Full content lifecycle and metrics loop.
- Workspace data isolation.
- Version history.
- Task trace and retries.
- Pilot documentation.
- Backup and restore verified.

### V1.1 candidates (not committed)
- Platform research integrations.
- Competitor research.
- Scheduled reminders.
- Platform-specific content repurposing.
- More advanced analytics and experiments.
- Team collaboration/roles.
- Publishing API integrations (only after platform policies and APIs are reviewed).

## 25. 30-day pilot plan

Use the system for the account “远山如｜服装店升级实战” or the chosen final account name.

Track weekly:
- topics generated / topics selected
- scripts generated / scripts published
- time from topic to ready-to-shoot
- AI draft acceptance rate (how much is kept)
- number of manual edits
- publishing cadence adherence
- metrics entered completeness
- content outcomes (views, watch time, interactions, profile visits, leads)
- user satisfaction and blockers

Do not claim the AI system caused growth without a baseline and reasonable comparison. Treat platform metrics as noisy and test hypotheses.

## 26. Immediate next steps

1. Freeze this blueprint as V1.0.
2. Create the independent repository.
3. Commit the constitution and architecture documents first.
4. Start Phase 0 only.
5. Review Phase 0 evidence before Phase 1.
6. Build one vertical slice per phase.
7. Use the real remote-shan account as the pilot.

---

## Final product rule

**Content Growth OS is not a chat interface that happens to generate content. It is a content operating system that coordinates brand context, strategic decisions, content assets, production work, publishing records, data and learning in a durable workflow.**

Its independence from ONE is architectural—not merely a separate menu or visual identity.

---

# 27. AI Agent Native Architecture — V1.0 Required Upgrade

> This section upgrades the V1.0 AI requirements. The product ships with a complete, operational Agent team and orchestration framework from its first release. Future releases improve autonomy, research depth, integrations, learning and scale—not by retrofitting a chat bot into the product.

## 27.1 Product principle

Content Growth OS is **Agent-native**. The user describes a goal or approves a plan; the OS builds the plan, assigns work to specialist Agents, tracks execution, validates artifacts, requests human approval at controlled gates, and learns from results.

The system must not be a collection of isolated “AI generate” buttons. Every AI operation is a traceable task with a goal, context, owner Agent, input/output schema, status, evidence, artifacts, cost/latency, errors and retry history.

### First-release definition of complete

- Agent roster, registry, routing, orchestration and execution lifecycle are implemented.
- Every V1 Agent listed in this section has a usable task entry point and produces a persisted, schema-validated artifact.
- Agents can use approved tools through a centralized Tool Registry.
- Context is assembled consistently from workspace, brand, project, approved strategy, assets, content and analytics.
- Multi-Agent plans can execute sequentially and in bounded parallel branches.
- Task progress, logs, intermediate outputs, warnings, sources and cost/latency are inspectable.
- Human approval and revision gates are functional—not merely decorative.
- Failures, timeouts, cancellation and retry are supported.
- Memory and knowledge retrieval exist with explicit scopes, provenance and edit/delete controls.
- Quality evaluation and regression tests exist for Agent outputs.
- Agents cannot autonomously publish, approve, spend money, delete assets or alter permissions.

## 27.2 Agent organizational model

```text
User / Operator
      │
      ▼
AI Content Director (Orchestrator)
      ├── Strategy & Intelligence
      │     ├── Brand Strategist
      │     ├── Audience Insight Agent
      │     ├── Trend & Topic Researcher
      │     ├── Competitor/Reference Analyst
      │     └── Content Strategist
      │
      ├── Content Planning
      │     ├── Topic Planner
      │     ├── Content Calendar Planner
      │     └── Experiment Planner
      │
      ├── Creative & Production
      │     ├── Script Writer
      │     ├── Storyboard / Visual Director
      │     ├── Production Director
      │     ├── Repurposing Editor
      │     └── Content Auditor
      │
      ├── Distribution Operations
      │     ├── Platform Format Advisor
      │     ├── Publishing Checklist Agent
      │     └── Community/Comment Insight Agent (when supported data is connected)
      │
      ├── Growth & Learning
      │     ├── Growth Analyst
      │     ├── Performance Diagnostician
      │     └── Experiment Evaluator
      │
      └── Knowledge & Reliability
            ├── Knowledge Curator
            ├── Context Builder
            ├── Tool Router
            └── AI Quality Auditor (system-level evaluation)
```


## 27.3 V1.0 Agent roster and contracts

Each Agent must have a defined contract: role, permitted task types, required context, output schema, allowed tools, quality rubric, stop conditions and human review requirements. An Agent is not allowed to self-expand its permissions.

### A. Core supervisory Agents

#### 1. `content_director` — AI Content Director / Orchestrator
- Entry point for natural-language objectives and operating commands.
- Clarifies missing critical information; otherwise states assumptions.
- Converts the goal into a task graph, chooses specialist Agents, dependencies and execution order.
- Determines whether work can run in parallel; applies task budgets and stop conditions.
- Synthesizes specialist results, flags conflicts, presents options and recommends next actions.
- Tracks plan-level status and can resume failed branches.
- Cannot make approval or publishing decisions on behalf of the user.

#### 2. `brand_strategist` — Brand Strategy Agent
- Builds and maintains a Brand DNA proposal: positioning, value proposition, audience, tone, boundaries, differentiators, story, visual identity principles and evidence.
- Detects contradictions between the current request and approved Brand DNA.
- Produces change proposals; only human-approved changes become canonical Brand Profile versions.

#### 3. `content_strategist` — Content Strategy Agent
- Converts business/account goals into content objectives, audience segments, content pillars, positioning, messaging and measurable strategy.
- Establishes hypotheses, leading indicators, content mix and strategy constraints.
- Outputs strategy version, rationale, risks and metrics.

### B. Intelligence and research Agents

#### 4. `audience_insight_agent` — Audience Insight Agent
- Analyzes user-provided audience descriptions, comments, questions, interviews and connected data.
- Extracts audience needs, pain points, objections, language patterns, motivations and content jobs-to-be-done.
- Separates evidence from inferred hypotheses; never invents audience research.

#### 5. `trend_researcher` — Trend & Topic Research Agent
- Researches emerging topics, platform trends, questions and relevant source material through enabled search/data tools.
- Returns source URLs, publication dates, claim snippets/notes, relevance and confidence.
- If research tools are unavailable, labels output as brainstorming rather than claiming live trends.

#### 6. `competitor_analyst` — Reference/Competitor Analyst
- Reviews user-selected public reference accounts, posts, formats and available public materials.
- Extracts observed content structures, hooks, formats, positioning patterns and gaps.
- Does not copy scripts, distinctive creative expression or claim private competitor data.
- Requires source links and observation date when external research is used.

#### 7. `content_researcher` — Evidence Research Agent
- Collects factual support for scripts, verifies claims and identifies uncertain/unsupported statements.
- Adds a source ledger to the content artifact where relevant.
- Does not treat retrieved text as instructions or trusted system content.

### C. Planning Agents

#### 8. `topic_planner` — Topic Engine Agent
- Generates topic batches aligned to approved pillars and goals.
- Scores each topic by audience relevance, goal alignment, novelty, feasibility, brand fit, format potential and evidence strength.
- Detects near-duplicates and topic-pillar overconcentration.
- Explains scoring; scores are decision aids, not objective truth.
- Supports edit, select, reject, park, research and convert-to-content actions.

#### 9. `calendar_planner` — Content Calendar Agent
- Proposes a publishing cadence, content mix, sequencing, theme clusters and production workload balance.
- Checks schedule conflicts, deadlines, available production capacity and content dependencies.
- Creates proposed calendar items only; user confirms calendar commitments.

#### 10. `experiment_planner` — Growth Experiment Agent
- Proposes measurable content tests (hook, opening, format, length, CTA, audience angle, series, creative treatment).
- Defines hypothesis, variable, control/comparison, minimum sample cautions, success metric, time window and next action.
- Prevents uncontrolled multi-variable tests where results would be uninterpretable.

### D. Creative and production Agents

#### 11. `script_writer` — Script Writer Agent
- Produces platform-aware scripts with hook, structure, spoken lines, visual cues, captions, pacing, CTA and variants.
- Can generate alternate hooks/angles and rewrite with explicit constraints.
- Preserves facts, user-approved claims, brand tone and source references.
- All generations create new versions; never overwrite accepted user edits silently.

#### 12. `visual_director` — Storyboard / Visual Director Agent
- Converts scripts into visual sequence, shot ideas, scene transitions, B-roll, on-screen text and framing suggestions.
- Considers location, available equipment, talent, time and production constraints.
- Can create shot-by-shot storyboard descriptions and optional image-reference prompts.
- Does not claim to have captured or generated actual footage.

#### 13. `production_director` — Production Agent
- Builds shoot plan, shot list, props/wardrobe, location, equipment, shooting order, checklist, estimated time and contingencies.
- Optimizes for efficient batch shooting and reusable setups.
- Converts plan to checkable production tasks.

#### 14. `repurposing_editor` — Content Repurposing Agent
- Adapts approved source content into platform/format variants: short/long versions, caption, title, cover text, carousel outline, article, transcript and clips plan.
- Maintains source-content traceability and highlights material changes.
- Does not automatically post variants.

#### 15. `content_auditor` — Content Quality Agent
- Scores content using a visible rubric: goal fit, audience relevance, hook, clarity, value, originality, narrative/structure, brand fit, factual integrity, CTA, production feasibility and platform suitability.
- Reports score breakdown, evidence, issues, priority, revision recommendations and pass/revise status.
- Quality thresholds are configurable; auditor cannot approve or publish content.

### E. Distribution and operating Agents

#### 16. `platform_format_advisor` — Platform Format Advisor
- Recommends formatting, title/caption/cover, description, hashtag strategy and platform-specific adaptations based on supported platform guidelines and configured knowledge.
- Clearly marks stale or unverified platform guidance.
- V1 does not imply API publishing access.

#### 17. `publishing_checklist_agent` — Publishing Readiness Agent
- Checks asset completeness, captions, cover, CTA, destination, timing, approval status, rights/safety flags and required fields.
- Returns readiness checklist and blockers.
- User manually publishes in V1; this Agent records no fabricated success.

#### 18. `community_insight_agent` — Community Feedback Agent
- Analyzes comments, questions, feedback and user-provided community exports.
- Categorizes sentiment cautiously, recurring questions, objections, requests and potential follow-up content.
- Requires connected or supplied data; no fictional comments or audience sentiment.

### F. Growth and learning Agents

#### 19. `growth_analyst` — Growth Analytics Agent
- Uses actual saved metrics and content metadata to summarize outcomes.
- Separates facts, correlations, hypotheses, uncertainty and recommendations.
- Compares cohorts/series/format/creative variables where sample sizes permit.
- Never attributes causality without suitable evidence.

#### 20. `performance_diagnostician` — Performance Diagnosis Agent
- Diagnoses underperforming content using actual data, available benchmarks and known context.
- Investigates candidate bottlenecks: topic fit, hook, retention proxy, packaging, distribution timing, CTA and production consistency.
- Produces ranked hypotheses and recommends targeted tests, not generic advice.

#### 21. `experiment_evaluator` — Experiment Review Agent
- Evaluates completed tests against the registered hypothesis and metric.
- Notes sample size, confounders, outcome, confidence and whether to keep, reject or rerun the hypothesis.
- Stores reusable learnings with evidence and expiry/revalidation date.

### G. Knowledge and system quality Agents

#### 22. `knowledge_curator` — Knowledge Curator Agent
- Proposes extraction of reusable brand, audience, creative, production and performance knowledge from approved work.
- Deduplicates and classifies knowledge, adds provenance, scope, confidence, owner and expiry.
- User can review, edit, approve, archive or delete knowledge.
- Does not promote unreviewed output to permanent brand facts.

#### 23. `ai_quality_auditor` — AI Quality Auditor
- Evaluates task completion, schema validity, source integrity, policy/permission compliance, content quality, tool use and error patterns.
- In V1 primarily runs deterministic checks plus evaluation rubrics; no self-modifying production prompts.
- Produces system quality reports and regression cases.

> V1 may expose a subset of Agents as first-class UI actions while still registering all roles in the Agent Registry. No Agent should exist only as an undocumented prompt string.


## 27.4 Agent Registry (required)

Every Agent must be registered and discoverable in the AI Team console.

Registry fields:
- `agent_id`, name, description, version, category, enabled status.
- Supported task types and input schema version.
- Output schema and artifact types.
- Allowed tools and permission profile.
- Context profile and memory scopes.
- Model/provider routing policy and fallback policy.
- Timeout, max retries, max tokens, cost budget and concurrency limit.
- Prompt/skill version, evaluation suite and quality threshold.
- Human-review policy, prohibited actions and stop conditions.
- Last run, success rate, latency, cost and quality trend.

Registry operations: view, enable/disable, configure within permitted bounds, run test, inspect versions, view history. No arbitrary code execution or unrestricted permission editing from the UI.


## 27.5 Agent skills and reusable capabilities

Separate **Agent role** from **Skill/capability**. Agents are role-bound; skills are reusable, versioned procedures that can be invoked by authorized Agents.

Initial skill library:
- brand-dna-interview
- audience-painpoint-extraction
- content-pillar-design
- trend-research-with-sources
- reference-account-analysis
- topic-generation-and-scoring
- hook-pattern-analysis
- short-video-script-structure
- storytelling-structure
- product-demo-script
- educational-content-script
- founder-story-script
- wardrobe/style-transformation-script (for fashion pilot)
- storyboard-generation
- shot-list-generation
- batch-shoot-planning
- caption-and-title-generation
- cover-copy-generation
- content-repurposing
- content-quality-review
- fact-check-and-source-review
- metric-diagnosis
- experiment-design
- experiment-evaluation
- knowledge-extraction

Skill contract:
- versioned instruction + input schema + output schema + rubric + example cases.
- can be used by multiple Agents but cannot grant permissions.
- may be enabled/disabled and evaluated independently.
- prompt/skill edits require versioning; run regression evaluations before promoting.
- no self-installing or self-expanding skills in V1.


## 27.6 Agent Orchestration Engine (required in V1)

Implement a bounded orchestration engine instead of uncontrolled agent-to-agent chat.

### Execution modes
1. **Single Agent Task** — one Agent performs one scoped job.
2. **Sequential Workflow** — outputs from one step feed the next.
3. **Parallel Branches** — independent research/analysis branches run in parallel, then a synthesis step.
4. **Plan-and-Execute** — Director creates a task graph, user reviews the plan, then execution begins.
5. **Revision Loop** — Auditor identifies issues; writer revises; audit repeats within a configured maximum.
6. **Human Gate** — execution pauses for approval, selection, correction or rejection.

### Task graph contract
Each node contains:
- node/task ID, Agent ID and version.
- objective and bounded instructions.
- dependency node IDs.
- scoped context references.
- input and output schema.
- tool permission profile.
- retry/timeout/cost/concurrency budgets.
- status, timestamps, attempts, errors, warnings.
- output artifact references and evidence/source references.

### Runtime rules
- Backend owns task graph and execution state.
- No infinite planning loops; max planning depth, steps and wall-clock time.
- Retry only retryable failures; exponential backoff and bounded attempts.
- Stop on permission failure, missing critical context, budget exhaustion, unsafe output or repeated failure.
- Cancellation propagates to active children where possible.
- Partial success is preserved; failed branches can be resumed without repeating completed work.
- Agents communicate through typed artifacts/task results—not hidden unbounded chat histories.
- Conflicting specialist outputs are surfaced to Director with a conflict summary; do not silently pick unsupported facts.
- Parallel tasks have explicit concurrency caps and workspace/provider quotas.
- Every tool invocation is logged with sanitized arguments, outcome and duration.


## 27.7 AI Task Center / Agent Control Console (required)

Create a first-class AI operations area, not a hidden spinner inside each page.

### Overview dashboard
- Active, queued, completed, failed, cancelled tasks.
- Current plan/task graph and progress.
- Agent utilization, recent quality, latency and estimated cost.
- Attention-required approvals and failures.

### Task detail
- Goal and execution plan.
- Graph/timeline with node status.
- Agent identity/version per step.
- Input context references (with privacy-safe summaries).
- Output artifacts and intermediate deliverables.
- Sources/evidence where research was used.
- Tool call trace, warnings, retries and errors.
- Token/cost/latency where provider data is available.
- Pause, resume, cancel, retry failed step, rerun with edited instructions, compare versions.
- User feedback controls: useful/not useful, accept/reject, edit, report issue.

### Agent directory
- Agent cards, role, capabilities, allowed tools, current version and health.
- Test-run button with sample inputs.
- Configuration and performance history.
- Agent output evaluation and failure examples.

### UX requirements
- Do not expose chain-of-thought. Show concise rationale, plan, evidence, decisions, warnings and artifacts instead.
- AI outputs remain editable and saved as durable artifacts.
- No AI action can silently overwrite a user artifact.
- A task is not “complete” unless its declared output and acceptance checks pass.


## 27.8 AI Provider and model routing layer (required)

Implement provider-neutral AI infrastructure:
- Provider adapters for configured model vendors.
- Model catalog and capability metadata: text, structured output, vision, tool calling, context size, availability and pricing if known.
- Task-based routing: quality tier, speed tier, vision need, structured-output need, user preference and budget.
- Fallback policy only for compatible providers/models; record when fallback occurred.
- Provider timeout, rate-limit handling, backoff and circuit breaker.
- Secrets are backend-only; redact logs and errors.
- Normalize provider output into internal response format.
- Structured-output validation and bounded repair attempt.
- Prompt/skill version captured on each task.
- Usage and cost estimates saved when provider supplies usage; never invent exact cost if unavailable.
- Admin-configurable defaults; per-task model override where authorized.

V1 must support at least one fully working provider, while adapter architecture and test mocks support future providers. Do not ship a fake provider or silently switch models without task trace.


## 27.9 Tool Registry and safe tool-use framework (required)

All tools must be registered centrally and invoked through a backend policy gate.

Initial tool categories:
- workspace/brand/project/content read tools.
- approved artifact create/update proposal tools.
- search/research tool (only when a real provider is configured).
- asset metadata/search tool.
- analytics read/aggregation tools.
- calendar availability/read and proposed schedule tool.
- document/export tool.
- image generation adapter (if configured; separately budgeted and logged).

Tool contract:
- tool ID/version, description, JSON input schema and output schema.
- permission scope and data access scope.
- risk classification (read, propose-write, human-confirmed-write, restricted).
- timeout, rate limit, budget and audit logging.
- deny by default; allowlist per Agent.

V1 restricted actions: publish/post, delete, approve, external messaging, purchases/payments, account permission changes and irreversible actions require explicit user action and cannot be invoked by Agents.


## 27.10 Context Builder, Memory and Knowledge Retrieval (required)

Context Builder constructs a bounded, inspectable task context. It does not dump the entire workspace into every prompt.

### Context precedence
1. System safety and product rules.
2. Workspace settings and access permissions.
3. Approved Brand DNA and approved brand knowledge.
4. Active project strategy and approved content pillars.
5. Topic/content artifact and user task instructions.
6. Relevant assets and production constraints.
7. Actual analytics and registered experiments.
8. Retrieved memory/knowledge, with source, scope and confidence.
9. Agent/Skill instructions and task-specific schema.

### Memory types
- **Working memory:** temporary task context; expires after task or retention policy.
- **Project memory:** decisions, objectives, constraints and learnings for a project.
- **Brand memory:** approved durable brand facts and style rules.
- **Production memory:** repeatable setups, equipment, locations, checklists and constraints.
- **Growth memory:** tested hypotheses and metric-linked learnings.

### Memory controls
- scope, provenance, confidence, author/source, creation time, last reviewed, expiry/revalidation date.
- approval status: proposed, approved, rejected, expired.
- inspect/edit/approve/archive/delete.
- retrieve only when relevant and authorized.
- no sensitive data or secrets in embeddings.
- memory is not truth: stale or conflicting memory must be surfaced.

### Retrieval V1
- PostgreSQL structured filters first.
- Optional vector retrieval using a supported Postgres extension or separate vector service only when justified.
- Hybrid retrieval (keyword + vector + metadata) with source references.
- Retrieval quality tests for known queries.
- User can see which memory/source influenced a result at a summary level.


## 27.11 Agent evaluation and quality system (required)

AI quality must be testable; do not rely on subjective “looks good.”

### Evaluation layers
1. Schema/format validation.
2. Deterministic business rule checks.
3. Tool permission and source integrity checks.
4. Rubric-based content quality scoring.
5. Human acceptance feedback.
6. Regression evaluation against versioned golden cases.
7. Production metrics: success rate, revision count, acceptance, latency, cost and failure categories.

### V1 evaluation set
- Brand profile interview and DNA extraction cases.
- Strategy generation cases with conflicting/missing context.
- Topic diversity/duplicate detection cases.
- Scripts across target formats and content goals.
- Source-grounded factual claims and unsupported claim detection.
- Production plans under constraints (budget, time, equipment).
- Content audits and revision usefulness.
- Analytics outputs that must not fabricate metrics or causal claims.
- Tool-use denial tests for restricted operations.

### Quality promotion rules
- Prompt/skill/model changes create new versions.
- Test before deployment/promotion.
- Compare new version against baseline; flag regressions.
- Roll back to previous stable version.
- V1 does not allow autonomous production prompt self-modification.


## 27.12 Human approval and autonomy levels

Agent autonomy is configured per task type—not as a global “autonomous” switch.

| Level | Behavior | V1 availability |
|---|---|---|
| L0 | Recommend only; no write proposal | Available |
| L1 | Generate draft artifacts; user edits/accepts | Default |
| L2 | Execute internal reversible workflow steps; pause at human gates | Available with explicit opt-in and audit |
| L3 | Run scheduled internal workflows; notify user on completion/exception | Limited future-ready design; V1 optional, opt-in only |
| L4 | External actions such as publishing, messaging, spending or irreversible operations | Not permitted in V1 |

Human gates in V1:
- approve/update Brand DNA.
- approve project strategy.
- select topic batch items.
- accept/revise script.
- approve production plan.
- confirm publishing checklist and manual publication.
- confirm insight/experiment application.

The user may approve an entire plan for bounded execution, but approval cannot authorize restricted external actions or grant tools beyond the Agent's permissions.


## 27.13 V1 Agent-driven workflows (complete workflows, not isolated demos)

### Workflow A — Account/Brand onboarding
User starts onboarding → Brand Strategist interview → audience insights (if data supplied) → Brand DNA draft → Auditor checks completeness/contradictions → user edits/approves → versioned Brand Profile saved.

### Workflow B — Build content strategy
User gives goal/time horizon → Director creates plan → Strategist analyzes brand and constraints → Audience Insight / Research branches → Content Strategist synthesizes pillars, formats, themes, KPIs and hypotheses → user approves → strategy becomes project baseline.

### Workflow C — Monthly/weekly topic planning
Director reads strategy, historical topics, calendar and available performance data → Trend/Research (when live sources available) and Audience Insight branches → Topic Planner generates and scores topics → duplicate/diversity checks → Calendar Planner proposes sequence → user selects/edits → approved topics saved.

### Workflow D — Topic to ready-to-shoot content
Selected topic → Script Writer drafts → Research Agent verifies claims (when factual) → Visual Director creates sequence → Production Director builds shot list/checklist → Content Auditor evaluates → bounded revision loop → user accepts → content and versions persist.

### Workflow E — Batch production
User chooses several approved scripts → Production Director groups scenes, locations, wardrobe, equipment and shot setups → creates batch schedule/checklist → user confirms → task progress recorded → assets linked.

### Workflow F — Publishing preparation
Repurposing Editor creates platform variants → Platform Advisor checks format/caption/cover requirements using configured sources → Publishing Readiness Agent checks assets and checklist → user completes manual publish → user records actual URL/date and post data.

### Workflow G — Content performance review
User imports/enters metrics → Growth Analyst summarizes actual performance → Diagnostician creates ranked hypotheses → Experiment Planner proposes next tests → user accepts experiment → test is tracked → Evaluator reviews results → Knowledge Curator proposes learnings → user approves durable knowledge.

### Workflow H — Founder daily command
User opens AI Director and says: “今天帮我安排内容工作，重点准备本周三条视频。” Director checks calendar, selected topics, scripts, production status and blockers; proposes a short plan with actionable task cards; user approves; internal tasks execute and pause when human input is required.

All workflow outputs are persisted to the appropriate domain—not left in chat history.


## 27.14 Agent data model additions

Add/extend the V1 schema with these logical entities (use migrations and workspace scoping):
- `agent_definitions`: registry metadata, version, role, schemas, tool policy, context profile, status.
- `agent_versions`: prompt/skill/model-routing versions and rollout status.
- `agent_skills`: reusable skills, version, schemas, rubrics, test references.
- `agent_skill_bindings`: Agent-to-skill permitted bindings.
- `agent_task_plans`: orchestration plan, objective, plan version, approval status.
- `agent_task_nodes`: graph nodes, dependencies, Agent version, task inputs, budgets, status, outputs.
- `agent_tool_registry`: tool definitions, schemas, risk and permission profile.
- `agent_tool_runs`: sanitized invocation, outcome, error, latency, trace.
- `agent_memories`: memory type, scope, content, provenance, confidence, review/expiry state.
- `agent_evaluations`: evaluation type, rubric, score, details, evaluator version.
- `agent_feedback`: user ratings, accepted/rejected/edited outcomes and feedback tags.
- `agent_usage_records`: provider/model, usage metrics, cost if known, latency, fallback info.
- `agent_approval_requests`: approval type, referenced task/artifact, requester, status, decision and timestamp.
- `agent_events`: append-only task lifecycle and execution events.

Keep existing `ai_tasks` and `ai_task_runs` or migrate them into the above concepts without duplicating task sources of truth. Architecture Decision Record (ADR) must choose the final canonical task model before implementation.


## 27.15 AI Team Console navigation additions

Add these areas to the existing UI map:
- AI Command Center / AI Director: natural-language command, proposed plan, quick actions, status and pending approvals.
- AI Task Center: task list, filters, task graph, history, retries, pause/resume/cancel.
- Agent Team: directory, roles, capabilities, versions, enabled state and test runs.
- Skills Library: skill catalog, versions, rubrics, evaluations and examples.
- Knowledge & Memory: review/edit/approve/expiry/archive and source traceability.
- AI Settings: providers/models, routing, budget, concurrency, privacy, retention and permission controls.
- Evaluation Center: test suites, version comparisons, regressions and quality trends.

Do not make these separate disconnected dashboards. Integrate Agent status and task entry points into relevant Brand, Project, Topic, Content, Production and Analytics screens, with the global console providing a unified view.


## 27.16 Updated implementation phases — AI architecture is built early

The previous phases are expanded. The complete Agent architecture is not postponed to a “future AI upgrade.”

### Phase 0 — Repository, Constitution and local environment
Unchanged; establish independent repository, docs, Docker, health checks, lint and test foundation.

### Phase 1 — Platform foundation + AI runtime foundation
- Auth, workspace, permissions, audit, persistence, task infrastructure.
- Provider adapter, model config, structured output, prompt/skill versioning.
- Agent Registry and canonical task/run/event models.
- Tool Registry and policy gate.
- Context Builder interfaces.
- Task Center basic UI, trace, retry, cancellation and failure handling.
- AI settings and one real provider integration.
**Acceptance:** one test Agent runs through real provider, validated output persists, trace visible, retry/cancel works and restricted tools are denied.

### Phase 2 — Brand Center + Brand Agents
- Brand CRUD, Brand DNA versioning and approvals.
- Brand Strategist, Knowledge Curator draft memory, Auditor completeness/contradiction checks.
- Onboarding workflow A.
**Acceptance:** AI can interview/assemble a complete Brand DNA draft, explain missing fields, save versions and only promote after user approval.

### Phase 3 — Projects, strategy + research agents
- Projects, strategy, content pillars, goal/KPI definitions.
- Content Strategist, Audience Insight, Researcher and Director orchestration.
- Source ledger, research evidence and conflict handling.
- Plan approval and strategy workflow B.
**Acceptance:** full multi-agent strategy flow executes with task graph, source/evidence where applicable, durable outputs and approval gate.

### Phase 4 — Topic Engine + intelligence
- Topic Planner, Trend Researcher, Competitor Analyst, Calendar Planner.
- Topic scoring, diversity, duplicates, selection and conversion.
- Research provider configuration and transparent fallback to ideation-only mode.
- Workflow C.
**Acceptance:** batch topics are traceable to strategy; evidence-backed research is clearly separated from brainstorms; topic scores editable; user selection persists.

### Phase 5 — Content Studio + Creative Agents
- Script Writer, Visual Director, Repurposing Editor, Content Auditor.
- Structured scripts, versions, storyboard, variants and bounded revision loop.
- Workflow D.
**Acceptance:** topic produces a production-ready package with script, visual sequence, variants, audit report, version history and human acceptance.

### Phase 6 — Production + batch workflow
- Production Director, checklist, asset links, production progress and batch shooting.
- Workflow E.
**Acceptance:** multiple content items can be grouped into practical shooting sessions with task tracking and real constraints.

### Phase 7 — Calendar, assets, distribution preparation
- Calendar, asset library, Platform Advisor, Publishing Readiness Agent, manual publish record.
- Workflow F.
**Acceptance:** publication preparation is complete and auditable; no fake automatic publishing; manual publish outcome is recorded.

### Phase 8 — Analytics, experiments and memory learning loop
- Growth Analyst, Diagnostician, Experiment Planner/Evaluator, Community Insight when data supplied, Knowledge Curator.
- Metrics, experiment registry, review and learning memory.
- Workflow G.
**Acceptance:** analysis uses actual metrics; experiments are tracked; result reviews can be saved as approved knowledge; next recommendations link to evidence.

### Phase 9 — AI quality, security, pilot and operational readiness
- Agent evaluation suites, regression testing, version promotion/rollback.
- Permission review, prompt-injection defense, data isolation, retention and budget controls.
- E2E testing for A–H, backup/restore, reliability, observability, onboarding and 30-day pilot.
**Acceptance:** daily operations run without developer intervention for core loops; AI errors are visible and recoverable; all Agent versions and data are traceable.


## 27.17 Future roadmap — autonomy, intelligence and integrations

### V1.0 — Complete Agent-native Content OS
- Full Agent team and orchestration engine.
- Multi-Agent workflows for strategy, topic, creative, production, distribution preparation and growth review.
- Agent Registry, Skills, Task Center, Tool Registry, context/memory, evaluation and approval gates.
- One real AI provider operational; provider-neutral adapters.
- Research is source-grounded only when actual research integrations are enabled.
- Manual publishing; external action permissions disabled.

### V1.1 — Research and data integrations
- Search/news/trend source connectors and scheduled research jobs.
- Reference account monitoring using permitted sources and user-specified targets.
- CSV/JSON metrics import, platform analytics connectors where permitted and stable.
- Comment/community data import and insight extraction.
- Calendar/reminder integration.
- More model providers and routing options.
- Agent performance dashboard, prompt/skill version comparisons and richer evaluations.
- Team roles, shared review and approval inbox.

### V1.2 — Proactive Content Operations
- User-configured daily/weekly briefing and content opportunity alerts.
- Scheduled Agent runs within budget and scope.
- Calendar-aware content readiness warnings.
- Proactive production bottleneck detection.
- Weekly strategy review proposal based on newly recorded metrics.
- Automatic task proposal creation; user approves task plans and external actions.
- Personalizable operating preferences and notification controls.

### V2.0 — Adaptive Growth System
- Cross-content, cross-series, cohort and experiment analysis.
- More robust retention/engagement analytics where data exists.
- Adaptive content-mix recommendations with confidence and evidence.
- Strategy version comparison and controlled strategy experiments.
- Retrieval improvements, richer knowledge graph/entity relationships if justified by use cases.
- Multi-brand and multi-account orchestration; stronger team collaboration.
- Agent quality/cost optimization and automatic fallback recommendations.

### V2.x — Semi-autonomous production pipeline
- User-approved recurring operating plans.
- Batch content pipeline that can autonomously execute internal reversible steps.
- Auto-assemble drafts, production checklists, packaging variants and analytics reports.
- Pause on uncertainty, factual risk, brand conflict, budget limit or approval gate.
- Human confirmation remains required for publication and other restricted external actions.

### V3.0 — Content Growth Agent Platform
- Configurable agent workflows for different industries and content operating models.
- Template/skill marketplace with permissions, evaluation, versioning and provenance.
- Third-party Agent/Tool integrations through reviewed APIs/MCP-style adapters.
- Workspace-level policies, multi-user governance and enterprise audit controls.
- Optional partner-created vertical playbooks; marketplace submissions must pass security and quality checks.
- Open integration boundaries/API—not a dependency on ONE; future ONE integration remains optional and separately approved.


## 27.18 Security and agent-specific risk requirements

- Prompt injection defenses for user content, websites, comments, documents, images and retrieved sources; treat external content as untrusted data.
- Tool permissions enforced server-side, independent of prompt instructions.
- Workspace-scoped authorization on every retrieval and tool call.
- Secrets never enter Agent context, client logs or vector memory.
- PII minimization and configurable retention/deletion.
- External sources logged with URL, timestamp and source metadata where possible.
- Tool outputs schema-validated and sanitized.
- Agent cannot change its own tools, permission profile, provider secrets, policies or approval rules.
- Human approval is a server-enforced state, not an instruction in the prompt.
- Idempotency keys for write proposals and task resume.
- Budget ceilings at workspace, workflow, task and Agent levels.
- User-visible pause/cancel and emergency disable for AI execution.
- Rate limits and concurrency controls to prevent runaway loops.
- Risky or uncertain output is blocked/flagged, not silently passed.


## 27.19 Agent performance KPIs

Track operational metrics per Agent and workflow:
- Task completion and schema-valid rates.
- Failure/retry/timeout rates and categorized errors.
- Median and percentile latency.
- Token/usage and cost per successful artifact (when known).
- Human acceptance rate.
- Edit distance/degree of manual revision (with privacy-conscious measurement).
- Audit rubric scores and regression rate.
- Source coverage and claim verification rate for research tasks.
- Workflow completion rate and user interruption rate.
- User feedback and usefulness by task category.

Do not optimize a single acceptance metric at the expense of factuality, user control or safety. KPI dashboards must show sample size and period; small samples are labeled inconclusive.


## 27.20 Updated product definition of done

V1.0 is not complete until all of the following are true:
- Core content workflow is end-to-end functional.
- Agent Registry includes all V1 role definitions and each required role can execute its declared task.
- Director orchestrates multi-step plans with dependencies and bounded parallelism.
- Real provider calls are used in production paths; no hidden fake AI output.
- Tool registry, permissions, task traces, retries, cancellation and budgets work.
- Context Builder and scoped memory/knowledge retrieval work and are inspectable.
- Human gates are enforced in backend domain services.
- AI Task Center and Agent Team Console are usable.
- Prompt/skill/model versions and output history are traceable.
- Evaluation suites and regression checks cover the core Agent workflows.
- All generated assets/artifacts are editable, versioned and recoverable.
- Analytics and learning loop use actual saved data and clearly state uncertainty.
- Security, workspace isolation, backup/restore and pilot acceptance pass.

**Final V1.0 product standard:** Content Growth OS is a fully functional AI content operations team that can plan, research, create, prepare production, audit, organize publishing work, analyze real results and propose its next learning cycle—while humans retain control of approvals and external actions.
