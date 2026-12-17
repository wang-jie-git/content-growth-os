# 任务：L12-1 外部事实变更事件模型（ADR-0042 红线 12）

## 目标
品牌 DNA 改版后，引用旧 DNA 的策略/内容被显式标记 `needs_recheck`，审批与发布两处硬拦。

## 关键发现（动工前实测）
- `project_strategies` / `contents` **无 provenance 字段**，不知道各自基于哪一版 DNA 生成 → 级联无法判定对象
- `brand_dna_version` 只在 `ProjectDetailOut` 读时计算，不落库
- Alembic head：`079adf50cdc8`

结论：provenance 是级联的前置条件，纳入 L12-1 范围（否则任务不可完成）。

## 规划步骤
1. ✅ 迁移 `b3e1a7f92c04`：`external_change_events` + `stale_marks` 两张表；`project_strategies.source_dna_version`、`contents.source_dna_version` 两列（已应用到开发库，当前 head = b3e1a7f92c04）
2. ✅ 模型：`app/domains/staleness/models.py`
3. ✅ 服务：`record_change` / `cascade_brand_profile_change` / `list_marks` / `open_marks_for` / `assert_not_stale` / `clear_mark`
4. ✅ 挂钩：`brand_service.approve_profile` 在版本真正变化时触发级联（重批同一版不触发）
5. ✅ 写 provenance：`projects.service.create_strategy` 与 `content.service.create_from_topic`
6. ✅ API：`GET /workspaces/{ws}/stale-marks`、`POST /stale-marks/{id}/clear`（basis 必填，无批量清除端点）
7. ✅ 测试：`app/tests/test_redline12_staleness.py` 6 项；全量 492 通过

## L12-3 硬拦（已完成 2026-12-17）
| 门禁 | 位置 | 行为 |
|---|---|---|
| 策略批准 | `projects.service.approve_strategy` | 有未清除标记 → `409` + `details.stale_marks` |
| 内容批准 / 排期 | `content.service.change_status`（`approved` / `scheduled`） | 同上；该检查排在审核记录检查**之前** |
| 发布就绪 | `publishing.service.readiness` | 新增 `key=stale` 阻塞项，`ready=false`，回传 `stale_marks` |
| 发布结果登记 | `publishing.service.record_publish` | **不拦**：记录已发生的事实，拦它只会导致不记录 |

测试：`app/tests/test_redline12_gates.py` 4 项；全量 496 通过。

## L12-5 前端（已完成 2026-12-17）
- `src/lib/staleness.ts`：工作区级一次拉取 + 按对象索引；清除后失效重取；从 409 body 提取标记
- `src/components/StaleNotice.tsx`：`StaleBadge`（列表用）+ `StaleNotice`（详情用，含依据输入框，空依据前端不提交）
- 接线：内容列表、内容日历、内容详情
- 实测：真实浏览器登录 QA 账号 → 列表出现「待核对」→ 详情出现变更摘要与原因 → 填写依据解除 → `stale-marks` 未清除 0 条、`cleared` 1 条且 basis 已持久化
- 前端测试 82 项通过（新增 `staleness.test.ts` 4 项）

## 已无剩余待办（P0 红线段 5/5 完成）

## 行为契约（实现并已验证）
| 场景 | 行为 |
|---|---|
| 品牌 DNA v1→v2 | 生成 1 条事件，标记所有 `source_dna_version < 2` 与 `IS NULL` 的策略/内容 |
| 同一版本重复批准 | 不触发级联（无实际变化） |
| v2→v3 且旧标记未清除 | 不重复打标（一个对象一条未清标记，指向最初的变更） |
| 清除后再次改版 | 重新打标（门禁重新武装） |
| 清除标记 | `basis` 必填；`status=cleared` 保留记录，不物理删除 |
| 跨工作区 | 完全隔离 |
| 来源版本未记录 | 标记并注明「版本未记录，需人工确认」，不猜测版本 |
