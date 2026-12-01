"""Phase 9 P9-3 — knowledge and context security.

Unit-level scope filtering was already covered. These tests check what actually reaches
the rendered prompt, because "the service filtered it" and "the model never saw it" are
different claims.
"""

from __future__ import annotations

import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.domains.knowledge import service as knowledge_service
from app.main import app as shared_app


@pytest.fixture()
def env() -> dict:
    client = TestClient(shared_app)
    email = f"k{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "上下文", "workspace_name": "上下文"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    b1 = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "品牌一"}, headers=h).json()["id"]
    b2 = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "品牌二"}, headers=h).json()["id"]
    p1 = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": b1, "name": "P1", "objective": "leads", "primary_platform": "douyin"},
        headers=h,
    ).json()["id"]
    return {"client": client, "ws": ws, "h": h, "b1": b1, "b2": b2, "p1": p1}


def _item(
    env: dict, title: str, status: str, *, scope: str = "workspace", scope_id: str | None = None, expires: str | None = None
) -> None:
    body: dict = {"scope_type": scope, "category": "creative", "title": title, "body": f"body-{title}", "confidence": "low"}
    if scope_id:
        body["scope_id"] = scope_id
    if expires:
        body["expires_at"] = expires
    created = env["client"].post(f"/api/v1/workspaces/{env['ws']}/knowledge", json=body, headers=env["h"])
    assert created.status_code == 201, created.text
    env["client"].post(
        f"/api/v1/workspaces/{env['ws']}/knowledge/{created.json()['id']}/status", json={"status": status}, headers=env["h"]
    )


def test_context_injection_matrix(env) -> None:
    """Only approved + unexpired + in-scope may reach the model."""
    from app.db.session import SessionLocal

    _item(env, "APPROVED-WS", "approved")
    _item(env, "PROPOSED", "proposed")
    _item(env, "REJECTED", "rejected")
    _item(env, "EXPIRED", "approved", expires="2020-01-01T00:00:00+00:00")
    _item(env, "BRAND-OWN", "approved", scope="brand", scope_id=env["b1"])
    _item(env, "BRAND-SIBLING", "approved", scope="brand", scope_id=env["b2"])
    _item(env, "PROJECT-OWN", "approved", scope="project", scope_id=env["p1"])

    db = SessionLocal()
    try:
        visible = {
            v["title"]
            for v in knowledge_service.active_knowledge(db, uuid.UUID(env["ws"]), brand_id=None, project_id=uuid.UUID(env["p1"]))
        }
    finally:
        db.close()

    assert "APPROVED-WS" in visible
    assert "BRAND-OWN" in visible, "a project must see its own brand's knowledge"
    assert "PROJECT-OWN" in visible
    assert "PROPOSED" not in visible
    assert "REJECTED" not in visible
    assert "EXPIRED" not in visible
    assert "BRAND-SIBLING" not in visible, "a sibling brand must never leak"


