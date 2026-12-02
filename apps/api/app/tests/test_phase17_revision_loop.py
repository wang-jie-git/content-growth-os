"""V1.1 Phase 6 — bounded audit/revision loop with explicit human decisions."""

from __future__ import annotations

import copy
import uuid

import pytest
from sqlalchemy import select

from app.ai.providers import mock
from app.core.errors import Conflict
from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask
from app.domains.content.models import ContentVersion
from app.domains.identity.models import AuditEvent, User, WorkspaceMember
from app.domains.orchestration import engine
from app.domains.orchestration.models import AgentTaskNode, AgentTaskPlan
from app.tests.test_phase5_content import GOOD_SCRIPT
from app.tests.test_phase5_content import content_ctx as content_ctx


def _review_fixture(original, verdict: str = "revise"):
    def fixture(system: str, json_schema: dict | None = None):
        result = original(system, json_schema)
        if result is not None and "verdict" in result and "scores" in result:
            result = copy.deepcopy(result)
            result["verdict"] = verdict
            result["findings"] = ["结尾没有具体动作"] if verdict != "pass" else []
            result["revision_priorities"] = ["把 CTA 改成预约量体"] if verdict != "pass" else []
        return result

    return fixture


def _loop_ctx(c: dict, monkeypatch: pytest.MonkeyPatch, verdict: str = "revise") -> tuple[str, str]:
    content = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]
    ).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"
    assert c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"]).status_code == 201
    monkeypatch.setattr(mock, "_fixture_for", _review_fixture(mock._fixture_for, verdict))
    proposal = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "script_revision_loop",
            "objective": "审核当前脚本；仅在人工批准后返修一次",
            "project_id": c["pid"],
            "content_id": content["id"],
        },
        headers=c["h"],
    )
    assert proposal.status_code == 201, proposal.text
    assert proposal.json()["workflow_key"] == "script_revision_loop"
    plan_id = proposal.json()["plan_id"]
    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    return content["id"], plan_id


def _detail(c: dict, plan_id: str) -> dict:
    response = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"])
    assert response.status_code == 200, response.text
    return response.json()


