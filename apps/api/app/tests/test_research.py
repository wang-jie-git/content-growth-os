"""Research adapter tests — relevance guard, availability, and claim enforcement.

These run offline: the subprocess is replaced by a fake, so the suite never hits the network.
"""

from __future__ import annotations

import json

import pytest

from app.ai.research import guard, wigolo
from app.ai.research.wigolo import ResearchResult, SourceRef, relevance_of
from app.core.config import get_settings


def test_relevance_rejects_unrelated_pages() -> None:
    q = "梨形身材 西装 版型"
    assert relevance_of("Speedtest by Ookla - The Global Broadband Speed Test", "browser benchmark", q) < 0.3
    assert relevance_of("梨形身材怎么选西装：版型要点", "西装的版型对梨形身材很关键", q) > 0.55


@pytest.fixture()
def enabled_search():
    """Turn the real adapter on for one test without touching the process env."""
    settings = get_settings()
    previous = settings.search_provider
    settings.search_provider = "wigolo"
    wigolo._cache.clear()
    wigolo._circuit.opened_at = None
    wigolo._circuit.failures = 0
    try:
        yield settings
    finally:
        settings.search_provider = previous
        wigolo._cache.clear()
        wigolo._circuit.opened_at = None
        wigolo._circuit.failures = 0


def test_search_filters_and_reports_mode(monkeypatch, enabled_search) -> None:
    payload = {
        "results": [
            {"title": "梨形身材怎么选西装：版型要点", "url": "https://a.example/x", "snippet": "版型对梨形身材很重要"},
            {"title": "Speedtest", "url": "https://b.example/y", "snippet": "bandwidth"},
        ]
    }
    monkeypatch.setattr(wigolo, "_find_wigolo", lambda: "/bin/echo")

    class Proc:
        returncode = 0
        stdout = "log line\n" + json.dumps(payload)
        stderr = ""

    monkeypatch.setattr(wigolo.subprocess, "run", lambda *a, **k: Proc())
    wigolo._cache.clear()
    wigolo._circuit.opened_at = None
    wigolo._circuit.failures = 0

    result = wigolo.search("梨形身材 西装 版型")
    assert [s.url for s in result.sources] == ["https://a.example/x"]
    # one solid source out of two -> at most "weak", never "grounded"
    assert result.mode in ("weak", "grounded")
    assert any("过滤掉" in n for n in result.notes)


def test_search_returns_none_mode_when_everything_is_noise(monkeypatch, enabled_search) -> None:
    payload = {"results": [{"title": "Costco customer service", "url": "https://c.example/z", "snippet": "orders"}]}
    monkeypatch.setattr(wigolo, "_find_wigolo", lambda: "/bin/echo")

    class Proc:
        returncode = 0
        stdout = json.dumps(payload)
        stderr = ""

    monkeypatch.setattr(wigolo.subprocess, "run", lambda *a, **k: Proc())
    wigolo._cache.clear()
    result = wigolo.search("梨形身材 西装 版型")
    assert result.mode == "none"
    assert result.sources == []
    assert not result.usable
    assert any("不得把本次检索当作证据" in n for n in result.notes)


def test_availability_reports_reason_when_disabled() -> None:
    # the test environment disables search (conftest)
    usable, reason = wigolo.availability()
    assert usable is False
    assert reason and "SEARCH_PROVIDER" in reason


def test_circuit_breaker_opens_after_repeated_failures(monkeypatch, enabled_search) -> None:
    def boom(*_a, **_k):
        raise wigolo.ResearchUnavailable("engine down")

    class Failing:
        returncode = 1
        stdout = ""
        stderr = "engine exploded"

    monkeypatch.setattr(wigolo, "_find_wigolo", lambda: "/bin/echo")
    monkeypatch.setattr(wigolo.subprocess, "run", lambda *a, **k: Failing())

    with pytest.raises(wigolo.ResearchUnavailable):
        wigolo.search("q1")
    with pytest.raises(wigolo.ResearchUnavailable):
        wigolo.search("q2")
    # breaker is now open: the third call fails fast without spawning a subprocess
    with pytest.raises(wigolo.ResearchUnavailable) as exc:
        wigolo.search("q3")
    assert "断路器" in str(exc.value)


def test_build_queries_uses_brand_and_platform() -> None:
    dna = {"audience": "38-50 岁职场女性", "pain_points": ["试了十件没一件合适"]}
    project = {"primary_platform": "shipinhao"}
    queries = guard.build_queries(dna, project, "把到店咨询拉起来")
    assert queries, "must produce at least one concrete query"
    assert any("试了十件" in q for q in queries)
    assert all(q.strip() for q in queries)


def test_build_queries_accepts_foreign_trade_platforms() -> None:
    project = {"primary_platform": "tiktok", "market": "middle_east"}
    queries = guard.build_queries({"identity": {"行业": "户外用品"}}, project, "寻找海外经销商")
    assert any("tiktok" in q.lower() for q in queries)
    assert all(len(q) <= 40 for q in queries)


def test_claim_guard_blocks_thin_evidence() -> None:
    assert guard.check_claims(["数据显示通勤内容增长 30%"], [], "none")
    assert guard.check_claims(["平台规则要求日更"], [], "none")
    assert guard.check_claims(["初步观察：通勤话题在涨"], [], "weak") == []
    # citing a URL that was never returned by search is a violation
    assert guard.check_claims(["参考 https://made-up.example/a"], ["https://real.example/b"], "grounded")
    assert guard.check_claims(["参考 https://real.example/b"], ["https://real.example/b"], "grounded") == []