def test_unapproved_knowledge_never_reaches_the_prompt(env) -> None:
    """The decisive check: inspect the stored prompt text, not the service filter."""
    from app.db.session import SessionLocal
    from app.domains.ai_runtime.models import AgentTaskRun

    c = env
    base = f"/api/v1/workspaces/{c['ws']}"
    prof = (
        c["client"]
        .post(
            f"{base}/brands/{c['b1']}/profiles",
            json={
                "profile_json": {
                    "dna": {
                        "identity": {"城市": "杭州"},
                        "positioning": "p",
                        "audience": "a",
                        "value_proposition": "v",
                        "brand_voice": ["短句"],
                    },
                    "meta": {},
                }
            },
            headers=c["h"],
        )
        .json()
    )
    c["client"].post(f"{base}/brands/{c['b1']}/profiles/{prof['id']}/approve", json={}, headers=c["h"])
    strategy = {
        "goal": "g",
        "audience": "a",
        "positioning_angle": "pa",
        "message": "m",
        "pillars": [
            {
                "key": "fit",
                "name": "版型",
                "description": "d",
                "objective": "education",
                "target_audience": "x",
                "formats": ["短视频"],
                "example_angles": ["e"],
            }
        ],
        "formats": ["短视频"],
        "cadence": "每周2条",
        "success_metrics": ["基线"],
        "risks": [],
        "assumptions": [],
        "research_refs": [],
    }
    s0 = c["client"].post(f"{base}/projects/{c['p1']}/strategies", json={"strategy_json": strategy}, headers=c["h"]).json()
    c["client"].post(f"{base}/projects/{c['p1']}/strategies/{s0['id']}/approve", json={}, headers=c["h"])

    import io
    from pathlib import Path

    fixture = Path(__file__).parent / "fixtures_metrics_short.csv"
    data = fixture.read_bytes()
    prev = (
        c["client"]
        .post(f"{base}/metrics/import-preview", files={"file": ("s.csv", io.BytesIO(data), "text/csv")}, headers=c["h"])
        .json()
    )
    c["client"].post(
        f"{base}/metrics/commit", json={"project_id": c["p1"], "platform": "douyin", "rows": prev["rows"]}, headers=c["h"]
    )

    _item(c, "SECRET-APPROVED", "approved")
    _item(c, "SECRET-PROPOSED", "proposed")
    _item(c, "SECRET-REJECTED", "rejected")

    plan = c["client"].post(f"{base}/projects/{c['p1']}/diagnose", headers=c["h"])
    assert plan.status_code == 201, plan.text
    c["client"].post(f"{base}/plans/{plan.json()['plan']['id']}/approve", headers=c["h"])

    db = SessionLocal()
    try:
        runs = list(db.scalars(select(AgentTaskRun).order_by(AgentTaskRun.started_at.desc()).limit(5)))
        seen = ""
        for run in runs:
            seen += (run.prompt_text or "") + json.dumps(run.context_snapshot or {}, ensure_ascii=False)
    finally:
        db.close()

    assert "SECRET-APPROVED" in seen, "approved knowledge must reach the model (otherwise the test proves nothing)"
    assert "SECRET-PROPOSED" not in seen, "proposed knowledge leaked into the prompt"
    assert "SECRET-REJECTED" not in seen, "rejected knowledge leaked into the prompt"


def test_unrelated_approved_knowledge_is_ranked_not_dropped(env) -> None:
    """Ordinary plan text may affect ordering, but only explicit instructions filter."""
    from app.db.session import SessionLocal

    c = env
    _item(c, "APPROVED-FIT", "approved")
    _item(c, "APPROVED-UNRELATED", "approved")

    db = SessionLocal()
    try:
        ranked = knowledge_service.active_knowledge(
            db,
            uuid.UUID(c["ws"]),
            brand_id=None,
            project_id=uuid.UUID(c["p1"]),
            ranking_query="FIT",
        )
    finally:
        db.close()

    titles = [item["title"] for item in ranked]
    assert titles == ["APPROVED-FIT", "APPROVED-UNRELATED"]


def test_ai_cannot_promote_its_own_knowledge(env) -> None:
    """Knowledge proposed by the curator must start unapproved and stay that way without a human."""
    from app.db.session import SessionLocal
    from app.domains.knowledge.models import KnowledgeItem

    db = SessionLocal()
    try:
        item = knowledge_service.create_item(
            db,
            workspace_id=uuid.UUID(env["ws"]),
            user_id=None,
            scope_type="workspace",
            scope_id=None,
            category="creative",
            title="AI 提案",
            body="b",
            source_type="manual",
            source_ids=[],
        )
        assert item.status == "proposed"
        stored = db.get(KnowledgeItem, item.id)
        assert stored is not None and stored.status == "proposed"
        assert stored.approved_at is None
    finally:
        db.close()


def test_knowledge_actions_are_audited(env) -> None:
    """Approve/reject must leave an audit trail."""
    from app.db.session import SessionLocal
    from app.domains.audit import AuditEvent

    _item(env, "AUDIT-ME", "approved")
    db = SessionLocal()
    try:
        rows = list(db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == uuid.UUID(env["ws"]))))
    finally:
        db.close()
    actions = {r.action for r in rows}
    assert any("knowledge" in a for a in actions), actions
