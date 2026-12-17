"""Redline 12 — brand DNA change flags the work built on the older DNA (ADR-0042)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

PROFILE = {
    "dna": {
        "positioning": "为 35+ 职场女性做「一次买对」的版型顾问店",
        "audience": "38–50 岁职场女性",
        "value_proposition": "先量体再选衣",
        "brand_voice": ["短句"],
        "pain_points": [],
        "products_services": ["通勤套装"],
        "content_style": ["店内实拍"],
        "proof_points": [],
        "constraints": [],
        "goals": [],
        "platform_preferences": ["小红书"],
        "identity": {"所在城市": "杭州"},
    },
    "meta": {},
}

@pytest.fixture()
def client(db):
    return TestClient(create_app())

@pytest.fixture()
def ws_client(client: TestClient) -> dict:
    email = f"s{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}

def _approve_profile(c: dict, brand_id: str) -> dict:
    base = f"/api/v1/workspaces/{c['ws']}/brands/{brand_id}/profiles"
    r = c["client"].post(base, json={"profile_json": PROFILE}, headers=c["h"])
    assert r.status_code == 201, r.text
    profile = r.json()
    a = c["client"].post(f"{base}/{profile['id']}/approve", json={}, headers=c["h"])
    assert a.status_code == 200, a.text
    return a.json()

def _seed_derived_work(c: dict, brand_id: str) -> tuple[str, str, str]:
    """A project, a strategy and a topic→content, all built while DNA is v1."""
    base = f"/api/v1/workspaces/{c['ws']}"
    r = c["client"].post(f"{base}/projects", json={"brand_id": brand_id, "name": "冬季通勤"}, headers=c["h"])
    assert r.status_code == 201, r.text
    project_id = r.json()["id"]

    s = c["client"].post(
        f"{base}/projects/{project_id}/strategies", json={"strategy_json": {"goal": "到店率"}}, headers=c["h"]
    )
    assert s.status_code == 201, s.text
    strategy_id = s.json()["id"]

    t = c["client"].post(
        f"{base}/projects/{project_id}/topics",
        json={"title": "为什么试十件没一件合适", "format": "short_video"},
        headers=c["h"],
    )
    assert t.status_code == 201, t.text
    topic_id = t.json()["id"]
    st = c["client"].post(f"{base}/topics/{topic_id}/status", json={"status": "selected"}, headers=c["h"])
    assert st.status_code == 200, st.text
    ct = c["client"].post(f"{base}/topics/{topic_id}/content", json={}, headers=c["h"])
    assert ct.status_code == 201, ct.text
    return project_id, strategy_id, ct.json()["id"]

def test_dna_upgrade_marks_strategy_and_content(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    assert _approve_profile(c, brand_id)["version"] == 1

    _, strategy_id, content_id = _seed_derived_work(c, brand_id)

    assert _approve_profile(c, brand_id)["version"] == 2

    marks = c["client"].get(f"{base}/stale-marks", headers=c["h"]).json()
    assert len(marks) == 2, marks
    by_object = {m["object_id"]: m for m in marks}
    assert by_object[strategy_id]["object_type"] == "project_strategy"
    assert by_object[content_id]["object_type"] == "content"
    for mark in marks:
        assert mark["status"] == "needs_recheck"
        assert "v1" in mark["reason"] and "v2" in mark["reason"]
        # The reason must name the change, not just hand back a UUID.
        assert mark["event_summary"] == "品牌 DNA 升级 v1 → v2"

def test_clearing_requires_a_stated_basis(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    _approve_profile(c, brand_id)
    _seed_derived_work(c, brand_id)
    _approve_profile(c, brand_id)
    mark = c["client"].get(f"{base}/stale-marks", headers=c["h"]).json()[0]

    empty = c["client"].post(f"{base}/stale-marks/{mark['id']}/clear", json={"basis": ""}, headers=c["h"])
    assert empty.status_code == 422

    ok = c["client"].post(
        f"{base}/stale-marks/{mark['id']}/clear",
        json={"basis": "已核对：脚本只引用旧版版型段，本片不涉及"},
        headers=c["h"],
    )
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["status"] == "cleared"
    assert body["cleared_basis"].startswith("已核对")

    # A cleared mark is retained, not deleted, so the history stays auditable.
    open_ids = [m["id"] for m in c["client"].get(f"{base}/stale-marks", headers=c["h"]).json()]
    assert mark["id"] not in open_ids
    cleared_ids = [m["id"] for m in c["client"].get(f"{base}/stale-marks?status=cleared", headers=c["h"]).json()]
    assert cleared_ids == [mark["id"]]

def test_reapproving_same_version_does_not_cascade(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    profile = _approve_profile(c, brand_id)
    _seed_derived_work(c, brand_id)

    again = c["client"].post(f"{base}/brands/{brand_id}/profiles/{profile['id']}/approve", json={}, headers=c["h"])
    assert again.status_code == 200, again.text
    assert c["client"].get(f"{base}/stale-marks", headers=c["h"]).json() == []

def test_second_dna_upgrade_does_not_pile_up_marks(ws_client: dict) -> None:
    """Already-blocked work is not re-marked until the first mark is re-checked."""
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    _approve_profile(c, brand_id)
    _seed_derived_work(c, brand_id)

    _approve_profile(c, brand_id)  # v2 → 2 marks
    assert len(c["client"].get(f"{base}/stale-marks", headers=c["h"]).json()) == 2

    _approve_profile(c, brand_id)  # v3 → still un-rechecked, so no new marks
    assert len(c["client"].get(f"{base}/stale-marks", headers=c["h"]).json()) == 2

    for mark in c["client"].get(f"{base}/stale-marks", headers=c["h"]).json():
        cleared = c["client"].post(
            f"{base}/stale-marks/{mark['id']}/clear", json={"basis": "人工核对通过"}, headers=c["h"]
        )
        assert cleared.status_code == 200, cleared.text

    _approve_profile(c, brand_id)  # v4 → the gate is re-armed
    assert len(c["client"].get(f"{base}/stale-marks", headers=c["h"]).json()) == 2

def test_unknown_provenance_is_surfaced_not_guessed(db, ws_client: dict) -> None:
    """Rows created before provenance existed are flagged with an honest reason."""
    import sqlalchemy as sa

    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    _approve_profile(c, brand_id)
    _, strategy_id, _ = _seed_derived_work(c, brand_id)

    db.execute(sa.text("update project_strategies set source_dna_version = null where id = :i"), {"i": strategy_id})
    db.commit()

    _approve_profile(c, brand_id)
    marks = c["client"].get(f"{base}/stale-marks", headers=c["h"]).json()
    unknown = [m for m in marks if m["object_id"] == strategy_id]
    assert unknown, marks
    assert "版本未记录" in unknown[0]["reason"]

def test_marks_are_workspace_isolated(ws_client: dict) -> None:
    """One workspace's stale marks never leak into another's list."""
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    _approve_profile(c, brand_id)
    _seed_derived_work(c, brand_id)
    _approve_profile(c, brand_id)
    assert len(c["client"].get(f"{base}/stale-marks", headers=c["h"]).json()) == 2

    other = c["client"].post(
        "/api/v1/auth/register",
        json={
            "email": f"t{uuid.uuid4().hex[:10]}@example.com",
            "password": "correct-horse-1",
            "display_name": "别人",
            "workspace_name": "别家",
        },
    )
    assert other.status_code == 201, other.text
    other_token = other.json()["access_token"]
    other_ws = c["client"].get(
        "/api/v1/workspaces", headers={"Authorization": f"Bearer {other_token}"}
    ).json()["items"][0]["workspace"]["id"]
    other_headers = {"Authorization": f"Bearer {other_token}", "X-Workspace-Id": other_ws}
    assert c["client"].get(f"/api/v1/workspaces/{other_ws}/stale-marks", headers=other_headers).json() == []
