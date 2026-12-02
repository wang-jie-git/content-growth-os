"""V1.1 Phase 36 — workspace-owned provider credentials are encrypted and bounded."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.orchestration.runner import TaskRunner
from app.ai.providers.mock import MockProvider
from app.core.config import Settings, get_settings
from app.core.errors import ValidationFailed
from app.core.security import create_access_token, hash_password
from app.domains.ai_runtime.models import AgentTask
from app.domains.identity.models import (
    AuditEvent,
    User,
    Workspace,
    WorkspaceMember,
    WorkspaceProviderConnection,
)
from app.main import app as shared_app


def _signup() -> dict:
    client = TestClient(shared_app)
    email = f"p36-{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "correct-horse-1",
            "display_name": "Provider 管理员",
            "workspace_name": "Provider 工作区",
        },
    )
    assert response.status_code == 201, response.text
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {response.json()['access_token']}"}).json()[
        "items"
    ][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {response.json()['access_token']}", "X-Workspace-Id": ws}
    return {"client": client, "ws": ws, "h": h}


@pytest.fixture()
def provider_env(monkeypatch) -> None:
    monkeypatch.setenv("WORKSPACE_PROVIDER_SECRET_KEY", "phase36-test-secret")
    monkeypatch.setenv("WORKSPACE_PROVIDER_ALLOWED_HOSTS", "llm.example.com,evil.example.com")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture()
def ctx() -> dict:
    return _signup()


def _settings(**overrides: str) -> Settings:
    values = {
        "APP_ENV": "test",
        "WORKSPACE_PROVIDER_SECRET_KEY": "phase36-test-secret",
        "WORKSPACE_PROVIDER_ALLOWED_HOSTS": "llm.example.com,evil.example.com",
    }
    values.update(overrides)
    return Settings(**values)


def test_get_returns_deployment_source_and_never_exposes_secret(ctx: dict, provider_env: None) -> None:
    response = ctx["client"].get(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/provider-connection", headers=ctx["h"]
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "deployment"
    assert body["enabled"] is False
    assert "api_key" not in body
    assert "encrypted_api_key" not in body


def test_put_encrypts_key_and_audits_without_secret(ctx: dict, db, provider_env: None) -> None:
    payload = {
        "provider": "openai_compatible",
        "base_url": "https://llm.example.com/v1",
        "api_key": "sk-workspace-secret-123",
        "default_model": "provider-default",
        "fast_model": "provider-fast",
        "enabled": True,
    }
    response = ctx["client"].put(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/provider-connection",
        headers=ctx["h"],
        json=payload,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["source"] == "workspace"
    assert body["has_api_key"] is True
    assert "api_key" not in body

    row = db.scalar(
        select(WorkspaceProviderConnection).where(
            WorkspaceProviderConnection.workspace_id == uuid.UUID(ctx["ws"])
        )
    )
    assert row is not None
    assert row.base_url == payload["base_url"]
    assert "sk-workspace-secret-123" not in row.encrypted_api_key
    assert "sk-workspace-secret-123" not in str(row.encrypted_api_key)

    event = db.scalar(
        select(AuditEvent).where(AuditEvent.action == "workspace.provider_connection.updated")
    )
    assert event is not None
    assert "sk-workspace-secret-123" not in str(event.metadata_)
    assert "sk-" not in str(event.metadata_)


def test_empty_api_key_keeps_existing_key(ctx: dict, db, provider_env: None) -> None:
    first = {
        "base_url": "https://llm.example.com/v1",
        "api_key": "sk-keep-me",
        "default_model": "m1",
        "fast_model": "m2",
        "enabled": True,
    }
    assert (
        ctx["client"].put(
            f"/api/v1/workspaces/{ctx['ws']}/ai-settings/provider-connection",
            headers=ctx["h"],
            json=first,
        ).status_code
        == 200
    )
    row = db.scalar(
        select(WorkspaceProviderConnection).where(
            WorkspaceProviderConnection.workspace_id == uuid.UUID(ctx["ws"])
        )
    )
    assert row is not None
    encrypted_before = row.encrypted_api_key

    second = {
        "base_url": "https://llm.example.com/v2",
        "api_key": "",
        "default_model": "m3",
        "fast_model": "m4",
        "enabled": True,
    }
    assert (
        ctx["client"].put(
            f"/api/v1/workspaces/{ctx['ws']}/ai-settings/provider-connection",
            headers=ctx["h"],
            json=second,
        ).status_code
        == 200
    )
    db.refresh(row)
    assert row.encrypted_api_key == encrypted_before
    assert row.base_url == "https://llm.example.com/v2"


def test_viewer_cannot_write_provider_connection(ctx: dict, db, provider_env: None) -> None:
    viewer = User(
        email=f"viewer-{uuid.uuid4().hex[:8]}@example.com",
        password_hash=hash_password("correct-horse-2"),
        is_active=True,
    )
    db.add(viewer)
    db.flush()
    db.add(
        WorkspaceMember(
            workspace_id=uuid.UUID(ctx["ws"]),
            user_id=viewer.id,
            role="viewer",
        )
    )
    db.commit()
    h = {"Authorization": f"Bearer {create_access_token(viewer.id)}", "X-Workspace-Id": ctx["ws"]}
    response = ctx["client"].put(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/provider-connection",
        headers=h,
        json={
            "base_url": "https://llm.example.com/v1",
            "api_key": "sk-viewer",
            "default_model": "m",
            "fast_model": "m",
            "enabled": True,
        },
    )
    assert response.status_code == 403


def test_cross_workspace_connection_does_not_leak(ctx: dict, provider_env: None) -> None:
    other = _signup()
    assert (
        ctx["client"].put(
            f"/api/v1/workspaces/{ctx['ws']}/ai-settings/provider-connection",
            headers=ctx["h"],
            json={
                "base_url": "https://llm.example.com/v1",
                "api_key": "sk-private",
                "default_model": "private-model",
                "fast_model": "private-fast",
                "enabled": True,
            },
        ).status_code
        == 200
    )
    response = other["client"].get(
        f"/api/v1/workspaces/{ctx['ws']}/ai-settings/provider-connection", headers=other["h"]
    )
    assert response.status_code in (403, 404)
    own = other["client"].get(
        f"/api/v1/workspaces/{other['ws']}/ai-settings/provider-connection", headers=other["h"]
    ).json()
    assert own["source"] == "deployment"
    assert "private-model" not in str(own)


def test_url_and_host_validation_fail_closed() -> None:
    from app.domains.identity.workspace_provider import validate_base_url

    with pytest.raises(ValidationFailed):
        validate_base_url("http://llm.example.com/v1", _settings(APP_ENV="prod"))
    with pytest.raises(ValidationFailed):
        validate_base_url("https://not-allowed.example.com/v1", _settings())
    with pytest.raises(ValidationFailed):
        validate_base_url("https://user:pass@llm.example.com/v1", _settings())
    with pytest.raises(ValidationFailed):
        validate_base_url("https://llm.example.com/v1?key=x", _settings())


def test_task_runner_uses_workspace_provider_and_skips_deployment_fallback(
    ctx: dict, db, provider_env: None, monkeypatch
) -> None:
    from app.ai.providers import registry

    assert (
        ctx["client"].put(
            f"/api/v1/workspaces/{ctx['ws']}/ai-settings/provider-connection",
            headers=ctx["h"],
            json={
                "base_url": "https://llm.example.com/v1",
                "api_key": "sk-runner",
                "default_model": "ws-default",
                "fast_model": "ws-fast",
                "enabled": True,
            },
        ).status_code
        == 200
    )
    workspace = db.get(Workspace, uuid.UUID(ctx["ws"]))
    assert workspace is not None
    owner = db.scalar(
        select(WorkspaceMember.user_id).where(
            WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.role == "owner"
        )
    )
    task = AgentTask(
        workspace_id=workspace.id,
        task_type="brand_dna_generate",
        agent_key="brand_strategist",
        status="queued",
        input_json={"instruction": "x"},
        created_by=owner,
    )
    db.add(task)
    db.commit()

    class RecordingProvider(MockProvider):
        def __init__(self) -> None:
            super().__init__()
            self.base_url_seen = None
            self.api_key_seen = None

    captured: dict[str, object] = {}

    def fake_build(**kwargs):
        captured.update(kwargs)
        return MockProvider()

    def forbidden_fallback():
        raise AssertionError("workspace provider must never call deployment fallback")

    monkeypatch.setattr(registry, "build_openai_compatible_provider", fake_build)
    monkeypatch.setattr(registry, "get_fallback_provider", forbidden_fallback)

    runner = TaskRunner(db)
    runner.execute(task.id)
    assert captured["api_key"] == "sk-runner"
    assert captured["base_url"] == "https://llm.example.com/v1"
    assert captured["default_model"] == "ws-default"
    assert runner._workspace_provider_used is True
    assert task.input_json["_routing_snapshot"]["provider_source"] == "workspace"
    assert task.model_name == "ws-default"
