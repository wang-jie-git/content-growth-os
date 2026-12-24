# LEPS × CGOS × NocoReach 集成决策记录（P0）

> 状态：P0 待人工确认；本文件仅记录决策建议与冲突裁决，不代表已实施。  
> 结论标记：`CONFIRMED` / `INFERRED` / `UNVERIFIED`

---

## D-01 分支与用户工作区保护

`CONFIRMED` CGOS 位于 `master` / `e39076011792e7ce79813723a14fa3b61cc180c8`，有 12 个用户未提交修改与 1 个未跟踪 `apps/api/cgos.db`；NocoReach 审计副本位于 `main` / `1b07d35695f10d708ab91de2623f334eadcc1d6d`，clean。

**建议**：P0 不创建/切换分支，不做 `git reset`/`git checkout`/`git add`/提交/部署。P1 获准后：
- 用户先自行处理 CGOS 未提交修改（提交或暂存补丁），再从锁定 HEAD 创建 `feature/leps-growth-integration`；
- NocoReach 从锁定 HEAD 创建 `feature/leps-integration-api`；
- 两个仓库独立提交，不揉成单仓。

**红线**：保留所有用户未提交修改；禁止整体回退、清理工作区。

## D-02 CGOS `nocoreach` Connector：不存在，需新增并默认关闭

`CONFIRMED` `apps/api/app/domains/connectors/registry.py` 的 `CONNECTORS` 仅注册 `web_search`、`weather`、`fx_rates`、`android_agent`、`smart_trade_workbench`，没有 `nocoreach`。

**裁决**：任务书 §6.2 的“优先复用现有 Connector `nocoreach`”按代码事实修正为“新增 `nocoreach` ConnectorSpec 并复用现有 Connector 框架”。新增规格建议：

```python
ConnectorSpec(
    "nocoreach",
    "NocoReach 增长引擎",
    kind="api",
    read_only=False,       # P4 将发起受控任务，但走审批白名单
    default_enabled=False, # 必须 Workspace admin 显式开启
    default_base_url=None, # 由 Workspace 独立配置
)
```

启停、base_url、密钥加密、Kill Switch、熔断全部复用 `config.py` + `policy.py`，禁止在 `Workspace.settings` 明文保存密钥。

## D-03 两个系统仍独立部署，LEPS 第一阶段为 CGOS 内集成模块

`CONFIRMED` 任务书 §1.1/§3.2/§14；CGOS 是模块化 FastAPI 单体，NocoReach 是 NocoBase 3 app。

**裁决**：不新建 LEPS Gateway 微服务；在 CGOS 内实现 `domains/growth_integrations/` + `integrations/nocoreach/`，NocoReach 只暴露受控 LEPS API。双方仅通过 HTTPS + scoped API key + 事件协议通信，禁止跨库直连。

## D-04 Opportunities 契约：导出稳定投影，不暴露 StrategyState 裸对象

`CONFIRMED` NocoReach 无 opportunities 表；机会是 `StrategyState` JSON 卡片，经 `rowsFor(state)` / `opportunityState(row,state)` 计算得到，`reviewAt` 与生命周期状态均为计算字段；证据通过 `signalIds` 引用 `batch.evidence.signals.items`。

**裁决**：
- NocoReach 新增 `server/nocoreach/leps/opportunities.ts`，把内部卡片投影为明确版本化的 `LepsOpportunity` DTO（含 `externalOpportunityId`、`projectId`、`title`、`summary`、`category`、`priority`、`confidence`、`evidenceRefs`、`externalStatus`、`lifecycleState`、`reviewAt`、`occurredAt`、`strategyRevision`、`projectionVersion`）。
- CGOS 只保存业务投影与映射，不复制 NocoReach 原始库表，不自行计算 `opportunityState` 作为权威状态。
- 证据缺失时 `evidenceIncomplete=true`，UI 明示，禁止 AI 补造来源。
- 对 `pending/task/archived` 与 `ignored/expired/replaced/cooled` 使用原始计算值加中文标签，不自造第二套生命周期。

## D-05 Runner 契约：禁止服务身份伪装人工 owner，P4 走人工衔接

`CONFIRMED` `server/nocoreach/execution/service.ts:451` 的 `queueAgentRun` 硬门槛 `if (!w.humanOwnerId) fail(..., 409)`；`strategy-service.ts` 的 `createDirectionTask` 仅 `u.kind !== 'service'` 时设置 `createdBy` 人工 owner。

