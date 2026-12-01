"""ADR-0024: add registered accounts to a workspace and change non-owner roles."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app as shared_app


def _account(client: TestClient, label: str) -> tuple[str, dict[str, str], str]:
    email = f"member-{label}-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "workspace_name": f"{label} 的工作区"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    h = {"Authorization": f"Bearer {token}"}
    ws = client.get("/api/v1/workspaces", headers=h).json()["items"][0]["workspace"]["id"]
    return ws, {**h, "X-Workspace-Id": ws}, email


def test_owner_adds_registered_member_and_changes_role() -> None:
    client = TestClient(shared_app)
    ws, owner_h, _ = _account(client, "owner")
    _member_ws, _, member_email = _account(client, "editor")

    members_url = f"/api/v1/workspaces/{ws}/members"
    missing = client.post(members_url, json={"email": "unknown@example.com", "role": "editor"}, headers=owner_h)
    assert missing.status_code == 404

    added = client.post(members_url, json={"email": member_email, "role": "editor"}, headers=owner_h)
    assert added.status_code == 201, added.text
    user_id = added.json()["user_id"]
    assert added.json()["role"] == "editor"
    duplicate = client.post(members_url, json={"email": member_email, "role": "viewer"}, headers=owner_h)
    assert duplicate.status_code == 409

    member_login = client.post("/api/v1/auth/login", json={"email": member_email, "password": "correct-horse-1"})
    member_h = {"Authorization": f"Bearer {member_login.json()['access_token']}", "X-Workspace-Id": ws}
    assert client.get(f"/api/v1/workspaces/{ws}", headers=member_h).status_code == 200
    assert client.get(members_url, headers=member_h).status_code == 403

    changed = client.patch(f"{members_url}/{user_id}", json={"role": "viewer"}, headers=owner_h)
    assert changed.status_code == 200, changed.text
    assert changed.json()["role"] == "viewer"
    assert client.get(members_url, headers=owner_h).json()["total"] == 2
    audit = client.get(f"/api/v1/workspaces/{ws}/audit-events?action=member.role_changed", headers=owner_h)
    assert audit.json()["total"] == 1


def test_member_management_enforces_owner_boundary_and_roles() -> None:
    client = TestClient(shared_app)
    ws, owner_h, _ = _account(client, "owner2")
    _other_ws, other_h, admin_email = _account(client, "admin")
    members_url = f"/api/v1/workspaces/{ws}/members"
    added = client.post(members_url, json={"email": admin_email, "role": "admin"}, headers=owner_h)
    assert added.status_code == 201

    assert client.post(members_url, json={"email": "x@example.com", "role": "owner"}, headers=owner_h).status_code == 422
    members = client.get(members_url, headers=owner_h).json()["items"]
    owner_id = next(m["user_id"] for m in members if m["role"] == "owner")
    self_role = client.patch(f"{members_url}/{owner_id}", json={"role": "editor"}, headers=owner_h)
    assert self_role.status_code == 403

    # admin's token from their own registration can now read this workspace, but cannot grant admin.
    admin_token = other_h["Authorization"]
    admin_here = {"Authorization": admin_token, "X-Workspace-Id": ws}
    assert client.get(members_url, headers=admin_here).status_code == 200
    unknown_email = f"nobody-{uuid.uuid4().hex[:6]}@example.com"
    assert client.post(members_url, json={"email": unknown_email, "role": "editor"}, headers=admin_here).status_code == 404
    assert client.patch(f"{members_url}/{owner_id}", json={"role": "admin"}, headers=admin_here).status_code == 403
