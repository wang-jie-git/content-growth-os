# 交付证据 — Phase 10 工作台

## 1. 对齐范围

蓝图 §6.1 要求的工作台摘要：活跃品牌/项目、本周计划与完成、内容管线、“下一步动作”、一条可追溯的 AI 洞察、近期内容及最近指标；并强调“必须可执行，不做没有决策价值的装饰图”。

本次新增 `GET /api/v1/workspaces/{id}/dashboard`，前端工作台改为以业务摘要为主，运行时自检降为侧栏的辅助卡片。

## 2. 数据口径

- 所有查询按当前工作区过滤；跨工作区测试断言另一工作区读取为空。
- 本周按工作区时区计算周一 00:00 至下周一 00:00，转换为 UTC 后比较。
- `active_projects` 包括 `planning`、`active`、`paused`，与内容项目状态机一致。
- `pipeline` 只统计没有发布记录的未归档内容，避免已发布内容继续算作“待生产”。
- `post_review` 只统计已有发布记录的内容，并按 `published` / `analyzed` 分别计数。
- `next_actions` 全部指向真实内容：逾期发布、待审核、制作中、本周待发布。
- `recent_contents[].latest_metric_views` 只使用关联了 `publishing_record` 的单条指标；账号级导入（无发布记录）明确返回 `null`，不冒充单条内容数据。
- `insight` 只取最新的 `new` 洞察；没有待处理洞察时返回 `null`，前端不编造建议。

## 3. 测试

```
cd apps/api
.venv/bin/python -m pytest app/tests/test_phase10_dashboard.py --no-header -o addopts='' -q
```

覆盖空工作区、审核/制作动作、单条指标与账号级指标区分、逾期发布时间、跨工作区隔离；全部通过。

## 4. 设置页与配置占位

设置页原先把已上线的资产上传、数据导入与运维备份写成“尚未交付”，与实际能力相反。现在拆为“已可使用”和“已知限制”；不再承诺 UI 上没有的管理功能。

同时补充两条后端约束：

- `storage_backend` 只实现 `local`。配置为 `s3` 时应用启动立刻失败并指出原因，避免“配置成功、实际仍写本地磁盘”的静默偏差；有契约测试锁定。
- `rate_limit_auth_per_minute` / `rate_limit_ai_per_minute` 仅为声明，API 没有限流中间件，设置页明确提示应在网关层配置，不把它们描述成已生效的保护。

## 5. 前端

`apps/web/src/pages/dashboard/DashboardPage.tsx`：加载骨架、错误重试、空态、成功态四态齐备；KPI、动作列表、最近内容、活跃项目、AI 洞察、内容管线同屏；AI 任务仅作为运行时提醒和辅助自检，不再是工作台主体。
