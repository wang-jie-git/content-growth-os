"""V1.1 Phase 4A — immutable workflow snapshots and human-approved script revision."""

from __future__ import annotations

import copy
import uuid
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.ai.providers import mock
from app.core.errors import Conflict
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask
from app.domains.identity.models import User, WorkspaceMember
from app.domains.orchestration import engine
from app.domains.orchestration.models import AgentTaskPlan, AgentWorkflowVersion
from app.main import app as shared_app
from app.tests.test_phase5_content import GOOD_SCRIPT
from app.tests.test_phase5_content import content_ctx as content_ctx


def test_workflow_snapshot_is_reused_and_plan_binds_hash(content_ctx) -> None:
    c = content_ctx
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"
    assert c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"]).status_code == 201

    first = c["client"].post(f"{base}/script-review", headers=c["h"])
    second = c["client"].post(f"{base}/script-review", headers=c["h"])
    assert first.status_code == 201 and second.status_code == 201
    a, b = first.json(), second.json()
    assert a["workflow_template"]["id"] == b["workflow_template"]["id"]
    assert a["workflow_template"]["version"] == b["workflow_template"]["version"] == 1
    assert a["plan"]["workflow_template_sha256"] == a["workflow_template"]["content_sha256"]
    assert b["plan"]["workflow_template_id"] == a["workflow_template"]["id"]

    with SessionLocal() as db:
        rows = list(db.scalars(select(AgentWorkflowVersion).where(AgentWorkflowVersion.workspace_id == uuid.UUID(c["ws"]))))
        assert len(rows) == 1
        assert len(rows[0].content_sha256) == 64


def test_invalid_topology_examples_fail_closed() -> None:
    base = engine.WORKFLOWS["script_revision"]
    duplicate = replace(base, steps=(base.steps[0], replace(base.steps[1], key="review")))
    with pytest.raises(Conflict):
        engine._validate_topology(engine._topology_payload(engine._template_payload(duplicate)))
    cycle = replace(
        base,
        steps=(replace(base.steps[0], depends_on=("revision",)), base.steps[1]),
    )
    with pytest.raises(Conflict):
        engine._validate_topology(engine._topology_payload(engine._template_payload(cycle)))
    mismatch = replace(base, steps=(replace(base.steps[0], agent_key="script_writer"), base.steps[1]))
    with pytest.raises(Conflict):
        engine._validate_topology(engine._topology_payload(engine._template_payload(mismatch)))
    bad_policy = replace(base, revision_policy={**base.revision_policy, "max_rounds": 4})
    with pytest.raises(Conflict):
        engine._validate_topology(engine._topology_payload(engine._template_payload(bad_policy)))


def test_plan_cannot_accept_client_supplied_template(content_ctx) -> None:
    c = content_ctx
    forged_id = uuid.uuid4()
    forged_sha = "f" * 64
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/strategy/plan",
        json={"workflow_template_id": str(forged_id), "workflow_template_sha256": forged_sha, "steps": [{"key": "forged"}]},
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    detail = r.json()
    assert detail["plan"]["workflow_template_id"] != str(forged_id)
    assert detail["plan"]["workflow_template_sha256"] != forged_sha
    assert [n["key"] for n in detail["nodes"]] != ["forged"]


def test_plan_execution_rejects_template_drift(content_ctx) -> None:
    c = content_ctx
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/strategy/plan", json={}, headers=c["h"])
    plan_id = uuid.UUID(r.json()["plan"]["id"])
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, plan_id)
        assert plan is not None
        plan.workflow_template_sha256 = "0" * 64
        db.commit()
    rejected = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert rejected.status_code == 409, rejected.text
    with SessionLocal() as db:
        assert all(node.status == "pending" for node in engine.plan_nodes(db, plan_id))


def test_plan_detail_rejects_template_binding_drift(content_ctx) -> None:
    c = content_ctx
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/strategy/plan", json={}, headers=c["h"])
    plan_id = uuid.UUID(r.json()["plan"]["id"])
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, plan_id)
        assert plan is not None
        plan.workflow_template_sha256 = "0" * 64
        db.commit()
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"])
    assert detail.status_code == 409, detail.text


