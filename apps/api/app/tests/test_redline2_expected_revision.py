"""Redline 2 (minimal): a stale save cannot silently overwrite someone else's edit."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

PROFILE = {
    "dna": {
        "positioning": "为 35+ 职场女性做版型顾问店",
        "audience": "38–50 岁职场女性",
        "value_proposition": "先量体再选衣",
        "brand_voice": ["短句"],
        "pain_points": [],
        "products_services": ["通勤套装"],
        "content_style": ["实拍"],
        "proof_points": [],
        "constraints": [],
        "goals": [],
        "platform_preferences": ["小红书"],
        "identity": {"所在城市": "杭州"},
    },
    "meta": {},
}

STRATEGY = {
    "goal": "到店率提升 30%",
    "audience": "38–50 岁职场女性",
    "success_metrics": ["到店率"],
    "message": "先量体再选衣",
    "positioning_angle": "版型顾问",
}

@pytest.fixture()
def client(db):
    return TestClient(create_app())

@pytest.fixture()
def ws_client(client: TestClient) -> dict:
    email = f"r{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.get("/api/v1/workspaces", headers=headers).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {**headers, "X-Workspace-Id": ws}}

def _brand_and_draft(c: dict) -> tuple[str, str]:
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    draft = c["client"].post(f"{base}/brands/{brand_id}/profiles", json={"profile_json": PROFILE}, headers=c["h"])
    assert draft.status_code == 201, draft.text
    return brand_id, draft.json()["id"]

def test_stale_brand_draft_save_is_rejected(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id, profile_id = _brand_and_draft(c)

    first = c["client"].patch(
        f"{base}/brands/{brand_id}/profiles/{profile_id}",
        json={"profile_json": PROFILE, "expected_revision": 0},
        headers=c["h"],
    )
    assert first.status_code == 200, first.text
    assert first.json()["revision"] == 1

    # Second editor still holds revision 0 — their save must not win silently.
    stale = c["client"].patch(
        f"{base}/brands/{brand_id}/profiles/{profile_id}",
        json={"profile_json": PROFILE, "expected_revision": 0},
        headers=c["h"],
    )
    assert stale.status_code == 409, stale.text
    details = stale.json()["error"]["details"]
    assert details == {"expected_revision": 0, "current_revision": 1}

    # With the fresh revision it succeeds.
    fresh = c["client"].patch(
        f"{base}/brands/{brand_id}/profiles/{profile_id}",
        json={"profile_json": PROFILE, "expected_revision": 1},
        headers=c["h"],
    )
    assert fresh.status_code == 200, fresh.text
    assert fresh.json()["revision"] == 2

def test_omitting_revision_keeps_old_clients_working(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id, profile_id = _brand_and_draft(c)
    r = c["client"].patch(
        f"{base}/brands/{brand_id}/profiles/{profile_id}", json={"profile_json": PROFILE}, headers=c["h"]
    )
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1

def test_stale_strategy_draft_save_is_rejected(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id, _ = _brand_and_draft(c)
    project_id = c["client"].post(
        f"{base}/projects", json={"brand_id": brand_id, "name": "冬季通勤"}, headers=c["h"]
    ).json()["id"]
    strategy = c["client"].post(
        f"{base}/projects/{project_id}/strategies", json={"strategy_json": STRATEGY}, headers=c["h"]
    )
    assert strategy.status_code == 201, strategy.text
    strategy_id = strategy.json()["id"]
    assert strategy.json()["revision"] == 0

    ok = c["client"].patch(
        f"{base}/projects/{project_id}/strategies/{strategy_id}",
        json={"strategy_json": STRATEGY, "expected_revision": 0},
        headers=c["h"],
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["revision"] == 1

    stale = c["client"].patch(
        f"{base}/projects/{project_id}/strategies/{strategy_id}",
        json={"strategy_json": STRATEGY, "expected_revision": 0},
        headers=c["h"],
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["error"]["details"]["current_revision"] == 1
