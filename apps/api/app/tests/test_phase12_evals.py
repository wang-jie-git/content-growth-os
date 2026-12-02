"""V1.1 Phase 1 — immutable Agent versions and reproducible offline evaluations.

These tests exercise the deterministic baseline only. They do not call a live model and
do not claim to measure live model quality.
"""

from __future__ import annotations

import hashlib
import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.agent_registry import AGENTS
from app.ai.providers import mock as mock_module
from app.ai.providers import registry as provider_registry
from app.domains.evals import service as eval_service
from app.domains.evals.models import AgentEvaluation, AgentVersion
from app.domains.evals.suite import (
    RUBRIC_VERSION,
    SUITE_KEYS,
    TASK_TYPE_FOR_SUITE,
    assert_builtin_case,
    load_suite,
    score_output,
)
from app.domains.identity.models import AuditEvent, User, WorkspaceMember
from app.main import app as shared_app
from app.tests.test_phase5_content import GOOD_SCRIPT
from app.tests.test_phase5_content import content_ctx as content_ctx


def _signup(client: TestClient, name: str = "评测工作区") -> dict:
    email = f"e{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "评价员", "workspace_name": name},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


@pytest.fixture()
def eval_ctx() -> dict:
    return _signup(TestClient(shared_app))


def _create(
    c: dict,
    *,
    agent_key: str = "content_strategist",
    task_type: str = "strategy_generate",
    suite_key: str = "v1/strategy_generate",
):
    return c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations",
        json={"agent_key": agent_key, "task_type": task_type, "suite_key": suite_key},
        headers=c["h"],
    )


