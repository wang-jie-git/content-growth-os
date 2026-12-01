"""ADR-0023: auth and AI task creation are limited by a shared Redis window."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.core import rate_limit
from app.core.config import get_settings
from app.main import app as shared_app


class FakeRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def incr(self, key: str) -> int:
        self.counts[key] = self.counts.get(key, 0) + 1
        return self.counts[key]

    def expire(self, _key: str, _seconds: int) -> bool:
        return True


class BrokenRedis:
    def incr(self, _key: str) -> int:
        raise RedisConnectionError("redis is down")


def _install_limiter(monkeypatch: pytest.MonkeyPatch, client: Any) -> None:
    limiter = rate_limit.RedisRateLimiter(url="redis://unused", client=client)
    monkeypatch.setattr(rate_limit, "_limiter", limiter)


def _register(client: TestClient) -> tuple[str, dict[str, str]]:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": f"rl{uuid.uuid4().hex[:10]}@example.com", "password": "correct-horse-1", "workspace_name": "限流测试"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return ws, {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}


def test_auth_limit_returns_429_with_retry_after(monkeypatch: pytest.MonkeyPatch, db) -> None:
    fake = FakeRedis()
    _install_limiter(monkeypatch, fake)
    monkeypatch.setattr(get_settings(), "rate_limit_auth_per_minute", 2)
    client = TestClient(shared_app)
    body = {"email": "nobody@example.com", "password": "wrong-password-1"}
    assert client.post("/api/v1/auth/login", json=body).status_code in (401, 429)
    second = client.post("/api/v1/auth/login", json=body)
    assert second.status_code == 401
    third = client.post("/api/v1/auth/login", json=body)
    assert third.status_code == 429
    error = third.json()["error"]
    assert error["code"] == "RATE_LIMITED"
    assert error["details"]["retry_after_seconds"] >= 1
    assert third.headers["Retry-After"] == str(error["details"]["retry_after_seconds"])
    assert third.headers["X-Request-Id"]


def test_ai_task_limit_is_scoped_to_workspace_and_user(monkeypatch: pytest.MonkeyPatch, db) -> None:
    fake = FakeRedis()
    _install_limiter(monkeypatch, fake)
    monkeypatch.setattr(get_settings(), "rate_limit_ai_per_minute", 1)
    client = TestClient(shared_app)
    _ws, headers = _register(client)
    body = {"task_type": "runtime_probe", "input": {}}
    ws = headers["X-Workspace-Id"]
    first = client.post(f"/api/v1/workspaces/{ws}/ai-tasks", json=body, headers=headers)
    assert first.status_code == 202, first.text
    second = client.post(f"/api/v1/workspaces/{ws}/ai-tasks", json=body, headers=headers)
    assert second.status_code == 429, second.text
    assert second.json()["error"]["details"]["scope"] == "ai"
    # A different account/workspace has its own budget.
    _other_ws, other_headers = _register(client)
    third = client.post(f"/api/v1/workspaces/{other_headers['X-Workspace-Id']}/ai-tasks", json=body, headers=other_headers)
    assert third.status_code == 202, third.text


def test_redis_outage_fails_closed(monkeypatch: pytest.MonkeyPatch, db) -> None:
    _install_limiter(monkeypatch, BrokenRedis())
    monkeypatch.setattr(get_settings(), "rate_limit_auth_per_minute", 2)
    client = TestClient(shared_app)
    r = client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "wrong-password-1"})
    assert r.status_code == 503
    assert r.json()["detail"]["error"]["code"] == "RATE_LIMITER_UNAVAILABLE"


def test_zero_limit_disables_enforcement_for_local_experiments(monkeypatch: pytest.MonkeyPatch, db) -> None:
    fake = FakeRedis()
    _install_limiter(monkeypatch, fake)
    monkeypatch.setattr(get_settings(), "rate_limit_auth_per_minute", 0)
    client = TestClient(shared_app)
    body = {"email": "nobody@example.com", "password": "wrong-password-1"}
    for _ in range(3):
        assert client.post("/api/v1/auth/login", json=body).status_code == 401
    assert fake.counts == {}