def test_initial_audit_pauses_before_any_revision(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    _, plan_id = _loop_ctx(c, monkeypatch)
    detail = _detail(c, plan_id)
    nodes = {n["key"]: n for n in detail["nodes"]}
    assert detail["plan"]["status"] == "paused"
    assert nodes["review"]["status"] == "succeeded"
    assert nodes["revision"]["status"] == "pending"
    assert nodes["re_review"]["status"] == "pending"
    suggestion = detail["revision_suggestion"]
    assert suggestion["eligible"] is True
    assert suggestion["loop"] == {
        "enabled": True,
        "stage": "revision_decision",
        "round": 1,
        "max_rounds": 2,
        "awaiting_decision": True,
        "last_verdict": "revise",
        "automatic_revision": False,
        "stop_reason": None,
    }
    with SessionLocal() as db:
        tasks = list(db.scalars(select(AgentTask).where(AgentTask.workspace_id == uuid.UUID(c["ws"]))))
        assert [t.task_type for t in tasks] == ["script_review"]
        event = db.scalar(
            select(AuditEvent).where(
                AuditEvent.workspace_id == uuid.UUID(c["ws"]),
                AuditEvent.action == "plan.loop.paused",
            )
        )
        assert event is not None and event.metadata_["round"] == 1


def test_approved_revision_creates_new_draft_and_reviews_exactly_it(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    content_id, plan_id = _loop_ctx(c, monkeypatch)
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content_id}"
    before = c["client"].get(base, headers=c["h"]).json()
    response = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions",
        json={"note": "确认按审核意见返修"},
        headers=c["h"],
    )
    assert response.status_code == 200, response.text
    out = response.json()
    nodes = {n["key"]: n for n in out["nodes"]}
    assert nodes["revision"]["status"] == "succeeded"
    assert nodes["re_review"]["status"] == "succeeded"
    assert out["plan"]["status"] == "paused"
    assert out["revision_suggestion"]["eligible"] is True
    assert out["revision_suggestion"]["rounds_used"] == 1
    assert out["revision_suggestion"]["loop"]["stage"] == "human_spot_check"
    assert out["revision_suggestion"]["loop"]["awaiting_decision"] is False
    assert "1 / 2" in out["revision_suggestion"]["reason"]

    # A fresh GET must show the same measured stop. A second round is available only
    # through the explicit human endpoint, never as an automatic continuation.
    settled = _detail(c, plan_id)
    settled_nodes = {n["key"]: n for n in settled["nodes"]}
    assert settled["plan"]["status"] == "paused"
    assert settled["revision_suggestion"]["loop"]["stage"] == "human_spot_check"
    assert settled_nodes["revision"]["status"] == "succeeded"
    assert settled_nodes["re_review"]["status"] == "succeeded"

    after = c["client"].get(base, headers=c["h"]).json()
    assert after["content"]["status"] == "draft"
    assert after["current_version"]["source"] == "ai"
    assert after["current_version"]["version"] == before["current_version"]["version"] + 1

    with SessionLocal() as db:
        revision_task = db.get(AgentTask, uuid.UUID(nodes["revision"]["task_id"]))
        re_review_task = db.get(AgentTask, uuid.UUID(nodes["re_review"]["task_id"]))
        assert len(list(db.scalars(select(AgentTask).where(AgentTask.workspace_id == uuid.UUID(c["ws"]))))) == 3
        version = db.scalar(
            select(ContentVersion).where(
                ContentVersion.content_id == uuid.UUID(content_id),
                ContentVersion.version == after["current_version"]["version"],
            )
        )
        assert revision_task is not None and re_review_task is not None and version is not None
        assert version.task_id == revision_task.id
        assert revision_task.input_json["content_id"] == content_id
        assert revision_task.input_json["revision_round"] == 1
        assert revision_task.input_json["audit_findings"] == ["结尾没有具体动作"]
        assert revision_task.input_json["revision_priorities"] == ["把 CTA 改成预约量体"]
        assert re_review_task.input_json["version_id"] == str(version.id)
        assert re_review_task.input_json["review_evidence"]["version_id"] == str(version.id)
        revision_node = db.get(AgentTaskNode, uuid.UUID(nodes["revision"]["id"]))
        assert revision_node is not None
        assert revision_node.metadata_json["approved_by"]
        assert revision_node.metadata_json["approved_at"]
        revision_event = db.scalar(
            select(AuditEvent).where(
                AuditEvent.workspace_id == uuid.UUID(c["ws"]),
                AuditEvent.action == "plan.revision_requested",
            )
        )
        assert revision_event is not None and revision_event.metadata_["bounded_loop"] is True

    # A second manual round is allowed once, and only once: the following call hits
    # the hard 2 / 2 limit instead of silently appending another revision.
    second = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={"note": "人工第二轮回退"}, headers=c["h"]
    )
    assert second.status_code == 200, second.text
    assert second.json()["revision_suggestion"]["loop"]["round"] == 2
    duplicate = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"]
    )
    assert duplicate.status_code == 409


def test_re_review_fails_instead_of_auditing_the_old_draft(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    _, plan_id = _loop_ctx(c, monkeypatch)
    monkeypatch.setattr(engine, "_loop_re_review_version", lambda db, plan, template, node_key=None: None)
    response = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"]
    )
    assert response.status_code == 200, response.text
    nodes = {n["key"]: n for n in response.json()["nodes"]}
    assert nodes["revision"]["status"] == "succeeded"
    assert nodes["re_review"]["status"] == "failed"
    assert "缺少本轮返修产出的草稿版本" in nodes["re_review"]["error_message"]
    assert response.json()["plan"]["status"] == "failed"
    with SessionLocal() as db:
        reviews = list(
            db.scalars(
                select(AgentTask)
                .where(
                    AgentTask.workspace_id == uuid.UUID(c["ws"]),
                    AgentTask.task_type == "script_review",
                )
                .order_by(AgentTask.created_at)
            )
        )
        # The failed re-review must not have been dispatched against the old draft.
        assert len(reviews) == 1