**裁决**：
- P1 的 LEPS API 只开放只读项目、机会、任务状态与健康检查（R0）。
- P4 研究/执行任务创建采用白名单 playbook + 明确项目绑定 + 人工 owner/审批绑定；CGOS 服务身份可创建“请求/待人工绑定”记录或由真实登录用户经 NocoReach 原生身份完成绑定，绝不把服务身份写入 `humanOwnerId`/`createdBy` 冒充人工。
- R4/R5（修改外部网站、对外发布、不可逆操作）必须真实用户最终确认，且审批绑定参数哈希；参数变更即审批失效。

## D-06 API 命名适配：服从 NocoReach 规范，保留任务书业务语义

`CONFIRMED` NocoReach `defineApiRoutes()` 约定 camelCase 段、响应 `{ data }` / `{ data, meta }`、每路由 `auth.required()` + `describeRoute()` + `apiValidator()`；`/healthz` 是保留健康检查路径；CGOS 为 `/api/v1` + `{"error":{"code","message","details"}}`。

**裁决**：NocoReach 侧统一 `/api/leps/v1/...` + camelCase 路径段（如 `/api/leps/v1/healthz`、`/api/leps/v1/projects`、`/api/leps/v1/opportunities`），事件回调放在 CGOS 侧 `/api/v1/growth-integrations/...`。`GET /api/leps/v1/health` 改名为 `/api/leps/v1/healthz`，避免与框架保留路径冲突。详细 DTO 见 `LEPS-INTEGRATION-API-DRAFT.md`。

## D-07 文档滞后以代码为准

`CONFIRMED` 任务书 §12 的 `/growth*` 前端页面与 `apps/web/src/features/` 目录不存在；实际前端页面在 `apps/web/src/pages/`，路由与菜单集中在 `apps/web/src/app/router.tsx` 与 `layouts/AppShell.tsx`。

**裁决**：P2 起按实际目录新增 `apps/web/src/pages/growth/*`，在 `router.tsx` 注册路由、在 `AppShell.tsx` 的 `NAV_ITEMS` 增加中文菜单项；不修改不存在的 `features/`。

## D-08 风险分级与审批映射

`CONFIRMED` 任务书 §10；`INFERRED` 与现有机制映射如下：

| 等级 | 操作 | 落地机制 |
|---|---|---|
| R0 | 查询项目/机会/任务状态 | CGOS `require("viewer")`，NocoReach scoped key read + project membership |
| R1 | 生成研究报告、分析数据 | P4 playbook 白名单 + 审计 + NocoReach 人工 owner |
| R2 | 机会转 Topic | **用户明确接纳** + `create_topic(..., source=...)` + 幂等唯一约束 |
| R3 | 创建/修改内容版本 | CGOS 原生 `content` 状态机与审核流程 |
| R4 | 修改外部网站/资源 | 操作前预览 + 明确审批 + 参数哈希绑定 |
| R5 | 对外发布/不可逆操作 | 真实用户最终确认，禁止服务身份代批 |

## D-09 安全处置：只报告与建议，不擅自删文件或改历史

`CONFIRMED` `apps/api/.env.bak-20261217-141141-pre-connector-key` 被 Git 跟踪（提交 `fe6cffc`），含真实形态开发凭据键名（`DATABASE_URL`、`JWT_SECRET`、`LLM_API_KEY`、`TAVILY_API_KEY` 等）；`.gitignore` 仅覆盖 `.env`、`.env.local`，不覆盖 `.env.bak-*`。详见 `LEPS-INTEGRATION-SECURITY-CHECKLIST.md`。

**建议**：管理员轮换相关开发凭据、从 Git 跟踪移除备份文件、检查历史暴露范围并决定是否做历史清理；本轮不执行删除或改写历史。

---

## 待人工确认的开放决策

| 编号 | 问题 | 影响 |
|---|---|---|
| Q-01 | CGOS 12 个未提交修改如何移交并创建 integration 分支 | 决定 P1 开工方式 |
| Q-02 | NocoReach 实际部署版本与地址是否等于 `beta.97` 参考副本 | 决定 API 兼容性审计范围 |
| Q-03 | scoped API key 的归属、权限分组、轮换周期与撤销流程 | 决定 P1 身份与密钥实现 |
| Q-04 | P4 人工 owner/审批与 CGOS 用户的绑定方式 | 决定 P4 Runner 链路 |
| Q-05 | `.env.bak` 凭据是否在其他环境复用、是否轮换/清理历史 | 决定安全处置等级 |
