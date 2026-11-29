# 交付证据 — Phase 2 品牌中心

记录时间：2026-11-29（Asia/Shanghai） · 真实模型：`agnes-3.0-flash`

## 1. 数据与迁移

```
$ uv run alembic upgrade head
Running upgrade 8256993c90e3 -> f49807b56a1c, phase2 brand center

$ docker exec cgos-db psql -U cgos -d cgos -c "\dt" | grep brand
 public | brand_interviews | brand_profiles | brands
```

`brand_profiles` 带 `unique(brand_id, version)`，`brands` 带 `unique(workspace_id, name)`。

## 2. 工作流 A 的真实端到端回放（API 复现）

1. 建品牌「远山如」→ 行业「服装零售」。
2. 完成 8/8 访谈（含「试了十件没一件合适」「经营 6 年，回头客约六成」「不出镜」）。
3. 触发 `POST /brands/{id}/generate-dna`。

**第一次运行就暴露了缺陷**：任务 `succeeded`，但落库的 DNA 只填了 4/14 分区，
`audience`、`brand_voice`、`pain_points`、`constraints`、`goals` 全是空 —— 而这些都是访谈里已给出的。

排查原始输出：

```json
{ "brand_name": "远山如", "positioning": "...", "products_services": [...],
  "summary": "...", "value_proposition": "...", "warnings": [...] }
```

模型**没有输出**这些字段。根因：`json_schema` 非严格模式下，带默认值的字段不在 `required` 里，
Agnes 服务端把它们填成 `null`，pydantic 又把 `null` 当成「未提供」套用了空默认值。
于是系统产出了一份**看起来算出来了、其实空着**的 Brand DNA。

## 3. 修复

- `to_json_schema()` 改为：所有属性加入 `required`，类型放宽为 `["x","null"]`，去掉 `default`。
- 校验前新增 `normalize_nulls()`：`null` → 该字段声明类型的空值（`""` / `[]` / `{}`）。
- 回归测试 `test_schema_strictness.py`：断言严格 schema、断言 null 归一、断言完整度计算会正确报缺失。

修复后同一品牌、同一份访谈重新生成：

```
task=succeeded | 9326 ms | tokens: 1160 + 1050
completeness: 13/14 | ready: True | missing: []
audience: "38-50 岁职场女性，久坐偏梨形，身高 158-168，常抱怨试了十件没一件合适。"
brand_voice: ["用短句，一句话讲清一件事。", "语气亲切，像朋友聊天，不端着。", … "不出现店主或员工出镜画面。"]
pain_points: ["试了十件没一件合适。"]
constraints: ["不承诺瘦身效果。", "不安排出镜内容。"]
proof_points: ["经营 6 年", "回头客约六成（需核实统计口径）", …]
unknowns: ["回头客 60% 的统计口径与时间范围。", "当前客单价基线。", …]
```

注意两点质量信号：把口头数据标注为「需核实统计口径」，把空白处写进 `unknowns` 而不是编造。

## 4. 版本与审批不变量（测试覆盖）

| 不变量 | 验证方式 |
|---|---|
| AI 产出不可以自动成为正式版 | `test_ai_dna_generation_creates_draft_only`：生成后 `current_profile` 仍为 `null` |
| 同一时刻只有一个正式版 | 批准 v2 后，v1 状态变 `superseded`，`approved` 数量恰为 1 |
| 已批准版本只读 | PATCH 已批准版本返回 409 |
| 恢复 = 新建版本 | 恢复 v1 得到 v3（draft, `restored_from_id=v1`），v1 原样保留 |
| 审批门 | 核心段落缺失时批准返回 409 并列出缺失项；带理由可强制批准，理由进入 meta 与审计 |
| 访谈可跳过 | 提交空答案等于清除该题，不计入已答 |
| 品牌租户隔离 | 跨工作区访问品牌返回 404；列表为 0 |
| 品牌分区进上下文 | 任务 run 的 `context_snapshot.sections` 中 `brand` 状态为 `loaded` |

```
$ uv run pytest
27 passed
$ uv run ruff check app   → All checks passed
$ pnpm exec tsc -b        → 通过
$ pnpm exec oxlint src    → 0 errors
```

## 5. 浏览器 E2E

注册 → 品牌中心空态 → 新建品牌 → 品牌详情 → 访谈 8 题 → 生成 DNA 草稿（真实模型）→ 编辑区渲染 14 个分区 →
批准（含确认）→ 头部显示「正式版本 v1 · 批准时间」→ AI 上下文页显示真实 prompt 载荷与 diff。浏览器控制台 0 error。

## 6. 已知限制

1. 可执行 Agent 仍为 2 个；Phase 3 起按需增加。
2. `identity` 字典目前只读展示已有键，暂不支持在 UI 中新增键。
3. diff 页只在存在草稿时展示；无草稿时显示「无差异」。
4. 审批人角色限制为 `admin`+；工作区目前只有 owner 单用户，多成员场景未在真实数据上演练。
