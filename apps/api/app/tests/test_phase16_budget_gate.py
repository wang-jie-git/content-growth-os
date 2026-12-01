"""V1.1 — budget gates use real usage evidence and fail closed on unverifiable cost."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.orchestration.runner import TaskRunner
from app.ai.providers.mock import MockProvider
from app.core.config import get_settings
from app.domains.ai_runtime.models import AgentTask, AgentUsageRecord
from app.domains.identity.models import User, Workspace, WorkspaceMember
from app.main import app as shared_app


def _signup() -> dict:
    client = TestClient(shared_app)
    email = f"b{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "管理员", "workspace_name": "预算工作区"},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


def _add_usage(db, workspace_id: uuid.UUID, *, tokens: int, cost: Decimal | None, model: str = "priced-model") -> None:
    task = AgentTask(workspace_id=workspace_id, task_type="brand_dna_generate", agent_key="brand_strategist", status="succeeded")
    db.add(task)
    db.flush()
    db.add(
        AgentUsageRecord(
            workspace_id=workspace_id,
            task_id=task.id,
            provider="mock",
            model=model,
            prompt_tokens=tokens,
            completion_tokens=0,
            input_cost_usd=cost,
            output_cost_usd=None,
            created_at=datetime.now(UTC),
        )
    )
    db.commit()


def test_budget_is_off_by_default() -> None:
    ctx = _signup()
    resp = ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/ai-settings/budget", headers=ctx["h"])
    assert resp.status_code == 200
    assert resp.json()["enabled"] is False
    assert resp.json()["period_days"] == 30
    assert resp.json()["max_tokens"] is None
    assert resp.json()["max_cost_usd"] is None
    assert resp.json()["can_edit"] is True


def test_viewer_can_read_budget_but_cannot_change_it(db) -> None:
    from app.core.security import create_access_token, hash_password

    ctx = _signup()
    viewer = User(
        email=f"v{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("correct-horse-2"),
        is_active=True,
    )
    db.add(viewer)
    db.flush()
    db.add(WorkspaceMember(workspace_id=uuid.UUID(ctx["ws"]), user_id=viewer.id, role="viewer"))
    db.commit()
    h = {"Authorization": f"Bearer {create_access_token(viewer.id)}", "X-Workspace-Id": ctx["ws"]}
    resp = ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/ai-settings/budget", headers=h)
    assert resp.status_code == 200
    assert resp.json()["can_edit"] is False
    put = ctx["client"].put(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/budget",
        headers=h,
        json={"enabled": True, "max_tokens": 1000},
    )
    assert put.status_code == 403


def test_token_budget_blocks_task_creation_and_runner(db) -> None:
    ctx = _signup()
    ws_id = uuid.UUID(ctx["ws"])
    _add_usage(db, ws_id, tokens=3000, cost=None)
    saved = ctx["client"].put(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/budget",
        headers=ctx["h"],
        json={"enabled": True, "period_days": 30, "max_tokens": 4000},
    )
    assert saved.status_code == 200, saved.text
    created = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/ai-tasks",
        headers=ctx["h"],
        json={"task_type": "brand_dna_generate", "input": {"instruction": "should be blocked"}},
    )
    assert created.status_code == 409, created.text
    assert created.json()["error"]["code"] == "AI_BUDGET_EXCEEDED"

    workspace = db.get(Workspace, ws_id)
    assert workspace is not None
    owner = db.scalar(
        select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == ws_id, WorkspaceMember.role == "owner")
    )
    task = AgentTask(
        workspace_id=ws_id,
        task_type="brand_dna_generate",
        agent_key="brand_strategist",
        status="queued",
        input_json={"instruction": "runner block"},
        created_by=owner,
    )
    db.add(task)
    db.commit()
    provider = MockProvider()
    TaskRunner(db, provider=provider).execute(task.id)
    assert task.status == "failed"
    assert task.error_code == "AI_BUDGET_TOKEN_LIMIT"
    assert provider.calls == []


def test_cost_budget_fails_closed_on_unpriced_model(db, monkeypatch) -> None:
    ctx = _signup()
    monkeypatch.setenv("LLM_PRICING_JSON", '{"priced-model":{"input_per_million":2,"output_per_million":6}}')
    get_settings.cache_clear()
    saved = ctx["client"].put(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/routing",
        headers=ctx["h"],
        json={"models": {"default": "unpriced-model"}, "provider_mode": "mock"},
    )
    assert saved.status_code == 200, saved.text
    budget = ctx["client"].put(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/budget",
        headers=ctx["h"],
        json={"enabled": True, "period_days": 30, "max_cost_usd": 10},
    )
    assert budget.status_code == 200, budget.text
    created = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/ai-tasks",
        headers=ctx["h"],
        json={"task_type": "brand_dna_generate", "input": {"instruction": "unpriced"}},
    )
    assert created.status_code == 409, created.text
    assert created.json()["error"]["code"] == "AI_BUDGET_EXCEEDED"
    details = created.json()["error"]["details"]
    assert details["code"] == "AI_BUDGET_MODEL_UNPRICED"
    assert details["cost_complete"] is False
    assert "used_cost_usd" in details
    assert "cost_limit_usd" in details
    get_settings.cache_clear()


def test_cost_budget_fails_closed_on_partial_pricing(db, monkeypatch) -> None:
    ctx = _signup()
    ws_id = uuid.UUID(ctx["ws"])
    monkeypatch.setenv("LLM_PRICING_JSON", '{"priced-model":{"input_per_million":2,"output_per_million":6}}')
    get_settings.cache_clear()
    _add_usage(db, ws_id, tokens=1000, cost=Decimal("0.002"), model="priced-model")
    _add_usage(db, ws_id, tokens=1000, cost=None, model="unpriced-model")
    budget = ctx["client"].put(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/budget",
        headers=ctx["h"],
        json={"enabled": True, "period_days": 30, "max_cost_usd": 10},
    )
    assert budget.status_code == 200, budget.text
    created = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/ai-tasks",
        headers=ctx["h"],
        json={"task_type": "brand_dna_generate", "input": {"instruction": "partial pricing"}},
    )
    assert created.status_code == 409, created.text
    get_settings.cache_clear()


def test_budget_config_is_workspace_scoped_and_audited(db) -> None:
    from app.domains.identity.models import AuditEvent

    ctx = _signup()
    other = _signup()
    saved = ctx["client"].put(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/budget",
        headers=ctx["h"],
        json={"enabled": True, "period_days": 7, "max_tokens": 1000},
    )
    assert saved.status_code == 200, saved.text
    own_budget = other["client"].get(f"/api/v1/workspaces/{other['ws']}/ai-settings/budget", headers=other["h"])
    assert own_budget.json()["enabled"] is False
    foreign_budget = other["client"].get(f"/api/v1/workspaces/{ctx['ws']}/ai-settings/budget", headers=other["h"])
    assert foreign_budget.status_code in (403, 404)
    event = db.scalar(
        select(AuditEvent).where(
            AuditEvent.action == "workspace.ai_budget.updated",
            AuditEvent.workspace_id == uuid.UUID(ctx["ws"]),
        )
    )
    assert event is not None
    assert event.metadata_["to"]["max_tokens"] == 1000
