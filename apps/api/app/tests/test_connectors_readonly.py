"""Read-only connectors: honest results, guard first, no fabricated values."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.domains.connectors import policy, runner
from app.domains.connectors.adapters import fetch_fx_rates, fetch_weather
from app.main import create_app


def _enabled(key: str) -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), settings={"connectors": {key: {"enabled": True}}})

@pytest.fixture(autouse=True)
def _secret_key(monkeypatch):
    """Connector keys reuse the deployment secret (ADR-0036): one key to manage."""
    monkeypatch.setenv("WORKSPACE_PROVIDER_SECRET_KEY", "connector-test-secret")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()

@pytest.fixture(autouse=True)
def _clean_breakers():
    policy.reset_breakers()
    yield
    policy.reset_breakers()

# ------------------------------------------------------------------ weather
def test_weather_requires_coordinates() -> None:
    result = fetch_weather({})
    assert result.ok is False
    assert result.error_kind == "bad_request"
    assert "latitude" in result.message

def test_weather_returns_real_reading() -> None:
    def fake(url: str) -> dict:
        assert "latitude=31.2" in url and "longitude=121.5" in url
        return {
            "latitude": 31.2,
            "longitude": 121.5,
            "timezone": "Asia/Shanghai",
            "current": {"temperature_2m": 7.4, "relative_humidity_2m": 63, "weather_code": 3, "time": "2026-12-17T10:00"},
        }

    result = fetch_weather({"latitude": 31.2, "longitude": 121.5}, http_get=fake)
    assert result.ok is True
    assert result.data["temperature_c"] == 7.4
    assert result.data["humidity_pct"] == 63
    assert result.source_url is not None and "open-meteo" in result.source_url
    assert result.fetched_at is not None

def test_weather_missing_reading_is_not_zero() -> None:
    result = fetch_weather({"latitude": 1, "longitude": 2}, http_get=lambda url: {"current": {}})
    assert result.ok is False
    assert result.error_kind == "invalid_response"
    assert "0 度" in result.message

def test_weather_network_failure_is_unavailable() -> None:
    def boom(url: str):
        raise httpx.ConnectTimeout("timeout")

    result = fetch_weather({"latitude": 1, "longitude": 2}, http_get=boom)
    assert result.ok is False
    assert result.error_kind == "unavailable"

def test_weather_garbage_body_is_invalid_response() -> None:
    def bad(url: str):
        raise ValueError("not json")

    result = fetch_weather({"latitude": 1, "longitude": 2}, http_get=bad)
    assert result.ok is False
    assert result.error_kind == "invalid_response"

# ------------------------------------------------------------------ fx
def test_fx_validates_currency_code() -> None:
    result = fetch_fx_rates({"base": "RMB"})
    assert result.ok is False
    assert result.error_kind == "bad_request"

def test_fx_returns_rates() -> None:
    def fake(url: str) -> dict:
        assert url.endswith("/CNY")
        return {"base_code": "CNY", "rates": {"USD": 0.14, "EUR": 0.13}, "time_last_update_utc": "Thu, 17 Dec 2026"}

    result = fetch_fx_rates({}, http_get=fake)
    assert result.ok is True
    assert result.data["rates"]["USD"] == 0.14
    assert result.data["base"] == "CNY"

def test_fx_without_rates_does_not_fake_one() -> None:
    result = fetch_fx_rates({}, http_get=lambda url: {"base_code": "CNY"})
    assert result.ok is False
    assert result.error_kind == "invalid_response"
    assert "1.0" in result.message

# ------------------------------------------------------------------ guard integration
def test_runner_blocks_disabled_connector_before_network() -> None:
    called = {"n": 0}

    def fake(url: str) -> dict:  # pragma: no cover - must not run
        called["n"] += 1
        return {}

    result = runner.run(SimpleNamespace(id=uuid.uuid4(), settings={}), "weather", {"latitude": 1, "longitude": 2}, http_get=fake)
    assert result.ok is False
    assert result.error_kind == "blocked"
    assert called["n"] == 0, "守卫必须先于任何网络调用"

def test_runner_records_failures_on_the_breaker(monkeypatch) -> None:
    workspace = _enabled("weather")
    monkeypatch.setattr(get_settings(), "connector_breaker_cooldown_seconds", 300, raising=False)

    def boom(url: str):
        raise httpx.ConnectError("down")

    for _ in range(3):
        assert runner.run(workspace, "weather", {"latitude": 1, "longitude": 2}, http_get=boom).error_kind == "unavailable"

    blocked = runner.run(workspace, "weather", {"latitude": 1, "longitude": 2}, http_get=boom)
    assert blocked.error_kind == "blocked"
    assert "熔断" in blocked.message

def test_runner_success_resets_breaker() -> None:
    workspace = _enabled("weather")
    def boom(url: str):
        raise httpx.ConnectError("x")

    runner.run(workspace, "weather", {"latitude": 1, "longitude": 2}, http_get=boom)
    ok = runner.run(
        workspace,
        "weather",
        {"latitude": 1, "longitude": 2},
        http_get=lambda url: {"current": {"temperature_2m": 5}},
    )
    assert ok.ok is True
    assert policy.breaker_for("weather").failures == 0

def test_unknown_connector_reports_blocked_not_crash() -> None:
    result = runner.run(_enabled("weather"), "not_a_thing", {})
    assert result.ok is False
    assert result.error_kind == "blocked"

# ------------------------------------------------------------------ API
@pytest.fixture()
def ws_client(db) -> dict:
    client = TestClient(create_app())
    email = f"n{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.get("/api/v1/workspaces", headers=headers).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {**headers, "X-Workspace-Id": ws}}

def test_api_lists_connectors_with_defaults(ws_client: dict) -> None:
    c = ws_client
    rows = c["client"].get(f"/api/v1/workspaces/{c['ws']}/connectors", headers=c["h"]).json()
    by_key = {r["key"]: r for r in rows}
    assert by_key["web_search"]["enabled"] is True
    assert by_key["weather"]["enabled"] is False
    assert by_key["fx_rates"]["enabled"] is False
    # Read-only connectors stay read-only. The phone agent is read-only in this phase:
    # acting on the phone is a separate, unreviewed decision.
    assert by_key["weather"]["read_only"] is True
    assert by_key["fx_rates"]["read_only"] is True
    assert by_key["android_agent"]["read_only"] is True
    assert by_key["android_agent"]["enabled"] is False

def test_api_trial_reports_disabled(ws_client: dict) -> None:
    c = ws_client
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/connectors/weather/try",
        json={"params": {"latitude": 31.2, "longitude": 121.5}},
        headers=c["h"],
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is False and body["error_kind"] == "blocked"

def test_api_toggle_opens_and_closes(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}/connectors"
    opened = c["client"].put(f"{base}/weather", json={"enabled": True}, headers=c["h"])
    assert opened.status_code == 200, opened.text
    assert opened.json()["enabled"] is True

    # Enabling one connector must not enable its neighbours.
    rows = {r["key"]: r for r in c["client"].get(base, headers=c["h"]).json()}
    assert rows["fx_rates"]["enabled"] is False

    closed = c["client"].put(f"{base}/weather", json={"enabled": False}, headers=c["h"])
    assert closed.json()["enabled"] is False

def test_api_toggle_rejects_unknown_connector(ws_client: dict) -> None:
    c = ws_client
    r = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/connectors/not_real", json={"enabled": True}, headers=c["h"]
    )
    assert r.status_code == 404, r.text

# ------------------------------------------------------------------ context injection
def test_context_entry_carries_provenance_on_success() -> None:
    from app.domains.connectors import context as connector_context

    workspace = _enabled("weather")
    entry = connector_context.as_context(
        workspace,
        "weather",
        {"latitude": 31.2, "longitude": 121.5},
        http_get=lambda url: {"current": {"temperature_2m": 6.0, "relative_humidity_2m": 63}},
    )
    payload = entry["weather"]
    assert "unavailable" not in payload  # success carries no failure marker
    assert payload["source_url"] and payload["fetched_at"]
    assert "temperature_c" in payload


def test_context_entry_on_failure_has_no_value_to_quote() -> None:
    from app.domains.connectors import context as connector_context

    entry = connector_context.as_context(SimpleNamespace(id=uuid.uuid4(), settings={}), "weather", {})
    payload = entry["weather"]
    assert payload["unavailable"] is True
    assert payload["error_kind"] == "blocked"
    # Nothing to quote means nothing can be invented from it.
    assert "temperature_c" not in payload


def test_connector_tools_are_registered_as_read() -> None:
    from app.ai.tool_registry import TOOLS

    for key in ("read_weather", "read_fx_rates"):
        assert key in TOOLS
        assert TOOLS[key].risk == "read"
        assert TOOLS[key].category == "connector"

# ------------------------------------------------------------------ config page backend
def test_location_is_saved_and_used_when_coords_omitted(ws_client: dict, monkeypatch) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}/connectors"
    saved = c["client"].put(
        f"{base}/weather",
        json={"enabled": True, "location": {"latitude": 31.2304, "longitude": 121.4737, "name": "上海"}},
        headers=c["h"],
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["location"]["name"] == "上海"

    # Trial with no coordinates must not 500 or invent a place; the deterministic
    # fallback behaviour itself is asserted below without touching the network.
    r = c["client"].post(f"{base}/weather/try", json={"params": {}}, headers=c["h"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] in (True, False)
    if not body["ok"]:
        assert body["error_kind"] in ("unavailable", "invalid_response")

def test_saved_location_is_the_fallback() -> None:
    from app.domains.connectors.config import weather_params_with_saved_location

    entry = {"location": {"latitude": 31.23, "longitude": 121.47, "name": "上海"}}
    assert weather_params_with_saved_location(entry, {}) == {"latitude": 31.23, "longitude": 121.47}
    # An explicit coordinate always wins over the saved one.
    explicit = weather_params_with_saved_location(entry, {"latitude": 39.9, "longitude": 116.4})
    assert explicit == {"latitude": 39.9, "longitude": 116.4}
    # No saved location means no invented one.
    assert weather_params_with_saved_location({}, {}) == {}

def test_api_key_is_stored_but_never_echoed(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}/connectors"
    r = c["client"].put(
        f"{base}/fx_rates", json={"enabled": True, "api_key": "sk-test-secret"}, headers=c["h"]
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["has_api_key"] is True
    assert "sk-test-secret" not in r.text, "API key 不得出现在响应里"

    # Listing must not leak it either.
    listed = c["client"].get(base, headers=c["h"]).text
    assert "sk-test-secret" not in listed

    removed = c["client"].put(f"{base}/fx_rates", json={"api_key": ""}, headers=c["h"])
    assert removed.json()["has_api_key"] is False

def test_bad_location_is_rejected(ws_client: dict) -> None:
    c = ws_client
    r = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/connectors/weather",
        json={"location": {"latitude": 999, "longitude": 0}},
        headers=c["h"],
    )
    assert r.status_code in (400, 422), r.text

def test_base_url_must_be_http(ws_client: dict) -> None:
    c = ws_client
    r = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/connectors/weather",
        json={"base_url": "ftp://evil.example"},
        headers=c["h"],
    )
    assert r.status_code in (400, 422), r.text

def test_custom_base_url_is_used_by_adapter() -> None:
    from app.domains.connectors.adapters import fetch_weather

    seen: list[str] = []

    def fake(url: str) -> dict:
        seen.append(url)
        return {"current": {"temperature_2m": 1.0}}

    fetch_weather(
        {"latitude": 1, "longitude": 2},
        http_get=fake,
        config={"base_url": "https://my-weather.example/v2/forecast", "api_key": None},
    )
    assert seen and seen[0].startswith("https://my-weather.example/v2/forecast?")

def test_geocode_returns_candidates_not_a_guess() -> None:
    from app.domains.connectors.adapters import geocode

    def fake(url: str) -> dict:
        assert "name=" in url
        return {
            "results": [
                {"name": "上海", "country": "中国", "admin1": "上海市", "latitude": 31.22, "longitude": 121.46},
                {"name": "上海", "country": "中国", "admin1": "辽宁省", "latitude": 40.0, "longitude": 122.0},
            ]
        }

    result = geocode("上海", http_get=fake)
    assert result.ok is True
    assert len(result.data["candidates"]) == 2  # 两个「上海」都摆出来，由人挑

def test_geocode_without_results_refuses_to_invent() -> None:
    from app.domains.connectors.adapters import geocode

    result = geocode("火星基地", http_get=lambda url: {"results": []})
    assert result.ok is False
    assert result.error_kind == "invalid_response"
    assert "不猜" in result.message

def test_android_agent_needs_an_operator_token() -> None:
    """Enabled, but with no serve token it refuses — and says what is missing."""
    from app.domains.connectors.registry import spec_for
    from app.domains.connectors.runner import run

    spec = spec_for("android_agent")
    assert spec is not None
    # Anything that can reach a phone must never be opt-out: it stays off until chosen.
    assert spec.default_enabled is False
    # Read phase: the adapter reads state and screen, it cannot tap.
    assert spec.read_only is True
    assert spec.kind == "mcp"

    # No db means no stored secret, so the adapter has nothing to authenticate with.
    result = run(_enabled("android_agent"), "android_agent", {})
    assert result.ok is False
    assert result.error_kind == "bad_request"
    assert "serve token" in result.message

# ------------------------------------------------------------------ forecast
def test_forecast_returns_daily_rows() -> None:
    from app.domains.connectors.adapters import fetch_weather_forecast

    def fake(url: str) -> dict:
        assert "daily=" in url and "forecast_days=7" in url
        return {
            "timezone": "Asia/Shanghai",
            "daily": {
                "time": ["2026-12-18", "2026-12-19"],
                "temperature_2m_max": [12.4, 9.1],
                "temperature_2m_min": [4.0, 2.2],
                "precipitation_probability_max": [10, 65],
                "weather_code": [1, 61],
            },
        }

    result = fetch_weather_forecast({"latitude": 30.29, "longitude": 120.16}, http_get=fake)
    assert result.ok is True
    days = result.data["days"]
    assert len(days) == 2
    assert days[0]["temp_max_c"] == 12.4
    assert days[1]["precip_probability_max"] == 65
    assert result.source_url and "open-meteo" in result.source_url

def test_forecast_requires_coordinates() -> None:
    from app.domains.connectors.adapters import fetch_weather_forecast

    result = fetch_weather_forecast({})
    assert result.ok is False
    assert result.error_kind == "bad_request"

def test_forecast_day_limit_is_enforced() -> None:
    from app.domains.connectors.adapters import MAX_FORECAST_DAYS, fetch_weather_forecast

    too_many = fetch_weather_forecast(
        {"latitude": 1, "longitude": 2, "days": MAX_FORECAST_DAYS + 1}, http_get=lambda u: {}
    )
    assert too_many.ok is False
    assert too_many.error_kind == "bad_request"
    assert str(MAX_FORECAST_DAYS) in too_many.message

def test_forecast_without_daily_block_refuses_to_invent() -> None:
    from app.domains.connectors.adapters import fetch_weather_forecast

    result = fetch_weather_forecast({"latitude": 1, "longitude": 2}, http_get=lambda u: {"timezone": "x"})
    assert result.ok is False
    assert result.error_kind == "invalid_response"
    assert "不编造" in result.message

def test_forecast_endpoint_reports_blocked_when_disabled(ws_client: dict) -> None:
    c = ws_client
    r = c["client"].get(f"/api/v1/workspaces/{c['ws']}/connectors/weather/forecast", headers=c["h"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is False
    assert body["error_kind"] == "blocked"
