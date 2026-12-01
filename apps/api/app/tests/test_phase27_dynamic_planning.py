"""ADR-0027 — bounded, read-only dynamic Plan-and-Execute."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask
from app.domains.content.models import Content
from app.domains.identity.models import AuditEvent
from app.domains.orchestration import director
from app.domains.orchestration.models import AgentTaskPlan, AgentWorkflowVersion
from app.domains.projects.models import ContentProject
from app.domains.topics.models import Topic
from app.tests.test_phase5_content import content_ctx as content_ctx


def _url(c: dict, suffix: str) -> str:
    return f"/api/v1/workspaces/{c['ws']}/director{suffix}"


def _draft(c: dict, mode: str = "auto", headers: dict | None = None) -> dict:
    r = c["client"].post(_url(c, "/dynamic-drafts"), json={"project_id": c["pid"], "mode": mode}, headers=headers or c["h"])
    assert r.status_code == 200, r.text
    return r.json()


def _counts(ws: str) -> tuple[int, int, int]:
    with SessionLocal() as db:
        workspace_id = uuid.UUID(ws)
        return (
            db.scalar(select(func.count()).select_from(AgentTask).where(AgentTask.workspace_id == workspace_id)) or 0,
            db.scalar(select(func.count()).select_from(AgentTaskPlan).where(AgentTaskPlan.workspace_id == workspace_id)) or 0,
            db.scalar(
                select(func.count())
                .select_from(AgentWorkflowVersion)
                .where(AgentWorkflowVersion.workspace_id == workspace_id)
            )
            or 0,
        )


def test_draft_is_deterministic_read_only_and_has_a_frozen_identity(content_ctx) -> None:
    c = content_ctx
    before = _counts(c["ws"])
    draft = _draft(c)
    assert _counts(c["ws"]) == before, "a draft must create no task, plan, or workflow snapshot"
    assert len(draft["draft_id"]) == 64
    assert draft["read_only"] is True and draft["creates_tasks"] is False
    assert 2 <= len(draft["steps"]) <= 5
    assert {s["key"] for s in draft["steps"]} == {"trend", "competitor", "quality", "calendar"}
    assert draft["facts"]["topics"] == 1 and draft["facts"]["contents"] == 0
    assert draft["preflight"] == "ready"
    assert all(s["preflight"] == "ready" for s in draft["steps"])
    assert _draft(c) == draft, "the same project state must yield the same draft"


def test_mode_and_draft_freshness_are_part_of_the_identity(content_ctx) -> None:
    c = content_ctx
    auto = _draft(c, "auto")
    content = _draft(c, "content")
    assert [s["key"] for s in content["steps"]] == ["diagnose", "quality", "calendar"]
    stale = c["client"].post(
        _url(c, "/dynamic-proposals"),
        json={"project_id": c["pid"], "draft_id": auto["draft_id"], "objective": "按内容模式推进", "mode": "content"},
        headers=c["h"],
    )
    assert stale.status_code == 409
    assert _counts(c["ws"])[1] == 0


def test_project_state_change_invalidates_snapshot(content_ctx) -> None:
    c = content_ctx
    draft = _draft(c)
    with SessionLocal() as db:
        workspace_id = uuid.UUID(c["ws"])
        project_id = uuid.UUID(c["pid"])
        topic = db.scalar(select(Topic).where(Topic.project_id == project_id).limit(1))
        assert topic is not None
        db.add(
            Content(
                workspace_id=workspace_id,
                project_id=project_id,
                topic_id=topic.id,
                title="草案外新增内容",
                content_type="short_video",
                status="draft",
            )
        )
        db.commit()
    stale = c["client"].post(
        _url(c, "/dynamic-proposals"),
        json={"project_id": c["pid"], "draft_id": draft["draft_id"], "objective": "按旧草案推进"},
        headers=c["h"],
    )
    assert stale.status_code == 409
    assert "过期" in stale.json()["error"]["message"]


def test_whole_proposal_freezes_topology_and_waits_for_human(content_ctx) -> None:
    c = content_ctx
    draft = _draft(c)
    r = c["client"].post(
        _url(c, "/dynamic-proposals"),
        json={"project_id": c["pid"], "draft_id": draft["draft_id"], "objective": "完成选题质量审计与排期提案"},
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "awaiting_approval"
    assert body["draft_id"] == draft["draft_id"]
    assert body["preflight"] == "ready"
    assert body["steps"] == [s["key"] for s in draft["steps"]]
    assert [s["key"] for s in body["step_details"]] == body["steps"]
    assert len(body["workflow_template_sha256"]) == 64
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{body['plan_id']}", headers=c["h"])
    assert detail.status_code == 200
    assert detail.json()["plan"]["status"] == "awaiting_approval"
    assert [n["status"] for n in detail.json()["nodes"]] == ["pending"] * len(body["steps"])
    assert all(n["task_id"] is None for n in detail.json()["nodes"])
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, uuid.UUID(body["plan_id"]))
        assert plan is not None and plan.workflow_template_id is not None
        snapshot = db.get(AgentWorkflowVersion, plan.workflow_template_id)
        assert snapshot is not None and snapshot.content_sha256 == body["workflow_template_sha256"]
        audit_event = db.scalar(
            select(AuditEvent).where(
                AuditEvent.workspace_id == uuid.UUID(c["ws"]), AuditEvent.action == "director.dynamic_proposal_created"
            )
        )
        assert audit_event is not None
        assert audit_event.metadata_["draft_id"] == draft["draft_id"]
    assert _counts(c["ws"])[0] == 0, "proposal creation must not call a model"


def test_approved_dynamic_plan_runs_its_frozen_topology(content_ctx) -> None:
    c = content_ctx
    draft = _draft(c, "content")
    r = c["client"].post(
        _url(c, "/dynamic-proposals"),
        json={"project_id": c["pid"], "draft_id": draft["draft_id"], "objective": "诊断并审计当前内容", "mode": "content"},
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    plan_id = r.json()["plan_id"]
    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    nodes = run.json()["nodes"]
    assert [n["key"] for n in nodes] == ["diagnose", "quality", "calendar"]
    # The mock provider has no diagnosis fixture, so that node honestly fails schema
    # validation. The engine still runs the independent branch and rolls up failure;
    # an approval must never be reported as success just because some nodes ran.
    assert run.json()["plan"]["status"] == "failed"
    by_key = {n["key"]: n for n in nodes}
    assert by_key["diagnose"]["status"] == "failed"
    assert by_key["quality"]["status"] == "succeeded"
    assert by_key["calendar"]["status"] == "succeeded"


def test_disabled_agent_removes_its_steps_and_missing_research_dependency(content_ctx) -> None:
    c = content_ctx
    with SessionLocal() as db:
        project = db.get(ContentProject, uuid.UUID(c["pid"]))
        assert project is not None
        plan_draft = director.build_draft(
            db, workspace_id=uuid.UUID(c["ws"]), project_id=project.id, version_id="v2", mode="auto"
        )
        assert "trend" in {s.key for s in plan_draft.steps}
    disable = c["client"].patch(
        f"/api/v1/workspaces/{c['ws']}/agents/trend_researcher/enabled",
        json={"enabled": False},
        headers=c["h"],
    )
    assert disable.status_code == 200, disable.text
    # Removing the root also removes its dependent competitor. This leaves only
    # quality and calendar, so the bounded planner must fail closed rather than persist
    # a topology with a dangling or silently dropped dependency.
    rejected = c["client"].post(
        _url(c, "/dynamic-drafts"), json={"project_id": c["pid"], "mode": "auto"}, headers=c["h"]
    )
    assert rejected.status_code == 422
    assert _counts(c["ws"])[1] == 0

    # In content focus, quality/calendar remain available and the draft is still
    # executable. No disabled agent is replaced by an invented one.
    reenable = c["client"].patch(
        f"/api/v1/workspaces/{c['ws']}/agents/trend_researcher/enabled",
        json={"enabled": True},
        headers=c["h"],
    )
    assert reenable.status_code == 200
    draft = _draft(c, "content")
    keys = [s["key"] for s in draft["steps"]]
    assert "trend" not in keys
    assert "competitor" not in keys
    assert "quality" in keys and "calendar" in keys

    with SessionLocal() as db:
        plan_draft = director.build_draft(
            db, workspace_id=uuid.UUID(c["ws"]), project_id=uuid.UUID(c["pid"]), version_id="v2", mode="auto"
        )
        assert "trend" in {s.key for s in plan_draft.steps}


def test_single_actions_only_target_steps_without_unavailable_upstream(content_ctx) -> None:
    c = content_ctx
    draft = _draft(c)
    base = {"project_id": c["pid"], "draft_id": draft["draft_id"], "mode": "auto"}
    dependent = c["client"].post(
        _url(c, "/dynamic-nodes"), json={**base, "step_key": "quality", "objective": "单独审计"}, headers=c["h"]
    )
    assert dependent.status_code == 422
    assert "整体草案" in dependent.json()["error"]["message"]
    root = c["client"].post(
        _url(c, "/dynamic-nodes"), json={**base, "step_key": "trend", "objective": "单独研究趋势"}, headers=c["h"]
    )
    assert root.status_code == 201, root.text
    assert root.json()["steps"] == ["trend"]
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{root.json()['plan_id']}", headers=c["h"]).json()
    assert [n["key"] for n in detail["nodes"]] == ["trend"]
    assert detail["plan"]["status"] == "awaiting_approval"


def test_bad_inputs_archived_project_and_cross_workspace_fail_closed(content_ctx) -> None:
    c = content_ctx
    bad_id = c["client"].post(
        _url(c, "/dynamic-proposals"),
        json={"project_id": c["pid"], "draft_id": "x" * 64, "objective": "伪造草案"},
        headers=c["h"],
    )
    assert bad_id.status_code == 409
    bad_mode = c["client"].post(
        _url(c, "/dynamic-drafts"), json={"project_id": c["pid"], "mode": "publish"}, headers=c["h"]
    )
    assert bad_mode.status_code == 422
    cross = c["client"].post(
        _url(c, "/dynamic-drafts"), json={"project_id": str(uuid.uuid4())}, headers=c["h"]
    )
    assert cross.status_code == 404
    archived = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/status", json={"status": "archived"}, headers=c["h"]
    )
    assert archived.status_code == 200, archived.text
    draft_archived = c["client"].post(
        _url(c, "/dynamic-drafts"), json={"project_id": c["pid"]}, headers=c["h"]
    )
    assert draft_archived.status_code == 409
    assert _counts(c["ws"])[1] == 0
