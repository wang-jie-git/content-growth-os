"""§27.3 business roster, contracts and operative specialist workflows.

This does not claim a fully dynamic Plan-and-Execute engine. It proves that every
blueprint business role is registered with a real output contract and prompt, and
that the specialist workflows are executable behind the ordinary human approval gate.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from pydantic import BaseModel
from sqlalchemy import select

from app.ai.agent_registry import AGENTS, schema_for_task_type
from app.ai.prompts.templates import get_prompt
from app.ai.providers import mock
from app.ai.schemas.base import to_json_schema
from app.domains.ai_runtime.models import AgentEvent, AgentTask
from app.domains.evals.suite import SUITE_KEYS, score_output
from app.tests.test_phase5_content import GOOD_SCRIPT
from app.tests.test_phase5_content import content_ctx as content_ctx

# The 23 business roles defined by BLUEPRINT-V1.0 §27.3. runtime_probe is a system
# self-test, and workflow_h_intake is a bounded natural-language routing entry (ADR-0028);
# neither is a business role. performance_diagnostician is implemented under its existing
# stable registry key ``diagnostician`` (Blueprint task type: diagnosis).
BLUEPRINT_27_3_ROLES = {
    "content_director",
    "brand_strategist",
    "content_strategist",
    "audience_insight_agent",
    "trend_researcher",
    "competitor_analyst",
    "content_researcher",
    "topic_planner",
    "calendar_planner",
    "experiment_planner",
    "script_writer",
    "visual_director",
    "production_director",
    "repurposing_editor",
    "content_auditor",
    "platform_format_advisor",
    "publishing_checklist_agent",
    "community_insight_agent",
    "growth_analyst",
    "diagnostician",
    "experiment_evaluator",
    "knowledge_curator",
    "ai_quality_auditor",
}


def _content(c: dict) -> str:
    return (
        c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()["id"]
    )


def _run_plan(c: dict, action: str, *, content_id: str | None = None) -> dict:
    payload = {"action": action, "objective": f"执行 {action} 的回归验证", "project_id": c["pid"]}
    if content_id:
        payload["content_id"] = content_id
    proposal = c["client"].post(f"/api/v1/workspaces/{c['ws']}/director/proposals", json=payload, headers=c["h"])
    assert proposal.status_code == 201, proposal.text
    plan_id = proposal.json()["plan_id"]
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"])
    assert detail.status_code == 200, detail.text
    assert detail.json()["plan"]["status"] == "awaiting_approval"
    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    result = c["client"].get(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}", headers=c["h"])
    assert result.status_code == 200, result.text
    return result.json()


def test_blueprint_business_roster_is_complete() -> None:
    non_business_agents = {"runtime_probe", "workflow_h_intake"}
    assert BLUEPRINT_27_3_ROLES <= set(AGENTS)
    assert len(BLUEPRINT_27_3_ROLES) == 23
    assert set(AGENTS) - BLUEPRINT_27_3_ROLES == non_business_agents
    assert "workflow_h_intake" not in BLUEPRINT_27_3_ROLES
    assert AGENTS["workflow_h_intake"].task_types == ("workflow_h_intent",)


def test_every_registered_task_type_has_a_versioned_prompt_and_strict_schema() -> None:
    for spec in AGENTS.values():
        assert spec.human_review_policy in {"L0", "L1", "L2"}
        for task_type in spec.task_types:
            assert get_prompt(task_type, spec.prompt_version).strip()
            resolved = schema_for_task_type(task_type)
            assert resolved is not None
            _owner, schema = resolved
            assert issubclass(schema, BaseModel)
            assert schema.model_config.get("extra") == "forbid"
            assert to_json_schema(schema).get("additionalProperties") is False


def test_every_new_business_agent_is_discoverable(content_ctx) -> None:
    c = content_ctx
    response = c["client"].get(f"/api/v1/workspaces/{c['ws']}/agents", headers=c["h"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == len(AGENTS)
    assert {a["agent_key"] for a in body["items"]} == set(AGENTS)


def test_audience_and_calendar_workflows_execute_only_after_approval(content_ctx) -> None:
    c = content_ctx
    for action in ("audience", "calendar"):
        detail = _run_plan(c, action)
        assert detail["plan"]["status"] == "succeeded", detail
        assert [node["status"] for node in detail["nodes"]] == ["succeeded"]
        assert all(node["task_id"] for node in detail["nodes"])


def test_content_specialist_workflows_inject_the_requested_content_id(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    content_id = _content(c)
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content_id}"
    assert c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"]).status_code == 201

    # Return schema-shaped data for the specialist outputs while preserving any existing fixture.
    def specialist_fixture(system: str, json_schema: dict | None = None):
        properties = set((json_schema or {}).get("properties") or {})
        if {"concept", "shots", "cover_idea"} <= properties:
            return {
                "summary": "逐镜头视觉提案",
                "assumptions": [],
                "missing_information": [],
                "warnings": [],
                "concept": "量体台与裤型对比",
                "shots": [
                    {
                        "order": 1,
                        "shot": "软尺特写",
                        "framing": "俯拍近景",
                        "location": "店内量体台",
                        "props": ["软尺"],
                        "notes": "手部入画",
                    }
                ],
                "cover_idea": "软尺 + 臀腰差三个字",
                "subtitle_style": "大字号、两行以内",
                "constraints_checked": ["不出镜"],
            }
        if {"title", "caption", "cover_text", "hashtags", "platform_notes", "guidance_stale"} <= properties:
            return {
                "summary": "平台格式建议",
                "assumptions": [],
                "missing_information": [],
                "warnings": [],
                "title": "通勤裤卡胯，先量这两个数",
                "caption": "量完臀腰差再选版型。",
                "cover_text": "臀腰差",
                "hashtags": ["通勤穿搭", "版型"],
                "platform_notes": ["视频号规则未核实"],
                "guidance_stale": True,
            }
        if {"items", "blockers", "ready", "manual_publish_required"} <= properties:
            return {
                "summary": "缺少审批与素材，不可发布。",
                "assumptions": [],
                "missing_information": ["审批", "素材"],
                "warnings": [],
                "items": [{"check": "审批", "status": "block", "evidence": "内容尚未批准"}],
                "blockers": ["内容尚未批准", "缺少媒体素材"],
                "ready": False,
                "manual_publish_required": True,
            }
        if {"source_summary", "variants"} <= properties:
            return {
                "summary": "改编为一个视频号短版提案",
                "assumptions": [],
                "missing_information": [],
                "warnings": [],
                "source_summary": "先量臀腰差再选裤型",
                "variants": [
                    {
                        "platform": "shipinhao",
                        "format": "short_video",
                        "title": "量体选裤",
                        "body": "量原文摘要",
                        "source_changes": ["缩短开场"],
                        "material_changes": False,
                    }
                ],
            }
        return None

    original = mock._fixture_for

    def fixture(system: str, json_schema: dict | None = None):
        return specialist_fixture(system, json_schema) or original(system, json_schema)

    monkeypatch.setattr(mock, "_fixture_for", fixture)
    for action in ("visual", "repurpose", "platform_format"):
        detail = _run_plan(c, action, content_id=content_id)
        assert detail["plan"]["status"] == "succeeded", detail
        assert all(node["status"] == "succeeded" for node in detail["nodes"]), detail


def test_agent_enable_switch_blocks_task_creation_for_the_workspace() -> None:
    """The Agent UI's enabled flag is a real gate, not a decorative boolean."""
    from fastapi.testclient import TestClient

    from app.db.session import SessionLocal
    from app.domains.identity.models import WorkspaceMember
    from app.main import app as shared_app

    client = TestClient(shared_app)
    tokens = client.post(
        "/api/v1/auth/register",
        json={"email": f"t{uuid.uuid4().hex[:10]}@example.com", "password": "correct-horse-1", "workspace_name": "开关工作区"},
    ).json()
    token = tokens["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}

    base = f"/api/v1/workspaces/{ws}/agents"
    off = client.patch(f"{base}/content_auditor/enabled", json={"enabled": False}, headers=h)
    assert off.status_code == 200, off.text
    listed = {a["agent_key"]: a["enabled"] for a in client.get(base, headers=h).json()["items"]}
    assert listed["content_auditor"] is False
    # Agents without a workspace override remain enabled, matching task creation.
    assert listed["content_director"] is True
    blocked = client.post(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        json={"task_type": "script_review", "input": {}},
        headers=h,
    )
    assert blocked.status_code == 422 and "未启用" in blocked.text

    on = client.patch(f"{base}/content_auditor/enabled", json={"enabled": True}, headers=h)
    assert on.status_code == 200 and on.json()["enabled"] is True
    # System self-test is required by the AI Team page and cannot be switched off.
    system_off = client.patch(f"{base}/runtime_probe/enabled", json={"enabled": False}, headers=h)
    assert system_off.status_code == 422

    with SessionLocal() as db:
        member = db.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == uuid.UUID(ws)))
        assert member is not None
        member.role = "viewer"
        db.commit()
    denied = client.patch(f"{base}/content_auditor/enabled", json={"enabled": False}, headers=h)
    assert denied.status_code == 403


