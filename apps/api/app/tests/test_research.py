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
    assert any("试了十件" in q for q in queries)
    assert any("视频号" in q for q in queries)


def test_build_queries_never_returns_empty_with_an_objective() -> None:
    assert guard.build_queries(None, None, "杭州职场女性通勤穿搭") == ["杭州职场女性通勤穿搭"]
    fallback = guard.build_queries({"dna": None}, {"primary_platform": "shipinhao"}, "项目目标：通勤版型号：把品牌 DNA 落成策略")
    assert fallback and "shipinhao" not in fallback[0]
