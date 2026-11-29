# 交付证据 — Tavily 接入与查询模板实测定型

记录时间：2026-11-29 · 模型 `agnes-3.0-flash` · 检索 `TAVILY_API_KEY`

## 1. provider 对比（同一批中文查询）

| 查询 | wigolo 原始返回 | Tavily 最高分 |
|---|---|---|
| `梨形身材 西装 版型` | Speedtest / Costco 客服 / JDK 说明 | 0.77（知乎/Vogue/公众号） |
| `试了十件没一件合适 视频号` | Microsoft 首页 / YouTube「Karen」/ AOL | 0.32（整句不可检索） |
| `视频号 服装 内容运营` | — | 0.77（腾讯营销学堂/人人都是产品经理） |
| `通勤套装 wechat channels` | — | 0.30（翻译平台名更差） |

延迟：Tavily 0.5–1.8s；wigolo 5–100s。

## 2. 查询模板（这是本轮最贵的经验）

同一主题，四种写法，Tavily 分数差 0.45：

```
通勤套装 wechat channels        0.30   ← 翻译平台名 + 窄主题
服装零售 通勤套装 视频号          0.51   ← 中文平台名 + 领域词
视频号 女装 内容运营             0.74   ← 平台优先 + 行业 + 运营
视频号 服装 内容运营             0.77   ← 最好
```

所以 `build_queries()` 现在生成：`<平台> <行业词> 内容运营`、`<行业词> 私域 转化`（销售/线索目标时）、`<行业词> <产品> <平台>`。
口语痛点只在 ≤14 字时才当主题词用 —— 它是好文案，是坏搜索词。

## 3. 一次完整的真实运行

```
plan: succeeded
research  mode=grounded  sources=4
    https://lusongsong.com/reed/16466.html
    https://zhuanlan.zhihu.com/p/655491690
    https://www.bilibili.com/video/BV1qaU6BYECP
    https://www.31fabu.com/topic/shipinhao-kaitong.html
strategy  产出 v15 草稿，来源台账 4 条（origin=research_step）
review    verdict=revise（支柱仍有重叠）
```

## 4. 引用真实性校验（新发现的缺陷）

模型在没有拿到对应来源时，编造了 `facebook.com/watch/hashtag/...`、`instagram.com/reel/...` 作为 `research_refs`。

修复：`validate_citations()` 用**检索结果集合**校验模型引用，不在集合内的一律剔除并记警告；
来源台账改为以检索结果为准（`origin=research_step`），模型自填链接降级为 `model_cited`。

## 5. 测试

```
$ uv run pytest  → 56 passed（11s，全程不联网）
- test_tavily_maps_provider_scores_and_modes
- test_tavily_errors_are_explicit（401 → 明确报错）
- test_availability_reports_missing_tavily_key
- test_build_queries_are_short_enough_to_search
- test_audience_keywords_strip_numbers_and_keep_topic_word
- test_fabricated_citations_are_dropped_from_the_ledger
- test_source_ledger_keeps_retrieved_sources_when_model_omits_refs
- test_demo_mode_gives_replayable_artifacts
```

## 6. 演示模式

`LLM_PROVIDER=demo_adapter` 会回放**真实产生过的**输出（`app/ai/providers/fixtures/`，由
`python -m app.ai.providers.fixtures.extract` 从数据库导出），每条都带
「演示模式（demo_adapter）：回放历史样例，非实时生成」警告；生产环境启用会直接报错拒绝。
用途：不花额度、不依赖 provider 在线，也能把整条链路走一遍给人看。
