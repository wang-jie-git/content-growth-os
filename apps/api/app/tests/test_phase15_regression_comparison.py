"""V1.1 Phase 7 — read-only cross-version evaluation regression evidence.

The suite is fixed and deterministic. Tests mutate only persisted evaluation snapshots
to prove that comparison reports check-level direction without pretending to be a gate.
"""

from __future__ import annotations

import copy
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.domains.evals import service as eval_service
from app.domains.evals.models import AgentEvaluation, AgentVersion
from app.domains.evals.suite import load_suite
from app.domains.identity.models import AuditEvent
from app.main import app as shared_app
from app.tests.test_phase12_evals import _add_viewer, _signup


def _run(c, *, prompt_suffix: str = "", suite_key: str = "v1/strategy_generate"):
    original = eval_service._contract
    if prompt_suffix:
        def shifted(task_type: str):
            spec, schema, json_schema, prompt = original(task_type)
            return spec, schema, json_schema, prompt + prompt_suffix

        eval_service._contract = shifted
    try:
        response = c["client"].post(
            f"/api/v1/workspaces/{c['ws']}/agent-evaluations",
            json={"agent_key": "content_strategist", "task_type": "strategy_generate", "suite_key": suite_key},
            headers=c["h"],
        )
    finally:
        eval_service._contract = original
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "succeeded", response.text
    return response.json()


def _compare(c, baseline_id: str, candidate_id: str):
    return c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations/{baseline_id}/compare/{candidate_id}",
        headers=c["h"],
    )


def _version(c, version_id: str) -> AgentVersion:
    response = c["client"].get(f"/api/v1/workspaces/{c['ws']}/agent-versions/{version_id}", headers=c["h"])
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture()
def regression_ctx() -> dict:
    return _signup(TestClient(shared_app), name="回归比较工作区")


def _two_versions(c) -> tuple[dict, dict]:
    baseline = _run(c)
    candidate = _run(c, prompt_suffix="\n\n回归比较版本变更。")
    assert baseline["agent_version_id"] != candidate["agent_version_id"]
    return baseline, candidate


