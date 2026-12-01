"""Phase 8 — Knowledge items (ADR-0005): scope inheritance, approval gate, provenance."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import quote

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


def _search(c: dict, query: str, **params: object) -> dict:
    # httpx 0.28 does not merge an existing query string with request params, so build
    # the whole URL and percent-encode whitespace for the AND semantics.
    pieces = [f"query={quote(query, safe='')}"]
    pieces.extend(f"{key}={quote(str(value))}" for key, value in params.items())
    response = c["client"].get(f"/api/v1/workspaces/{c['ws']}/knowledge?{'&'.join(pieces)}", headers=c["h"])
    assert response.status_code == 200, response.text
    return response.json()


def test_search_requires_every_token_and_matches_title_or_body(ctx) -> None:
    c = ctx
    both = _create(c, title="通勤裤的配色选择", body="适合日常通勤")
    title_only = _create(c, title="通勤裤版型", body="直筒剪裁")
    split_fields = _create(c, title="通勤裤的选色", body="配色参考低饱和")
    other = _create(c, title="周末穿搭", body="彩色配饰")

    page = _search(c, "  通勤裤   配色  ")
    ids = {item["id"] for item in page["items"]}
    assert ids == {both["id"], split_fields["id"]}
    assert page["total"] == 2
    assert title_only["id"] not in ids, "every token must match title or body"
    assert other["id"] not in ids
    assert {item["id"] for item in _search(c, "通勤裤 配色")["items"]} == ids


def test_search_is_case_insensitive_ranks_title_and_keeps_total(ctx) -> None:
    c = ctx
    body_hit = _create(c, title="版型方法", body="HOOK 先设悬念")
    title_hit = _create(c, title="hook retest", body="second")

    page = _search(c, "hook")

    assert page["total"] == 2
    assert [item["id"] for item in page["items"]] == [title_hit["id"], body_hit["id"]]
    assert _search(c, "hook", limit=1)["total"] == 2


def test_search_combines_status_and_scope_filters(ctx) -> None:
    c = ctx
    shared = _create(c, scope_type="workspace", title="共同 配色")
    mine = _create(c, scope_type="brand", scope_id=c["b1"], title="远山如 配色")
    sibling = _create(c, scope_type="brand", scope_id=c["b2"], title="另一家 配色")
    project = _create(c, scope_type="project", scope_id=c["p1"], title="项目 配色")
    for item in (shared, mine, sibling, project):
        c["client"].post(
            f"/api/v1/workspaces/{c['ws']}/knowledge/{item['id']}/status",
            json={"status": "approved"},
            headers=c["h"],
        )

    scoped = _search(c, "配色", project_id=c["p1"])
    assert {item["id"] for item in scoped["items"]} == {shared["id"], mine["id"], project["id"]}
    assert scoped["total"] == 3

    c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/knowledge/{project['id']}/status",
        json={"status": "proposed"},
        headers=c["h"],
    )
    proposed = _search(c, "配色", project_id=c["p1"], status_filter="proposed")
    assert {item["id"] for item in proposed["items"]} == {project["id"]}
    assert proposed["total"] == 1
    assert _search(c, "配色", project_id=c["p1"], active_only=True)["total"] == 2


def test_search_treats_percent_and_underscore_as_literals(ctx) -> None:
    c = ctx
    literal_percent = _create(c, title="转化提升 15% 的方法", body="实测")
    literal_underscore = _create(c, title="snake_case 命名", body="规范")
    _create(c, title="普通经验", body="没有特殊字符")

    assert {item["id"] for item in _search(c, "%")["items"]} == {literal_percent["id"]}
    assert {item["id"] for item in _search(c, "_")["items"]} == {literal_underscore["id"]}


def test_search_rejects_unbounded_queries_without_listing_everything(ctx) -> None:
    c = ctx
    _create(c, title="不应被超长查询返回")

    assert _search(c, "词 " * 9)["total"] == 0
    assert _search(c, "x" * 81)["total"] == 0
    assert _search(c, "背景")["total"] == 0, "a query with no matches stays empty"


def test_active_knowledge_search_filters_to_relevant_approved_items(ctx) -> None:
    from app.db.session import SessionLocal

    c = ctx
    relevant = _create(c, scope_type="workspace", title="通勤裤 配色", body="低饱和")
    unrelated = _create(c, scope_type="workspace", title="周末 野餐", body="户外")
    proposed = _create(c, scope_type="workspace", title="通勤裤 未批准", body="不要注入")
    expired = _create(
        c,
        scope_type="workspace",
        title="通勤裤 过期",
        body="旧经验",
        expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat(),
    )
    sibling = _create(c, scope_type="brand", scope_id=c["b2"], title="通勤裤 他家", body="不要泄漏")
    for item in (relevant, unrelated, expired, sibling):
        c["client"].post(
            f"/api/v1/workspaces/{c['ws']}/knowledge/{item['id']}/status",
            json={"status": "approved"},
            headers=c["h"],
        )

    db = SessionLocal()
    try:
        active = knowledge_service.active_knowledge(
            db,
            uuid.UUID(c["ws"]),
            brand_id=uuid.UUID(c["b1"]),
            project_id=uuid.UUID(c["p1"]),
            query="通勤裤 配色",
        )
        ranked_only = knowledge_service.active_knowledge(
            db,
            uuid.UUID(c["ws"]),
            brand_id=uuid.UUID(c["b1"]),
            project_id=uuid.UUID(c["p1"]),
            ranking_query="通勤裤 配色",
        )
    finally:
        db.close()

    assert [item["id"] for item in active] == [relevant["id"]]
    ranked = {item["id"] for item in ranked_only}
    assert {relevant["id"], unrelated["id"]} <= ranked, "ranking must not drop valid approved knowledge"
    assert proposed["id"] not in ranked
    assert expired["id"] not in ranked
    assert sibling["id"] not in ranked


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
