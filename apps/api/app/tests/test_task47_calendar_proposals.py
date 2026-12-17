"""Calendar proposals must stay proposals until an operator ticks them (task 4.7)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.domains.ai_runtime.models import AgentTask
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

OUTPUT = {
    "summary": "按两周一更排四条",
    "items": [
        {
            "scheduled_date": "2027-01-05",
            "content_type": "short_video",
            "theme": "试十件退八件的真相",
            "pillar_key": "fit",
            "production_notes": "外景，需晴天",
            "is_proposal": True,
        },
        {
            "scheduled_date": "2027-01-12",
            "content_type": "image_text",
            "theme": "通勤三件套搭配",
            "pillar_key": "outfit",
            "production_notes": "室内可拍",
            "is_proposal": True,
        },
    ],
    "cadence": "两周一更",
    "conflicts": ["1 月中旬与春节拍摄冲突"],
    "missing_information": ["每周产能未登记"],
    "warnings": [],
}

@pytest.fixture()
def client(db):
    return TestClient(create_app())

@pytest.fixture()
def ws_client(client: TestClient) -> dict:
    email = f"p{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.get("/api/v1/workspaces", headers=headers).json()["items"][0]["workspace"]["id"]
    me = client.get("/api/v1/auth/me", headers=headers).json()["user"]["id"]
    return {"client": client, "ws": ws, "user": me, "h": {**headers, "X-Workspace-Id": ws}}

def _project(c: dict) -> str:
    base = f"/api/v1/workspaces/{c['ws']}"
    brand_id = c["client"].post(f"{base}/brands", json={"name": "远山如"}, headers=c["h"]).json()["id"]
    draft = c["client"].post(f"{base}/brands/{brand_id}/profiles", json={"profile_json": PROFILE}, headers=c["h"])
    c["client"].post(f"{base}/brands/{brand_id}/profiles/{draft.json()['id']}/approve", json={}, headers=c["h"])
    return c["client"].post(f"{base}/projects", json={"brand_id": brand_id, "name": "冬季"}, headers=c["h"]).json()["id"]

def _task(db, workspace_id: str, user_id: str) -> str:
    task = AgentTask(
        workspace_id=uuid.UUID(workspace_id),
        agent_key="calendar_planner",
        task_type="calendar_plan",
        status="succeeded",
        artifact_type="calendar_plan_proposal",
        output_json=OUTPUT,
        created_by=uuid.UUID(user_id),
    )
    db.add(task)
    db.commit()
    return str(task.id)

def test_proposal_is_listed_but_not_applied(db, ws_client: dict) -> None:
    c = ws_client
    _project(c)
    task_id = _task(db, c["ws"], c["user"])

    r = c["client"].get(f"/api/v1/workspaces/{c['ws']}/calendar/proposals", headers=c["h"])
    assert r.status_code == 200, r.text
    rows = r.json()
    assert len(rows) == 1
    assert rows[0]["task_id"] == task_id
    assert len(rows[0]["items"]) == 2
    assert all(item["already_applied"] is False for item in rows[0]["items"])
    # Conflicts and gaps must reach the operator, not be swallowed.
    assert rows[0]["conflicts"] == ["1 月中旬与春节拍摄冲突"]
    assert rows[0]["missing_information"] == ["每周产能未登记"]

def test_applying_only_ticked_items(db, ws_client: dict) -> None:
    c = ws_client
    project_id = _project(c)
    task_id = _task(db, c["ws"], c["user"])

    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/calendar/proposals/{task_id}/apply",
        json={"project_id": project_id, "indexes": [1]},
        headers=c["h"],
    )
    assert r.status_code == 200, r.text
    created = r.json()["created"]
    assert len(created) == 1
    assert created[0]["title"] == "通勤三件套搭配"
    assert created[0]["content_type"] == "carousel"
    assert created[0]["planned_publish_at"].startswith("2027-01-12")

    listed = c["client"].get(f"/api/v1/workspaces/{c['ws']}/calendar/proposals", headers=c["h"]).json()[0]
    assert [item["already_applied"] for item in listed["items"]] == [False, True]

def test_applying_same_item_twice_does_not_duplicate(db, ws_client: dict) -> None:
    c = ws_client
    project_id = _project(c)
    task_id = _task(db, c["ws"], c["user"])
    body = {"project_id": project_id, "indexes": [0]}
    first = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/calendar/proposals/{task_id}/apply", json=body, headers=c["h"]
    )
    assert first.status_code == 200, first.text
    again = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/calendar/proposals/{task_id}/apply", json=body, headers=c["h"]
    )
    assert again.status_code == 409, again.text

def test_empty_selection_is_rejected(db, ws_client: dict) -> None:
    c = ws_client
    project_id = _project(c)
    task_id = _task(db, c["ws"], c["user"])
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/calendar/proposals/{task_id}/apply",
        json={"project_id": project_id, "indexes": []},
        headers=c["h"],
    )
    assert r.status_code in (400, 422), r.text

def test_vague_date_stays_undated(db, ws_client: dict) -> None:
    """A suggestion like "下次上新前" must not become a made-up date."""
    c = ws_client
    project_id = _project(c)
    vague = dict(OUTPUT)
    vague["items"] = [{**OUTPUT["items"][0], "scheduled_date": "下次上新前"}]
    task = AgentTask(
        workspace_id=uuid.UUID(c["ws"]),
        agent_key="calendar_planner",
        task_type="calendar_plan",
        status="succeeded",
        artifact_type="calendar_plan_proposal",
        output_json=vague,
        created_by=uuid.UUID(c["user"]),
    )
    db.add(task)
    db.commit()

    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/calendar/proposals/{task.id}/apply",
        json={"project_id": project_id, "indexes": [0]},
        headers=c["h"],
    )
    assert r.status_code == 200, r.text
    assert r.json()["created"][0]["planned_publish_at"] is None
