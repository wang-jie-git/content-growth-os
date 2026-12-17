"""Redline 13 — workspace settings carry a version and an unknown version is refused."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core.errors import ValidationFailed
from app.domains.identity import workspace_settings
from app.domains.identity.ai_budget import resolve_budget
from app.domains.identity.model_routing import resolve_routing
from app.main import create_app


@pytest.fixture()
def client(db):
    return TestClient(create_app())

@pytest.fixture()
def ws_client(client: TestClient) -> dict:
    email = f"v{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.get("/api/v1/workspaces", headers=headers).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {**headers, "X-Workspace-Id": ws}}

def test_write_stamps_version_and_keeps_other_keys() -> None:
    workspace = SimpleNamespace(settings={"ai_routing": {"models": {"default": "m"}}})
    workspace_settings.write_key(workspace, "ai_budget", {"enabled": True})
    assert workspace.settings["_schema_version"] == workspace_settings.SETTINGS_SCHEMA_VERSION
    assert workspace.settings["ai_budget"] == {"enabled": True}
    # The untouched subset survives, so saving one panel cannot wipe another.
    assert workspace.settings["ai_routing"] == {"models": {"default": "m"}}

def test_absent_version_reads_as_one() -> None:
    assert workspace_settings.read_version({}) == 1
    assert workspace_settings.read_version(None) == 1
    workspace_settings.assert_supported({"ai_budget": {}})  # no raise: legacy row

def test_newer_version_is_refused_not_guessed() -> None:
    future = {"_schema_version": workspace_settings.SETTINGS_SCHEMA_VERSION + 1}
    with pytest.raises(ValidationFailed) as exc:
        workspace_settings.assert_supported(future)
    assert "高于" in str(exc.value)

def test_non_integer_version_is_refused() -> None:
    with pytest.raises(ValidationFailed):
        workspace_settings.read_version({"_schema_version": "2"})
    with pytest.raises(ValidationFailed):
        workspace_settings.read_version({"_schema_version": True})

def test_readers_reject_future_version() -> None:
    workspace = SimpleNamespace(settings={"_schema_version": 99, "ai_budget": {"enabled": True}})
    with pytest.raises(ValidationFailed):
        resolve_budget(workspace)
    with pytest.raises(ValidationFailed):
        resolve_routing(workspace)

def test_api_write_stamps_version(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    r = c["client"].put(f"{base}/ai-settings/budget", json={"enabled": True, "max_cost_usd": 5}, headers=c["h"])
    assert r.status_code == 200, r.text

    # Reading it back through the API proves the stamped row is still understood.
    got = c["client"].get(f"{base}/ai-settings/budget", headers=c["h"])
    assert got.status_code == 200, got.text
    assert got.json()["enabled"] is True
