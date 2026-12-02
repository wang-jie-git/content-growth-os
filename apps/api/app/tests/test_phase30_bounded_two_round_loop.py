"""Phase 30 — opt-in two-round loop with budget checks and hard human endpoints."""

from __future__ import annotations

import copy
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.ai.providers import mock
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask, AgentUsageRecord
from app.domains.identity.ai_budget import evaluate
from app.domains.identity.models import AuditEvent, Workspace
from app.domains.orchestration import engine
from app.domains.orchestration.models import AgentTaskPlan
from app.tests.test_phase5_content import GOOD_SCRIPT
from app.tests.test_phase5_content import content_ctx as content_ctx


def _verdicts(*verdicts: str):
    """Return a deterministic audit fixture while leaving writer output untouched."""
    original = mock._fixture_for
    calls = {"review": 0}

    def fixture(system: str, json_schema: dict | None = None):
        result = original(system, json_schema)
        if result is not None and "verdict" in result and "scores" in result:
            result = copy.deepcopy(result)
            index = min(calls["review"], len(verdicts) - 1)
            verdict = verdicts[index]
            calls["review"] += 1
            result["verdict"] = verdict
            result["findings"] = ["结尾没有具体动作"] if verdict != "pass" else []
            result["revision_priorities"] = ["把 CTA 改成预约量体"] if verdict != "pass" else []
        return result

    return fixture


def _proposal(c: dict, content_id: str, *, auto: bool) -> str:
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "script_revision_loop",
            "objective": "审核脚本并验证有界无人值守返修",
            "project_id": c["pid"],
            "content_id": content_id,
            "auto_revise": auto,
        },
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    return r.json()["plan_id"]


def _content(c: dict) -> str:
    content = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]
    ).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"
    version = c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"])
    assert version.status_code == 201, version.text
    return content["id"]


def _approve(c: dict, plan_id: str) -> dict:
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert r.status_code == 200, r.text
    return r.json()


def _detail(c: dict, plan_id: str) -> dict:
    r = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"])
    assert r.status_code == 200, r.text
    return r.json()


def test_opt_in_runs_exactly_two_rounds_then_requires_human_spot_check(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    content_id = _content(c)
    monkeypatch.setattr(mock, "_fixture_for", _verdicts("revise", "revise", "revise"))
    plan_id = _proposal(c, content_id, auto=True)
    detail = _approve(c, plan_id)
    nodes = {n["key"]: n for n in detail["nodes"]}
    assert detail["plan"]["status"] == "paused"
    assert nodes["review"]["status"] == "succeeded"
    assert nodes["revision"]["status"] == "succeeded"
    assert nodes["re_review"]["status"] == "succeeded"
    assert nodes["review-r2"]["status"] == "succeeded"
    assert nodes["revision-r2"]["status"] == "succeeded"
    assert nodes["re_review-r2"]["status"] == "succeeded"
    loop = detail["revision_suggestion"]["loop"]
    assert loop["round"] == 2
    assert loop["max_rounds"] == 2
    assert loop["automatic_revision"] is True
    assert loop["stage"] == "human_spot_check"
    assert loop["awaiting_decision"] is False
    assert "2 / 2" in (loop["stop_reason"] or "")

    with SessionLocal() as db:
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
        assert [t.input_json.get("revision_round") for t in tasks if t.task_type == "script_action"] == [1, 2]
        # Round 2 edits the exact draft produced by revision-r2, not the newest row.
        second_writer = [t for t in tasks if t.task_type == "script_action"][1]
        assert second_writer.input_json["previous_revision_node"] == "revision"
        automatic = list(
            db.scalars(
                select(AuditEvent).where(
                    AuditEvent.workspace_id == uuid.UUID(c["ws"]),
                    AuditEvent.action == "plan.loop.automatic_revision",
                )
            )
        )
        assert len(automatic) == 1 and automatic[0].metadata_["round"] == 2
        paused = list(
            db.scalars(
                select(AuditEvent).where(
                    AuditEvent.workspace_id == uuid.UUID(c["ws"]),
                    AuditEvent.action == "plan.loop.paused",
                )
            )
        )
        assert any(
            e.metadata_.get("round") == 2 and str(e.metadata_.get("stop_reason", "")).startswith("已完成 2 / 2")
            for e in paused
        )

    # No third round can be opened automatically or by the manual endpoint once the
    # plan reached the hard human endpoint. The plan remains unpublishable by design.
    manual = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={}, headers=c["h"])
    assert manual.status_code == 409
    final = _detail(c, plan_id)
    assert final["plan"]["status"] == "paused"
    assert len([n for n in final["nodes"] if n["key"].startswith("revision")]) == 2


