"""V1.1 Phase 5 — controlled Director proposals and command-center reads."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask
from app.domains.identity.models import AuditEvent, User, WorkspaceMember
from app.domains.orchestration.models import AgentTaskPlan, AgentWorkflowVersion
from app.tests.test_phase5_content import content_ctx as content_ctx


def _url(c: dict, suffix: str) -> str:
    return f"/api/v1/workspaces/{c['ws']}/director{suffix}"


def _script_content(c: dict) -> str:
    topic = c["topic"]
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{topic['id']}/content", json={}, headers=c["h"]).json()
    return content["id"]


def test_proposal_waits_for_human_and_calls_no_model(content_ctx) -> None:
    c = content_ctx
    with SessionLocal() as db:
        before = db.scalar(
            select(func.count()).select_from(AgentTask).where(AgentTask.workspace_id == uuid.UUID(c["ws"]))
        )
    r = c["client"].post(
        _url(c, "/proposals"),
        json={"action": "script", "objective": "为本月三条通勤裤内容写一个能引发到店咨询的脚本", "project_id": c["pid"]},
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "awaiting_approval"
    assert body["workflow_key"] == "write_script"
    assert len(body["workflow_template_sha256"]) == 64
    assert body["workflow_template_version"] >= 1
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{body['plan_id']}", headers=c["h"]).json()
    assert detail["plan"]["status"] == "awaiting_approval"
    assert [n["status"] for n in detail["nodes"]] == ["pending"]
    assert detail["approvals"][0]["status"] == "pending"
    pending = c["client"].get(_url(c, "/approvals"), headers=c["h"]).json()
    assert [a["plan_id"] for a in pending["items"]] == [body["plan_id"]]
    with SessionLocal() as db:
        after = db.scalar(
            select(func.count()).select_from(AgentTask).where(AgentTask.workspace_id == uuid.UUID(c["ws"]))
        )
        plan = db.get(AgentTaskPlan, uuid.UUID(body["plan_id"]))
        audit_event = db.scalar(
            select(AuditEvent).where(
                AuditEvent.workspace_id == uuid.UUID(c["ws"]), AuditEvent.action == "director.proposal_created"
            )
        )
        assert plan is not None and plan.workflow_template_id is not None
        assert audit_event is not None
        assert body["workflow_template_version"] == db.get(AgentWorkflowVersion, plan.workflow_template_id).version
    assert after == before


def test_unsupported_action_and_missing_project_fail_closed(content_ctx) -> None:
    c = content_ctx
    bad = c["client"].post(
        _url(c, "/proposals"), json={"action": "publish_everything", "objective": "帮我发三条内容"}, headers=c["h"]
    )
    assert bad.status_code == 422
    assert "allowed_actions" in bad.json()["error"]["details"]
    missing = c["client"].post(
        _url(c, "/proposals"), json={"action": "topics", "objective": "生成十个通勤选题"}, headers=c["h"]
    )
    assert missing.status_code == 422
    with SessionLocal() as db:
        count = db.scalar(
            select(func.count()).select_from(AgentTaskPlan).where(AgentTaskPlan.workspace_id == uuid.UUID(c["ws"]))
        )
        assert count == 0


def test_proposal_rejects_cross_workspace_project(content_ctx) -> None:
    c = content_ctx
    r = c["client"].post(
        _url(c, "/proposals"),
        json={"action": "script", "objective": "写一个不存在的项目脚本", "project_id": str(uuid.uuid4())},
        headers=c["h"],
    )
    assert r.status_code == 404


def test_script_review_requires_owned_content(content_ctx) -> None:
    c = content_ctx
    content_id = _script_content(c)
    missing = c["client"].post(
        _url(c, "/proposals"),
        json={"action": "script_review", "objective": "审核脚本", "project_id": c["pid"]},
        headers=c["h"],
    )
    assert missing.status_code == 422
    wrong_project = c["client"].post(
        _url(c, "/proposals"),
        json={
            "action": "script_review",
            "objective": "审核脚本",
            "project_id": str(uuid.uuid4()),
            "content_id": content_id,
        },
        headers=c["h"],
    )
    assert wrong_project.status_code == 404
    ok = c["client"].post(
        _url(c, "/proposals"),
        json={
            "action": "script_review",
            "objective": "按品牌约束审核当前脚本",
            "project_id": c["pid"],
            "content_id": content_id,
        },
        headers=c["h"],
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["workflow_key"] == "script_revision"


def test_viewer_can_read_but_not_create(content_ctx) -> None:
    c = content_ctx
    with SessionLocal() as db:
        user = User(
            email=f"viewer-{uuid.uuid4().hex[:8]}@example.com",
            password_hash="x",
            display_name="只读",
        )
        db.add(user)
        db.flush()
        db.add(WorkspaceMember(workspace_id=uuid.UUID(c["ws"]), user_id=user.id, role="viewer"))
        db.commit()
    from app.core.security import hash_password

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == user.email))
        assert user is not None
        user.password_hash = hash_password("correct-horse-1")
        db.commit()
    login = c["client"].post(
        "/api/v1/auth/login", json={"email": user.email, "password": "correct-horse-1"}
    ).json()
    vh = {"Authorization": f"Bearer {login['access_token']}", "X-Workspace-Id": c["ws"]}
    actions = c["client"].get(_url(c, "/actions"), headers=vh)
    assert actions.status_code == 200 and actions.json()["total"] == 22
    plans = c["client"].get(_url(c, "/plans"), headers=vh)
    assert plans.status_code == 200
    draft = c["client"].post(_url(c, "/dynamic-drafts"), json={"project_id": c["pid"]}, headers=vh)
    assert draft.status_code == 200, draft.text
    blocked_draft = c["client"].post(
        _url(c, "/dynamic-proposals"),
        json={"project_id": c["pid"], "draft_id": draft.json()["draft_id"], "objective": "按草案推进"},
        headers=vh,
    )
    assert blocked_draft.status_code == 403
    blocked = c["client"].post(
        _url(c, "/proposals"), json={"action": "script", "objective": "写脚本", "project_id": c["pid"]}, headers=vh
    )
    assert blocked.status_code == 403
