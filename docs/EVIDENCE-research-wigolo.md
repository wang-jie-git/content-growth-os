# 交付证据 — 接入本机 wigolo 检索

记录时间：2026-11-29 · 环境：macOS，wigolo（`~/.npm-global/bin/wigolo`），后端 `WIGOLO_SEARCH=searxng`

## 1. 能力实测

| 项目 | 结果 |
|---|---|
| 可执行 | ✅ `wigolo search <q> --json`，结果与日志混排在同一 stdout |
| 延迟 | 5s（正常）／40–100s（引擎降级时） |
| 中文相关性 | ❌ 不可用：形近词会串到无关页面（见下表） |
| `wigolo health` | 报 `down`（本地 daemon 未起），但 CLI 单次调用可用 |
| `WIGOLO_SEARCH=core` | 中文查询 0 结果 |
| `WIGOLO_SEARCH=hybrid` | `fallback_signal=all_engines_failed` |

原始返回示例（查询 `试了十件没一件合适 视频号`）：

```
Microsoft - Official Home Page
THE WORST KARENS IN HISTORY - YouTube
AOL.com - News, Sports, Weather...
Sign in to your work or school account using two-step verification
14 Worst Karens Ever - BuzzFeed
```

## 2. 接入方式与护栏

```
Agent(requires_tools=("search_web",))
   └─ ToolGate.check → 可用？
        └─ runner._run_search
             ├─ guard.build_queries(品牌 DNA 受众/痛点 + 平台, 计划目标)
             ├─ wigolo.search(最多 2 次，70s 超时，1h 缓存，断路器)
             ├─ 相关度过滤（bigram 重合 ≥ 0.55）
             └─ 结果 → mode(grounded/weak/none) → 进入 prompt 的 tool_results 分区
   └─ 模型按 schema 产出
   └─ guard.check_claims（确定性核对）→ 违规写入 warnings / 剥离无据结论
```

## 3. 真实运行结果

```
plan status: succeeded
research  succeeded   mode=none   （40s + 19s 两次检索，0 条通过相关度阈值）
strategy  succeeded   research_refs=[]
review    succeeded
```

UI 上研究节点直接显示：**「无可用来源 —— 本次检索没有找到可信来源，以下是头脑风暴，不是研究结论」**，
并逐条标注 `[low]/[medium]` 置信度与"该推断属假设目标，需通过基线校准"的警告。

## 4. 测试

```
$ uv run pytest  → 48 passed
- test_relevance_rejects_unrelated_pages      无关页必被拦
- test_search_returns_none_mode_when_all_noise 全是噪声时 mode=none 且 usable=False
- test_circuit_breaker_opens_after_repeated_failures 连续失败后快速失败
- test_claim_guard_blocks_thin_evidence       无来源时的确定性断言被拦截
- test_build_queries_accepts_nested_briefs    嵌套 brand/project 结构回归
- test_build_queries_never_returns_empty_with_an_objective 兜底不为空
```

测试环境强制 `SEARCH_PROVIDER=none` + mock provider，**永不联网**，全套 13s 内完成。

## 5. 这一轮修掉的问题

| 问题 | 后果 | 修复 |
|---|---|---|
| 测试真的会联网 | 单测从 12s 变 40s，可能真调外部检索 | 测试强制 mock + 关闭检索 + 断言配置 |
| 查询是计划前缀 | 检索目标完全错 | 剥离 `项目目标：` 前导；兜底不为空 |
| 工具在上下文加载前运行 | 拿不到品牌/项目 | 工具内自行按 workspace 作用域加载 |
| 读 `section["dna"]` 但实际键是 `current_dna` | 静默 None，查询退化 | 修正键名 + 嵌套结构兼容 + 回归测试 |
| 引擎降级时 100s | 拖垮计划 | 70s 超时 + 断路器 + 缓存 |

## 6. 结论

wigolo 满足"能调用、可追踪、可关闭"，但**不满足"可作中文情报来源"**。
系统现在的价值不是"能搜到"，而是"搜不到时会承认搜不到"。

要提升到真正可用，需换 provider（Tavily / Brave / 千帆）或接平台数据，属于 V1.1 范围。
