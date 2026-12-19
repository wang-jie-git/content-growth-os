"""Platform-format generation must use the operator's explicit target platform."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.db import session as session_module
from app.domains.ai_runtime.models import AgentTask
from app.main import app as shared_app


def _ctx(platform: str) -> dict:
    client = TestClient(shared_app)
    email = f"p{uuid.uuid4().hex[:10]}@example.com"
    token = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "correct-horse-1",
            "display_name": "平台验证",
            "workspace_name": "平台格式切换工作区",
        },
    ).json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    bid = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "验证品牌"}, headers=h).json()["id"]
    pid = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": bid, "name": "平台格式项目", "objective": "leads", "primary_platform": platform},
        headers=h,
    ).json()["id"]
    topic = client.post(
        f"/api/v1/workspaces/{ws}/projects/{pid}/topics",
        json={"title": "可切换平台的内容", "premise": "同一内容发往不同平台"},
        headers=h,
    ).json()
    client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/status", json={"status": "selected"}, headers=h)
    content = client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/content", json={}, headers=h).json()
    return {"client": client, "ws": ws, "h": h, "content_id": content["id"], "pid": pid}


def test_generate_platform_copy_accepts_explicit_target_platform(db) -> None:
    c = _ctx("douyin")
    client, ws, h, content_id = c["client"], c["ws"], c["h"], c["content_id"]
    r = client.post(
        f"/api/v1/workspaces/{ws}/contents/{content_id}/generate-platform-copy",
        json={"platform": "tiktok"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    plan = body["plan"] if "plan" in body else body
    assert "目标平台：tiktok" in plan["objective"]
    updated = client.get(f"/api/v1/workspaces/{ws}/contents/{content_id}", headers=h).json()
    assert updated["content"]["platform"] == "tiktok"

    plan_id = plan["id"]
    approved = client.post(f"/api/v1/workspaces/{ws}/plans/{plan_id}/approve", json={}, headers=h)
    assert approved.status_code == 200, approved.text
    approved_body = approved.json()
    nodes = approved_body["nodes"]
    format_node = next(n for n in nodes if n.get("task_type") == "platform_format")
    task_id = format_node.get("task_id") or format_node["id"]
    session = session_module.SessionLocal()
    try:
        task = session.query(AgentTask).filter(AgentTask.id == task_id).one()
        assert task.input_json["target_platform"] == "tiktok"
    finally:
        session.close()