def _review_ctx(c: dict, monkeypatch: pytest.MonkeyPatch, *, verdict: str = "revise") -> tuple[str, str, dict]:
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"
    assert c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"]).status_code == 201

    original = mock._fixture_for

    def fixture(system: str, json_schema: dict | None = None):
        result = original(system, json_schema)
        if result is not None and "verdict" in result and "scores" in result:
            result = copy.deepcopy(result)
            result["verdict"] = verdict
            result["findings"] = ["结尾没有具体动作"] if verdict != "pass" else []
            result["revision_priorities"] = ["把 CTA 改成预约量体"] if verdict != "pass" else []
        return result

    monkeypatch.setattr(mock, "_fixture_for", fixture)
    plan = c["client"].post(f"{base}/script-review", headers=c["h"])
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert detail["workflow_template"]["workflow_key"] == "review_script"
    plan_id = detail["plan"]["id"]
    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    assert run.json()["plan"]["status"] == "succeeded"
    return content["id"], plan_id, run.json()


def test_human_revision_produces_a_draft_version_and_never_approves(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    content_id, plan_id, _ = _review_ctx(c, monkeypatch)
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content_id}"
    before = c["client"].get(base, headers=c["h"]).json()
    assert before["content"]["status"] == "draft"
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, uuid.UUID(plan_id))
        assert plan is not None
        objective = plan.objective
        plan.workflow_key = "script_revision"
        template = engine._snapshot_for_template(
            db,
            workspace_id=uuid.UUID(c["ws"]),
            template=engine.WORKFLOWS["script_revision"],
            user_id=None,
        )
        plan.workflow_template_id = template.id
        plan.workflow_template_sha256 = template.content_sha256
        db.commit()
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"]).json()
    assert detail["revision_suggestion"]["eligible"] is True
    assert detail["revision_suggestion"]["verdict"] == "revise"
    assert detail["revision_suggestion"]["rounds_used"] == 0
    assert detail["plan"]["objective"] == objective

    revised = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={"note": "客户同意按意见修改"}, headers=c["h"]
    )
    assert revised.status_code == 200, revised.text
    out = revised.json()
    nodes = {n["key"]: n for n in out["nodes"]}
    assert "revision" in nodes and nodes["revision"]["status"] == "succeeded"
    assert out["plan"]["status"] == "succeeded"
    assert out["plan"]["objective"] == objective
    assert out["revision_suggestion"]["rounds_used"] == 1
    assert out["revision_suggestion"]["eligible"] is False

    after = c["client"].get(base, headers=c["h"]).json()
    assert after["content"]["status"] == "draft"
    assert after["current_version"]["version"] > before["current_version"]["version"]
    assert after["current_version"]["source"] == "ai"
    assert c["client"].get(f"{base}/reviews", headers=c["h"]).json()["summary"]["latest"] is None

    duplicate = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"])
    assert duplicate.status_code == 409

    with SessionLocal() as db:
        task = db.get(AgentTask, uuid.UUID(nodes["revision"]["task_id"]))
        assert task is not None
        assert task.input_json["content_id"] == content_id
        assert task.input_json["revision_round"] == 1
        assert task.input_json["audit_findings"] == ["结尾没有具体动作"]
        assert task.input_json["revision_priorities"] == ["把 CTA 改成预约量体"]
        assert task.input_json["_original_script"]
        assert "结尾没有具体动作" in task.input_json["instruction"]
        plans = db.scalar(select(func.count()).select_from(AgentTaskPlan).where(AgentTaskPlan.id == uuid.UUID(plan_id)))
        assert plans == 1


@pytest.mark.parametrize(
    ("verdict", "expected_reason"),
    [("pass", None), ("block", None)],
)
def test_non_revise_verdict_does_not_offer_revision(
    content_ctx, monkeypatch: pytest.MonkeyPatch, verdict: str, expected_reason: str | None
) -> None:
    c = content_ctx
    _, plan_id, _ = _review_ctx(c, monkeypatch, verdict=verdict)
    _bind_revision_template(c, plan_id)
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"]).json()
    assert detail["revision_suggestion"]["verdict"] == verdict
    assert detail["revision_suggestion"]["eligible"] is False
    blocked = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"])
    assert blocked.status_code == 409


