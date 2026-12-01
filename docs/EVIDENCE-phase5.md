# 交付证据 — Phase 5 内容工作室

记录时间：2026-11-29 · 模型 `agnes-3.0-flash` · 蓝图 §7.10 / §7.11

验收目标：选题产出可拍摄的脚本包（结构化脚本、版本历史、人工验收）。

## 1. 真实生成（工作流 D）

```
POST /contents/{id}/generate-script → plan awaiting_approval
人工批准 → succeeded（14.1s，单步）
版本 v2 · source=ai · readiness.ready = true
```

产出摘要：

```
TITLE: H型直筒裤vs微A字通勤裤：臀部余量2cm的视觉差异
HOOK : 臀围多两公分，裤子松得像麻袋？
4 段共 30s，每段都有 口播 / 画面 / 字幕
CTA  : 私信「量体」预约到店，免费获取你的三条关键数据
标签 : 梨形身材 / 通勤穿搭 / 杭州探店 / 版型改造 / 量体
```

画面说明全部是「平铺 + 软尺 + 手部特写」，符合品牌「不出镜」约束 —— 这是约束真的进了 prompt。

## 2. 本轮修掉的三个问题

### 2.1 版本 diff 永远是空的

`GET /versions/{id}/diff` 拿「当前版本」和被查版本比较。查最新版时是**自己跟自己比**，永远返回 `[]`。

修复：改为与**上一版**比较。语义变成「这一版相对上一版的改动」，这才是人要看的东西。

### 2.2 模型输出机器占位符

Agnes 对描述性字符串字段返回 `__beat_0`、`__beat_1`，直接显示在界面上给人看。

修复：按位置归一为「钩子/展开/证明/方法/行动」，并对已存版本做了一次数据纠正（`versions fixed: 1`）。

### 2.3 分段脚本在 diff 里显示成原始 JSON

人读不了。改为按脚本格式逐段渲染（序号 / 段落作用 / 时长 / 口播 / 画面）。

## 3. 两个防止「看起来完成了」的机制

### 占位符

模型不知道的事实必须写成 `⟦待补：具体要补什么⟧`。就绪检查会把它们全列出来：

```
⚠ 仍有 2 处待补事实：⟦待补：实际售价⟧、⟦待补：门店地址⟧
```

一份没填完的脚本，看起来就是没填完。

### 断言核对

脚本里出现「数据显示 / 平台规则 / 据统计 / 业内普遍认为」等表述，但本次没有可用来源时，
自动写进备注待核。不给空口断言留退路。

## 4. 版本与状态机

```
选题 selected → 转为内容 → 生成 v1 种子版本（带标题与钩子，避免空白页）
编辑 → 新建 v2/v3…（旧版本不可变）
改已批准内容 → 状态退回 draft，重新走审核
缺分段/缺画面/缺时长 → ready 与 review 直接 409，列出 blockers
已发布/已归档 → 禁止再生成版本
```

## 5. 测试

```
$ uv run pytest → 79 passed（19s，不联网）
- test_normalize_produces_exactly_the_blueprint_fields（11 字段契约）
- test_placeholders_are_detected_and_reported
- test_claim_without_source_is_flagged
- test_machine_generated_beat_is_replaced_by_readable_label
- test_versions_are_append_only_and_reset_review
- test_incomplete_script_cannot_move_to_review
- test_illegal_transition_and_published_is_frozen
- test_workflow_d_writes_a_new_version
- test_content_isolation
```

## 6. 已知限制

1. 还没有分镜/拍摄清单（`production_plans`），属 Phase 6。
2. 多平台改写（同一母题生成小红书/公众号版本）尚未做。
3. 占位符检测依赖 `⟦⟧` 标记，模型若用别的方式表达"不确定"则检测不到。
4. 记忆中的 `45s → 30s` 纠正说明：早期版本有人为数据修正，历史 diff 会忠实反映那次修正。

## 7. 补充交付：局部 AI 优化 / 变体 / 版本恢复（2026-12-01）

对齐蓝图 §6.6 / §8 的内容编辑器能力。共同规则：AI 输出先是提案，不直接改正文。

```
POST /contents/{id}/ai-action        → 201 PlanDetail（awaiting_approval）→ 人工批准后模型运行
POST /contents/{id}/generate-variants → 201 PlanDetail（awaiting_approval）→ 输出 2–4 个变体
POST /contents/{id}/versions/{vid}/restore → 201 新版本（source=restore）
```

- 动作白名单：`strengthen_hook` `shorten` `rewrite_cta` `add_evidence_placeholder` `change_tone` `rewrite_section`。
- 局部改写只接收「分段序号」，prompt 明确范围为脚本第 N 段；不假装支持任意选中文本。
  分段越界 `422`；无当前版本 `409`。
- `script_action` 批准后生成 `source=ai` 的新版本，摘要写明动作；旧版本不改写。
- 变体只存在任务/计划结果中，不覆盖当前脚本；人在界面点「采用为新版本」才走
  `POST …/versions` 落库。
- 恢复为 append-only：基于旧快照创建 `source=restore` 的新版本，历史版本保持不可变。
- 工作流从 objective 解析 `内容ID`，多内容项目下不会落到「项目最新内容」。

前端：`ContentDetailPage` 增加 AI 动作区、变体展示与显式采用、版本恢复（二次确认）；
批准前不调用模型，批准后轮询计划显示 running / succeeded / failed / skipped。

验证：

```
$ .venv/bin/python -m pytest app/tests/test_phase5_content.py --no-header -o addopts='' -q
18 passed
$ .venv/bin/python -m pytest app/tests/test_mock_fixture_selection.py --no-header -o addopts='' -q
1 passed
- test_ai_action_targets_requested_content_and_creates_new_version（批准前不改正文；旧内容不被多内容项目中的新内容顶替）
- test_ai_action_requires_a_section_inside_the_current_script（缺失/越界 422）
- test_ai_action_without_a_version_is_409
- test_generate_variants_does_not_overwrite_script
- test_restore_version_creates_new_version_without_overwriting_history
- test_prompt_wording_does_not_choose_the_fixture（mock fixture 按输出 schema 选择）
```

已知限制：`rewrite_section` 的范围是整段，而非编辑器内任意选中文字；变体数量固定 2–4。
