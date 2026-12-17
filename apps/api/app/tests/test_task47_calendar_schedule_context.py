"""The calendar planner must plan over counted facts, not an empty context (task 4.7)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.ai.agent_registry import AGENTS
from app.ai.orchestration.sections import load_schedule_section
from app.main import create_app

PROFILE = {
    "dna": {
        "positioning": "版型顾问店",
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
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.get("/api/v1/workspaces", headers=headers).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {**headers, "X-Workspace-Id": ws}}

def _project(c: dict) -> str:
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    draft = c["client"].post(f"{base}/brands/{brand_id}/profiles", json={"profile_json": PROFILE}, headers=c["h"])
    c["client"].post(f"{base}/brands/{brand_id}/profiles/{draft.json()['id']}/approve", json={}, headers=c["h"])
    return c["client"].post(f"{base}/projects", json={"brand_id": brand_id, "name": "冬季"}, headers=c["h"]).json()["id"]

def _content(c: dict, project_id: str, title: str) -> str:
    base = f"/api/v1/workspaces/{c['ws']}"
    topic = c["client"].post(
        f"{base}/projects/{project_id}/topics", json={"title": title, "format": "short_video"}, headers=c["h"]
    ).json()["id"]
    c["client"].post(f"{base}/topics/{topic}/status", json={"status": "selected"}, headers=c["h"])
    return c["client"].post(f"{base}/topics/{topic}/content", json={}, headers=c["h"]).json()["id"]

def test_calendar_planner_declares_schedule_section() -> None:
    spec = AGENTS["calendar_planner"]
    assert "schedule" in spec.context_profile["sections"], "planner 没有负载数据就只能编日程"

def test_schedule_counts_real_dates(db, ws_client: dict) -> None:
    c = ws_client
    project_id = _project(c)
    content_id = _content(c, project_id, "试十件退八件")

    shoot_at = (datetime.now(UTC) + timedelta(days=2)).replace(hour=3, minute=0, second=0, microsecond=0)
    patched = c["client"].patch(
        f"/api/v1/workspaces/{c['ws']}/contents/{content_id}",
        json={"planned_shoot_at": shoot_at.isoformat()},
        headers=c["h"],
    )
    assert patched.status_code == 200, patched.text

    section = load_schedule_section(db, uuid.UUID(c["ws"]), uuid.UUID(project_id))
    days = section["load_per_day"]
    key = shoot_at.date().isoformat()
    assert days[key]["shoot"] == 1
    assert any(e["content_id"] == content_id and e["kind"] == "shoot" for e in section["scheduled_events"])

def test_schedule_reports_backlog_of_unscheduled_work(db, ws_client: dict) -> None:
    c = ws_client
    project_id = _project(c)
    content_id = _content(c, project_id, "版型实测")

    section = load_schedule_section(db, uuid.UUID(c["ws"]), uuid.UUID(project_id))
    # A draft is not backlog: only work that could actually be scheduled counts.
    assert all(item["content_id"] != content_id for item in section["backlog"]["items"])

    # Park it in an approved-but-unscheduled state; the state machine itself is covered
    # elsewhere, this test only cares how the planner counts backlog.
    import sqlalchemy as sa

    db.execute(sa.text("update contents set status = 'approved' where id = :i"), {"i": content_id})
    db.commit()
    section = load_schedule_section(db, uuid.UUID(c["ws"]), uuid.UUID(project_id))
    assert any(item["content_id"] == content_id for item in section["backlog"]["items"])

def test_capacity_is_reported_unknown_not_guessed(db, ws_client: dict) -> None:
    c = ws_client
    project_id = _project(c)
    section = load_schedule_section(db, uuid.UUID(c["ws"]), uuid.UUID(project_id))
    assert section["capacity"]["per_week"] is None
    assert section["capacity"]["source"] == "unset"
    assert "不得假设" in section["capacity"]["note"]

def test_schedule_section_is_workspace_scoped(db, ws_client: dict) -> None:
    c = ws_client
    project_id = _project(c)
    _content(c, project_id, "只属于这个工作区")

    other = c["client"].post(
        "/api/v1/auth/register",
        json={
            "email": f"o{uuid.uuid4().hex[:10]}@example.com",
            "password": "correct-horse-1",
            "display_name": "别人",
            "workspace_name": "别家",
        },
    ).json()["access_token"]
    other_ws = c["client"].get("/api/v1/workspaces", headers={"Authorization": f"Bearer {other}"}).json()["items"][0][
        "workspace"
    ]["id"]

    section = load_schedule_section(db, uuid.UUID(other_ws), None)
    assert section["backlog"]["count"] == 0
    assert section["scheduled_events"] == []
