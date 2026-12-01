"""§6.12 workspace export: real business data, no leaks, RBAC and tenant isolation."""

from __future__ import annotations

import json
import uuid

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.domains.identity.models import AuditEvent, WorkspaceMember
from app.main import app as shared_app
from app.tests.test_phase5_content import GOOD_SCRIPT
from app.tests.test_phase5_content import content_ctx as content_ctx


def _register(client: TestClient) -> tuple[str, str, dict[str, str]]:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"export-{uuid.uuid4().hex[:10]}@example.com",
            "password": "correct-horse-1",
            "workspace_name": "导出隔离工作区",
        },
    )
    assert response.status_code in (200, 201), response.text
    token = response.json()["access_token"]
    listed = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"]
    ws = listed[0]["workspace"]["id"]
    return ws, token, {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}


def test_export_contains_business_data_and_excludes_sensitive_fields(content_ctx) -> None:
    c = content_ctx
    client = c["client"]
    content = client.post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"])
    assert content.status_code in (200, 201), content.text
    content_id = content.json()["id"]
    version = client.post(
        f"/api/v1/workspaces/{c['ws']}/contents/{content_id}/versions",
        json={"content_json": GOOD_SCRIPT},
        headers=c["h"],
    )
    assert version.status_code == 201, version.text

    # An asset points at a private sentinel that must not leak the uploaded bytes.
    upload = client.post(
        f"/api/v1/workspaces/{c['ws']}/assets/upload-url",
        json={"filename": "private-note.png", "mime_type": "image/png", "size_bytes": 21},
        headers=c["h"],
    )
    assert upload.status_code in (200, 201), upload.text
    asset = upload.json()["asset"]
    put = client.put(
        upload.json()["upload_url"], content=b"TOP-SECRET-BYTES-123", headers={"Content-Type": "image/png"}
    )
    assert put.status_code in (200, 204), put.text
    complete = client.post(f"/api/v1/workspaces/{c['ws']}/assets/{asset['id']}/complete", headers=c["h"])
    assert complete.status_code == 200, complete.text
    metadata = client.patch(
        f"/api/v1/workspaces/{c['ws']}/assets/{asset['id']}",
        json={"tags": ["导出测试"], "usage_rights_notes": "内部素材"},
        headers=c["h"],
    )
    assert metadata.status_code == 200, metadata.text

    response = client.get(f"/api/v1/workspaces/{c['ws']}/export", headers=c["h"])
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/json")
    assert "attachment;" in response.headers["content-disposition"]
    payload = response.json()
    assert payload["schema_version"] == "1"
    assert payload["workspace"]["id"] == c["ws"]
    assert payload["counts"]["contents"] == 1
    assert payload["data"]["contents"][0]["id"] == content_id
    assert payload["data"]["assets"][0]["id"] == asset["id"]
    assert payload["data"]["assets"][0]["usage_rights_notes"] == "内部素材"
    serialized = json.dumps(payload, ensure_ascii=False)
    assert "TOP-SECRET-BYTES-123" not in serialized
    assert "email" not in serialized.lower()
    assert "api_key" not in serialized.lower()
    assert "input_json" not in serialized

    with SessionLocal() as db:
        event = db.scalar(
            select(AuditEvent).where(
                AuditEvent.workspace_id == uuid.UUID(c["ws"]),
                AuditEvent.action == "workspace.exported",
            )
        )
        assert event is not None
        assert event.metadata_["schema_version"] == "1"
        assert event.metadata_["counts"]["contents"] == 1


def test_export_is_admin_only_and_scoped_to_current_workspace() -> None:
    client = TestClient(shared_app)
    ws_a, _token_a, h_a = _register(client)
    ws_b, _token_b, h_b = _register(client)

    # Put a distinguishable brand into workspace B; A's export must not contain it.
    brand_b = client.post(f"/api/v1/workspaces/{ws_b}/brands", json={"name": "只属于B的品牌"}, headers=h_b)
    assert brand_b.status_code in (200, 201), brand_b.text

    # A token cannot switch to B.
    crossed = client.get(f"/api/v1/workspaces/{ws_b}/export", headers={**h_b, "X-Workspace-Id": ws_a})
    assert crossed.status_code in (403, 404)
    assert "只属于B的品牌" not in crossed.text

    exported = client.get(f"/api/v1/workspaces/{ws_a}/export", headers=h_a)
    assert exported.status_code == 200
    assert "只属于B的品牌" not in exported.text
    assert exported.json()["data"]["brands"] == []

    with SessionLocal() as db:
        member = db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == uuid.UUID(ws_a)))
        assert member is not None
        member.role = "editor"
        db.commit()
    denied = client.get(f"/api/v1/workspaces/{ws_a}/export", headers=h_a)
    assert denied.status_code == 403
