"""Account settings (blueprint §6.12): profile edit and the workspace audit trail."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.domains.identity.models import User, WorkspaceMember
from app.main import app as shared_app


def _account(client: TestClient, label: str) -> tuple[str, dict[str, str]]:
    email = f"{label}{uuid.uuid4().hex[:10]}@example.com"
    tokens = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "workspace_name": f"{label} 工作区"},
    ).json()
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tokens['access_token']}"}).json()["items"][0][
        "workspace"
    ]["id"]
    return ws, {"Authorization": f"Bearer {tokens['access_token']}", "X-Workspace-Id": ws}


def test_profile_display_name_is_editable_and_blank_becomes_null() -> None:
    client = TestClient(shared_app)
    _, h = _account(client, "profile")
    r = client.patch("/api/v1/auth/me", json={"display_name": "  主理人  "}, headers=h)
    assert r.status_code == 200, r.text
    assert r.json()["display_name"] == "主理人"
    assert client.get("/api/v1/auth/me", headers=h).json()["user"]["display_name"] == "主理人"
    blank = client.patch("/api/v1/auth/me", json={"display_name": "   "}, headers=h)
    assert blank.status_code == 200
    assert blank.json()["display_name"] is None


def test_audit_trail_is_workspace_scoped_and_admin_only() -> None:
    client = TestClient(shared_app)
    ws, h = _account(client, "audit")
    r = client.get(f"/api/v1/workspaces/{ws}/audit-events", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert any(e["action"] == "workspace.created" for e in body["items"])
    assert body["total"] >= 1
    assert body["items"][0]["metadata"] == {}

    # The second account's activity must never leak into the first account's trail.
    ws2, h2 = _account(client, "other")
    assert client.post(f"/api/v1/workspaces/{ws2}/brands", json={"name": "另一个品牌"}, headers=h2).status_code == 201
    first_ids = {e["id"] for e in client.get(f"/api/v1/workspaces/{ws}/audit-events?limit=100", headers=h).json()["items"]}
    second_ids = {e["id"] for e in client.get(f"/api/v1/workspaces/{ws2}/audit-events?limit=100", headers=h2).json()["items"]}
    assert first_ids and second_ids and first_ids.isdisjoint(second_ids)

    # Admin-only: demote the owner to viewer, and a mismatched header must also be rejected.
    with SessionLocal() as db:
        me = client.get("/api/v1/auth/me", headers=h).json()["user"]
        user = db.scalar(select(User).where(User.email == me["email"]))
        member = db.scalar(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == uuid.UUID(ws), WorkspaceMember.user_id == user.id
            )
        )
        member.role = "viewer"
        db.commit()
    assert client.get(f"/api/v1/workspaces/{ws}/audit-events", headers=h).status_code == 403
    mismatch = client.get(f"/api/v1/workspaces/{ws}/audit-events", headers={**h, "X-Workspace-Id": ws2})
    assert mismatch.status_code == 403
