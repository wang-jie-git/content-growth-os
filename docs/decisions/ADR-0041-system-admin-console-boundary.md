# ADR-0041：系统管理台边界与版本定位（蓝图外新增）

- 状态：Accepted
- 日期：2026-12-02
- 影响范围：产品导航、系统管理、用户与工作区管理、AI 配置入口、文档口径
- 相关文档：`docs/decisions/ADR-0008-agent-native-v1.1-scope.md`、`docs/decisions/ADR-0024-workspace-member-management.md`、`docs/decisions/ADR-0018-workspace-model-routing.md`、`docs/architecture/system-overview.md`、`docs/USER-GUIDE.md`

## 背景

蓝图 V1.0 定义了 9 个主导航页面：工作台、品牌中心、内容项目、内容创作、内容日历、资产中心、增长分析、AI 内容团队、设置。它没有定义独立的 `/admin` 系统管理后台，也没有定义“系统管理员”账号或全局后台密码。

蓝图里的管理含义集中在两处：

- `/settings`：个人资料、工作区、模型 / provider 设置、存储、数据导出、安全；
- `/ai-team`：§27.7 的 AI Task Center / Agent Control Console，§27.15 的 AI Command Center、Agent Team、Skills Library、Knowledge & Memory、AI Settings、Evaluation Center。

权限模型是工作区级 RBAC：`owner / admin / editor / viewer`。这里的 `admin` 是“某个工作区管理员”，不是全局系统管理员。

运行中还存在 NocoBase 服务（`18000` / `18001`）及其独立数据库。它是单独的进销存/服装业务后台，不属于内容增长系统 CGOS。把 NocoBase 当成 CGOS 后台会造成账号、权限和数据边界混淆。

因此，在新增任何 `/admin` 系统管理台之前，需要先把“蓝图内已定义能力”和“蓝图外新增能力”的边界写清楚。

## 决策

1. **CGOS 当前不设独立系统管理后台。** V1.0/V1.1 的管理入口仍按蓝图分布：
   - 工作区设置、账号密码、成员与权限、审计日志、数据导出：`/settings`；
   - AI 任务、Agent、Skills、评测、知识/记忆、反馈、用量、AI Settings：`/ai-team`；
   - 部署级 provider key、base URL、SMTP 等：仅服务端环境变量，不进入前端 UI。

2. **`admin` 只表示工作区角色。** 系统不引入“全局系统管理员密码”，也不把 `admin@nocobase.com` 或 NocoBase 的任何账号视作 CGOS 管理员。NocoBase 与 CGOS 是独立系统，账号、数据库和工作区边界互不通用。

3. **如果用户需要独立系统管理台，必须作为蓝图外 V1.2+ 新增能力，先走 ADR。** 其最小范围可定为：
   - 全局用户列表：邮箱、显示名、账号状态、创建时间、最后登录时间；
   - 工作区列表：名称、slug、成员数、创建时间；
   - 工作区成员总览：跨工作区查看成员与角色，不直接写业务数据；
   - 模型/provider 只读视图：只展示部署级 provider 类型、模型名、masked base URL 与密钥是否存在，不回显密钥；
   - 全系统审计聚合：只读，保留原工作区上下文；
   - 系统状态：数据库、Redis、provider 连通性与版本信息。

4. **V1.2+ 系统管理台不得复制或替代现有控制面。** 它不得：
   - 在工作区外直接改写品牌、项目、内容、发布、指标、知识库等业务数据；
   - 绕过工作区 RBAC 和审批门禁；
   - 在未写审计的情况下修改用户或工作区状态；
   - 暴露 provider key、SMTP 密码、API key、重置令牌等秘密；
   - 将 NocoBase 的角色、用户或权限模型映射到 CGOS。

5. **系统管理台若未来实现，需要独立权限模型。** 至少包含：
   - 独立角色 `system_admin`，不能由工作区 `owner/admin` 自动推导；
   - 单独授权与审计；
   - 默认关闭；
   - 所有读写接口与页面位于 `/api/v1/admin/*` 与 `/admin`；
   - 全局操作写不可变审计事件，包含操作者、目标对象、前后值和原因。

6. **当前产品文档必须明确三套概念的区别：**
   - `3081`：CGOS 业务前端与现有控制面；
   - `18000/18001`：NocoBase 业务后台，与 CGOS 无关；
   - 未来 `/admin`：CGOS 系统管理台，尚未实现。

## 明确不做

- 不在本 ADR 中实现 `/admin` 页面或 API；
- 不新增 `system_admin` 角色、表、迁移或全局密码；
- 不把 NocoBase 用户表、角色表或 `rolesUsers` 关系导入 CGOS；
- 不把 `/settings` 的团队与权限改名为“系统后台”；
- 不把 `/ai-team` 的 AI Settings 改名为“后台模型管理”；
- 不声称蓝图已经要求独立系统管理后台。

## 后果

- 蓝图口径保持一致：V1.0/V1.1 没有独立管理后台，管理能力在工作区设置与 AI 控制台中完成。
- 用户若确实需要全局用户/工作区/provider 统一管理，可基于本 ADR 作为 V1.2+ 新范围推进，而不会与 NocoBase 后台混淆。
- 任何未来 `/admin` 实现都必须先补齐系统管理员授权、审计与秘密保护，不能先做 UI 后补权限。
