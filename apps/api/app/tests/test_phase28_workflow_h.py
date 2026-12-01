"""ADR-0028 — bounded Workflow H natural-language intake."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.domains.ai_runtime.models import AgentTask
from app.domains.content.models import Content, ContentVersion
from app.domains.identity.models import AuditEvent
from app.domains.orchestration.models import AgentTaskPlan
from app.tests.test_phase5_content import content_ctx as content_ctx

BASE = {
    "schema_version": "1.0",
    "summary": "已识别为一个封闭动作",
    "assumptions": [],
    "missing_information": [],
    "warnings": [],
    "kind": "action",
    "action": "topics",
    "dynamic_mode": None,
    "objective": "为通勤裤系列生成选题",
    "reason": "用户明确要求生成选题",
    "missing_fields": [],
}


@pytest.fixture()
def h_ctx(content_ctx, monkeypatch):
    c = content_ctx
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"])
    assert r.status_code == 201, r.text
    c["content"] = r.json()
    c["intent"] = {**BASE}

    from app.ai.providers import mock

    original = mock._fixture_for

    def fixture(system, json_schema=None):
        props = set((json_schema or {}).get("properties") or {})
        if {"kind", "action", "reason", "missing_fields"} <= props:
            return {k: v for k, v in c["intent"].items() if v is not None}
        return original(system, json_schema)

    monkeypatch.setattr(mock, "_fixture_for", fixture)
    return c


def _url(c, suffix):
    return f"/api/v1/workspaces/{c['ws']}/director{suffix}"


def _preview(c, **overrides):
    body = {"instruction": "给通勤裤系列生成选题", "project_id": c["pid"], **overrides}
    r = c["client"].post(_url(c, "/workflow-h-previews"), json=body, headers=c["h"])
    return r


def _counts(ws):
    with SessionLocal() as db:
        wid = uuid.UUID(ws)
        return (
            db.scalar(select(func.count()).select_from(AgentTask).where(AgentTask.workspace_id == wid)) or 0,
            db.scalar(select(func.count()).select_from(AgentTaskPlan).where(AgentTaskPlan.workspace_id == wid)) or 0,
        )


def test_valid_preview_calls_model_once_and_creates_no_business_plan(h_ctx) -> None:
    c = h_ctx
    before = _counts(c["ws"])
    r = _preview(c)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "action" and body["action"] == "topics"
    assert body["project_id"] == c["pid"] and body["content_id"] is None
    assert len(body["binding_sha256"]) == 64
    assert body["creates_business_plan"] is False
    assert body["creates_business_tasks"] is False
    assert body["preview_task"]["status"] == "succeeded"
    assert body["preview_task"]["task_id"]
    assert _counts(c["ws"]) == (before[0] + 1, before[1]), "only the parsing task may be created"
    with SessionLocal() as db:
        task = db.get(AgentTask, uuid.UUID(body["preview_task"]["task_id"]))
        assert task is not None and task.task_type == "workflow_h_intent"
        audit = db.scalar(
            select(AuditEvent).where(
                AuditEvent.workspace_id == uuid.UUID(c["ws"]),
                AuditEvent.action == "director.workflow_h_previewed",
            )
        )
        assert audit is not None
        assert audit.metadata_["business_plan_created"] is False


def test_unknown_action_fails_closed_without_a_plan(h_ctx) -> None:
    c = h_ctx
    c["intent"] = {**BASE, "action": "publish_everything"}
    r = _preview(c)
    assert r.status_code == 422, r.text
    assert _counts(c["ws"])[1] == 0


def test_content_action_never_guesses_the_latest_content(h_ctx) -> None:
    c = h_ctx
    c["intent"] = {**BASE, "action": "script_review", "objective": "为指定内容审核脚本"}
    missing = _preview(c)
    assert missing.status_code == 422, missing.text
    assert "内容" in missing.json()["error"]["message"]
    c["intent"] = {**BASE, "kind": "clarification", "action": None, "objective": None,
                   "missing_fields": ["content_id"], "reason": "需要明确目标内容"}
    clarification = _preview(c)
    assert clarification.status_code == 200, clarification.text
    assert clarification.json()["kind"] == "clarification"
    assert clarification.json()["missing_fields"] == ["content_id"]
    assert clarification.json()["content_id"] is None
    assert _counts(c["ws"])[1] == 0


def test_dynamic_preview_uses_server_draft_and_requires_project(h_ctx) -> None:
    c = h_ctx
    c["intent"] = {**BASE, "kind": "dynamic", "action": None, "dynamic_mode": "content",
                   "objective": "按内容模式推进", "reason": "需要组合多个已登记步骤"}
    no_project = c["client"].post(
        _url(c, "/workflow-h-previews"), json={"instruction": "按内容模式推进"}, headers=c["h"]
    )
    assert no_project.status_code == 422
    r = _preview(c)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "dynamic" and body["dynamic_mode"] == "content"
    assert len(body["draft_id"]) == 64
    assert 2 <= len(body["steps"]) <= 5
    assert all(set(s) == {"key", "label", "purpose", "depends_on"} for s in body["steps"])
    assert _counts(c["ws"])[1] == 0


def test_action_confirmation_creates_only_an_awaiting_approval_plan(h_ctx) -> None:
    c = h_ctx
    p = _preview(c).json()
    tasks_before = _counts(c["ws"])[0]
    r = c["client"].post(
        _url(c, "/workflow-h-confirmations/actions"),
        json={
            "instruction": "给通勤裤系列生成选题",
            "project_id": c["pid"],
            "binding_sha256": p["binding_sha256"],
            "action": p["action"],
            "objective": p["objective"],
        },
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "awaiting_approval"
    assert _counts(c["ws"]) == (tasks_before, 1), "confirmation must not start execution"


def test_stale_cross_target_confirmation_is_rejected(h_ctx) -> None:
    c = h_ctx
    p = _preview(c).json()
    current = c["client"].get(f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}", headers=c["h"]).json()
    other_project = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/projects",
        json={"brand_id": current["project"]["brand_id"], "name": "另一个项目", "objective": "leads",
              "primary_platform": "shipinhao"},
        headers=c["h"],
    ).json()["id"]
    retarget = c["client"].post(
        _url(c, "/workflow-h-confirmations/actions"),
        json={"instruction": "给通勤裤系列生成选题", "project_id": other_project,
              "binding_sha256": p["binding_sha256"], "action": p["action"], "objective": p["objective"]},
        headers=c["h"],
    )
    assert retarget.status_code == 409
    changed_action = c["client"].post(
        _url(c, "/workflow-h-confirmations/actions"),
        json={"instruction": "给通勤裤系列生成选题", "project_id": c["pid"],
              "binding_sha256": p["binding_sha256"], "action": "strategy", "objective": p["objective"]},
        headers=c["h"],
    )
    assert changed_action.status_code == 409
    assert _counts(c["ws"])[1] == 0


def test_content_confirmation_is_bound_to_the_previewed_script_version(h_ctx) -> None:
    c = h_ctx
    c["intent"] = {**BASE, "action": "script_review", "objective": "为指定内容审核脚本", "kind": "action"}
    p = _preview(c, content_id=c["content"]["id"]).json()
    assert p["content_id"] == c["content"]["id"]
    assert p["content_version_id"] == c["content"]["current_version_id"]
    with SessionLocal() as db:
        content = db.get(Content, uuid.UUID(c["content"]["id"]))
        assert content is not None
        current = db.get(ContentVersion, uuid.UUID(p["content_version_id"]))
        newer = ContentVersion(
            workspace_id=content.workspace_id,
            content_id=content.id,
            version=2,
            content_json=current.content_json,
            created_by=content.created_by,
        )
        db.add(newer)
        db.flush()
        content.current_version_id = newer.id
        db.commit()
    r = c["client"].post(
        _url(c, "/workflow-h-confirmations/actions"),
        json={"instruction": "给通勤裤系列生成选题", "project_id": c["pid"], "content_id": c["content"]["id"],
              "binding_sha256": p["binding_sha256"], "action": p["action"], "objective": p["objective"],
              "content_version_id": p["content_version_id"]},
        headers=c["h"],
    )
    assert r.status_code == 409, r.text
    assert _counts(c["ws"])[1] == 0


def test_dynamic_confirmation_creates_awaiting_plan_and_rejects_rebind(h_ctx) -> None:
    c = h_ctx
    c["intent"] = {**BASE, "kind": "dynamic", "action": None, "dynamic_mode": "content",
                   "objective": "按内容模式推进", "reason": "需要组合多个已登记步骤"}
    p = _preview(c).json()
    body = {"instruction": "给通勤裤系列生成选题", "project_id": c["pid"],
            "binding_sha256": p["binding_sha256"], "mode": p["dynamic_mode"], "objective": p["objective"],
            "draft_id": p["draft_id"], "include_research": True}
    tasks_before = _counts(c["ws"])[0]
    r = c["client"].post(_url(c, "/workflow-h-confirmations/dynamic"), json=body, headers=c["h"])
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "awaiting_approval"
    assert _counts(c["ws"]) == (tasks_before, 1)
    stale = c["client"].post(
        _url(c, "/workflow-h-confirmations/dynamic"),
        json={**body, "mode": "growth"}, headers=c["h"],
    )
    assert stale.status_code == 409


def test_viewer_cannot_spend_model_budget_on_intake(h_ctx, db) -> None:
    from app.core.security import create_access_token, hash_password
    from app.domains.identity.models import User, WorkspaceMember

    c = h_ctx
    viewer = User(email=f"whv{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password("correct-horse-2"), is_active=True)
    db.add(viewer)
    db.flush()
    db.add(WorkspaceMember(workspace_id=uuid.UUID(c["ws"]), user_id=viewer.id, role="viewer"))
    db.commit()
    headers = {"Authorization": f"Bearer {create_access_token(viewer.id)}", "X-Workspace-Id": c["ws"]}
    before = _counts(c["ws"])
    r = c["client"].post(
        _url(c, "/workflow-h-previews"), json={"instruction": "生成选题", "project_id": c["pid"]}, headers=headers
    )
    assert r.status_code == 403
    assert _counts(c["ws"]) == before


def test_budget_gate_blocks_natural_language_parsing(h_ctx) -> None:
    c = h_ctx
    saved = c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/ai-settings/budget",
        headers=c["h"],
        json={"enabled": True, "period_days": 30, "max_tokens": 1},
    )
    assert saved.status_code == 200, saved.text
    before = _counts(c["ws"])
    r = _preview(c)
    # Any positive existing usage or configured limit must fail closed before a task is created.
    assert r.status_code in (409, 422), r.text
    if r.status_code == 409:
        assert r.json()["error"]["code"] == "AI_BUDGET_EXCEEDED"
    assert _counts(c["ws"]) == before
