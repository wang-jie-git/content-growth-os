"""V1.1 Phase 29 — citation judgements are human evidence, not causal adoption."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask, AgentTaskRun
from app.domains.audit import AuditEvent
from app.domains.evals import service as eval_service
from app.domains.feedback.models import AgentCitationFeedback
from app.domains.identity.models import User, WorkspaceMember
from app.main import app as shared_app


def _signup(name: str = "引用判断工作区") -> dict:
    client = TestClient(shared_app)
    email = f"c{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "编辑", "workspace_name": name},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


@pytest.fixture()
def citation_ctx() -> dict:
    return _signup()


def _member(c: dict, role: str) -> dict:
    db = SessionLocal()
    try:
        email = f"{role}{uuid.uuid4().hex[:10]}@example.com"
        user = User(email=email, password_hash=hash_password("correct-horse-1"), display_name=role)
        db.add(user)
        db.flush()
        db.add(WorkspaceMember(workspace_id=uuid.UUID(c["ws"]), user_id=user.id, role=role))
        db.commit()
    finally:
        db.close()
    token = TestClient(shared_app).post(
        "/api/v1/auth/login", json={"email": email, "password": "correct-horse-1"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": c["ws"]}


def _owner_id(c: dict) -> uuid.UUID:
    db = SessionLocal()
    try:
        return db.scalar(
            select(WorkspaceMember.user_id).where(
                WorkspaceMember.workspace_id == uuid.UUID(c["ws"]), WorkspaceMember.role == "owner"
            )
        )
    finally:
        db.close()


def _task(
    c: dict,
    *,
    status: str = "succeeded",
    task_type: str = "strategy_generate",
    agent_key: str = "content_strategist",
    with_run: bool = True,
) -> uuid.UUID:
    db = SessionLocal()
    try:
        task = AgentTask(
            workspace_id=uuid.UUID(c["ws"]),
            task_type=task_type,
            agent_key=agent_key,
            status=status,
            input_json={"instruction": "生成内容策略"},
            created_by=_owner_id(c),
        )
        db.add(task)
        db.flush()
        if with_run:
            db.add(
                AgentTaskRun(
                    task_id=task.id,
                    attempt=1,
                    status="succeeded",
                    started_at=datetime.now(UTC),
                    context_snapshot={
                        "sections": [
                            {
                                "key": "memory",
                                "status": "loaded",
                                "summary": {
                                    "items": [
                                        {
                                            "id": "k-1",
                                            "title": "通勤裤配色经验",
                                            "source_type": "manual",
                                        }
                                    ],
                                    "retrieval": "lexical",
                                },
                            }
                        ]
                    },
                )
            )
        db.commit()
        return task.id
    finally:
        db.close()


def _version(c: dict, *, agent_key: str = "content_strategist", task_type: str = "strategy_generate"):
    db = SessionLocal()
    try:
        version = eval_service.get_or_create_version(
            db,
            workspace_id=uuid.UUID(c["ws"]),
            agent_key=agent_key,
            task_type=task_type,
            created_by=_owner_id(c),
        )
        db.commit()
        return version
    finally:
        db.close()


def _put(c: dict, task_id: uuid.UUID, citation_id: str = "k-1", decision: str = "used", note: str | None = None):
    payload = {"citation_id": citation_id, "decision": decision}
    if note is not None:
        payload["note"] = note
    return c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/citation-feedback",
        json=payload,
        headers=c["h"],
    )


def test_citation_feedback_upsert_is_idempotent_and_audited(citation_ctx, db) -> None:
    c = citation_ctx
    version = _version(c)
    task_id = _task(c)
    db.expire_all()
    created = _put(c, task_id, note="正文确实用到了配色约束")
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["citation_id"] == "k-1"
    assert body["citation_title"] == "通勤裤配色经验"
    assert body["source_type"] == "knowledge"
    assert body["agent_version_id"] == str(version.id)
    assert body["decision"] == "used"
    updated = _put(c, task_id, decision="not_used")
    assert updated.status_code == 200, updated.text
    rows = list(db.scalars(select(AgentCitationFeedback).where(AgentCitationFeedback.task_id == task_id)))
    assert len(rows) == 1
    assert rows[0].decision == "not_used"
    actions = set(db.scalars(select(AuditEvent.action).where(AuditEvent.entity_id == rows[0].id)))
    assert actions == {"agent_citation_feedback.created", "agent_citation_feedback.updated"}


def test_citation_feedback_rejects_invalid_evidence(citation_ctx) -> None:
    c = citation_ctx
    running = _task(c, status="running", with_run=False)
    assert _put(c, running).status_code == 422
    db = SessionLocal()
    try:
        db.get(AgentTask, running).status = "cancelled"
        db.commit()
    finally:
        db.close()
    no_run = _task(c, status="succeeded", with_run=False)
    assert _put(c, no_run).status_code == 422
    assert _put(c, uuid.uuid4()).status_code == 404
    task_id = _task(c)
    assert _put(c, task_id, citation_id="missing").status_code == 404
    invalid = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/citation-feedback",
        json={"citation_id": "k-1", "decision": "maybe"},
        headers=c["h"],
    )
    assert invalid.status_code == 422
    extra = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/citation-feedback",
        json={"citation_id": "k-1", "decision": "used", "source_type": "memory"},
        headers=c["h"],
    )
    assert extra.status_code == 422


def test_citation_feedback_permissions_and_isolation(citation_ctx) -> None:
    c = citation_ctx
    task_id = _task(c)
    viewer = _member(c, "viewer")
    assert c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/citation-feedback",
        json={"citation_id": "k-1", "decision": "used"},
        headers=viewer,
    ).status_code == 403
    assert _put(c, task_id).status_code == 200
    listed = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/citation-feedback", headers=viewer
    )
    assert listed.status_code == 200
    assert listed.json()[0]["citation_id"] == "k-1"
    other = _signup("另一个工作区")
    assert other["client"].get(
        f"/api/v1/workspaces/{other['ws']}/ai-tasks/{task_id}/citation-feedback", headers=other["h"]
    ).status_code == 404
    assert other["client"].put(
        f"/api/v1/workspaces/{other['ws']}/ai-tasks/{task_id}/citation-feedback",
        json={"citation_id": "k-1", "decision": "used"},
        headers=other["h"],
    ).status_code == 404


def test_citation_summary_groups_by_agent_and_version(citation_ctx) -> None:
    c = citation_ctx
    version = _version(c)
    first = _task(c)
    second = _task(c)
    db = SessionLocal()
    try:
        for task_id in (first, second):
            task = db.get(AgentTask, task_id)
            task.input_json = {**task.input_json, "_agent_version_id": str(version.id)}
        db.commit()
    finally:
        db.close()
    assert _put(c, first, decision="used").status_code == 200
    assert _put(c, second, decision="not_used").status_code == 200
    # Keep this module's runs out of other tests that inspect the newest runs.
    db = SessionLocal()
    try:
        for task_id in (first, second):
            db.get(AgentTask, task_id).status = "cancelled"
        db.commit()
    finally:
        db.close()
    result = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-citation-feedback/summary", headers=c["h"]
    )
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["total"] >= 1
    group = next(item for item in body["items"] if item["agent_key"] == "content_strategist")
    assert group["agent_version_id"] == str(version.id)
    assert group["total"] == 2
    assert group["used"] == 1 and group["not_used"] == 1
    assert group["used_rate"] == 0.5
    assert {bucket["decision"] for bucket in group["decisions"]} == {"used", "not_used", "uncertain"}