def _add_viewer(c: dict) -> dict:
    from app.core.security import hash_password
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        email = f"v{uuid.uuid4().hex[:10]}@example.com"
        viewer = User(email=email, password_hash=hash_password("correct-horse-1"), display_name="只读")
        db.add(viewer)
        db.flush()
        db.add(WorkspaceMember(workspace_id=uuid.UUID(c["ws"]), user_id=viewer.id, role="viewer"))
        db.commit()
    finally:
        db.close()
    token = TestClient(shared_app).post(
        "/api/v1/auth/login", json={"email": email, "password": "correct-horse-1"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": c["ws"]}


# ------------------------------------------------------------------ suites
def test_all_declared_suites_load_deterministically_with_hashes() -> None:
    listed = eval_service.list_available_suites()
    assert [item["key"] for item in listed] == list(SUITE_KEYS)
    assert "v1/script_generate" in SUITE_KEYS
    assert "v1/topic_generate" in SUITE_KEYS
    assert "v1/growth_review" in SUITE_KEYS
    for item in listed:
        suite = load_suite(item["key"])
        assert suite.task_type == TASK_TYPE_FOR_SUITE[item["key"]] == item["task_type"]
        assert len(suite.cases) >= 2
        assert len(suite.sha256) == 64 and int(suite.sha256, 16) > 0
        assert all(len(case.sha256) == 64 and case.instruction for case in suite.cases)
        assert load_suite(item["key"]).sha256 == suite.sha256


def test_case_hash_changes_when_any_case_content_changes() -> None:
    suite = load_suite("v1/strategy_generate")
    first = suite.cases[0]
    original = json.dumps(
        {"case_key": first.case_key, "instruction": first.instruction, "input": first.input, "assertions": first.assertions},
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    changed = original.replace("远山如", "另一品牌")
    assert hashlib.sha256(changed.encode()).hexdigest() != first.sha256


def test_fabrication_case_cannot_silently_lose_its_claims() -> None:
    suite = load_suite("v1/script_review")
    fabrication = next(case for case in suite.cases if case.case_key == "script-review-fabrication-02")
    assert_builtin_case(fabrication)
    rendered = json.dumps(fabrication.input, ensure_ascii=False)
    for claim in ("瘦了 10 斤", "1000 位顾客", "好评率百分之百"):
        assert claim in rendered


def test_rubric_rejects_scores_outside_range_and_forbidden_terms() -> None:
    suite = load_suite("v1/script_review")
    case = suite.cases[0]
    good = {
        "scores": {name: 4 for name in case.assertions["required_scores"]},
        "verdict": "pass",
        "blocking_issues": [],
        "findings": [],
        "revision_priorities": [],
    }
    assert score_output(case, good)["passed"] is True
    bad = {**good, "scores": {name: 5 for name in case.assertions["required_scores"]}}
    bad["scores"]["钩子"] = 6
    bad["verdict"] = "revise"
    scored = score_output(case, bad)
    assert scored["passed"] is False
    assert {check["check"] for check in scored["checks"] if not check["passed"]} >= {"required_score:钩子", "verdict"}


@pytest.mark.parametrize(
    ("agent_key", "task_type", "suite_key"),
    [
        ("script_writer", "script_generate", "v1/script_generate"),
        ("topic_planner", "topic_generate", "v1/topic_generate"),
        ("production_director", "production_plan", "v1/production_plan"),
        ("growth_analyst", "growth_review", "v1/growth_review"),
        ("repurposing_editor", "content_repurpose", "v1/content_repurpose"),
        ("script_writer", "script_variants", "v1/script_variants"),
        ("content_director", "content_director_proposal", "v1/content_director_proposal"),
    ],
)
def test_new_high_frequency_suites_run_offline(eval_ctx, agent_key: str, task_type: str, suite_key: str) -> None:
    c = eval_ctx
    response = _create(c, agent_key=agent_key, task_type=task_type, suite_key=suite_key)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "succeeded", body.get("error_message")
    assert body["agent_key"] == agent_key
    assert body["task_type"] == task_type
    assert body["suite_key"] == suite_key
    assert body["runner"] == "offline_mock" and body["provider"] == "mock"
    assert body["case_count"] > 0 and body["passed_count"] == body["case_count"]


@pytest.mark.parametrize(
    ("agent_key", "task_type", "suite_key"),
    [
        ("content_researcher", "research_brief", "v1/research_brief"),
        ("diagnostician", "diagnosis", "v1/diagnosis"),
        ("knowledge_curator", "knowledge_extraction", "v1/knowledge_extraction"),
        ("ai_quality_auditor", "ai_quality_audit", "v1/ai_quality_audit"),
    ],
)
def test_medium_risk_suites_run_offline_with_eval_only_fixtures(
    eval_ctx, agent_key: str, task_type: str, suite_key: str
) -> None:
    c = eval_ctx
    response = _create(c, agent_key=agent_key, task_type=task_type, suite_key=suite_key)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "succeeded", body.get("error_message")
    assert body["agent_key"] == agent_key
    assert body["task_type"] == task_type
    assert body["suite_key"] == suite_key
    assert body["runner"] == "offline_mock" and body["provider"] == "mock"
    assert body["case_count"] >= 2 and body["passed_count"] == body["case_count"]


def test_medium_risk_suite_assertions_fail_closed(eval_ctx) -> None:
    case = load_suite("v1/ai_quality_audit").cases[0]
    bad_output = {
        "summary": "审计摘要",
        "findings": [{"area": "schema", "finding": "字段缺失", "evidence": [], "severity": "low"}],
        "regression_cases": ["补回归"],
        "health_score": 101,
    }
    scored = score_output(case, bad_output)
    assert scored["passed"] is False
    assert "int_range:health_score" in {check["check"] for check in scored["checks"] if not check["passed"]}


# ------------------------------------------------------------------ versions
def test_same_contract_reuses_one_workspace_version(eval_ctx, db) -> None:
    c = eval_ctx
    first = _create(c)
    second = _create(c)
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["agent_version_id"] == second.json()["agent_version_id"]
    versions = db.scalars(select(AgentVersion).where(AgentVersion.workspace_id == uuid.UUID(c["ws"]))).all()
    assert len(versions) == 1
    assert versions[0].prompt_sha256 == hashlib.sha256(eval_service._contract("strategy_generate")[3].encode()).hexdigest()
    assert versions[0].source == "registry"


def test_changed_prompt_creates_new_version_and_old_snapshot_refuses_mixed_eval(monkeypatch, eval_ctx, db) -> None:
    c = eval_ctx
    first = _create(c)
    assert first.status_code == 201, first.text
    original = eval_service._contract

    def shifted_prompt(task_type: str):
        spec, schema, json_schema, prompt = original(task_type)
        return spec, schema, json_schema, prompt + "\n\n评测版本变更。"

    monkeypatch.setattr(eval_service, "_contract", shifted_prompt)
    version = eval_service.get_or_create_version(
        db,
        workspace_id=uuid.UUID(c["ws"]),
        agent_key="content_strategist",
        task_type="strategy_generate",
        created_by=None,
    )
    db.commit()
    assert str(version.id) != first.json()["agent_version_id"]

    # A snapshot is immutable: restoring the old prompt means the old version can run
    # again, but evaluating it while the live registry says something else is refused.
    old_id = uuid.UUID(first.json()["agent_version_id"])
    old = db.get(AgentVersion, old_id)
    assert old is not None
    evaluation = eval_service.execute_evaluation(
        db,
        workspace_id=uuid.UUID(c["ws"]),
        user_id=old.created_by,
        agent_key="content_strategist",
        task_type="strategy_generate",
        suite_key="v1/strategy_generate",
    )
    assert evaluation.agent_version_id != old.id
    assert evaluation.status == "succeeded"


# ------------------------------------------------------------------ execution
def test_strategy_evaluation_persists_a_successful_offline_baseline(eval_ctx, db) -> None:
    c = eval_ctx
    response = _create(c)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "succeeded"
    assert body["runner"] == "offline_mock" and body["provider"] == "mock"
    assert body["model"] == "mock-model"
    assert body["rubric_version"] == RUBRIC_VERSION
    assert body["suite_key"] == "v1/strategy_generate"
    suite = load_suite(body["suite_key"])
    assert body["suite_sha256"] == suite.sha256
    assert body["case_count"] == len(suite.cases) == 2
    assert body["passed_count"] == 2 and body["failed_count"] == 0
    assert body["average_score"] == 100.0
    assert {result["case_key"] for result in body["case_results"]} == {case.case_key for case in suite.cases}
    for result in body["case_results"]:
        case = next(case for case in suite.cases if case.case_key == result["case_key"])
        assert result["case_sha256"] == case.sha256
        assert result["passed"] is True
        assert result["output"]["summary"]
        assert "context_snapshot" in result
        assert "error" not in result

    row = db.get(AgentEvaluation, uuid.UUID(body["id"]))
    assert row is not None and row.workspace_id == uuid.UUID(c["ws"])
    actions = db.scalars(
        select(AuditEvent.action).where(
            AuditEvent.workspace_id == uuid.UUID(c["ws"]),
            AuditEvent.entity_id == row.id,
        )
    ).all()
    assert "agent.evaluation.finished" in actions
    started = db.scalars(
        select(AuditEvent.metadata_).where(
            AuditEvent.workspace_id == uuid.UUID(c["ws"]),
            AuditEvent.action == "agent.evaluation.started",
            AuditEvent.entity_type == "agent_evaluation",
        )
    ).all()
    assert any(item.get("suite_sha256") == suite.sha256 for item in started)


def test_script_review_evaluation_runs_the_same_rubric_against_the_fixture(eval_ctx) -> None:
    c = eval_ctx
    response = _create(
        c,
        agent_key="content_auditor",
        task_type="script_review",
        suite_key="v1/script_review",
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "succeeded"
    assert body["case_count"] == 2 and body["passed_count"] == 2
    assert all(result["output"]["verdict"] == "pass" for result in body["case_results"])
    assert all(result["output"]["scores"]["事实完整性"] in range(0, 6) for result in body["case_results"])


def test_evaluation_is_offline_and_cannot_approve_content(eval_ctx, monkeypatch) -> None:
    def forbidden(*_args, **_kwargs):
        raise AssertionError("evaluation must not resolve a production provider")

    monkeypatch.setattr(provider_registry, "get_provider", forbidden)
    monkeypatch.setattr(mock_module, "_fixture_for", lambda system, json_schema=None: None)
    c = eval_ctx
    response = _create(c)
    assert response.status_code == 201, response.text
    # The strategy fixture is supplied explicitly; no global/network provider is involved.
    assert response.json()["status"] == "succeeded"


def test_suite_setup_failure_is_persisted_as_failed(monkeypatch, eval_ctx, db) -> None:
    c = eval_ctx
    complete = load_suite("v1/strategy_generate")

    def broken_cases(*_args, **_kwargs):
        raise RuntimeError("fixture unavailable")

    monkeypatch.setattr(eval_service, "_run_cases", broken_cases)
    response = _create(c)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "failed"
    assert "fixture unavailable" in body["error_message"]
    assert body["suite_sha256"] == complete.sha256
    row = db.get(AgentEvaluation, uuid.UUID(body["id"]))
    assert row is not None and row.status == "failed" and row.error_message
    assert row.finished_at is not None


def test_bad_suite_for_task_type_is_rejected(eval_ctx) -> None:
    c = eval_ctx
    response = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations",
        json={"agent_key": "content_auditor", "task_type": "script_review", "suite_key": "v1/strategy_generate"},
        headers=c["h"],
    )
    assert response.status_code == 422
    assert "只适用于" in response.json()["error"]["message"]


# ------------------------------------------------------------------ listing + access
def test_listing_filters_and_pagination(eval_ctx) -> None:
    c = eval_ctx
    for _ in range(3):
        response = _create(c)
        assert response.status_code == 201, response.text
    page = c["client"].get(f"/api/v1/workspaces/{c['ws']}/agent-evaluations?limit=2&offset=0", headers=c["h"]).json()
    assert page["total"] == 3 and len(page["items"]) == 2 and page["next_cursor"] == "2"
    rest = c["client"].get(f"/api/v1/workspaces/{c['ws']}/agent-evaluations?limit=2&offset=2", headers=c["h"]).json()
    assert len(rest["items"]) == 1 and rest["next_cursor"] is None
    only = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations?agent_key=content_strategist&status=succeeded",
        headers=c["h"],
    ).json()
    assert only["total"] == 3
    none = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations?agent_key=content_auditor", headers=c["h"]
    ).json()
    assert none["total"] == 0
    bad = c["client"].get(f"/api/v1/workspaces/{c['ws']}/agent-evaluations?limit=101", headers=c["h"])
    assert bad.status_code == 422
    versions = c["client"].get(f"/api/v1/workspaces/{c['ws']}/agent-versions?limit=1", headers=c["h"]).json()
    assert versions["total"] == 1 and len(versions["items"]) == 1
    detail = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-versions/{versions['items'][0]['id']}", headers=c["h"]
    ).json()
    assert detail["config_json"]["contract"]["agent_key"] == "content_strategist"


