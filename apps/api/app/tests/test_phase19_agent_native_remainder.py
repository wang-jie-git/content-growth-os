"""V1.1 Phase 17 — specialist workflows and the opt-in auto-revision allowance.

The automatic mode is deliberately narrow: at most two rounds, enabled by the same
human who approves the exact audited plan, and it always ends at a human spot-check.
It is not a dynamic DAG, an unbounded loop, or permission to approve/publish content.
"""

from __future__ import annotations

import copy
import uuid

import pytest
from sqlalchemy import select

from app.ai.agent_registry import AGENTS
from app.ai.providers import mock
from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask
from app.domains.identity.models import AuditEvent
from app.domains.orchestration import director, engine
from app.domains.orchestration.models import AgentTaskNode, AgentTaskPlan
from app.tests.test_phase5_content import GOOD_SCRIPT
from app.tests.test_phase5_content import content_ctx as content_ctx


def _detail(c: dict, plan_id: str) -> dict:
    response = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"])
    assert response.status_code == 200, response.text
    return response.json()


def _review_fixture(original, verdict: str):
    def fixture(system: str, json_schema: dict | None = None):
        result = original(system, json_schema)
        if result is not None and "verdict" in result and "scores" in result:
            result = copy.deepcopy(result)
            result["verdict"] = verdict
            result["findings"] = ["结尾没有具体动作"] if verdict != "pass" else []
            result["revision_priorities"] = ["把 CTA 改成预约量体"] if verdict != "pass" else []
            result["blocking_issues"] = []
        return result

    return fixture


def _content_with_script(c: dict) -> str:
    content = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]
    ).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"
    version = c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"])
    assert version.status_code == 201, version.text
    return content["id"]


def test_every_business_role_has_a_server_owned_workflow() -> None:
    assert len(engine.WORKFLOWS) == 25
    workflow_agents = {step.agent_key for template in engine.WORKFLOWS.values() for step in template.steps}
    # runtime_probe is a system self-check, not a business workflow.
    # brand_strategist is exercised through the brand interview profile endpoint,
    # not through a standalone project plan. workflow_h_intake is a natural-language
    # routing entry (ADR-0028), not a fixed business DAG node; its real task and budget
    # path is covered by test_phase28_workflow_h.py. Every other business role is here.
    assert workflow_agents == set(AGENTS) - {"runtime_probe", "brand_strategist", "workflow_h_intake"}
    assert len(director.ACTIONS) == 22
    assert "script_revision_loop" in director.ACTIONS


def test_new_research_workflows_are_honest_without_supplied_sources(content_ctx) -> None:
    c = content_ctx
    for action in ("trend_research", "competitor_analysis"):
        proposal = c["client"].post(
            f"/api/v1/workspaces/{c['ws']}/director/proposals",
            json={"action": action, "objective": "核对公开来源后再给结论", "project_id": c["pid"]},
            headers=c["h"],
        )
        assert proposal.status_code == 201, proposal.text
        plan_id = proposal.json()["plan_id"]
        run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
        assert run.status_code == 200, run.text
        nodes = run.json()["nodes"]
        assert len(nodes) == 1 and nodes[0]["status"] == "succeeded"
        assert nodes[0]["output_json"]["mode"] == "none"
        assert nodes[0]["output_json"]["research_available"] is False
        assert nodes[0]["output_json"]["sources_used"] == []


def test_strategy_quality_review_reads_existing_strategy_and_director_brief_does_not_mutate(content_ctx) -> None:
    c = content_ctx
    proposal = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={"action": "strategy_quality_review", "objective": "复核已批准策略是否可执行", "project_id": c["pid"]},
        headers=c["h"],
    )
    assert proposal.status_code == 201, proposal.text
    plan_id = proposal.json()["plan_id"]
    assert proposal.json()["workflow_key"] == "strategy_quality_review"
    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    node = run.json()["nodes"][0]
    assert node["status"] == "succeeded"
    assert node["output_json"]["verdict"] in ("pass", "revise", "block")

    brief = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={"action": "director_brief", "objective": "说明下一步该做什么"},
        headers=c["h"],
    )
    assert brief.status_code == 201, brief.text
    assert brief.json()["workflow_key"] == "director_brief"


def test_auto_revise_requires_explicit_opt_in_and_is_rejected_elsewhere(content_ctx) -> None:
    c = content_ctx
    content_id = _content_with_script(c)
    bad = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "script_review",
            "objective": "审核",
            "project_id": c["pid"],
            "content_id": content_id,
            "auto_revise": True,
        },
        headers=c["h"],
    )
    assert bad.status_code == 422
    with SessionLocal() as db:
        # Other tests may run in this shared database, so scope this proof to the
        # workspace that attempted the unsupported opt-in.
        assert (
            db.scalar(
                select(AgentTaskPlan).where(
                    AgentTaskPlan.workspace_id == uuid.UUID(c["ws"]),
                    AgentTaskPlan.auto_revision_at.is_not(None),
                )
            )
            is None
        )


