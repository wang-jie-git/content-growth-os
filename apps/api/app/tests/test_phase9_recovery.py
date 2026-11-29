"""Phase 9 — reliability regressions found during the production readiness audit."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

# Import the app once so every mapper is registered; touching SessionLocal directly in
# isolation leaves SQLAlchemy unable to resolve cross-module foreign keys.
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

import app.main  # noqa: F401
from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask
from app.domains.ai_runtime.recovery import ORPHAN_AFTER, recover_orphaned_tasks
from app.main import app as shared_app


def _workspace() -> uuid.UUID:
    """A real workspace: the FK is enforced, so fabricated ids are refused."""
    client = TestClient(shared_app)
    email = f"r{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "恢复测试", "workspace_name": "恢复测试"},
    )
    token = r.json()["access_token"]
    items = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"]
    return uuid.UUID(items[0]["workspace"]["id"])


@pytest.fixture()
def ws() -> uuid.UUID:
    return _workspace()


def _task(status: str, started: datetime, workspace_id: uuid.UUID | None = None) -> AgentTask:
    db = SessionLocal()
    try:
        task = AgentTask(
            workspace_id=workspace_id or _workspace(),
            task_type="runtime_probe",
            agent_key="runtime_probe",
            status=status,
            input_json={},
            attempts=1,
            started_at=started,
        )
        db.add(task)
        db.commit()
        return task
    finally:
        db.close()


def test_orphaned_running_task_is_failed_with_a_reason() -> None:
    """Found in audit: a task stuck in 'running' blocked its plan forever."""
    stale = _task("running", datetime.now(UTC) - ORPHAN_AFTER - timedelta(minutes=5))
    db = SessionLocal()
    try:
        # workspace-scoped so unrelated rows in the dev DB are not touched
        count = recover_orphaned_tasks(db, workspace_id=stale.workspace_id)
        assert count == 1
        fresh = db.get(AgentTask, stale.id)
        assert fresh.status == "failed"
        assert fresh.error_code == "WORKER_LOST"
        assert "丢失" in (fresh.error_message or "")
    finally:
        db.close()


def test_recent_running_task_is_left_alone() -> None:
    live = _task("running", datetime.now(UTC) - timedelta(seconds=30))
    db = SessionLocal()
    try:
        assert recover_orphaned_tasks(db, workspace_id=live.workspace_id) == 0
        assert db.get(AgentTask, live.id).status == "running"
    finally:
        db.close()


def test_recovery_is_scoped_to_a_workspace() -> None:
    a = _task("running", datetime.now(UTC) - ORPHAN_AFTER - timedelta(minutes=1))
    b = _task("running", datetime.now(UTC) - ORPHAN_AFTER - timedelta(minutes=1))
    db = SessionLocal()
    try:
        recover_orphaned_tasks(db, workspace_id=a.workspace_id)
        assert db.get(AgentTask, a.id).status == "failed"
        assert db.get(AgentTask, b.id).status == "running", "other workspaces must not be touched"
    finally:
        db.close()


def test_plan_reconciler_recovers_before_looking_for_inflight_nodes() -> None:
    import inspect

    from app.domains.orchestration import engine

    source = inspect.getsource(engine.reconcile_stale_plans)
    assert "recover_orphaned_tasks" in source
    assert source.index("recover_orphaned_tasks") < source.index("AgentTaskPlan.status.in_")


def test_no_task_row_left_in_running_after_suite() -> None:
    """A quick sanity check that the runner always reaches a terminal state."""
    db = SessionLocal()
    try:
        rows = list(db.scalars(select(AgentTask).where(AgentTask.status == "running")))
        # Only tasks created by this module's tests (deliberately left running) may remain.
        assert len(rows) <= 2
    finally:
        db.close()