def _insert_revision_round(c: dict, plan_id: str, round_no: int) -> None:
    """Model a completed human-approved round without fabricating audit evidence.

    The API deliberately does not re-run the audit after a revision. These rows
    only let the ceiling test reach the third round; eligibility still requires
    a fresh re-audit of each new draft.
    """
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, uuid.UUID(plan_id))
        assert plan is not None
        nodes = engine.plan_nodes(db, plan.id)
        audit = next(n for n in nodes if n.key == "review")
        assert audit.task_id is not None
        node_key = "revision" if round_no == 1 else f"revision-r{round_no}"
        assert all(n.key != node_key for n in nodes)
        db.add(
            engine.AgentTaskNode(
                workspace_id=plan.workspace_id,
                plan_id=plan.id,
                key=node_key,
                label=f"按审核意见返修（第 {round_no} 轮）",
                agent_key="script_writer",
                task_type="script_action",
                depends_on=[audit.key],
                sort_order=max(n.sort_order for n in nodes) + 1,
                status="succeeded",
                task_id=audit.task_id,
            )
        )
        db.commit()


def test_revision_ceiling_is_enforced(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    _, plan_id, _ = _review_ctx(c, monkeypatch)
    _bind_revision_template(c, plan_id)
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"])
    assert r.status_code == 200, r.text
    assert r.json()["revision_suggestion"]["rounds_used"] == 1
    _insert_revision_round(c, plan_id, 2)
    _insert_revision_round(c, plan_id, 3)
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"]).json()
    suggestion = detail["revision_suggestion"]
    assert suggestion["eligible"] is False
    assert suggestion["rounds_used"] == suggestion["max_rounds"] == 3
    assert "上限" in suggestion["reason"]
    assert c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"]).status_code == 409


def test_revision_requires_reaudit_before_another_round(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    _, plan_id, _ = _review_ctx(c, monkeypatch)
    _bind_revision_template(c, plan_id)
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"])
    assert r.status_code == 200, r.text
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"]).json()
    suggestion = detail["revision_suggestion"]
    assert suggestion["rounds_used"] == 1
    assert suggestion["eligible"] is False
    assert "重新质检" in suggestion["reason"]
    assert c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"]).status_code == 409


def test_revision_rejects_newer_manual_version(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    content_id, plan_id, _ = _review_ctx(c, monkeypatch)
    _bind_revision_template(c, plan_id)
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content_id}"
    edited = c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"])
    assert edited.status_code == 201
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"]).json()
    assert detail["revision_suggestion"]["eligible"] is False
    assert "重新质检" in detail["revision_suggestion"]["reason"]
    assert c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"]).status_code == 409


def _bind_revision_template(c: dict, plan_id: str) -> None:
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, uuid.UUID(plan_id))
        assert plan is not None
        template = engine._snapshot_for_template(
            db,
            workspace_id=uuid.UUID(c["ws"]),
            template=engine.WORKFLOWS["script_revision"],
            user_id=None,
        )
        plan.workflow_template_id = template.id
        plan.workflow_template_sha256 = template.content_sha256
        db.commit()


def _member(c: dict, role: str) -> dict:
    email = f"{role}{uuid.uuid4().hex[:10]}@example.com"
    with SessionLocal() as db:
        user = User(email=email, password_hash=hash_password("correct-horse-1"), display_name=role)
        db.add(user)
        db.flush()
        db.add(WorkspaceMember(workspace_id=uuid.UUID(c["ws"]), user_id=user.id, role=role))
        db.commit()
    token = TestClient(shared_app).post(
        "/api/v1/auth/login", json={"email": email, "password": "correct-horse-1"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": c["ws"]}


def test_revision_permissions_and_cross_workspace_isolation(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    _, plan_id, _ = _review_ctx(c, monkeypatch)
    _bind_revision_template(c, plan_id)
    viewer = _member(c, "viewer")
    assert c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=viewer).status_code == 403
    editor = _member(c, "editor")
    ok = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=editor)
    assert ok.status_code == 200, ok.text

    other = c["client"]
    email = f"o{uuid.uuid4().hex[:10]}@example.com"
    reg = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    token = reg.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws2}
    assert other.get(f"/api/v1/workspaces/{ws2}/plans/{plan_id}", headers=h2).status_code == 404
    assert other.post(f"/api/v1/workspaces/{ws2}/plans/{plan_id}/revisions", json={}, headers=h2).status_code == 404