def test_same_contract_across_versions_is_unchanged_and_read_only(regression_ctx, db) -> None:
    c = regression_ctx
    baseline, candidate = _two_versions(c)
    before_audit = len(db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == uuid.UUID(c["ws"]))).all())
    before_rows = [(row.id, row.status, row.passed_count, row.failed_count) for row in db.scalars(
        select(AgentEvaluation).where(AgentEvaluation.workspace_id == uuid.UUID(c["ws"]))
    )]

    response = _compare(c, baseline["id"], candidate["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "unchanged"
    assert body["suite_key"] == "v1/strategy_generate"
    assert body["suite_sha256"] == baseline["suite_sha256"] == candidate["suite_sha256"]
    assert body["baseline"]["agent_version_id"] == baseline["agent_version_id"]
    assert body["candidate"]["agent_version_id"] == candidate["agent_version_id"]
    assert body["baseline"]["fingerprint"] != body["candidate"]["fingerprint"]
    assert body["passed_delta"] == 0 and body["failed_delta"] == 0
    assert body["average_score_delta"] == 0
    assert all(case["status"] == "unchanged" for case in body["cases"])
    assert all(
        check["baseline_status"] == check["candidate_status"] == "passed"
        for case in body["cases"] for check in case["checks"]
    )

    db.expire_all()
    after_rows = [(row.id, row.status, row.passed_count, row.failed_count) for row in db.scalars(
        select(AgentEvaluation).where(AgentEvaluation.workspace_id == uuid.UUID(c["ws"]))
    )]
    after_audit = len(db.scalars(select(AuditEvent).where(AuditEvent.workspace_id == uuid.UUID(c["ws"]))).all())
    assert after_rows == before_rows
    assert after_audit == before_audit


def test_check_regression_is_reported_even_when_score_does_not_drop(regression_ctx, db) -> None:
    c = regression_ctx
    baseline, candidate = _two_versions(c)
    row = db.get(AgentEvaluation, uuid.UUID(candidate["id"]))
    assert row is not None
    results = copy.deepcopy(row.case_results)
    first = results[0]
    first["checks"][0]["passed"] = False
    first["passed"] = False
    row.case_results = results
    row.passed_count = sum(1 for result in results if result["passed"])
    row.failed_count = row.case_count - row.passed_count
    db.commit()

    response = _compare(c, baseline["id"], candidate["id"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "regressed"
    assert body["passed_delta"] == -1 and body["failed_delta"] == 1
    changed = next(case for case in body["cases"] if case["case_key"] == first["case_key"])
    assert changed["status"] == "regressed"
    check_name = first["checks"][0]["check"]
    check = next(item for item in changed["checks"] if item["check"] == check_name)
    assert check == {"check": check_name, "baseline_status": "passed", "candidate_status": "failed"}
    # The stored score is not silently recalculated; comparison status comes from checks.
    assert body["average_score_delta"] == 0


def test_improved_change_is_not_mislabelled_as_regression(regression_ctx, db) -> None:
    c = regression_ctx
    baseline, candidate = _two_versions(c)
    row = db.get(AgentEvaluation, uuid.UUID(baseline["id"]))
    assert row is not None
    results = copy.deepcopy(row.case_results)
    results[0]["checks"][0]["passed"] = False
    results[0]["passed"] = False
    row.case_results = results
    row.passed_count = sum(1 for result in results if result["passed"])
    row.failed_count = row.case_count - row.passed_count
    db.commit()

    body = _compare(c, baseline["id"], candidate["id"]).json()
    assert body["status"] == "changed"
    changed = next(case for case in body["cases"] if case["case_key"] == results[0]["case_key"])
    assert changed["status"] == "improved"
    check = next(item for item in changed["checks"] if item["check"] == results[0]["checks"][0]["check"])
    assert check["baseline_status"] == "failed" and check["candidate_status"] == "passed"


def test_comparison_rejects_same_version_and_self(regression_ctx) -> None:
    c = regression_ctx
    first = _run(c)
    same_version = _run(c)
    assert first["agent_version_id"] == same_version["agent_version_id"]
    assert _compare(c, first["id"], first["id"]).status_code == 422
    same = _compare(c, first["id"], same_version["id"])
    assert same.status_code == 422
    assert "同一个不可变 Agent 版本" in same.json()["error"]["message"]


def test_comparison_rejects_incomparable_suites_and_unfinished_or_failed_runs(regression_ctx, db) -> None:
    c = regression_ctx
    baseline = _run(c)
    other_suite = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations",
        json={"agent_key": "content_auditor", "task_type": "script_review", "suite_key": "v1/script_review"},
        headers=c["h"],
    ).json()
    assert _compare(c, baseline["id"], other_suite["id"]).status_code == 422

    row = db.get(AgentEvaluation, uuid.UUID(other_suite["id"]))
    assert row is not None
    row.status = "failed"
    db.commit()
    assert _compare(c, baseline["id"], other_suite["id"]).status_code == 422

    row.status = "running"
    db.commit()
    assert _compare(c, baseline["id"], other_suite["id"]).status_code == 422


def test_comparison_rejects_missing_case_hash_and_drifted_rubric(regression_ctx, db) -> None:
    c = regression_ctx
    baseline, candidate = _two_versions(c)
    row = db.get(AgentEvaluation, uuid.UUID(candidate["id"]))
    assert row is not None
    results = copy.deepcopy(row.case_results)
    del results[0]["case_sha256"]
    row.case_results = results
    db.commit()
    missing = _compare(c, baseline["id"], candidate["id"])
    assert missing.status_code == 422
    assert "哈希" in missing.json()["error"]["message"]

    row.case_results = candidate_case_results(candidate)
    row.rubric_version = "deterministic-schema-v0"
    db.commit()
    drifted = _compare(c, baseline["id"], candidate["id"])
    assert drifted.status_code == 422
    assert drifted.json()["error"]["details"]["field"] == "rubric_version"


def candidate_case_results(candidate: dict) -> list[dict]:
    """Rebuild exact rubric results from the fixed suite with a passing mock shape."""
    suite = load_suite("v1/strategy_generate")
    assert candidate["case_count"] == len(suite.cases)
    return [
        {
            "case_key": case.case_key,
            "case_sha256": case.sha256,
            "passed": True,
            "score": 100.0,
            "checks": [{"check": "fixture", "passed": True}],
            "output": {},
        }
        for case in suite.cases
    ]


def test_comparison_is_workspace_scoped_and_works_for_viewer(regression_ctx) -> None:
    c = regression_ctx
    baseline, candidate = _two_versions(c)
    viewer = _add_viewer(c)
    url = f"/api/v1/workspaces/{c['ws']}/agent-evaluations/{baseline['id']}/compare/{candidate['id']}"
    assert c["client"].get(url, headers=viewer).status_code == 200

    other = _signup(TestClient(shared_app), name="越权比较工作区")
    foreign = other["client"].get(
        f"/api/v1/workspaces/{other['ws']}/agent-evaluations/{baseline['id']}/compare/{candidate['id']}",
        headers=other["h"],
    )
    assert foreign.status_code == 404
    mixed_workspace = c["client"].get(
        f"/api/v1/workspaces/{c['ws']}/agent-evaluations/{baseline['id']}/compare/{uuid.uuid4()}",
        headers=c["h"],
    )
    assert mixed_workspace.status_code == 404