def test_pass_verdict_stops_before_second_automatic_round(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    content_id = _content(c)
    monkeypatch.setattr(mock, "_fixture_for", _verdicts("revise", "pass"))
    plan_id = _proposal(c, content_id, auto=True)
    detail = _approve(c, plan_id)
    nodes = {n["key"]: n for n in detail["nodes"]}
    assert nodes["revision"]["status"] == "succeeded"
    assert nodes["re_review"]["status"] == "succeeded"
    assert "review-r2" not in nodes
    loop = detail["revision_suggestion"]["loop"]
    assert loop["round"] == 1
    assert loop["stage"] == "human_spot_check"
    assert loop["awaiting_decision"] is False

    with SessionLocal() as db:
        tasks = list(
            db.scalars(
                select(AgentTask)
                .where(AgentTask.workspace_id == uuid.UUID(c["ws"]))
                .order_by(AgentTask.created_at, AgentTask.id)
            )
        )
        # Current plan's tasks: the shared workspace may hold earlier plans. Task
        # subject_id is the plan-node id, so select nodes first instead of trusting
        # the whole-workspace fallback to prove there was no extra review.
        plan_node_ids = {n.id for n in engine.plan_nodes(db, uuid.UUID(plan_id))}
        plan_tasks = [t for t in tasks if t.subject_id in plan_node_ids]
        assert plan_tasks, "no tasks bound to the current plan"
        assert [t.task_type for t in plan_tasks] == [
            "script_review",
            "script_action",
            "script_review",
        ]


def test_manual_round_two_is_gated_and_bounded(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    content_id = _content(c)
    monkeypatch.setattr(mock, "_fixture_for", _verdicts("revise", "revise", "revise", "revise"))
    plan_id = _proposal(c, content_id, auto=False)
    first = _approve(c, plan_id)
    assert first["plan"]["status"] == "paused"
    approved = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={"note": "第一轮人工返修"}, headers=c["h"]
    )
    assert approved.status_code == 200, approved.text
    paused = approved.json()
    assert paused["revision_suggestion"]["loop"]["stage"] == "human_spot_check"
    assert paused["revision_suggestion"]["loop"]["round"] == 1
    assert paused["revision_suggestion"]["eligible"] is True
    # At the 1/2 stop the human explicitly opens the second, final round.
    second = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={"note": "第二轮人工返修"}, headers=c["h"]
    )
    assert second.status_code == 200, second.text
    final_detail = second.json()
    # The same approval call both creates and consumes the final round's pending
    # revision node, so the response already describes its completed spot-check.
    assert "revision-r2" in {n["key"] for n in final_detail["nodes"]}
    loop = final_detail["revision_suggestion"]["loop"]
    assert loop["round"] == 2
    assert loop["stage"] in ("revision", "human_spot_check")
    assert loop["awaiting_decision"] is False
    third = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={"note": "第三轮"}, headers=c["h"]
    )
    assert third.status_code == 409, third.text
    final = _detail(c, plan_id)
    assert len([n for n in final["nodes"] if n["key"].startswith("revision")]) == 2


def test_second_auto_round_stops_at_human_spot_check_after_one_manual_round(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    content_id = _content(c)
    monkeypatch.setattr(mock, "_fixture_for", _verdicts("revise", "revise", "revise"))
    plan_id = _proposal(c, content_id, auto=False)
    assert _approve(c, plan_id)["plan"]["status"] == "paused"
    first = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/revisions", json={"note": "人工第一轮"}, headers=c["h"]
    )
    assert first.status_code == 200, first.text
    loop = first.json()["revision_suggestion"]["loop"]
    assert loop["round"] == 1
    assert loop["stage"] == "human_spot_check"
    assert loop["awaiting_decision"] is False
    # The following round is the last allowed one, so the human must explicitly
    # approve it; automation never follows a manual round.
    assert first.json()["revision_suggestion"]["eligible"] is True
    assert first.json()["revision_suggestion"]["reason"].startswith("已完成 1 / 2 轮")


