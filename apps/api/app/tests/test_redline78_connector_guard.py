"""Redline 7/8 — connector kill switch, per-connector enable, breaker, three-tier budget."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.errors import ValidationFailed
from app.domains.connectors import policy
from app.domains.connectors.policy import ConnectorBlocked
from app.domains.identity.ai_budget import default_budget, resolve_budget
from app.main import create_app


def _ws(settings: dict | None = None) -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), settings=settings or {})

@pytest.fixture(autouse=True)
def _clean_breakers():
    policy.reset_breakers()
    yield
    policy.reset_breakers()

@pytest.fixture()
def kill_switch(monkeypatch):
    def enable() -> None:
        s = get_settings()
        monkeypatch.setattr(s, "connectors_kill_switch", True, raising=False)

    return enable

# ------------------------------------------------------------------ kill switch
def test_kill_switch_blocks_every_connector(kill_switch) -> None:
    kill_switch()
    workspace = _ws({"connectors": {"web_search": {"enabled": True}}})
    with pytest.raises(ConnectorBlocked) as exc:
        policy.assert_allowed(workspace, "web_search")
    assert exc.value.code == "CONNECTORS_KILL_SWITCH"

def test_kill_switch_reports_state_to_ui(kill_switch) -> None:
    kill_switch()
    rows = policy.resolve_connectors(_ws())
    assert rows and all(row["kill_switch"] is True for row in rows)

# ------------------------------------------------------------------ per-connector enable
def test_unregistered_connector_is_blocked() -> None:
    with pytest.raises(ConnectorBlocked) as exc:
        policy.assert_allowed(_ws(), "definitely_not_a_connector")
    assert exc.value.code == "CONNECTOR_UNKNOWN"

def test_connector_off_by_default() -> None:
    # weather ships disabled: opening an external dependency is a deliberate act.
    with pytest.raises(ConnectorBlocked) as exc:
        policy.assert_allowed(_ws(), "weather")
    assert exc.value.code == "CONNECTOR_DISABLED"

def test_connector_enabled_explicitly_passes() -> None:
    policy.assert_allowed(_ws({"connectors": {"weather": {"enabled": True}}}), "weather")

def test_enabling_one_connector_does_not_open_others() -> None:
    workspace = _ws({"connectors": {"weather": {"enabled": True}}})
    policy.assert_allowed(workspace, "weather")
    with pytest.raises(ConnectorBlocked):
        policy.assert_allowed(workspace, "fx_rates")

# ------------------------------------------------------------------ breaker
def test_breaker_opens_after_repeated_failures(monkeypatch) -> None:
    workspace = _ws({"connectors": {"weather": {"enabled": True}}})
    monkeypatch.setattr(get_settings(), "connector_breaker_cooldown_seconds", 300, raising=False)
    breaker = policy.breaker_for("weather")
    for _ in range(breaker.failure_threshold):
        breaker.record(False)

    with pytest.raises(ConnectorBlocked) as exc:
        policy.assert_allowed(workspace, "weather")
    assert exc.value.code == "CONNECTOR_BREAKER_OPEN"

def test_breaker_half_opens_after_cooldown(monkeypatch) -> None:
    breaker = policy.breaker_for("weather")
    for _ in range(breaker.failure_threshold):
        breaker.record(False, now=1000.0)
    assert breaker.blocked(300, now=1100.0) is True
    # Cooldown elapsed: one probe is allowed through.
    assert breaker.blocked(300, now=1400.0) is False
    assert breaker.failures == 0

def test_success_resets_breaker() -> None:
    breaker = policy.breaker_for("weather")
    breaker.record(False)
    breaker.record(False)
    breaker.record(True)
    assert breaker.failures == 0
    assert breaker.opened_at is None

def test_breaker_does_not_affect_local_reads() -> None:
    """A broken connector must never block workspace reads — that is the point."""
    workspace = _ws({"connectors": {"weather": {"enabled": True}}})
    for _ in range(4):
        policy.breaker_for("weather").record(False)
    assert policy.is_enabled(workspace, "weather") is True
    assert len(policy.resolve_connectors(workspace)) >= 3

# ------------------------------------------------------------------ three-tier budget
def test_default_budget_has_no_tiers() -> None:
    budget = default_budget()
    assert budget.per_call_max_usd is None
    assert budget.per_agent_day_usd is None
    assert budget.global_day_usd is None

def test_tiers_are_parsed_from_settings() -> None:
    workspace = _ws(
        {
            "ai_budget": {
                "enabled": True,
                "per_call_max_usd": 0.05,
                "per_agent_day_usd": 1.5,
                "global_day_usd": 5,
            }
        }
    )
    budget = resolve_budget(workspace)
    assert budget.per_call_max_usd == Decimal("0.05")
    assert budget.per_agent_day_usd == Decimal("1.5")
    assert budget.global_day_usd == Decimal("5")

def test_negative_tier_is_rejected() -> None:
    workspace = _ws({"ai_budget": {"enabled": True, "global_day_usd": -1}})
    with pytest.raises(ValidationFailed):
        resolve_budget(workspace)

def test_tier_alone_can_enable_budget() -> None:
    workspace = _ws({"ai_budget": {"enabled": True, "per_call_max_usd": 0.01}})
    assert resolve_budget(workspace).per_call_max_usd == Decimal("0.01")

def test_enabled_budget_without_any_limit_is_rejected() -> None:
    with pytest.raises(ValidationFailed):
        resolve_budget(_ws({"ai_budget": {"enabled": True}}))

# ------------------------------------------------------------------ API surface
@pytest.fixture()
def ws_client(db) -> dict:
    client = TestClient(create_app())
    email = f"c{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.get("/api/v1/workspaces", headers=headers).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {**headers, "X-Workspace-Id": ws}}

def test_budget_api_accepts_tiers(ws_client: dict) -> None:
    c = ws_client
    r = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-settings/budget",
        json={"enabled": True, "per_call_max_usd": 0.02, "global_day_usd": 3},
        headers=c["h"],
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["per_call_max_usd"] == 0.02
    assert body["global_day_usd"] == 3
