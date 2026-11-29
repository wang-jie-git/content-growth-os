"""Phase 9 P9-4 — authentication, authorization and secret exposure.

Each assertion here corresponds to a probe that was run against the live app; these
tests keep the guarantees from silently regressing.
"""

from __future__ import annotations

import datetime as dt
import uuid

import pytest
from fastapi.testclient import TestClient

from app.core import security
from app.main import app as shared_app


@pytest.fixture()
def owner() -> dict:
    client = TestClient(shared_app)
    email = f"s{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "owner", "workspace_name": "w"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


def test_requests_without_token_are_rejected() -> None:
    client = TestClient(shared_app)
    assert client.get("/api/v1/workspaces").status_code in (401, 403)


def test_forged_token_is_rejected() -> None:
    client = TestClient(shared_app)
    r = client.get("/api/v1/workspaces", headers={"Authorization": "Bearer a.b.c"})
    assert r.status_code in (401, 403)


def test_expired_token_is_rejected(owner) -> None:
    user_id = security.decode_token(owner["h"]["Authorization"].removeprefix("Bearer "), "access")
    expired = security._create_token(subject=str(user_id), token_type="access", ttl=dt.timedelta(seconds=-60))
    r = owner["client"].get("/api/v1/workspaces", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code in (401, 403)


def test_workspace_header_cannot_be_spoofed(owner) -> None:
    """The client-supplied workspace id alone is not authorization."""
    foreign = str(uuid.uuid4())
    r = owner["client"].get(
        f"/api/v1/workspaces/{foreign}/assets",
        headers={**owner["h"], "X-Workspace-Id": foreign},
    )
    assert r.status_code == 404


def test_responses_do_not_leak_secrets(owner) -> None:
    body = owner["client"].get(f"/api/v1/workspaces/{owner['ws']}/ai-tasks", headers=owner["h"]).text
    for needle in ("api_key", "apiKey", "sk-", "password_hash"):
        assert needle not in body, f"response leaked {needle}"


def test_upload_rejects_dangerous_types_and_oversize(owner) -> None:
    base = f"/api/v1/workspaces/{owner['ws']}/assets/upload-url"
    bad_type = owner["client"].post(
        base, json={"filename": "a.exe", "mime_type": "application/x-msdownload", "size_bytes": 10}, headers=owner["h"]
    )
    assert bad_type.status_code == 422
    huge = owner["client"].post(
        base, json={"filename": "big.png", "mime_type": "image/png", "size_bytes": 10**10}, headers=owner["h"]
    )
    assert huge.status_code == 422


def test_forged_storage_signature_is_rejected() -> None:
    client = TestClient(shared_app)
    r = client.put("/api/v1/storage/upload?key=ws/x/a.png&expires=1&sig=deadbeef", content=b"x")
    assert r.status_code == 422


def test_malformed_id_is_a_client_error_not_a_crash(owner) -> None:
    r = owner["client"].get("/api/v1/workspaces/not-a-uuid/assets", headers=owner["h"])
    assert r.status_code < 500


def test_viewer_is_read_only(owner) -> None:
    """A viewer must be able to read but never write."""
    import uuid as _uuid

    from app.core.security import hash_password
    from app.db.session import SessionLocal
    from app.domains.identity.models import User, WorkspaceMember

    db = SessionLocal()
    try:
        viewer = User(
            email=f"v{_uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("correct-horse-1"),
            display_name="只读",
        )
        db.add(viewer)
        db.flush()
        db.add(WorkspaceMember(workspace_id=_uuid.UUID(owner["ws"]), user_id=viewer.id, role="viewer"))
        db.commit()
        email = viewer.email
    finally:
        db.close()

    client = TestClient(shared_app)
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-horse-1"}).json()["access_token"]
    v = {"Authorization": f"Bearer {token}", "X-Workspace-Id": owner["ws"]}
    ws = owner["ws"]

    assert client.get(f"/api/v1/workspaces/{ws}/brands", headers=v).status_code == 200
    assert client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "X"}, headers=v).status_code == 403
    assert (
        client.post(
            f"/api/v1/workspaces/{ws}/knowledge",
            json={"scope_type": "workspace", "category": "creative", "title": "t", "body": "b"},
            headers=v,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/workspaces/{ws}/knowledge/{uuid.uuid4()}/status", json={"status": "approved"}, headers=v
        ).status_code
        == 403
    )
    assert (
        client.post(f"/api/v1/workspaces/{ws}/metrics/commit", json={"platform": "douyin", "rows": []}, headers=v).status_code
        == 403
    )
