"""Redline 12 gates — stale work cannot be approved, scheduled, or cleared for publish.

Strategy approval and publishing readiness are exercised over HTTP (that is how an
operator meets them). Content approval sits behind a review record and a five-step state
machine, so it is driven at the service layer where the guard actually lives.
"""

from __future__ import annotations

import copy
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core.errors import Conflict
from app.domains.content import service as content_service
from app.main import create_app

PROFILE_V1 = {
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

STRATEGY = {
    "goal": "到店率提升 30%",
    "audience": "38–50 岁职场女性",
    "success_metrics": ["到店率", "客单价"],
    "message": "先量体再选衣",
    "positioning_angle": "版型顾问",
}

def _profile_v2() -> dict:
    """A genuinely different positioning, so the change is real, not cosmetic."""
    profile = copy.deepcopy(PROFILE_V1)
    profile["dna"]["positioning"] = "为 30+ 通勤女性做「少而准」的基础款衣橱顾问"
    profile["dna"]["value_proposition"] = "一年只买 8 件的搭配体系"
    return profile

@pytest.fixture()
def client(db):
    return TestClient(create_app())

@pytest.fixture()
def ws_client(client: TestClient) -> dict:
    email = f"g{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    ws = client.get("/api/v1/workspaces", headers=headers).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "user": me.json()["user"]["id"], "h": {**headers, "X-Workspace-Id": ws}}

def _approve_profile(c: dict, brand_id: str, profile: dict) -> dict:
    base = f"/api/v1/workspaces/{c['ws']}/brands/{brand_id}/profiles"
    r = c["client"].post(base, json={"profile_json": profile}, headers=c["h"])
    assert r.status_code == 201, r.text
    a = c["client"].post(f"{base}/{r.json()['id']}/approve", json={}, headers=c["h"])
    assert a.status_code == 200, a.text
    return a.json()

def _brand_and_project(c: dict) -> tuple[str, str]:
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    _approve_profile(c, brand_id, PROFILE_V1)
    project = c["client"].post(f"{base}/projects", json={"brand_id": brand_id, "name": "冬季通勤"}, headers=c["h"])
    assert project.status_code == 201, project.text
    return brand_id, project.json()["id"]

def _content(c: dict, project_id: str) -> str:
    base = f"/api/v1/workspaces/{c['ws']}"
    t = c["client"].post(
        f"{base}/projects/{project_id}/topics",
        json={"title": "为什么试十件没一件合适", "format": "short_video"},
        headers=c["h"],
    )
    assert t.status_code == 201, t.text
    topic_id = t.json()["id"]
    c["client"].post(f"{base}/topics/{topic_id}/status", json={"status": "selected"}, headers=c["h"])
    ct = c["client"].post(f"{base}/topics/{topic_id}/content", json={}, headers=c["h"])
    assert ct.status_code == 201, ct.text
    return ct.json()["id"]

def test_stale_strategy_cannot_be_approved(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id, project_id = _brand_and_project(c)

    s = c["client"].post(
        f"{base}/projects/{project_id}/strategies", json={"strategy_json": STRATEGY}, headers=c["h"]
    )
    assert s.status_code == 201, s.text
    strategy_id = s.json()["id"]

    _approve_profile(c, brand_id, _profile_v2())

    blocked = c["client"].post(
        f"{base}/projects/{project_id}/strategies/{strategy_id}/approve", json={}, headers=c["h"]
    )
    assert blocked.status_code == 409, blocked.text
    body = blocked.json()["error"]
    assert "品牌" in body["message"]
    marks = body["details"]["stale_marks"]
    assert len(marks) == 1
    assert marks[0]["object_type"] == "project_strategy"
    # The 409 must name the change, not just leak an internal id.
    assert marks[0]["event_summary"] == "品牌 DNA 升级 v1 → v2"

    cleared = c["client"].post(
        f"{base}/stale-marks/{marks[0]['mark_id']}/clear",
        json={"basis": "已核对：策略目标与受众未变，仅定位措辞调整"},
        headers=c["h"],
    )
    assert cleared.status_code == 200, cleared.text
    ok = c["client"].post(f"{base}/projects/{project_id}/strategies/{strategy_id}/approve", json={}, headers=c["h"])
    assert ok.status_code == 200, ok.text

def test_stale_content_cannot_be_approved(db, ws_client: dict) -> None:
    c = ws_client
    brand_id, project_id = _brand_and_project(c)
    content_id = _content(c, project_id)

    # Approval is only reachable from review; park it there before the DNA changes.
    db.execute(__import__("sqlalchemy").text("update contents set status = 'review' where id = :i"), {"i": content_id})
    db.commit()

    _approve_profile(c, brand_id, _profile_v2())

    with pytest.raises(Conflict) as exc:
        content_service.change_status(
            db,
            workspace_id=uuid.UUID(c["ws"]),
            content_id=uuid.UUID(content_id),
            user_id=uuid.UUID(c["user"]),
            target="approved",
        )
    details = exc.value.details
    assert "stale_marks" in details
    assert details["stale_marks"][0]["object_type"] == "content"
    assert details["stale_marks"][0]["event_summary"] == "品牌 DNA 升级 v1 → v2"

def test_readiness_reports_stale_as_blocking(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id, project_id = _brand_and_project(c)
    content_id = _content(c, project_id)

    before = c["client"].get(f"{base}/contents/{content_id}/readiness", headers=c["h"])
    assert before.status_code == 200, before.text
    assert all(ch["key"] != "stale" for ch in before.json()["checks"])
    assert before.json().get("stale_marks") is None

    _approve_profile(c, brand_id, _profile_v2())

    after = c["client"].get(f"{base}/contents/{content_id}/readiness", headers=c["h"]).json()
    stale = [ch for ch in after["checks"] if ch["key"] == "stale"]
    assert stale and stale[0]["ok"] is False and stale[0]["blocking"] is True
    assert after["ready"] is False
    assert any("变更后已重新核对" in b for b in after["blockers"])
    assert after["stale_marks"][0]["event_summary"] == "品牌 DNA 升级 v1 → v2"

def test_stale_content_cannot_be_scheduled(db, ws_client: dict) -> None:
    """Marks created *after* approval must still stop the schedule step."""
    c = ws_client
    brand_id, project_id = _brand_and_project(c)
    content_id = _content(c, project_id)
    cid = uuid.UUID(content_id)
    ws = uuid.UUID(c["ws"])
    uid = uuid.UUID(c["user"])

    # Walk to approved before any DNA change, so the mark appears post-approval.
    from app.domains.content.models import Content
    from app.workflows.definitions import CONTENT_TRANSITIONS

    db.execute(__import__("sqlalchemy").text("update contents set status = 'approved' where id = :i"), {"i": content_id})
    db.commit()
    assert "scheduled" in CONTENT_TRANSITIONS["approved"]
    assert db.get(Content, cid) is not None

    _approve_profile(c, brand_id, _profile_v2())

    with pytest.raises(Conflict) as exc:
        content_service.change_status(db, workspace_id=ws, content_id=cid, user_id=uid, target="scheduled")
    assert "stale_marks" in exc.value.details