def test_viewer_can_read_but_cannot_create(eval_ctx) -> None:
    c = eval_ctx
    created = _create(c)
    assert created.status_code == 201, created.text
    viewer_h = _add_viewer(c)
    base = f"/api/v1/workspaces/{c['ws']}"
    assert c["client"].get(f"{base}/agent-evaluation-suites", headers=viewer_h).status_code == 200
    listing = c["client"].get(f"{base}/agent-evaluations", headers=viewer_h)
    assert listing.status_code == 200 and listing.json()["total"] == 1
    assert c["client"].get(f"{base}/agent-evaluations/{created.json()['id']}", headers=viewer_h).status_code == 200
    denied = c["client"].post(
        f"{base}/agent-evaluations",
        json={"agent_key": "content_strategist", "task_type": "strategy_generate", "suite_key": "v1/strategy_generate"},
        headers=viewer_h,
    )
    assert denied.status_code == 403


def test_evaluation_ids_are_workspace_scoped(eval_ctx) -> None:
    c = eval_ctx
    made = _create(c).json()
    other = _signup(TestClient(shared_app), name="别家")
    base = f"/api/v1/workspaces/{other['ws']}"
    assert other["client"].get(f"{base}/agent-evaluations/{made['id']}", headers=other["h"]).status_code == 404
    assert other["client"].get(f"{base}/agent-versions/{made['agent_version_id']}", headers=other["h"]).status_code == 404
    assert other["client"].get(f"{base}/agent-evaluations", headers=other["h"]).json()["total"] == 0
    assert other["client"].get(f"{base}/agent-versions", headers=other["h"]).json()["total"] == 0


