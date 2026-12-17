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

## 明确未做（属于 L12-3 / L12-5）
- 审批与发布路径的硬拦未接线：`assert_not_stale()` 已提供，但 `content` 审批、`publishing` 就绪检查尚未调用它 → 当前标记是**提示性**，不是门禁
- 前端 stale 徽标与核对入口未做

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