def test_opt_in_automatic_allowance_stops_at_two_round_human_spot_check(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    content_id = _content_with_script(c)
    monkeypatch.setattr(mock, "_fixture_for", _review_fixture(mock._fixture_for, "revise"))
    proposal = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "script_revision_loop",
            "objective": "批准后最多自动返修两轮，随后人工抽查",
            "project_id": c["pid"],
            "content_id": content_id,
            "auto_revise": True,
        },
        headers=c["h"],
    )
    assert proposal.status_code == 201, proposal.text
    plan_id = proposal.json()["plan_id"]
    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    detail = run.json()
    nodes = {n["key"]: n for n in detail["nodes"]}
    assert detail["plan"]["status"] == "paused"
    assert nodes["review"]["status"] == "succeeded"
    assert nodes["revision"]["status"] == "succeeded"
    assert nodes["re_review"]["status"] == "succeeded"
    loop = detail["revision_suggestion"]["loop"]
    assert loop["automatic_revision"] is True
    assert loop["stage"] == "human_spot_check"
    assert loop["awaiting_decision"] is False

    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, uuid.UUID(plan_id))
        assert plan is not None and plan.auto_revision_at is not None
        tasks = list(
            db.scalars(
                select(AgentTask)
                .where(AgentTask.workspace_id == uuid.UUID(c["ws"]))
                .order_by(AgentTask.created_at, AgentTask.id)
            )
        )
        assert [t.task_type for t in tasks] == [
            "script_review",
            "script_action",
            "script_review",
            "script_review",
            "script_action",
            "script_review",
        ]
        revision_node = db.get(AgentTaskNode, uuid.UUID(nodes["revision"]["id"]))
        assert revision_node is not None
        assert revision_node.metadata_json["auto_approved"] is True
        approved = db.scalar(
            select(AuditEvent).where(
                AuditEvent.workspace_id == uuid.UUID(c["ws"]), AuditEvent.action == "plan.approved"
            )
        )
        assert approved is not None and approved.metadata_["automatic_revision"] is True

    # There is never a second automatic round.
    duplicate = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"])
    assert duplicate.status_code == 409


def test_auto_marker_cannot_execute_without_plan_level_approval(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    """A forged/legacy node marker alone must not bypass the human decision."""
    c = content_ctx
    content_id = _content_with_script(c)
    monkeypatch.setattr(mock, "_fixture_for", _review_fixture(mock._fixture_for, "revise"))
    proposal = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "script_revision_loop",
            "objective": "验证审批证明",
            "project_id": c["pid"],
            "content_id": content_id,
        },
        headers=c["h"],
    )
    assert proposal.status_code == 201, proposal.text
    plan_id = uuid.UUID(proposal.json()["plan_id"])
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, plan_id)
        revision = db.scalar(
            select(AgentTaskNode).where(AgentTaskNode.plan_id == plan_id, AgentTaskNode.key == "revision")
        )
        assert plan is not None and revision is not None
        revision.metadata_json = {"approved_by": "forged", "auto_approved": True}
        db.commit()
    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    nodes = {n["key"]: n for n in run.json()["nodes"]}
    assert nodes["review"]["status"] == "succeeded"
    assert nodes["revision"]["status"] == "pending"
    assert run.json()["plan"]["status"] == "paused"


def test_auto_revise_is_blocked_up_front_when_workspace_budget_is_exhausted(content_ctx) -> None:
    """The opt-in allowance reserves two extra writer calls; refuse before a plan exists."""
    c = content_ctx
    content_id = _content_with_script(c)
    saved = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-settings/budget",
        headers=c["h"],
        json={"enabled": True, "period_days": 30, "max_tokens": 1000},
    )
    assert saved.status_code == 200, saved.text

    blocked = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "script_revision_loop",
            "objective": "预算不足时不应生成自动返修计划",
            "project_id": c["pid"],
            "content_id": content_id,
            "auto_revise": True,
        },
        headers=c["h"],
    )
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["error"]["code"] == "AI_BUDGET_EXCEEDED"
    with SessionLocal() as db:
        assert (
            db.scalar(
                select(AgentTaskPlan).where(
                    AgentTaskPlan.workspace_id == uuid.UUID(c["ws"]),
                    AgentTaskPlan.auto_revision_at.is_not(None),
                )
            )
            is None
        )

    # The same plan without opt-in does not reserve the extra call and is still allowed;
    # the remaining budget is enforced again per agent task at execution time.
    manual = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "script_revision_loop",
            "objective": "手动返修计划不预占自动返修额度",
            "project_id": c["pid"],
            "content_id": content_id,
        },
        headers=c["h"],
    )
    assert manual.status_code == 201, manual.text
    with SessionLocal() as db:
        plan = db.get(AgentTaskPlan, uuid.UUID(manual.json()["plan_id"]))
        assert plan is not None
        assert plan.auto_revision_at is None
        assert plan.auto_revision_estimate is None


def test_director_brief_response_has_no_project_and_link_points_to_director_list(content_ctx) -> None:
    c = content_ctx
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={"action": "director_brief", "objective": "列出下一步动作"},
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["project_id"] is None
    assert body["auto_revision_at"] is None
    assert body["auto_revision_estimate"] is None
    assert body["detail_url"] == f"/api/v1/workspaces/{c['ws']}/director/plans/{body['plan_id']}"


def test_auto_revise_is_rejected_before_any_budget_or_plan_lookup(content_ctx) -> None:
    c = content_ctx
    content_id = _content_with_script(c)
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "visual",
            "objective": "生成分镜",
            "project_id": c["pid"],
            "content_id": content_id,
            "auto_revise": True,
        },
        headers=c["h"],
    )
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"
    with SessionLocal() as db:
        assert db.scalar(select(AgentTaskPlan).where(AgentTaskPlan.workspace_id == uuid.UUID(c["ws"]))) is None