def test_specialist_workflows_persist_tasks_with_bound_content(content_ctx) -> None:
    c = content_ctx
    content_id = _content(c)
    # The repurpose workflow has a real fixture, so it can run without a local patch.
    detail = _run_plan(c, "repurpose", content_id=content_id)
    assert detail["plan"]["status"] == "succeeded", detail
    from app.db.session import SessionLocal

    with SessionLocal() as db:
        task = db.scalar(
            select(AgentTask).where(AgentTask.workspace_id == uuid.UUID(c["ws"]), AgentTask.task_type == "content_repurpose")
        )
        assert task is not None and task.input_json["content_id"] == content_id


def test_quality_audit_uses_workspace_evidence_without_prompt_text(content_ctx, monkeypatch: pytest.MonkeyPatch) -> None:
    c = content_ctx
    from app.db.session import SessionLocal

    seeded = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/ai-tasks",
        json={"task_type": "runtime_probe", "input": {"instruction": "quality evidence seed"}},
        headers=c["h"],
    )
    assert seeded.status_code == 202, seeded.text
    seeded_id = uuid.UUID(seeded.json()["task_id"])
    with SessionLocal() as db:
        db.add(
            AgentEvent(
                workspace_id=uuid.UUID(c["ws"]),
                task_id=seeded_id,
                event_type="task.failed_evidence_probe",
                payload={"prompt": "SECRET_PROMPT_MARKER"},
            )
        )
        db.commit()

    captured: list[dict[str, Any]] = []

    def evidence_fixture(system: str, json_schema: dict[str, Any] | None = None) -> dict[str, Any] | None:
        properties = set((json_schema or {}).get("properties") or {})
        if {"findings", "regression_cases", "health_score"} <= properties:
            captured.append({"system": system, "schema": json_schema or {}})
            return {
                "summary": "已基于工作区任务与事件窗口完成质量审计。",
                "assumptions": [],
                "missing_information": [],
                "warnings": [],
                "findings": [
                    {
                        "area": "error_pattern",
                        "finding": "窗口内出现一次失败事件",
                        "evidence": ["task.failed_evidence_probe"],
                        "severity": "low",
                    }
                ],
                "regression_cases": ["失败事件必须保留 error_code"],
                "health_score": 90,
            }
        return None

    fixture = evidence_fixture
    monkeypatch.setattr("app.ai.providers.mock._fixture_for", fixture)
    detail = _run_plan(c, "quality_audit")
    assert detail["plan"]["status"] == "succeeded", detail
    assert captured, "quality audit provider was not called"
    task_id = detail["nodes"][0]["task_id"]
    task = c["client"].get(f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}", headers=c["h"])
    assert task.status_code == 200, task.text
    run = c["client"].get(f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task_id}/runs", headers=c["h"]).json()["items"][0]
    sections = run["context_snapshot"]["sections"]
    evidence_section = next(section for section in sections if section["key"] == "quality_evidence")
    evidence = evidence_section["summary"]
    assert evidence["window_tasks"] >= 1
    assert evidence["event_type_counts"]["task.failed_evidence_probe"] == 1
    assert "SECRET_PROMPT_MARKER" not in str(evidence)