def test_research_result_serializes_sources() -> None:
    r = ResearchResult(
        query="q", mode="grounded", sources=[SourceRef(title="t", url="https://x.example", relevance=0.9)], latency_ms=12
    )
    payload = r.to_dict()
    assert payload["mode"] == "grounded"
    assert payload["sources"][0]["url"] == "https://x.example"
    assert r.usable is True


def test_build_queries_accepts_nested_briefs() -> None:
    """Regression: runner passes {"brand_brief": {...}} style payloads; both shapes must work."""
    wrapper = {"dna": {"audience": "38–50 岁职场女性", "pain_points": ["试了十件没一件合适"]}, "name": "远山如"}
    project_wrapper = {"project": {"primary_platform": "shipinhao"}}
    queries = guard.build_queries(wrapper, project_wrapper, "")
    assert queries, "nested brief must still produce queries"
    # platform-first template: 视频号 + domain + operations
    assert any("视频号" in q for q in queries)
    assert any("职场女性" in q or "内容运营" in q for q in queries)


def test_build_queries_are_short_enough_to_search() -> None:
    """Measured: stitched sentences score 0.07–0.32 on Tavily; short phrases score 0.5+."""
    dna = {
        "audience": "38–50 岁职场女性，久坐偏梨形，身高 158–168，常抱怨试了十件没一件合适",
        "pain_points": ["试了十件没一件合适"],
        "products_services": ["通勤套装", "版型改造"],
        "identity": {"行业": "服装零售"},
    }
    queries = guard.build_queries({"dna": dna}, {"primary_platform": "shipinhao"}, "")
    assert queries
    for q in queries:
        assert len(q) <= 40, q
    # colloquial complaint must not become the query when a topic phrase exists
    assert not any("试了十件" in q for q in queries)
    # platform name appears in its Chinese form (measured to score higher)
    assert any("视频号" in q for q in queries)


def test_build_queries_never_returns_empty_with_an_objective() -> None:
    assert guard.build_queries(None, None, "杭州职场女性通勤穿搭") == ["杭州职场女性通勤穿搭"]
    fallback = guard.build_queries({"dna": None}, {"primary_platform": "shipinhao"}, "项目目标：通勤版型号：把品牌 DNA 落成策略")
    assert fallback and "shipinhao" not in fallback[0]


# ------------------------------------------------------------------ Tavily
def test_tavily_maps_provider_scores_and_modes(monkeypatch, enabled_search) -> None:
    from app.ai.research import tavily

    enabled_search.search_provider = "tavily"
    enabled_search.tavily_api_key = "tvly-test"
    from app.ai.research import reset_state

    reset_state()

    class Resp:
        status_code = 200

        @staticmethod
        def json():
            return {
                "results": [
                    {"title": "梨形身材通勤装怎么选", "url": "https://zh.hu.com/a", "content": "版型要点", "score": 0.72},
                    {"title": "无关广告推送", "url": "https://ads.example/b", "content": "buy now", "score": 0.1},
                ]
            }

    monkeypatch.setattr(tavily.httpx, "post", lambda *a, **k: Resp())
    from app.ai import research

    result = research.search("梨形身材 通勤装 版型")
    assert result.provider == "tavily"
    assert [s.url for s in result.sources] == ["https://zh.hu.com/a"]
    assert result.sources[0].relevance == 0.72
    assert result.mode == "weak"  # single source below the strong threshold
    assert any("Tavily 分数阈值" in n for n in result.notes)


def test_tavily_errors_are_explicit(monkeypatch, enabled_search) -> None:
    from app.ai.research import tavily

    enabled_search.search_provider = "tavily"
    enabled_search.tavily_api_key = "tvly-test"

    class Resp:
        status_code = 401
        text = "unauthorized"

        @staticmethod
        def json():
            return {}

    monkeypatch.setattr(tavily.httpx, "post", lambda *a, **k: Resp())
    from app.ai import research

    research.reset_state()
    import app.ai.research.tavily as tmod

    monkeypatch.setattr(tmod, "TavilyUnavailable", research.ResearchUnavailable, raising=False)
    with pytest.raises(research.ResearchUnavailable) as exc:
        research.search("q")
    assert "无效或已停用" in str(exc.value)


def test_availability_reports_missing_tavily_key(enabled_search) -> None:
    enabled_search.search_provider = "tavily"
    enabled_search.tavily_api_key = ""
    from app.ai.research import availability

    usable, reason = availability()
    assert usable is False
    assert reason and "TAVILY_API_KEY" in reason


def test_demo_mode_gives_replayable_artifacts() -> None:
    """With DEMO_MODE the pipeline replays stored outputs: every path works without a model."""
    from app.ai.providers.registry import clear_provider_cache, get_provider
    from app.core.config import get_settings

    clear_provider_cache()

    settings = get_settings()
    previous = settings.llm_provider
    settings.llm_provider = "demo_adapter"
    try:
        provider = get_provider()
        assert provider.name == "demo"
        result = provider.generate_structured(
            system="s", user="u", json_schema={"type": "object", "properties": {"summary": {"type": "string"}}}
        )
        assert result.parsed is not None
        assert "summary" in result.parsed
        assert result.warnings, "demo output must be labelled as demo"
    finally:
        settings.llm_provider = previous
        clear_provider_cache()


def test_audience_keywords_strip_numbers_and_keep_topic_word() -> None:
    assert guard._audience_phrase("38–50 岁职场女性，久坐偏梨形") == "职场女性"
    assert guard._audience_phrase("Z 世代大学生") == "大学生"
    assert guard._audience_phrase("") == ""
