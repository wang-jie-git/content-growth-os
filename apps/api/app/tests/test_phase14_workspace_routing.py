"""V1.1 — workspace-scoped model routing is real, bounded and actually used by TaskRunner."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.orchestration.runner import TaskRunner
from app.ai.providers.mock import MockProvider
from app.core.config import get_settings
from app.domains.ai_runtime.models import AgentTask
from app.domains.identity.model_routing import default_routing
from app.domains.identity.models import User, Workspace, WorkspaceMember
from app.main import app as shared_app


def _signup() -> dict:
    client = TestClient(shared_app)
    email = f"r{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "管理员", "workspace_name": "路由工作区"},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


@pytest.fixture()
def route_ctx() -> dict:
    return _signup()


def test_deployment_default_is_reported_explicitly(route_ctx: dict) -> None:
    response = route_ctx["client"].get(f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing", headers=route_ctx["h"])
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["models"] == default_routing()["models"]
    assert body["inherited_models"] == default_routing()["models"]
    assert isinstance(body["provider"]["has_api_key"], bool)  # only presence, never the value
    assert "api_key" not in body["provider"]
    assert body["can_edit"] is True


def test_put_persists_workspace_routing_and_audits(route_ctx: dict, db) -> None:
    from app.domains.identity.models import AuditEvent

    body = {
        "models": {"default": "ws-default-model", "fast": "ws-fast-model"},
        "max_tokens": 1024,
        "timeout_seconds": 30,
        "provider_mode": "mock",
    }
    response = route_ctx["client"].put(
        f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing", headers=route_ctx["h"], json=body
    )
    assert response.status_code == 200, response.text
    assert response.json()["models"] == body["models"]
    assert response.json()["max_tokens"] == 1024

    fetched = route_ctx["client"].get(
        f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing", headers=route_ctx["h"]
    ).json()
    assert fetched["models"] == body["models"]

    workspace = db.get(Workspace, uuid.UUID(route_ctx["ws"]))
    assert workspace is not None
    assert workspace.settings["ai_routing"]["models"] == body["models"]
    event = db.scalar(select(AuditEvent).where(AuditEvent.action == "workspace.ai_routing.updated"))
    assert event is not None
    assert "ws-default-model" in str(event.metadata_)
    assert "sk-" not in str(event.metadata_)


def test_settings_reject_values_above_deployment_caps(route_ctx: dict) -> None:
    settings = get_settings()
    response = route_ctx["client"].put(
        f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing",
        headers=route_ctx["h"],
        json={"models": {"default": "m"}, "max_tokens": settings.llm_max_tokens + 1},
    )
    assert response.status_code == 422, response.text
    response = route_ctx["client"].put(
        f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing",
        headers=route_ctx["h"],
        json={"models": {"default": "bad model with spaces"}},
    )
    assert response.status_code == 422, response.text


def test_viewer_cannot_change_routing_but_can_read_it(route_ctx: dict, db) -> None:
    from app.core.security import create_access_token, hash_password

    viewer = User(email=f"v{uuid.uuid4().hex[:8]}@example.com", password_hash=hash_password("correct-horse-2"), is_active=True)
    db.add(viewer)
    db.flush()
    db.add(WorkspaceMember(workspace_id=uuid.UUID(route_ctx["ws"]), user_id=viewer.id, role="viewer"))
    db.commit()
    h = {"Authorization": f"Bearer {create_access_token(viewer.id)}", "X-Workspace-Id": route_ctx["ws"]}
    assert route_ctx["client"].get(f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing", headers=h).status_code == 200
    response = route_ctx["client"].put(
        f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing",
        headers=h,
        json={"models": {"default": "m"}},
    )
    assert response.status_code == 403


def test_task_runner_uses_workspace_model_and_ceiling(route_ctx: dict, db) -> None:
    body = {
        "models": {"default": "workspace-model", "fast": "workspace-fast"},
        "max_tokens": 512,
        "timeout_seconds": 20,
        "provider_mode": "mock",
    }
    assert (
        route_ctx["client"].put(
            f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing", headers=route_ctx["h"], json=body
        ).status_code
        == 200
    )
    created = route_ctx["client"].post(
        f"/api/v1/workspaces/{route_ctx['ws']}/ai-tasks",
        headers=route_ctx["h"],
        json={"task_type": "brand_dna_generate", "input": {"instruction": "probe routing", "model_tier": "fast"}},
    )
    assert created.status_code == 202, created.text
    task = db.get(AgentTask, uuid.UUID(created.json()["task_id"]))
    assert task is not None
    assert task.model_name == "workspace-fast"
    snapshot = task.input_json["_routing_snapshot"]
    assert snapshot["model"] == "workspace-fast"
    assert snapshot["max_tokens"] == 512
    assert task.model_provider == "mock"


def test_runner_rejects_unknown_tier_before_calling_provider(route_ctx: dict, db) -> None:
    workspace = db.get(Workspace, uuid.UUID(route_ctx["ws"]))
    assert workspace is not None
    owner = db.scalar(
        select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.role == "owner")
    )
    provider = MockProvider()
    task = AgentTask(
        workspace_id=workspace.id,
        task_type="brand_dna_generate",
        agent_key="brand_strategist",
        status="queued",
        input_json={"instruction": "x", "model_tier": "turbo"},
        created_by=owner,
    )
    db.add(task)
    db.commit()
    TaskRunner(db, provider=provider).execute(task.id)
    assert task.status == "failed"
    assert task.error_code == "MODEL_TIER_INVALID"
    assert provider.calls == []


def test_wrong_workspace_routing_does_not_leak(route_ctx: dict) -> None:
    other = _signup()
    body = {"models": {"default": "private-model"}, "provider_mode": "mock"}
    assert (
        route_ctx["client"].put(
            f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing",
            headers=route_ctx["h"],
            json=body,
        ).status_code
        == 200
    )
    # The path workspace is checked before the routing endpoint runs, so an outsider is
    # rejected without learning whether the target workspace has routing configured.
    resp = other["client"].get(f"/api/v1/workspaces/{route_ctx['ws']}/ai-settings/routing", headers=other["h"])
    assert resp.status_code in (403, 404)
    own = other["client"].get(f"/api/v1/workspaces/{other['ws']}/ai-settings/routing", headers=other["h"]).json()
    assert own["models"] != body["models"]
