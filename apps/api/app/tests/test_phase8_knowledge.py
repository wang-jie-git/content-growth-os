"""Phase 8 — Knowledge items (ADR-0005): scope inheritance, approval gate, provenance."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.domains.knowledge import service as knowledge_service
from app.main import app as shared_app


@pytest.fixture()
def ctx() -> dict:
    client = TestClient(shared_app)
    email = f"k{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    b1 = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "远山如"}, headers=h).json()["id"]
    b2 = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "另一家店"}, headers=h).json()["id"]
    p1 = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": b1, "name": "项目A", "objective": "leads", "primary_platform": "douyin"},
        headers=h,
    ).json()["id"]
    p2 = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": b2, "name": "项目B", "objective": "leads", "primary_platform": "douyin"},
        headers=h,
    ).json()["id"]
    return {"client": client, "ws": ws, "h": h, "b1": b1, "b2": b2, "p1": p1, "p2": p2}


def _create(c: dict, **kw) -> dict:
    payload = {"category": "creative", "title": "经验", "body": "适用条件：…", "confidence": "low", **kw}
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/knowledge", json=payload, headers=c["h"])
    assert r.status_code == 201, r.text
    return r.json()


def test_new_knowledge_starts_una_proved(ctx) -> None:
    item = _create(ctx)
    assert item["status"] == "proposed"
    assert item["source_type"] == "manual"


def test_scope_requires_matching_id(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}/knowledge"
    bad = c["client"].post(base, json={"scope_type": "brand", "category": "brand", "title": "x", "body": "y"}, headers=c["h"])
    assert bad.status_code == 409
    assert "scope_id" in bad.json()["error"]["message"]


def test_workspace_knowledge_is_shared_across_brands(ctx) -> None:
    """跨品牌共享的落点：workspace 级知识在两个品牌的项目里都可见。"""
    c = ctx
    shared = _create(c, scope_type="workspace", title="全店通用：封面放对比图点击更高")
    brand1 = _create(c, scope_type="brand", scope_id=c["b1"], title="远山如专属：量体话术")
    brand2 = _create(c, scope_type="brand", scope_id=c["b2"], title="另一家店专属：清仓话术")

    for item in (shared, brand1, brand2):
        c["client"].post(
            f"/api/v1/workspaces/{c['ws']}/knowledge/{item['id']}/status", json={"status": "approved"}, headers=c["h"]
        )

    in_p1 = {
        i["title"]
        for i in c["client"].get(f"/api/v1/workspaces/{c['ws']}/knowledge?project_id={c['p1']}", headers=c["h"]).json()["items"]
    }
    assert "全店通用：封面放对比图点击更高" in in_p1
    assert "远山如专属：量体话术" in in_p1
    # sibling brand must NOT leak
    assert "另一家店专属：清仓话术" not in in_p1


def test_only_approved_knowledge_reaches_the_model(ctx) -> None:
    """An unapproved (or AI-proposed) item must never be injected into a prompt."""
    from app.db.session import SessionLocal

    c = ctx
    item = _create(c, scope_type="workspace", title="未批准的猜测")
    db = SessionLocal()
    try:
        active = knowledge_service.active_knowledge(db, uuid.UUID(c["ws"]), brand_id=None, project_id=None)
        assert all(a["title"] != "未批准的猜测" for a in active)

        knowledge_service.change_status(
            db, workspace_id=uuid.UUID(c["ws"]), item_id=uuid.UUID(item["id"]), user_id=None, status="approved"
        ) if False else None
    finally:
        db.close()

    c["client"].post(f"/api/v1/workspaces/{c['ws']}/knowledge/{item['id']}/status", json={"status": "approved"}, headers=c["h"])
    db = SessionLocal()
    try:
        active = knowledge_service.active_knowledge(db, uuid.UUID(c["ws"]), brand_id=None, project_id=None)
        assert any(a["title"] == "未批准的猜测" for a in active)
    finally:
        db.close()


def test_expired_knowledge_is_excluded(ctx) -> None:
    c = ctx
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    item = _create(c, scope_type="workspace", title="过期经验", expires_at=past)
    c["client"].post(f"/api/v1/workspaces/{c['ws']}/knowledge/{item['id']}/status", json={"status": "approved"}, headers=c["h"])
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        active = knowledge_service.active_knowledge(db, uuid.UUID(c["ws"]), brand_id=None, project_id=None)
        assert all(a["title"] != "过期经验" for a in active)
    finally:
        db.close()


def test_ai_knowledge_requires_provenance() -> None:
    """A claim with no origin can never be audited, so it is refused at the service boundary."""
    from app.core.errors import Conflict
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        with pytest.raises(Conflict):
            knowledge_service.create_item(
                db,
                workspace_id=uuid.uuid4(),
                user_id=None,
                scope_type="workspace",
                scope_id=None,
                category="creative",
                title="没有出处的结论",
                body="x",
                source_type="insight",
                source_ids=[],
            )
    finally:
        db.close()


def test_unknown_status_is_rejected(ctx) -> None:
    c = ctx
    item = _create(c)
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/knowledge/{item['id']}/status", json={"status": "blessed"}, headers=c["h"]
    )
    assert r.status_code == 409


def test_knowledge_isolation(ctx) -> None:
    c = ctx
    item = _create(c, scope_type="workspace")
    other = TestClient(shared_app)
    email = f"z{uuid.uuid4().hex[:10]}@example.com"
    r = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    tok = r.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tok}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": ws2}
    assert other.get(f"/api/v1/workspaces/{ws2}/knowledge", headers=h2).json()["total"] == 0
    assert (
        other.post(f"/api/v1/workspaces/{ws2}/knowledge/{item['id']}/status", json={"status": "approved"}, headers=h2).status_code
        == 404
    )


def test_extract_needs_accepted_insights(ctx) -> None:
    c = ctx
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{c['p1']}/extract-knowledge", headers=c["h"])
    assert r.status_code == 409
    assert "采纳" in r.json()["error"]["message"]


def test_diagnose_needs_metrics(ctx) -> None:
    c = ctx
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{c['p1']}/diagnose", headers=c["h"])
    assert r.status_code == 409
    assert "指标" in r.json()["error"]["message"]


def test_diagnosis_type_is_forced_by_the_system() -> None:
    """Observed: the model returned insight_type="insufficient_data", which broke lookups."""
    import inspect

    from app.domains.ai_runtime import artifacts

    source = inspect.getsource(artifacts._persist_diagnosis)
    assert 'payload["insight_type"] = "diagnosis"' in source
