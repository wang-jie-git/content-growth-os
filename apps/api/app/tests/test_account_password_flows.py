"""Password reset and change-password account flows (ADR-0040)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.domains.identity.models import User
from app.main import app as shared_app


def _account(client: TestClient, label: str) -> tuple[str, str, dict[str, str], str]:
    email = f"{label}{uuid.uuid4().hex[:10]}@example.com"
    password = "correct-horse-1"
    tokens = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "workspace_name": f"{label} 工作区"},
    ).json()
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tokens['access_token']}"}).json()["items"][0][
        "workspace"
    ]["id"]
    return email, password, {"Authorization": f"Bearer {tokens['access_token']}", "X-Workspace-Id": ws}, tokens["refresh_token"]


def test_change_password_rejects_wrong_current_and_updates_hash() -> None:
    client = TestClient(shared_app)
    email, password, headers, _refresh_before = _account(client, "chpwd")

    bad = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "wrong-password", "new_password": "new-horse-2"},
        headers=headers,
    )
    assert bad.status_code == 401, bad.text

    ok = client.post(
        "/api/v1/auth/change-password",
        json={"current_password": password, "new_password": "new-horse-2"},
        headers=headers,
    )
    assert ok.status_code == 200, ok.text
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "new-horse-2"}).status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": email, "password": password}).status_code == 401


def test_password_reset_is_single_use_and_audit_link_works(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(shared_app)
    email, _password, headers, refresh_before = _account(client, "reset")
    ws = headers["X-Workspace-Id"]
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "app.domains.identity.service.send_password_reset_email",
        lambda *, to_email, link: sent.append((to_email, link)),
    )

    req = client.post("/api/v1/auth/password-reset/request", json={"email": email})
    assert req.status_code == 200, req.text
    assert "如果该邮箱存在" in req.json()["message"]

    assert len(sent) == 1
    link = sent[0][1]
    assert link.startswith(get_settings().password_reset_base_url)
    token = link.split("token=", 1)[1]

    confirm = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "reset-horse-3"},
    )
    assert confirm.status_code == 200, confirm.text
    assert client.post("/api/v1/auth/login", json={"email": email, "password": "reset-horse-3"}).status_code == 200

    replay = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "another-horse-4"},
    )
    assert replay.status_code == 422, replay.text
    # Password reset must revoke refresh tokens issued before the reset.
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_before}).status_code == 401
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        assert user is not None
        assert client.post("/api/v1/auth/login", json={"email": email, "password": "another-horse-4"}).status_code == 401

    events = client.get(f"/api/v1/workspaces/{ws}/audit-events?limit=100", headers=headers).json()["items"]
    assert any(e["action"] == "account.password_reset_requested" for e in events)
    assert all("token" not in str(e["metadata"]) and "delivery_link" not in str(e["metadata"]) for e in events)


def test_password_reset_for_unknown_email_is_indistinguishable(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(shared_app)
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "app.domains.identity.service.send_password_reset_email",
        lambda *, to_email, link: sent.append((to_email, link)),
    )
    unknown = f"missing{uuid.uuid4().hex[:10]}@example.com"
    response = client.post("/api/v1/auth/password-reset/request", json={"email": unknown})
    assert response.status_code == 200
    assert response.json()["message"] == "如果该邮箱存在，重置链接已发送到邮箱"
    assert sent == []
