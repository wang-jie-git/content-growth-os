"""V1.1 Phase 3 — human feedback is persisted, version-attributed and explanatory only."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask
from app.domains.evals import service as eval_service
from app.domains.evals.models import AgentVersion
from app.domains.feedback.models import AgentFeedback
from app.domains.identity.models import AuditEvent, User, WorkspaceMember
from app.main import app as shared_app


def _signup(name: str = "反馈工作区") -> dict:
    client = TestClient(shared_app)
    email = f"f{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "编辑", "workspace_name": name},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


@pytest.fixture()
def feedback_ctx() -> dict:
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
        db.commit()
        return task.id
    finally:
        db.close()


def _version(c: dict, *, agent_key: str = "content_strategist", task_type: str = "strategy_generate") -> AgentVersion:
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


def _put(c: dict, task_id: uuid.UUID, payload: dict | None = None):
    return c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/feedback",
        json=payload or {"rating": "useful", "outcome": "accepted", "tags": ["hook", "brand-fit"], "comment": "可用"},
        headers=c["h"],
    )


def test_feedback_upsert_is_idempotent_and_explains_version(feedback_ctx, db) -> None:
    c = feedback_ctx
    version = _version(c)
    task_id = _task(c)
    created = _put(c, task_id)
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["agent_version_id"] == str(version.id)
    assert body["rating"] == "useful"
    assert body["tags"] == ["brand-fit", "hook"]
    assert c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/feedback",
        json={"rating": "not_useful", "outcome": "edited", "tags": ["hook"], "comment": "钩子仍需修改"},
        headers=c["h"],
    ).status_code == 200
    rows = list(db.scalars(select(AgentFeedback).where(AgentFeedback.task_id == task_id)))
    assert len(rows) == 1
    assert rows[0].rating == "not_useful" and rows[0].outcome == "edited"
    actions = set(
        db.scalars(select(AuditEvent.action).where(AuditEvent.entity_id == rows[0].id))
    )
    assert actions == {"agent.feedback.created", "agent.feedback.updated"}


def test_feedback_rejects_unfinished_task_and_client_version_fields(feedback_ctx) -> None:
    c = feedback_ctx
    running = _task(c, status="running")
    assert _put(c, running).status_code == 422
    # The sanity check in recovery tests counts deliberately running rows. Leaving this
    # one queued would make the suite order-dependent, so finish it after the assertion.
    db = SessionLocal()
    try:
        db.get(AgentTask, running).status = "cancelled"
        db.commit()
    finally:
        db.close()
    assert _put(c, uuid.uuid4()).status_code == 404
    task_id = _task(c)
    response = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/feedback",
        json={"rating": "useful", "agent_version_id": str(uuid.uuid4())},
        headers=c["h"],
    )
    assert response.status_code == 422


def test_feedback_permissions_and_cross_workspace_isolation(feedback_ctx, db) -> None:
    c = feedback_ctx
    task_id = _task(c)
    viewer = _member(c, "viewer")
    assert c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/feedback",
        json={"rating": "useful"},
        headers=viewer,
    ).status_code == 403
    assert _put(c, task_id).status_code == 200
    assert c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/feedback", headers=viewer
    ).status_code == 200
    other = _signup("另一工作区")
    assert other["client"].get(
        f"/api/v1/workspaces/{other['ws']}/ai-tasks/{task_id}/feedback", headers=other["h"]
    ).status_code == 404
    assert other["client"].put(
        f"/api/v1/workspaces/{other['ws']}/ai-tasks/{task_id}/feedback",
        json={"rating": "useful"},
        headers=other["h"],
    ).status_code == 404
    summary = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-feedback/summary", headers=viewer
    )
    assert summary.status_code == 200
    assert summary.json()["total"] >= 1


def test_summary_filters_and_unversioned_feedback_is_separate(feedback_ctx) -> None:
    c = feedback_ctx
    version = _version(c)
    first = _task(c)
    second = _task(c)
    # Directly attach the version reference is intentionally impossible through the API;
    # use the service-owned task snapshot shape to exercise the supported attribution path.
    db = SessionLocal()
    try:
        for task_id in (first, second):
            task = db.get(AgentTask, task_id)
            task.input_json = {**task.input_json, "_agent_version_id": str(version.id)}
        db.commit()
    finally:
        db.close()
    assert _put(c, first, {"rating": "useful", "outcome": "accepted", "tags": ["hook"]}).status_code == 200
    assert _put(c, second, {"rating": "not_useful", "outcome": "rejected", "tags": ["hook", "facts"]}).status_code == 200
    result = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-feedback/summary?agent_version_id={version.id}",
        headers=c["h"],
    )
    assert result.status_code == 200
    assert result.json()["total"] == 1
    group = result.json()["items"][0]
    assert group["agent_version_id"] == str(version.id)
    assert group["useful_count"] == 1 and group["not_useful_count"] == 1
    assert group["useful_rate"] == 0.5
    assert {tag["tag"] for tag in group["tags"]} == {"hook", "facts"}
    unknown = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-feedback/summary?agent_version_id={uuid.uuid4()}",
        headers=c["h"],
    )
    assert unknown.status_code == 404


def test_feedback_does_not_change_content_or_evaluations(feedback_ctx, db) -> None:
    c = feedback_ctx
    task_id = _task(c)
    assert _put(c, task_id).status_code == 200
    versions = db.scalars(select(AgentVersion).where(AgentVersion.workspace_id == uuid.UUID(c["ws"]))).all()
    assert versions == []
    task = db.get(AgentTask, task_id)
    assert task.status == "succeeded"
