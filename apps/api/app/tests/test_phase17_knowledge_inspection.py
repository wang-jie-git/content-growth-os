"""Phase 9 (V1.1) — read-only knowledge provenance and conflict inspection (ADR-0017)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.session import SessionLocal
from app.domains.audit import AuditEvent
from app.domains.content.models import Content
from app.domains.insights.models import Insight
from app.domains.knowledge import inspection
from app.domains.knowledge.models import KnowledgeItem
from app.main import app as shared_app


def _register(client: TestClient, name: str = "远山如") -> dict:
    email = f"ki{uuid.uuid4().hex[:10]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": name},
    )
    token = reg.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "token": token, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


@pytest.fixture()
def env() -> dict:
    client = TestClient(shared_app)
    ctx = _register(client)
    brand = client.post(f"/api/v1/workspaces/{ctx['ws']}/brands", json={"name": "远山如"}, headers=ctx["h"]).json()
    project = client.post(
        f"/api/v1/workspaces/{ctx['ws']}/projects",
        json={"brand_id": brand["id"], "name": "项目", "objective": "leads", "primary_platform": "douyin"},
        headers=ctx["h"],
    ).json()
    ctx.update(brand_id=brand["id"], project_id=project["id"])
    return ctx


def _insert_knowledge(env: dict, **fields: Any) -> KnowledgeItem:
    db = SessionLocal()
    try:
        defaults = {
            "workspace_id": uuid.UUID(env["ws"]),
            "scope_type": "workspace",
            "scope_id": None,
            "category": "creative",
            "title": "经验",
            "body": "正文",
            "source_type": "manual",
            "source_ids": [],
            "confidence": "low",
            "status": "approved",
            "approved_at": datetime.now(UTC),
        }
        item = KnowledgeItem(**{**defaults, **fields})
        db.add(item)
        db.commit()
        return item
    finally:
        db.close()


def _insert_insight(env: dict, *, status: str, title: str = "洞察") -> Insight:
    db = SessionLocal()
    try:
        row = Insight(
            workspace_id=uuid.UUID(env["ws"]),
            project_id=uuid.UUID(env["project_id"]),
            insight_type="diagnosis",
            title=title,
            facts=[],
            hypotheses=[],
            recommendations=[],
            confidence="low",
            source_metrics_ids=[],
            status=status,
        )
        db.add(row)
        db.commit()
        return row
    finally:
        db.close()


def _insert_content(env: dict, *, title: str = "内容", archived: bool = False) -> Content:
    db = SessionLocal()
    try:
        row = Content(
            workspace_id=uuid.UUID(env["ws"]),
            project_id=uuid.UUID(env["project_id"]),
            title=title,
            status="draft",
            archived_at=datetime.now(UTC) if archived else None,
        )
        db.add(row)
        db.commit()
        return row
    finally:
        db.close()


def _inspect(env: dict, item_id: str) -> dict:
    r = env["client"].get(f"/api/v1/workspaces/{env['ws']}/knowledge/{item_id}/inspection", headers=env["h"])
    assert r.status_code == 200, r.text
    return r.json()


def test_manual_item_reports_manual_without_false_missing_source(env) -> None:
    item = _insert_knowledge(env)
    data = _inspect(env, str(item.id))
    assert data["provenance"][0]["status"] == "manual"
    assert data["provenance_summary"]["missing_source"] is False
    assert data["context_eligible"] is True


def test_resolved_and_stale_insight_sources(env) -> None:
    accepted = _insert_insight(env, status="accepted", title="已被采纳")
    pending = _insert_insight(env, status="new", title="尚未采纳")
    item = _insert_knowledge(
        env, source_type="insight", source_ids=[str(accepted.id), str(pending.id)]
    )
    data = _inspect(env, str(item.id))
    statuses = {p["id"]: p["status"] for p in data["provenance"]}
    assert statuses[str(accepted.id)] == "resolved"
    assert data["provenance"][0]["title"] == "已被采纳"
    assert statuses[str(pending.id)] == "stale"
    assert data["provenance_summary"]["stale"] == 1


def test_missing_and_wrong_type_sources_are_broken(env) -> None:
    item = _insert_knowledge(env, source_type="insight", source_ids=[str(uuid.uuid4()), "not-a-uuid"])
    data = _inspect(env, str(item.id))
    statuses = [p["status"] for p in data["provenance"]]
    assert statuses == ["missing", "wrong_type"]
    assert data["provenance_summary"]["broken"] == 2


def test_non_manual_without_sources_flags_missing_source(env) -> None:
    item = _insert_knowledge(env, source_type="insight", source_ids=[])
    data = _inspect(env, str(item.id))
    assert data["provenance_summary"]["missing_source"] is True


def test_cross_workspace_source_is_flagged_without_leaking_its_title(env) -> None:
    other = _register(TestClient(shared_app), "别家")
    db = SessionLocal()
    try:
        foreign = Insight(
            workspace_id=uuid.UUID(other["ws"]),
            insight_type="diagnosis",
            title="别家机密洞察标题",
            facts=[],
            hypotheses=[],
            recommendations=[],
            confidence="low",
            source_metrics_ids=[],
            status="accepted",
        )
        db.add(foreign)
        db.commit()
        foreign_id = foreign.id
    finally:
        db.close()

    item = _insert_knowledge(env, source_type="insight", source_ids=[str(foreign_id)])
    data = _inspect(env, str(item.id))
    assert data["provenance"][0]["status"] == "cross_workspace"
    assert "别家机密洞察标题" not in str(data)


def test_archived_content_source_is_marked(env) -> None:
    content = _insert_content(env, title="已归档内容", archived=True)
    item = _insert_knowledge(env, source_type="content", source_ids=[str(content.id)])
    data = _inspect(env, str(item.id))
    assert data["provenance"][0]["status"] == "archived"


def test_explicit_supersedes_points_to_live_replacement(env) -> None:
    old = _insert_knowledge(env, title="旧经验", expires_at=datetime.now(UTC) - timedelta(days=1))
    _insert_knowledge(env, title="新经验", body=f"本条取代 {old.id}：改用竖向封面。")
    data = _inspect(env, str(old.id))
    assert data["replacement"] is not None
    assert data["replacement"]["title"] == "新经验"
    assert data["context_eligible"] is False


def test_recent_item_is_not_assumed_to_replace_old(env) -> None:
    old = _insert_knowledge(env, title="旧经验", expires_at=datetime.now(UTC) - timedelta(days=1))
    _insert_knowledge(env, title="仅更新时间更近")
    assert _inspect(env, str(old.id))["replacement"] is None


def test_opposing_numeric_claims_are_flagged(env) -> None:
    first = _insert_knowledge(env, title="A", body="封面放对比图可提高点击率 20%。")
    second = _insert_knowledge(env, title="B", body="封面放对比图会降低点击率 15%。")
    data = _inspect(env, str(first.id))
    assert len(data["conflicts"]) == 1
    conflict = data["conflicts"][0]
    assert conflict["rule"] == "opposing_direction"
    assert conflict["other_id"] == str(second.id)


def test_same_direction_or_different_unit_is_not_a_conflict(env) -> None:
    _insert_knowledge(env, title="A", body="封面放对比图可提高点击率 20%。")
    _insert_knowledge(env, title="B", body="封面放对比图能提升点击率 10%。")
    unit_diff = _insert_knowledge(env, title="C", body="封面放对比图降低点击率 15 个百分点。")
    item = _insert_knowledge(env, title="D", body="封面放对比图降低点击率 25%。")
    data = _inspect(env, str(item.id))
    assert all(c["other_id"] not in {str(unit_diff.id)} for c in data["conflicts"])


def test_qualitative_claims_and_proposed_items_are_not_conflicts(env) -> None:
    body = "封面放对比图可提高点击率 20%。"
    _insert_knowledge(env, title="A", body=body)
    proposed = _insert_knowledge(env, title="未批准", body="封面放对比图会降低点击率 15%。", status="proposed")
    item = _insert_knowledge(env, title="D", body="封面放对比图会降低点击率 30%。")
    data = _inspect(env, str(item.id))
    assert all(c["other_id"] != str(proposed.id) for c in data["conflicts"])

    vague = _insert_knowledge(env, title="E", body="封面放对比图可能影响点击率。")
    _insert_knowledge(env, title="F", body="封面放对比图可提高点击率 20%。")
    assert _inspect(env, str(vague.id))["conflicts"] == []


def test_inspection_is_read_only_and_viewer_can_read(env) -> None:
    from app.core.security import hash_password
    from app.domains.identity.models import User, WorkspaceMember

    item = _insert_knowledge(env, title="检查对象")
    db = SessionLocal()
    try:
        before = {
            r.id: (r.status, r.title, r.body, r.approved_at)
            for r in db.scalars(select(KnowledgeItem).where(KnowledgeItem.workspace_id == uuid.UUID(env["ws"])))
        }
        audit_before = db.scalar(
            select(AuditEvent.id).where(
                AuditEvent.workspace_id == uuid.UUID(env["ws"]),
                AuditEvent.action == "knowledge.inspected",
            )
        )
        viewer = User(
            email=f"kv{uuid.uuid4().hex[:8]}@example.com",
            password_hash=hash_password("correct-horse-1"),
            display_name="只读",
        )
        db.add(viewer)
        db.flush()
        db.add(WorkspaceMember(workspace_id=uuid.UUID(env["ws"]), user_id=viewer.id, role="viewer"))
        db.commit()
        viewer_email = viewer.email
    finally:
        db.close()

    client = TestClient(shared_app)
    token = client.post("/api/v1/auth/login", json={"email": viewer_email, "password": "correct-horse-1"}).json()["access_token"]
    v = {"Authorization": f"Bearer {token}", "X-Workspace-Id": env["ws"]}
    r = client.get(f"/api/v1/workspaces/{env['ws']}/knowledge/{item.id}/inspection", headers=v)
    assert r.status_code == 200

    db = SessionLocal()
    try:
        after = {
            r.id: (r.status, r.title, r.body, r.approved_at)
            for r in db.scalars(select(KnowledgeItem).where(KnowledgeItem.workspace_id == uuid.UUID(env["ws"])))
        }
        audit_after = db.scalar(
            select(AuditEvent.id).where(
                AuditEvent.workspace_id == uuid.UUID(env["ws"]),
                AuditEvent.action == "knowledge.inspected",
            )
        )
    finally:
        db.close()
    assert before == after
    assert audit_before is None and audit_after is None


def test_cross_workspace_inspection_is_404(env) -> None:
    item = _insert_knowledge(env)
    other = _register(TestClient(shared_app), "别家")
    r = other["client"].get(
        f"/api/v1/workspaces/{other['ws']}/knowledge/{item.id}/inspection", headers=other["h"]
    )
    assert r.status_code == 404


def test_context_payload_carries_approval_and_expiry(env) -> None:
    _insert_knowledge(env, title="带时间范围的经验")
    db = SessionLocal()
    try:
        from app.domains.knowledge import service

        rows = service.active_knowledge(db, uuid.UUID(env["ws"]), brand_id=None, project_id=None)
    finally:
        db.close()
    row = next(r for r in rows if r["title"] == "带时间范围的经验")
    assert row["approved_at"] is not None
    assert "expires_at" in row


def test_assertion_parser_requires_direction_number_and_unit(env) -> None:
    assert inspection._assertions("封面放对比图可提高点击率 20%") == [("点击率", "提高", 20.0, "%")]
    assert inspection._assertions("可能提高点击率，但没有数字") == []
    assert inspection._assertions("降低开头 15 个百分点") == [("开头", "降低", 15.0, "个百分点")]
