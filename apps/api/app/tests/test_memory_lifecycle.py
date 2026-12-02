"""§27.10 five memory types: independent lifecycle, approval and retrieval gates."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.domains.knowledge import memory
from app.main import app as shared_app

pytestmark = pytest.mark.usefixtures("db")


@pytest.fixture()
def ctx(db) -> dict:
    client = TestClient(shared_app)
    email = f"m{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "记忆", "workspace_name": "记忆"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    headers = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    brand = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "远山如"}, headers=headers).json()["id"]
    sibling = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "另一家"}, headers=headers).json()["id"]
    project = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": brand, "name": "项目", "objective": "leads", "primary_platform": "douyin"},
        headers=headers,
    ).json()["id"]
    return {"client": client, "db": db, "ws": ws, "h": headers, "brand": brand, "sibling": sibling, "project": project}


def _create(ctx: dict, **overrides) -> dict:
    payload = {
        "memory_type": "project",
        "scope_type": "project",
        "scope_id": ctx["project"],
        "title": "默认内容",
        "content": "品牌不接受荧光色",
        "confidence": "medium",
        "expires_at": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
        **overrides,
    }
    r = ctx["client"].post(f"/api/v1/workspaces/{ctx['ws']}/memories", json=payload, headers=ctx["h"])
    assert r.status_code == 201, r.text
    return r.json()


def _status(ctx: dict, item: dict, status: str, expires_at: str | None = None) -> dict:
    payload = {"approval_status": status}
    if expires_at:
        payload["expires_at"] = expires_at
    r = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/memories/{item['id']}/status", json=payload, headers=ctx["h"]
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_all_five_types_exist_and_working_has_default_ttl(ctx: dict) -> None:
    deadline = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    for kind in memory.MEMORY_TYPES:
        item = _create(ctx, memory_type=kind, expires_at=None if kind == "working" else deadline)
        assert item["memory_type"] == kind
        if kind == "working":
            assert item["approval_status"] == "approved"
            assert item["expires_at"] is not None
        else:
            assert item["approval_status"] == "proposed", "durable memory must be human-approved"


def test_durable_memory_needs_future_deadline_to_be_approved(ctx: dict) -> None:
    item = _create(ctx, expires_at=None)
    bad = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/memories/{item['id']}/status",
        json={"approval_status": "approved"},
        headers=ctx["h"],
    )
    assert bad.status_code == 409, bad.text
    approved = _status(ctx, item, "approved", (datetime.now(UTC) + timedelta(days=10)).isoformat())
    assert approved["approval_status"] == "approved"


def test_working_cannot_be_manually_approved_and_invalid_scope_is_refused(ctx: dict) -> None:
    working = _create(ctx, memory_type="working")
    r = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/memories/{working['id']}/status",
        json={"approval_status": "approved"},
        headers=ctx["h"],
    )
    assert r.status_code == 409
    bad = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/memories",
        json={"memory_type": "brand", "scope_type": "brand", "scope_id": str(uuid.uuid4()), "title": "x", "content": "y"},
        headers=ctx["h"],
    )
    assert bad.status_code == 404, "another workspace/nonexistent scope must not be accepted"


def test_retrieval_only_returns_in_scope_approved_unexpired_durable_memory(ctx: dict) -> None:
    ws = uuid.UUID(ctx["ws"])
    project = uuid.UUID(ctx["project"])
    brand = uuid.UUID(ctx["brand"])
    approved = _create(ctx, title="已批准")
    _status(ctx, approved, "approved", (datetime.now(UTC) + timedelta(days=3)).isoformat())
    proposed = _create(ctx, title="待批准")
    rejected = _create(ctx, title="已拒绝")
    _status(ctx, rejected, "rejected")
    expired = _create(ctx, title="旧记忆")
    _status(ctx, expired, "approved", (datetime.now(UTC) + timedelta(days=3)).isoformat())
    # Force an already-expired approval to exercise the persisted lifecycle transition.
    row = memory._get_row(ctx["db"], ws, uuid.UUID(expired["id"]))
    row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    ctx["db"].commit()
    _create(ctx, title="兄弟品牌记忆", scope_type="brand", scope_id=ctx["sibling"])
    _create(ctx, title="临时工作记忆", memory_type="working", scope_type="workspace", scope_id=None, expires_at=None)

    rows = memory.retrieval_rows(ctx["db"], ws, brand_id=brand, project_id=project)
    titles = {r["title"] for r in rows}
    assert titles == {"已批准"}
    assert proposed["id"] not in {r["id"] for r in rows}
    expired_list = ctx["client"].get(
        f"/api/v1/workspaces/{ctx['ws']}/memories?approval_status=expired", headers=ctx["h"]
    )
    assert expired_list.json()["total"] >= 1


def test_editing_approved_memory_reopens_approval(ctx: dict) -> None:
    item = _create(ctx)
    _status(ctx, item, "approved", (datetime.now(UTC) + timedelta(days=5)).isoformat())
    updated = ctx["client"].patch(
        f"/api/v1/workspaces/{ctx['ws']}/memories/{item['id']}",
        json={"content": "新的约束"},
        headers=ctx["h"],
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["approval_status"] == "proposed"


def test_archive_is_soft_and_removes_from_retrieval(ctx: dict) -> None:
    item = _create(ctx)
    _status(ctx, item, "approved", (datetime.now(UTC) + timedelta(days=5)).isoformat())
    archived = ctx["client"].post(f"/api/v1/workspaces/{ctx['ws']}/memories/{item['id']}/archive", headers=ctx["h"])
    assert archived.status_code == 200
    assert archived.json()["approval_status"] == "expired"
    assert memory.retrieval_rows(
        ctx["db"], uuid.UUID(ctx["ws"]), brand_id=uuid.UUID(ctx["brand"]), project_id=uuid.UUID(ctx["project"])
    ) == []
    listing = ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/memories?query={item['title'][:2]}", headers=ctx["h"])
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