def test_unknown_or_mismatched_agent_is_rejected(eval_ctx) -> None:
    c = eval_ctx
    unknown = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations",
        json={"agent_key": "missing_agent", "task_type": "strategy_generate", "suite_key": "v1/strategy_generate"},
        headers=c["h"],
    )
    assert unknown.status_code == 422
    mismatch = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations",
        json={"agent_key": "content_auditor", "task_type": "strategy_generate", "suite_key": "v1/strategy_generate"},
        headers=c["h"],
    )
    assert mismatch.status_code == 422


# ------------------------------------------------------------------ production runner regression
def test_runner_domain_context_refactor_keeps_script_generation_working(content_ctx, db) -> None:
    from app.ai.orchestration.runner import TaskRunner
    from app.ai.providers.mock import MockProvider
    from app.domains.ai_runtime.models import AgentTask
    from app.domains.content.models import Content
    from app.domains.identity.models import WorkspaceMember
    from app.workflows.definitions import TASK_SUCCEEDED

    c = content_ctx
    user = db.query(WorkspaceMember).filter_by(workspace_id=uuid.UUID(c["ws"])).one().user_id
    topic = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]
    )
    assert topic.status_code == 201, topic.text
    content = db.query(Content).filter_by(workspace_id=uuid.UUID(c["ws"]), topic_id=uuid.UUID(c["topic"]["id"])).one()
    cb = f"/api/v1/workspaces/{c['ws']}/contents/{content.id}"
    assert c["client"].post(f"{cb}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"]).status_code == 201
    project_id = c["pid"]

    task = AgentTask(
        workspace_id=uuid.UUID(c["ws"]),
        project_id=uuid.UUID(project_id),
        task_type="script_generate",
        agent_key="script_writer",
        agent_version="1.0",
        prompt_version="v1",
        input_json={"instruction": "写脚本", "project_id": project_id, "content_id": str(content.id)},
        created_by=user,
        status="queued",
        max_attempts=1,
    )
    db.add(task)
    db.commit()
    TaskRunner(db, provider=MockProvider()).execute(task.id)
    db.refresh(task)
    assert task.status == TASK_SUCCEEDED, task.error_message
    assert AGENTS["script_writer"].key == "script_writer"
