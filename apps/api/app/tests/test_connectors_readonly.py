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
    assert all(r["read_only"] is True for r in rows)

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