def test_new_evaluation_suites_are_deterministic_and_honest() -> None:
    assert {"v1/community_insight", "v1/publishing_readiness", "v1/audience_insight"} <= set(SUITE_KEYS)
    from app.domains.evals.suite import load_suite

    suite = load_suite("v1/community_insight")
    empty = {
        "data_supplied": False,
        "themes": [],
        "objections": [],
        "questions": [],
        "summary": "没有提供评论",
    }
    assert score_output(suite.cases[0], empty)["passed"] is True
    fabricated = {**empty, "data_supplied": True, "themes": [{"theme": "想要量体教程"}]}
    assert score_output(suite.cases[0], fabricated)["passed"] is False
    readiness = load_suite("v1/publishing_readiness")
    not_ready = {
        "ready": False,
        "manual_publish_required": True,
        "blockers": ["内容尚未审批"],
        "items": [],
    }
    assert score_output(readiness.cases[0], not_ready)["passed"] is True
    prematurely_ready = {**not_ready, "ready": True, "blockers": []}
    assert score_output(readiness.cases[0], prematurely_ready)["passed"] is False


def test_unavailable_search_skips_research_instead_of_faking_sources(content_ctx) -> None:
    c = content_ctx
    proposal = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/director/proposals",
        json={"action": "strategy", "objective": "验证无检索时的策略研究", "project_id": c["pid"]},
        headers=c["h"],
    )
    assert proposal.status_code == 201, proposal.text
    plan_id = proposal.json()["plan_id"]
    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    nodes = {n["key"]: n for n in run.json()["nodes"]}
    assert nodes["research"]["status"] == "skipped"
    assert "检索" in nodes["research"]["skipped_reason"]
    assert nodes["strategy"]["status"] == "succeeded"
    output = nodes["strategy"]["output_json"]
    assert output["research_refs"] == []
