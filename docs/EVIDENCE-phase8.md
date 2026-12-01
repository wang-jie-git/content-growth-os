# 交付证据 — Phase 8 指标与增长复盘

记录时间：2026-11-29 · 模型 `agnes-3.0-flash` · 数据源：真实抖音创作者中心导出

验收：分析使用真实记录的数据；输出区分事实/假设/建议；下一步实验被保存。

## 1. 用真实导出跑通

```
输入：数据表现_短视频全量指标.xlsx（7 天）+ 数据表现_粉丝全量指标.xlsx（7 天）
导入：preview → 人工确认 → commit（7 + 7 条）

sufficiency: insufficient｜总播放 15 次，样本太小：只能描述事实，不能做趋势或归因
anomaly: 2 天有完播率但播放量为 0（2026-11-23）：平台口径问题，勿当作真实完播
anomaly: 2026-11-28 点赞为负数（-1）：说明有人取消点赞，保留原值不修正
```

## 2. 为什么导入要分两步

实测截图识别：把图压缩、缩小、加模糊后，模型把 `12,486` 读成 `12.486`——**两次降质，两次犯同一个错误**。

一个数量级错误写进库里，看起来和数据完全一样正常。所以：

```
上传 → 解析预览（不落库）→ 显示异常与充分性 → 人工确认 → 才写库
```

`/metrics/import-preview` 明确返回 `requires_confirmation: true`，测试断言此时库里仍是 0 条。

## 3. 数据充分性决定「能说什么」

| 总播放 | 等级 | 允许 |
|---|---|---|
| 0 | none | 什么都不能说 |
| < 100 | insufficient | 只能描述事实，不能做趋势或归因 |
| < 1000 | weak | 可做方向性观察 |
| ≥ 1000 | ok | 可对比与归因 |

判据是**播放量**而不是行数：7 天 7 行数据看起来不少，但 15 次播放什么都证明不了。
这个等级会注入模型上下文，模型无法「自己发现」一个趋势。

## 4. 真实复盘产出

```
TITLE: 通勤版型号 · 内容增长复盘（2026-11-22 至 2026-11-28）
confidence: low | metrics: 7 条

FACTS:
  · 近 7 天总播放量为 15 次

HYPOTHESES:
  · 播放量集中在 2026-11-26（9 次），其余 6 天共 6 次，可能受单日外部推送影响
    test: 累积 3 周（6 条内容）后观察分布是否仍集中于单日

RECOMMENDATIONS:
  · 暂停基于当前 7 天数据的策略调整，按既定节奏发布，确保数据回传正常
    evidence: [数据充分性 insufficient，总播放仅 15 次，明确不可做趋势或归因]
  · 核查 likes 负值及 0 播放仍产生观看时长的统计逻辑
    evidence: [总点赞数 -1, 11-27 播放 0 但观看 7.0 秒, 11-23 播放 0 但观看 284.0 秒]
```

模型自己没有编造趋势，还主动指出了数据本身的矛盾。

## 5. 三个真问题

### 5.1 提示词里的符号让 provider 返回空

`✗` / `✓` 出现在 prompt 里时，Agnes 返回**空字符串**，任务报 `OUTPUT_NOT_JSON`。
最小化复现确认：同一提示词去掉符号即可正常返回。已改纯文本，并加测试禁止 prompt 出现装饰性符号。

### 5.2 事实句丢了指标名

模型输出「7天内累计为15」——数字在，指标没了，无法核对。现在提示词要求把指标写进句子，
并有确定性检查：事实句里找不到指标名就记入 warnings。

### 5.3 日期被解析进 values

映射表把「日期」当成普通列写入 `values`，导致 `rows[i].metric_date` 是 `None`，
日期全部丢失。现已单独处理。

## 6. 测试

```
$ uv run pytest → 117 passed（27s，不联网）
- test_thousands_separator_is_not_a_decimal（12,486 必须解析为 12486）
- test_missing_markers_are_null_not_zero
- test_anomalies_capture_the_real_data_quirks
- test_sufficiency_refuses_to_conclude_from_15_views
- test_import_preview_writes_nothing
- test_commit_then_reimport_replaces_same_day
- test_growth_review_needs_metrics_first
- test_prompts_avoid_glyphs_that_break_the_provider
```

## 7. 已知限制

1. 分析 UI 未做（接口已就绪）。
2. 截图 OCR 未接入：实测会误读数量级，需要「识别 → 人工确认」的界面配合，属下一步。
3. Diagnostician / Experiment Planner / Knowledge Curator 未实现——蓝图 §7 没有为它们定义表结构，
   需要先定数据模型（可能要走 ADR）。


## 6. 手工单条指标、概览筛选与洞察修订（2026-12-01）

补上 §6.10 的两个实际缺口，同时保持「账号级导出 ≠ 单条内容」的边界：

- `POST /metrics/manual`：必须关联本工作区发布记录；平台必须与发布记录一致；同内容+日期+平台覆盖旧手工值，遗漏字段置空（测试断言第二次录入 `likes` 变为 `null`）。账号级导出仍走两步入库。
- `GET /analytics/overview`：按项目/平台/日期过滤真实记录，返回 `published_contents` 与每条内容的最近单条指标；无数据返回空，不生成假趋势。
- `PATCH /insights/{id}`：只允许改标题、事实、假设、建议与置信度，状态仍走单独接口；写 `insight.edited` 审计。
- 前端：日期/平台/项目筛选、已发布内容列表、单条指标表单（四态）、洞察内联编辑；导入平台不再硬编码抖音。

测试：`apps/api/app/tests/test_phase8_insights.py` 由 18 条增至 **22 passed**，覆盖覆盖语义、平台/项目/跨工作区隔离、空白与越界指标、概览日期过滤、洞察字段白名单。
