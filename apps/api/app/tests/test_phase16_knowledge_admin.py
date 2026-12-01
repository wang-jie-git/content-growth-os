"""Phase 8 (V1.1) — knowledge detail/edit/archive and approval reopening (ADR-0016)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.domains.audit import AuditEvent
from app.domains.knowledge import service as knowledge_service
from app.main import app as shared_app


@pytest.fixture()
def env() -> dict:
    client = TestClient(shared_app)
    email = f"ka{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


def _base(env: dict, item_id: str | None = None) -> str:
    suffix = f"/{item_id}" if item_id else ""
    return f"/api/v1/workspaces/{env['ws']}/knowledge{suffix}"


def _create(env: dict, **kw) -> dict:
    payload = {"category": "creative", "title": "原经验", "body": "原正文", "confidence": "low", **kw}
    r = env["client"].post(_base(env), json=payload, headers=env["h"])
    assert r.status_code == 201, r.text
    return r.json()


def _approve(env: dict, item_id: str) -> dict:
    r = env["client"].post(f"{_base(env, item_id)}/status", json={"status": "approved"}, headers=env["h"])
    assert r.status_code == 200, r.text
    return r.json()


def _active_titles(ws: str) -> set[str]:
    db = SessionLocal()
    try:
        return {r["title"] for r in knowledge_service.active_knowledge(db, uuid.UUID(ws), brand_id=None, project_id=None)}
    finally:
        db.close()


def _audit_rows(ws: str, action: str) -> list[AuditEvent]:
    db = SessionLocal()
    try:
        return list(
            db.scalars(
                select(AuditEvent).where(AuditEvent.workspace_id == uuid.UUID(ws), AuditEvent.action == action)
            )
        )
    finally:
        db.close()


def test_detail_is_workspace_scoped(env) -> None:
    item = _create(env)
    r = env["client"].get(_base(env, item["id"]), headers=env["h"])
    assert r.status_code == 200
    assert r.json()["id"] == item["id"]
    assert r.json()["source_type"] == "manual"


def test_cross_workspace_detail_and_update_are_404(env) -> None:
    item = _create(env)
    other = TestClient(shared_app)
    email = f"kb{uuid.uuid4().hex[:10]}@example.com"
    reg = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    tok = reg.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tok}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": ws2}
    assert other.get(f"/api/v1/workspaces/{ws2}/knowledge/{item['id']}", headers=h2).status_code == 404
    assert (
        other.patch(f"/api/v1/workspaces/{ws2}/knowledge/{item['id']}", json={"title": "偷改"}, headers=h2).status_code
        == 404
    )
    assert other.post(f"/api/v1/workspaces/{ws2}/knowledge/{item['id']}/archive", headers=h2).status_code == 404


def test_editing_approved_body_reopens_for_approval(env) -> None:
    item = _approve(env, _create(env, title="复核前经验")["id"])
    assert item["title"] in _active_titles(env["ws"])
    assert item["approved_at"] is not None

    r = env["client"].patch(_base(env, item["id"]), json={"body": "未经复核的新正文"}, headers=env["h"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "proposed"
    assert body["approved_at"] is None
    assert body["body"] == "未经复核的新正文"
    # The old approval must not carry over to the edited text.
    assert "复核前经验" not in _active_titles(env["ws"])

    db = SessionLocal()
    try:
        from app.domains.knowledge.models import KnowledgeItem

        stored = db.get(KnowledgeItem, uuid.UUID(item["id"]))
        assert stored is not None and stored.approved_by is None
    finally:
        db.close()

    audited = _audit_rows(env["ws"], "knowledge.updated")
    assert len(audited) == 1
    meta = audited[0].metadata_
    assert "body" in meta["fields"]
    assert meta["before"]["body"] == "原正文"
    assert meta["after"]["body"] == "未经复核的新正文"
    assert meta["reopened"] is True


def test_editing_expiry_reopens_approval(env) -> None:
    item = _approve(env, _create(env)["id"])
    future = (datetime.now(UTC) + timedelta(days=30)).isoformat()
    r = env["client"].patch(_base(env, item["id"]), json={"expires_at": future}, headers=env["h"])
    assert r.status_code == 200
    assert r.json()["status"] == "proposed"
    assert r.json()["expires_at"] is not None


def test_clearing_expiry_requires_explicit_null(env) -> None:
    future = (datetime.now(UTC) + timedelta(days=30)).isoformat()
    item = _create(env, expires_at=future)
    # Omitting expires_at leaves it untouched...
    r = env["client"].patch(_base(env, item["id"]), json={"title": "只改标题"}, headers=env["h"])
    assert r.json()["expires_at"] is not None
    # ...while explicit null clears it.
    r = env["client"].patch(_base(env, item["id"]), json={"expires_at": None}, headers=env["h"])
    assert r.status_code == 200
    assert r.json()["expires_at"] is None


def test_noop_patch_does_not_reopen_or_audit(env) -> None:
    item = _approve(env, _create(env)["id"])
    r = env["client"].patch(_base(env, item["id"]), json={"title": item["title"]}, headers=env["h"])
    assert r.status_code == 200
    assert r.json()["status"] == "approved"
    assert r.json()["approved_at"] is not None
    assert _audit_rows(env["ws"], "knowledge.updated") == []


def test_proposed_edit_remains_proposed(env) -> None:
    item = _create(env)
    r = env["client"].patch(_base(env, item["id"]), json={"title": "待批准经验改名"}, headers=env["h"])
    assert r.status_code == 200
    assert r.json()["status"] == "proposed"
    assert r.json()["title"] == "待批准经验改名"


def test_unknown_category_and_bad_scope_are_rejected(env) -> None:
    item = _create(env)
    bad_cat = env["client"].patch(_base(env, item["id"]), json={"category": "gossip"}, headers=env["h"])
    assert bad_cat.status_code == 409
    bad_scope = env["client"].patch(_base(env, item["id"]), json={"scope_type": "brand"}, headers=env["h"])
    assert bad_scope.status_code == 409
    # Valid scope transition is allowed and sticks.
    brand = env["client"].post(f"/api/v1/workspaces/{env['ws']}/brands", json={"name": "远山如"}, headers=env["h"]).json()
    ok = env["client"].patch(
        _base(env, item["id"]), json={"scope_type": "brand", "scope_id": brand["id"]}, headers=env["h"]
    )
    assert ok.status_code == 200
    assert ok.json()["scope_type"] == "brand"
    assert ok.json()["scope_id"] == brand["id"]


def test_archive_is_soft_idempotent_and_excludes_context(env) -> None:
    item = _approve(env, _create(env, title="待归档经验")["id"])
    assert "待归档经验" in _active_titles(env["ws"])

    first = env["client"].post(f"{_base(env, item['id'])}/archive", headers=env["h"])
    assert first.status_code == 200
    assert first.json()["status"] == "archived"
    assert first.json()["approved_at"] is None
    assert "待归档经验" not in _active_titles(env["ws"])
    # Record is retained, not deleted.
    assert env["client"].get(_base(env, item["id"]), headers=env["h"]).status_code == 200

    second = env["client"].post(f"{_base(env, item['id'])}/archive", headers=env["h"])
    assert second.status_code == 200
    assert second.json()["status"] == "archived"
    assert len(_audit_rows(env["ws"], "knowledge.archived")) == 2


def test_active_only_filter_and_pagination(env) -> None:
    for i in range(3):
        _approve(env, _create(env, title=f"生效经验{i}")["id"])
    _create(env, title="未批准经验")
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    _approve(env, _create(env, title="过期经验", expires_at=past)["id"])
    archived = _approve(env, _create(env, title="已归档经验")["id"])
    env["client"].post(f"{_base(env, archived['id'])}/archive", headers=env["h"])

    r = env["client"].get(_base(env), params={"active_only": "true", "limit": 2}, headers=env["h"])
    assert r.status_code == 200
    assert r.json()["total"] == 3
    assert len(r.json()["items"]) == 2
    assert r.json()["next_cursor"] == "2"
    titles = {i["title"] for i in r.json()["items"]}
    assert titles <= {"生效经验0", "生效经验1", "生效经验2"}


def test_viewer_can_read_but_cannot_edit_or_archive(env) -> None:
    from app.core.security import hash_password
    from app.domains.identity.models import User, WorkspaceMember

    item = _create(env)
    db = SessionLocal()
    try:
        viewer = User(
            email=f"v{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("correct-horse-1"),
            display_name="只读",
        )
        db.add(viewer)
        db.flush()
        db.add(WorkspaceMember(workspace_id=uuid.UUID(env["ws"]), user_id=viewer.id, role="viewer"))
        db.commit()
        email = viewer.email
    finally:
        db.close()

    client = TestClient(shared_app)
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "correct-horse-1"}).json()["access_token"]
    v = {"Authorization": f"Bearer {token}", "X-Workspace-Id": env["ws"]}
    assert client.get(_base(env, item["id"]), headers=v).status_code == 200
    assert client.patch(_base(env, item["id"]), json={"title": "只读改不了"}, headers=v).status_code == 403
    assert client.post(f"{_base(env, item['id'])}/archive", headers=v).status_code == 403


def test_status_is_not_editable_through_patch(env) -> None:
    item = _create(env)
    r = env["client"].patch(_base(env, item["id"]), json={"status": "approved"}, headers=env["h"])
    # Pydantic ignores unknown fields by default; the write must not sneak approval through.
    assert r.status_code in (200, 422)
    detail = env["client"].get(_base(env, item["id"]), headers=env["h"]).json()
    assert detail["status"] == "proposed"