def test_second_round_budget_gate_stops_without_creating_tasks(
    content_ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = content_ctx
    content_id = _content(c)
    monkeypatch.setattr(mock, "_fixture_for", _verdicts("revise", "revise", "revise"))
    # Enough budget for round 1. The mock provider reports no token usage, so the
    # test injects real usage rows for round 1 just before the first automatic
    # round-2 gate call, then lowers the budget through the public settings API.
    saved = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-settings/budget",
        headers=c["h"],
        json={"enabled": True, "period_days": 30, "max_tokens": 40000},
    )
    assert saved.status_code == 200, saved.text
    plan_id = _proposal(c, content_id, auto=True)

    original_allowed = engine._automatic_revision_allowed
    injected = {"done": False, "allowed": None}

    def budget_drop_before_gate(db, plan, template):
        if not injected["done"]:
            rounds_used = len(
                engine._revision_rounds(db, plan.id, str(template.revision_policy["revision_node"]))
            )
            if rounds_used == 1:
                injected["done"] = True
                lowered = c["client"].put(
                    f"/api/v1/workspaces/{c['ws']}/ai-settings/budget",
                    headers=c["h"],
                    json={"enabled": True, "period_days": 30, "max_tokens": 6500},
                )
                assert lowered.status_code == 200, lowered.text
                with SessionLocal() as usage_db:
                    rows = list(
                        usage_db.scalars(
                            select(AgentTask)
                            .where(
                                AgentTask.workspace_id == plan.workspace_id,
                                AgentTask.task_type.in_(("script_review", "script_action")),
                            )
                            .order_by(AgentTask.created_at, AgentTask.id)
                        )
                    )
                    assert [t.task_type for t in rows] == ["script_review", "script_action", "script_review"]
                    usage_db.add_all(
                        [
                            AgentUsageRecord(
                                workspace_id=plan.workspace_id,
                                task_id=rows[0].id,
                                provider="mock",
                                model=rows[0].model_name or "mock-model",
                                prompt_tokens=196,
                                completion_tokens=4,
                                agent_key="content_auditor",
                                created_at=datetime.now(UTC),
                            ),
                            AgentUsageRecord(
                                workspace_id=plan.workspace_id,
                                task_id=rows[1].id,
                                provider="mock",
                                model=rows[1].model_name or "mock-model",
                                prompt_tokens=2000,
                                completion_tokens=1000,
                                agent_key="script_writer",
                                created_at=datetime.now(UTC),
                            ),
                            AgentUsageRecord(
                                workspace_id=plan.workspace_id,
                                task_id=rows[2].id,
                                provider="mock",
                                model=rows[2].model_name or "mock-model",
                                prompt_tokens=2500,
                                completion_tokens=500,
                                agent_key="content_auditor",
                                created_at=datetime.now(UTC),
                            ),
                        ]
                    )
                    usage_db.commit()
                db.expire_all()
        decision = original_allowed(db, plan, template)
        injected["allowed"] = decision
        return decision

    monkeypatch.setattr(engine, "_automatic_revision_allowed", budget_drop_before_gate)
    detail = _approve(c, plan_id)
    assert injected["done"] is True
    assert injected["allowed"] is False
    assert detail["plan"]["status"] == "paused"
    nodes = {n["key"]: n for n in detail["nodes"]}
    assert set(nodes) == {"review", "revision", "re_review"}
    assert nodes["re_review"]["status"] == "succeeded"
    loop = detail["revision_suggestion"]["loop"]
    assert loop["round"] == 1
    assert loop["stage"] == "human_spot_check"
    with SessionLocal() as db:
        # Real budget gate evidence: the lowered limit is below the next writer
        # reservation, so the projected spend must be rejected.
        # 4000-token writer reservation makes the projected 10200 exceed it.
        decision = evaluate(db, db.get(Workspace, uuid.UUID(c["ws"])), agent_key="script_writer")
        assert decision.allowed is False, decision
        assert decision.code in ("AI_BUDGET_TOKEN_LIMIT", "AI_BUDGET_REQUEST_REJECTED")
        assert decision.details["reserved_tokens"] == 4000
        assert decision.details["used_tokens"] < 6500
        tasks = list(
            db.scalars(
                select(AgentTask)
                .where(
                    AgentTask.workspace_id == uuid.UUID(c["ws"]),
                    AgentTask.task_type.in_(("script_review", "script_action")),
                )
                .order_by(AgentTask.created_at, AgentTask.id)
            )
        )
        assert [t.task_type for t in tasks] == ["script_review", "script_action", "script_review"]
        assert len([n for n in engine.plan_nodes(db, uuid.UUID(plan_id)) if "-r2" in n.key]) == 0
        stopped = list(
            db.scalars(
                select(AuditEvent).where(
                    AuditEvent.workspace_id == uuid.UUID(c["ws"]),
                    AuditEvent.action == "plan.loop.automatic_stopped",
                )
            )
        )
        assert len(stopped) == 1 and stopped[0].metadata_["stop_reason"] == "budget"
    assert get_settings().llm_provider == "mock"


def test_workspace_budget_blocks_automatic_creation_up_front(content_ctx) -> None:
    c = content_ctx
    content_id = _content(c)
    saved = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-settings/budget",
        headers=c["h"],
        json={"enabled": True, "period_days": 30, "max_tokens": 1},
    )
    assert saved.status_code == 200, saved.text
    blocked = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={
            "action": "script_revision_loop",
            "objective": "预算不足时不允许创建预授权计划",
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
                    AgentTaskPlan.workflow_key == "script_revision_loop",
                )
            )
            is None
        )


def test_roll_up_never_auto_approves_content(content_ctx) -> None:
    c = content_ctx
    content_id = _content(c)
    plan_id = _proposal(c, content_id, auto=False)
    # Before approval, the plan has only its human approval gate; no model call or
    # content mutation may occur from planning/validation alone.
    with SessionLocal() as db:
        tasks = list(db.scalars(select(AgentTask).where(AgentTask.workspace_id == uuid.UUID(c["ws"]))))
        assert tasks == []
    assert _approve(c, plan_id)["plan"]["status"] == "paused"
    with SessionLocal() as db:
        content = db.get(__import__("app.domains.content.models", fromlist=["Content"]).Content, uuid.UUID(content_id))
        assert content is not None and content.status == "draft"
