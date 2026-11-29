# AI 质量评测报告 — Phase 9 P9-1

时间：2026-11-29 · 模型 `agnes-3.0-flash` · 执行：`uv run pytest app/tests/test_phase9_ai_quality.py`

## 方法

评测集不是凭空设计的，**每一条都来自本仓库实际发生过的失败**。
清单在 `apps/api/app/tests/eval/cases.py`，每条记录：现象 → 根因 → 防护位置。

评测的是**坏输出能不能进入数据库**，不是模型好不好。
（后者需要真实调用、花钱、且结果不稳定，不适合放进 CI。）

## 10 个已观测缺陷及防护状态

| # | 缺陷 | 严重度 | 防护位置 | 状态 |
|---|---|---|---|---|
| 1 | 脚本段落名输出成 `__beat_0` | High | `content/script.py: normalize` | ✅ |
| 2 | 分镜 `shot` 字段塞进整个 JSON | High | `production/plan.py: _flatten_shot` | ✅ |
| 3 | 自报时长与镜头合计不符（55s vs 15s） | Medium | `production/plan.py: _align_duration` | ✅ |
| 4 | 引用未检索到的来源 | **Critical** | `projects/service.py: validate_citations` | ✅ |
| 5 | 事实句丢失指标名（「7天内累计为15」） | High | `runner.py: _check_growth_review` | ✅ |
| 6 | 模型自行改写 `insight_type` | **Critical** | 分类字段移出模型 schema | ✅ |
| 7 | 要求 1 条选题写出 2 条 | **Critical** | `topics/service.py: persist_batch` | ✅ |
| 8 | 提示词装饰符号导致空输出 | **Critical** | prompt 纯文本 + 测试禁止符号 | ✅ |
| 9 | 数据不足仍下结论（15 次播放） | High | `insights/metrics.py: sufficiency` | ✅ |
| 10 | 产出违反品牌 DNA 禁区 | High | `orchestration/sections.py` 注入 DNA | ✅ |

## 本轮新发现

### 拍摄方案时长解析会崩溃（High）
`_align_duration` 对原始草稿做 `int(s.get("duration"))`，**没有防护**。
模型返回 `"5s"` 或 `"3 秒"` 时抛 `ValueError`，整个方案生成失败。

`normalize()` 里对同字段有 try/except，但 `_align_duration` 在归一化之前运行，绕过了它。

**修复**：抽取 `_secs()` 做防御性转换，数字和带单位字符串都能解析。
`schema` 里 `duration` 是 `int`，但校验发生在归一化之后，所以这条路径确实可达。

## 关于「跨模型稳定性」

**未做，且我认为现在做没有意义。**

原因：
1. 当前只接入了 Agnes 一个真实 provider，没有第二个模型可比。
2. 跨模型对比需要真实调用，单次成本与稳定性都不适合 CI。
3. 真正影响质量的是**防护是否生效**（本报告 10 条），不是换模型后差异如何。

如果 V1.0 后要接第二个模型，建议单独跑一次性评测，而不是放进日常门禁。

## 关于「重试是否重复创建」

已在 Phase 9 早前修复并验证：
- `agent_tasks` 有 `(workspace_id, idempotency_key)` 部分唯一索引
- 创建前加 `pg_advisory_xact_lock`
- 实测并发批准 → 1 个任务、1 个批次、1 条选题

## 关于「prompt 改动后的回归」

已有两道门禁：
1. `test_prompts_contain_no_provider_breaking_glyphs` — 禁止会导致空输出的符号
2. `test_every_documented_defect_has_a_guard_location` — 防护代码被删除时测试失败

## 结果

```
$ uv run pytest app/tests/test_phase9_ai_quality.py
13 passed in 0.64s

$ uv run pytest
170 passed
```

## 已知局限

1. 本评测验证「坏输出被拦截」，不验证「好输出的质量高低」。后者需要人工评分样本。
2. 品牌一致性（#10）只验证 DNA 被注入上下文，未验证模型是否真的遵守——那需要逐条人工审阅。
3. 空输出检测依赖 provider 抛错，若某 provider 静默返回空字符串，需要额外断言。