@pytest.mark.parametrize("verdict", ["pass", "block"])
def test_non_revise_verdict_stops_at_decision_without_offering_revision(
    content_ctx, monkeypatch: pytest.MonkeyPatch, verdict: str
) -> None:
    c = content_ctx
    _, plan_id = _loop_ctx(c, monkeypatch, verdict=verdict)
    detail = _detail(c, plan_id)
    assert detail["plan"]["status"] == "paused"
    assert detail["revision_suggestion"]["eligible"] is False
    assert detail["revision_suggestion"]["verdict"] == verdict
    assert detail["revision_suggestion"]["loop"]["last_verdict"] == verdict
    blocked = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"]
    )
    assert blocked.status_code == 409
    with SessionLocal() as db:
        assert db.scalar(
            select(AgentTask).where(
                AgentTask.workspace_id == uuid.UUID(c["ws"]), AgentTask.task_type == "script_action"
            )
        ) is None


def test_loop_template_validation_fails_closed() -> None:
    base = engine.WORKFLOWS["script_revision_loop"]
    missing_re_review = {
        key: value for key, value in base.revision_policy.items() if key != "re_review_node"
    }
    missing_audit = {
        **base.revision_policy,
        "re_review_node": "missing",
    }
    bad_type = {
        **base.revision_policy,
        "re_review_node": "revision",
    }
    too_many = {**base.revision_policy, "max_rounds": 3}
    for policy in (missing_audit, bad_type, too_many):
        broken = engine.WorkflowTemplate(
            key=base.key, title=base.title, steps=base.steps, revision_policy=policy
        )
        with pytest.raises(Conflict):
            engine._validate_topology(engine._topology_payload(engine._template_payload(broken)))
    # Omitting re_review_node is a legacy two-node policy and cannot apply to the
    # three-node loop, whose re-review would otherwise never be gated.
    incomplete = engine.WorkflowTemplate(
        key=base.key,
        title=base.title,
        steps=base.steps,
        revision_policy=missing_re_review,
    )
    with pytest.raises(Conflict):
        engine._validate_topology(engine._topology_payload(engine._template_payload(incomplete)))


def test_revision_decision_permissions_and_workspace_isolation(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    _, plan_id = _loop_ctx(c, monkeypatch)
    detail = _detail(c, plan_id)
    assert detail["revision_suggestion"]["eligible"] is True
    other_ws = c["client"].post("/api/v1/workspaces", json={"name": "循环隔离"}, headers=c["h"])
    assert other_ws.status_code == 201, other_ws.text
    other_id = other_ws.json()["workspace"]["id"]
    headers = {"X-Workspace-Id": other_id, **{k: v for k, v in c["h"].items() if k != "X-Workspace-Id"}}
    assert c["client"].get(f"/api/v1/workspaces/{other_id}/plans/{plan_id}", headers=headers).status_code == 404
    assert c["client"].post(
        f"/api/v1/workspaces/{other_id}/plans/{plan_id}/revisions", json={}, headers=headers
    ).status_code == 404
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, uuid.UUID(plan_id))
        assert plan is not None and plan.status == "paused"


def test_viewer_can_read_loop_but_cannot_approve_revision(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    _, plan_id = _loop_ctx(c, monkeypatch)
    with SessionLocal() as db:
        user = User(
            email=f"loop-viewer-{uuid.uuid4().hex[:8]}@example.com",
            password_hash="x",
            display_name="只读",
        )
        db.add(user)
        db.flush()
        db.add(WorkspaceMember(workspace_id=uuid.UUID(c["ws"]), user_id=user.id, role="viewer"))
        db.commit()
        viewer_email = user.email
    from app.core.security import hash_password

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == viewer_email))
        assert user is not None
        user.password_hash = hash_password("correct-horse-1")
        db.commit()
    login = c["client"].post(
        "/api/v1/auth/login", json={"email": viewer_email, "password": "correct-horse-1"}
    )
    assert login.status_code == 200, login.text
    vh = {"Authorization": f"Bearer {login.json()['access_token']}", "X-Workspace-Id": c["ws"]}
    visible = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=vh)
    assert visible.status_code == 200
    assert visible.json()["revision_suggestion"]["eligible"] is True
    blocked = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=vh
    )
    assert blocked.status_code == 403
    assert _detail(c, plan_id)["plan"]["status"] == "paused"
