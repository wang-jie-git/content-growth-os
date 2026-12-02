"""V1.1 Phase 15 — automatic regression gate for enabling Skill bindings.

The gate consumes ADR-0015 read-only comparison evidence. It never changes the
comparison semantics, never blocks content, and never rolls back or promotes.
"""

from __future__ import annotations

import copy
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.domains.evals.models import AgentEvaluation
from app.domains.identity.models import AuditEvent
from app.main import app as shared_app
from app.tests.test_phase12_evals import _add_viewer, _signup
from app.tests.test_phase13_skills import _bind, _create_skill, _skill_payload
from app.tests.test_phase15_regression_comparison import _two_versions

GATE_URL = "/ai-settings/regression-gate"


@pytest.fixture()
def gate_ctx() -> dict:
    return _signup(TestClient(shared_app), name="回归拦截工作区")


def _put_gate(c: dict, payload: dict):
    return c["client"].put(f"/api/v1/workspaces/{c['ws']}{GATE_URL}", json=payload, headers=c["h"])


def _enable_gate(c: dict, baseline_id: str, candidate_id: str, agent_key: str = "content_strategist") -> None:
    response = _put_gate(c, {
        "enabled": True,
        "agent_key": agent_key,
        "baseline_evaluation_id": baseline_id,
        "candidate_evaluation_id": candidate_id,
    })
    assert response.status_code == 200, response.text


def _make_regressed(c: dict, db, baseline_id: str, candidate_id: str) -> None:
    row = db.get(AgentEvaluation, uuid.UUID(candidate_id))
    assert row is not None
    results = copy.deepcopy(row.case_results)
    results[0]["checks"][0]["passed"] = False
    results[0]["passed"] = False
    row.case_results = results
    row.passed_count = sum(1 for r in results if r["passed"])
    row.failed_count = row.case_count - row.passed_count
    db.commit()


def test_gate_is_off_by_default_and_viewer_is_read_only(gate_ctx) -> None:
    c = gate_ctx
    get = c["client"].get(f"/api/v1/workspaces/{c['ws']}{GATE_URL}", headers=c["h"])
    assert get.status_code == 200, get.text
    body = get.json()
    assert body["enabled"] is False
    assert body["can_edit"] is True
    viewer = _add_viewer(c)
    assert c["client"].get(f"/api/v1/workspaces/{c['ws']}{GATE_URL}", headers=viewer).status_code == 200
    assert _put_gate({**c, "h": viewer}, {"enabled": False}).status_code == 403


def test_gate_description_reports_invalid_evidence_reason(gate_ctx) -> None:
    c = gate_ctx
    missing = str(uuid.uuid4())
    _enable_gate(c, missing, str(uuid.uuid4()))

    response = c["client"].get(f"/api/v1/workspaces/{c['ws']}{GATE_URL}", headers=c["h"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["last_status"] == "invalid"
    assert "证据不可核实" in body["last_reason"]


def test_enable_requires_complete_evidence_pair(gate_ctx) -> None:
    c = gate_ctx
    assert _put_gate(c, {"enabled": True}).status_code == 422
    complete = _put_gate(
        c,
        {
            "enabled": True,
            "baseline_evaluation_id": str(uuid.uuid4()),
            "candidate_evaluation_id": str(uuid.uuid4()),
        },
    )
    assert complete.status_code == 200


def _content_strategy_skill_payload(**overrides) -> dict:
    payload = {
        **_skill_payload(),
        "skill_key": "content-pillar-design",
        "output_schema_name": "content_strategy",
        "title": "内容支柱设计",
    }
    payload.update(overrides)
    return payload


def test_regressed_comparison_blocks_binding_enable_and_is_audited(gate_ctx, db) -> None:
    c = gate_ctx
    skill = _create_skill(c, _content_strategy_skill_payload()).json()
    # Off by default: enable still works.
    enabled = _bind(c, skill["id"], agent_key="content_strategist")
    assert enabled.status_code == 201, enabled.text

    baseline, candidate = _two_versions(c)
    _make_regressed(c, db, baseline["id"], candidate["id"])
    _enable_gate(c, baseline["id"], candidate["id"])

    skill2 = _create_skill(
        c,
        _content_strategy_skill_payload(version=2, instruction="v2 内容支柱版本"),
    ).json()
    blocked_create = _bind(c, skill2["id"], agent_key="content_strategist")
    assert blocked_create.status_code == 409, blocked_create.text
    assert blocked_create.json()["error"]["code"] == "AGENT_REGRESSION_BLOCKED"
    assert blocked_create.json()["error"]["details"]["status"] == "regressed"

    assert c["client"].patch(
        f"/api/v1/workspaces/{c['ws']}/agent-skill-bindings/{enabled.json()['id']}",
        json={"enabled": False},
        headers=c["h"],
    ).status_code == 200
    blocked_enable = c["client"].patch(
        f"/api/v1/workspaces/{c['ws']}/agent-skill-bindings/{enabled.json()['id']}",
        json={"enabled": True},
        headers=c["h"],
    )
    assert blocked_enable.status_code == 409
    actions = set(db.scalars(
        select(AuditEvent.action).where(AuditEvent.workspace_id == uuid.UUID(c["ws"]))
    ))
    assert "agent.skill.binding.regression_blocked" in actions


def test_unchanged_comparison_allows_binding_enable(gate_ctx) -> None:
    c = gate_ctx
    baseline, candidate = _two_versions(c)
    _enable_gate(c, baseline["id"], candidate["id"])

    skill = _create_skill(c, _content_strategy_skill_payload()).json()
    assert _bind(c, skill["id"], agent_key="content_strategist").status_code == 201


def test_gate_does_not_block_content_tasks(gate_ctx, db) -> None:
    c = gate_ctx
    baseline, candidate = _two_versions(c)
    _make_regressed(c, db, baseline["id"], candidate["id"])
    _enable_gate(c, baseline["id"], candidate["id"])

    response = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks",
        json={
            "task_type": "strategy_generate",
            "agent_key": "content_strategist",
            "input": {"instruction": "制定策略"},
        },
        headers=c["h"],
    )
    assert response.status_code in (201, 202), response.text


def test_gate_is_workspace_scoped(gate_ctx) -> None:
    c = gate_ctx
    other = _signup(TestClient(shared_app), name="另一个回归拦截工作区")
    baseline, candidate = _two_versions(c)
    _enable_gate(c, baseline["id"], candidate["id"])
    foreign = other["client"].get(f"/api/v1/workspaces/{c['ws']}{GATE_URL}", headers=other["h"])
    assert foreign.status_code in (403, 404)
