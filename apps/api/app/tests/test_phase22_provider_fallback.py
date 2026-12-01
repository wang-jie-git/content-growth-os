"""ADR-0026 — one bounded, deployment-owned provider fallback on retryable outages.

Tests use an explicit failing primary provider and a mocked factory for the fallback;
the real registry only creates mock/demo/OpenAI-compatible adapters and no test reaches
the network. An injected provider (eval runner) must remain untouched.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.orchestration.runner import TaskRunner
from app.ai.providers.base import AIProvider, ProviderError_, ProviderResult
from app.ai.providers.mock import MockProvider
from app.ai.providers.registry import clear_provider_cache, get_fallback_provider
from app.core.config import get_settings
from app.domains.ai_runtime.models import AgentEvent, AgentTask, AgentUsageRecord
from app.domains.identity.models import WorkspaceMember
from app.main import app as shared_app


class FlakyProvider(AIProvider):
    name = "primary"

    def __init__(self, *, fail: bool = True, retryable: bool = True) -> None:
        self.fail = fail
        self.retryable = retryable
        self.calls = 0

    @property
    def default_model(self) -> str:
        return "primary-model"

    def generate_structured(self, **kwargs: Any) -> ProviderResult:
        self.calls += 1
        if self.fail:
            raise ProviderError_("PROVIDER_5XX", "primary is down", retryable=self.retryable)
        return ProviderResult(text="{}", parsed={}, provider=self.name, model=kwargs["model"], latency_ms=1)

    def generate_text(self, **kwargs: Any) -> ProviderResult:
        raise AssertionError("not used")


@pytest.fixture()
def fallback_env(monkeypatch):
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "mock")
    monkeypatch.setenv("LLM_FALLBACK_DEFAULT_MODEL", "fallback-model")
    get_settings.cache_clear()
    clear_provider_cache()
    yield
    get_settings.cache_clear()
    clear_provider_cache()


def _signup() -> dict:
    client = TestClient(shared_app)
    email = f"f{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "管理员", "workspace_name": "降级工作区"},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


def _task(db, ctx: dict, *, max_attempts: int = 1) -> AgentTask:
    owner_id = db.scalar(
        select(WorkspaceMember.user_id).where(
            WorkspaceMember.workspace_id == uuid.UUID(ctx["ws"]), WorkspaceMember.role == "owner"
        )
    )
    task = AgentTask(
        workspace_id=uuid.UUID(ctx["ws"]),
        task_type="brand_dna_generate",
        agent_key="brand_strategist",
        status="queued",
        input_json={"instruction": "fallback probe"},
        created_by=owner_id,
        max_attempts=max_attempts,
    )
    db.add(task)
    db.commit()
    return task


def test_retryable_primary_error_switches_once_and_records_usage(db, fallback_env, monkeypatch) -> None:
    ctx = _signup()
    primary = FlakyProvider()
    fallback = MockProvider(default_model="fallback-model")
    import sys

    registry = sys.modules["app.ai.providers.registry"]
    monkeypatch.setattr(registry, "_build", lambda *args, **kwargs: fallback)
    runner = TaskRunner(db)
    runner._provider = primary

    task = _task(db, ctx)
    runner.execute(task.id)
    db.refresh(task)

    assert task.status == "succeeded", task.error_message
    assert primary.calls == 1
    assert get_fallback_provider() is not None
    usage = db.scalar(select(AgentUsageRecord).where(AgentUsageRecord.task_id == task.id))
    assert usage is not None and usage.fallback_used is True
    assert usage.provider == "mock" and usage.model == "fallback-model"
    events = set(
        db.scalars(select(AgentEvent.event_type).where(AgentEvent.task_id == task.id)).all()
    )
    assert "task.fallback_switched" in events
    assert task.input_json["_routing_snapshot"]["fallback"]["used"] is True
    assert task.input_json["_routing_snapshot"]["fallback"]["from_provider"] == "primary"
    assert task.input_json["_routing_snapshot"]["fallback"]["to_provider"] == "mock"
    assert task.input_json["_routing_snapshot"]["provider"] == "mock"
    assert task.warnings


def test_non_retryable_error_does_not_switch(db, fallback_env, monkeypatch) -> None:
    ctx = _signup()
    primary = FlakyProvider(retryable=False)
    import sys

    registry = sys.modules["app.ai.providers.registry"]
    monkeypatch.setattr(
        registry, "_build", lambda *args, **kwargs: pytest.fail("fallback factory must not be called")
    )
    runner = TaskRunner(db)
    runner._provider = primary
    task = _task(db, ctx)
    runner.execute(task.id)
    db.refresh(task)
    assert task.status == "failed" and task.error_code == "PROVIDER_5XX"
    assert primary.calls == 1


def test_fallback_failure_is_terminal_and_not_retried_forever(db, fallback_env, monkeypatch) -> None:
    ctx = _signup()
    import app.ai.providers.registry as registry

    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "mock")
    get_settings.cache_clear()
    clear_provider_cache()
    monkeypatch.setattr(registry, "_build", lambda *args, **kwargs: FlakyProvider())
    runner = TaskRunner(db)
    runner._provider = FlakyProvider()
    task = _task(db, ctx, max_attempts=3)
    runner.execute(task.id)
    db.refresh(task)
    assert task.status == "failed"
    assert task.attempts == 2, "one primary attempt plus exactly one fallback attempt"
    assert task.error_code == "PROVIDER_5XX"


def test_injected_provider_is_never_replaced(db, fallback_env, monkeypatch) -> None:
    ctx = _signup()
    import app.ai.providers.registry as registry

    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "mock")
    get_settings.cache_clear()
    clear_provider_cache()
    monkeypatch.setattr(
        registry, "_build", lambda *args, **kwargs: pytest.fail("injected provider must not be replaced")
    )
    provider = FlakyProvider()
    # An injected provider is outside the provider-fallback contract; this task only
    # asserts it is not substituted (ordinary retry policy still applies).
    task = _task(db, ctx, max_attempts=1)
    TaskRunner(db, provider=provider).execute(task.id)
    db.refresh(task)
    assert task.status == "failed"
    assert provider.calls == 1


def test_no_fallback_configured_keeps_existing_retry_semantics(db, monkeypatch) -> None:
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "")
    get_settings.cache_clear()
    ctx = _signup()
    primary = FlakyProvider()
    runner = TaskRunner(db)
    runner._provider = primary
    task = _task(db, ctx, max_attempts=3)
    runner.execute(task.id)
    db.refresh(task)
    assert task.status == "failed"
    assert task.attempts == 3, "without fallback, the configured retry budget is still used"
    assert primary.calls == 3
    get_settings.cache_clear()


def test_fallback_factory_requires_connection_and_rejects_mock_in_prod(monkeypatch) -> None:
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "openai_compatible")
    monkeypatch.setenv("LLM_FALLBACK_BASE_URL", "")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="LLM_FALLBACK_BASE_URL"):
        get_fallback_provider()
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("LLM_FALLBACK_PROVIDER", "mock")
    get_settings.cache_clear()
    with pytest.raises(ValueError, match="mock"):
        get_fallback_provider()
    get_settings.cache_clear()
