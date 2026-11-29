# 交付证据 — Phase 6 生产与拍摄方案

记录时间：2026-11-29 · 模型 `agnes-3.0-flash` · 蓝图 §7.12 / §7.13 / §6

验收：已批准脚本 → 可执行的拍摄方案 + 可勾选清单。

## 1. 真实生成

```
POST /contents/{id}/generate-production-plan → 人工批准 → succeeded
plan v3 · 4 个镜头 · 合计 35s（脚本 35s，完全一致）
场地：量体台 / 改衣台 / 店内收银台
道具：通勤版裤子 / 软尺 / 改衣用剪刀与针线 / 写有地址的实体卡片
```

镜头 4「平铺成品裤子与地址卡片」的口播自动带上了占位符：

> 在⟦待补：门店具体地址⟧，我们等你到店体验。

**脚本阶段留下的待补事实，一路传到了拍摄方案里**，没有被悄悄丢掉。

## 2. 抓到的四个问题

### 2.1 方案拿不到脚本

第一次生成，模型老老实实回：

> shot_list 为空，因脚本缺失无法规划镜头。
> estimated_duration 为 0，因脚本缺失无法估算时长。

它是对的 —— `production_director` 的 context 里根本没有脚本。补上 `content_script` 分区后正常。
**模型这次没有编造，是因为提示词里写了「不要编造镜头」**，这条约束起了作用。

### 2.2 空方案被当成成功

0 个镜头的方案会落库并标记 succeeded。现在直接失败并说明原因。

### 2.3 模型自造字段结构

Agnes 在 `shot` 字段里塞了一个 JSON 对象：

```json
{"shot_type": "中景", "camera_movement": "推近", "subject": "量体台上的裤装与软尺",
 "location": "店内量体台", "note": "开场建立专业量体概念"}
```

`shot_type`、`camera_movement`、`note` 蓝图里都没有。现在拍平成可读文本，只保留蓝图 6 个字段。

### 2.4 方案自报时长与镜头矛盾

声称 55s，镜头合计只有 15s。现在**以镜头清单为准**校正，并给出警告：

> ⚠ 拍摄方案自报 55s，镜头合计 15s，已按镜头清单校正
> ⚠ 镜头合计仅 15s，脚本要求 35s：镜头偏少，可能漏拍

一个写着「55 秒」实际只有 15 秒的方案，在拍摄当天比没有更糟。

## 3. 确定性的两道闸门

| 闸门 | 作用 |
|---|---|
| 完整性 | 缺拍摄方式 / 镜头<2 / 无画面 / 无场地 → 不允许标为「待拍」 |
| 品牌边界 | 方案出现「出镜」但品牌写着「不出镜」→ 直接报错 |

## 4. 测试

```
$ uv run pytest → 90 passed（21s，不联网）
- test_normalize_keeps_only_blueprint_fields
- test_completeness_blocks_empty_plan
- test_completeness_warns_on_duration_drift
- test_constraint_conflict_is_surfaced_not_hidden
- test_invented_shot_json_is_flattened
- test_self_contradictory_duration_is_corrected
- test_incomplete_plan_cannot_be_marked_ready
- test_workflow_e_generates_plan_from_script
```

## 5. 已知限制

1. 批量拍摄场次编组（多条内容拼一次拍摄）未做。
2. 清单暂不支持打印/导出。
3. 镜头时长校正只在明显矛盾时触发（差值 > 10s 或 > 40%）。
