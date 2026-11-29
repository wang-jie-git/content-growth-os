# 交付证据 — Phase 4 选题引擎

记录时间：2026-11-29 · 模型 `agnes-3.0-flash` · 检索 Tavily

验收目标：批量生成选题 → 编辑 → 选中 → 转内容；重复被标注，评分理由可见。

## 1. 一次真实生成（工作流 C）

```
POST /projects/{id}/topics/generate-plan  {"count":6,"instruction":"偏版型与量体的具体细节，不要泛泛的穿搭建议"}
plan: awaiting_approval  → 人工批准 → succeeded（38.9s）
  research  succeeded   （Tavily，真实来源）
  topics    succeeded   （6 条选题落库）
```

产出样例：

| 分 | 标题 | 格式 |
|---|---|---|
| 100 | H型直筒裤 vs 微A字通勤裤：臀部余量 2cm 的视觉差异 | 短视频 |
| 96 | 裤长与裤脚收口联动：脚踝多留 2cm 避免坐下卷边 | 图文 |
| 93 | 腰合适但胯紧的版型死结：裙裤腰胯围度 3cm 差值拆解 | 短视频 |

钩子与前 3 个要点都是可直接开拍的具体内容，不是「教你穿出高级感」这类空话。

## 2. 这轮抓到的两个真问题

### 2.1 中文数字让去重失效

「梨形身材通勤裤的**三个**版型细节」与「…的**3个**版型细节」是人眼里的同一选题，
字符 3-gram 相似度只有 **0.64**，指纹也不同 —— 两条会被当成不同选题同时进池。

修复：`normalize_text` 先把中文数字归一成阿拉伯数字再比对。现在两者相似度 **1.0**，指纹相同，
第二条直接按重复丢弃。

### 2.2 字面去重看不见「模板化」

真实批次 6 条中有 **5 条**用「量尺/平铺特写 + 厘米数」开场：

```
同腰同臀平铺叠放：…余量差2cm      坐下动作平铺拉伸：…多留2cm
平铺量尺特写：腰围70cm…           平铺对折对比：…下移3cm
量尺实拍：腹围每超标准2cm…         量尺拉直特写：衣长…3cm
```

15 组两两相似度**全部 < 0.3**，去重判定「无重复」。但连续发布这样的账号，观众看到的就是
同一个模板在自动生成。

修复：新增钩子形态检测（`hook_template` → `measure_closeup+number_led`），
`diversity_report` 在单一形态占比 ≥ 60% 时报警。该批次实测判为 **83% 同一模板**，并在选题池顶部展示：

> ⚠ 钩子结构过于单一：83% 的选题都是「measure_closeup+number_led」型开场，
> 连续发布会让账号看起来像同一个模板在自动生成

提示词也加了对应约束：一批里至少 3 种不同开场方式。

## 3. 评分不是摆设

- 五维加权（钩子权重最高 1.2，可执行 0.8），0–100。
- 模型分 `scores` 与人工覆盖 `scores_override` **分开存**，按维度合并，界面标「已人工调整」。
- 滑杆改任一维度即重算总分；「恢复 AI 评分」一键回退。

## 4. 状态机与不可变性

```
idea → selected → converted
idea → rejected / archived
converted → （冻结，不可编辑）
```

`idea → converted` 直接返回 409 并列出允许的目标；已转内容的选题拒绝 PATCH（历史必须可追溯）。

## 5. 测试

```
$ uv run pytest → 67 passed（14s，不联网）
新增：
- test_similarity_catches_rewording（中文数字归一）
- test_partial_override_keeps_other_dimensions
- test_identical_hook_formula_is_flagged_even_when_texts_differ（本轮核心回归）
- test_batch_persist_drops_duplicates_and_flags_near_dupes
- test_workflow_c_generates_topics_after_approval
- test_topic_plan_requires_approved_strategy
- test_topic_isolation_and_similar_explanation
```

## 6. 已知限制

1. 选题转内容只改状态，内容实体在 Phase 5 创建。
2. 钩子形态是 3 类粗标签，语义级重复（换个说法讲同一件事）仍需人判断。
3. Trend Researcher / Competitor Analyst 仍是研究 Agent 的一部分，未拆成独立角色。
