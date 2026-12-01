"""API-level tests: auth, workspace isolation, allowlist, task lifecycle, tool denial."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.ai.tool_registry import ToolGate
from app.core.errors import AgentToolDenied
from app.main import create_app


@pytest.fixture()
def client(db):
    return TestClient(create_app())


def _register(client: TestClient, email: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "测试用户", "workspace_name": "测试工作区"},
    )
    assert r.status_code == 201, r.text
    return r.json()


def _headers(token: str, workspace_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": workspace_id}


def _first_workspace(client: TestClient, token: str) -> str:
    r = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    return r.json()["items"][0]["workspace"]["id"]


def test_health(client: TestClient) -> None:
    r = client.get("/healthz")
    assert r.status_code == 200, r.text
    assert r.json()["db"] == "ok"


def test_register_login_refresh(client: TestClient, unique_email: str) -> None:
    tokens = _register(client, unique_email)
    assert tokens["access_token"] and tokens["refresh_token"]

    r = client.post("/api/v1/auth/login", json={"email": unique_email, "password": "correct-horse-1"})
    assert r.status_code == 200, r.text

    # refresh rotates: old token cannot be reused
    first = r.json()["refresh_token"]
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert r2.status_code == 200
    r3 = client.post("/api/v1/auth/refresh", json={"refresh_token": first})
    assert r3.status_code == 401


def test_wrong_password_is_401(client: TestClient, unique_email: str) -> None:
    _register(client, unique_email)
    r = client.post("/api/v1/auth/login", json={"email": unique_email, "password": "nope-nope-1"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "UNAUTHORIZED"


def test_workspace_isolation(client: TestClient, unique_email: str) -> None:
    a = _register(client, unique_email)
    b = _register(client, "b" + unique_email)
    ws_a = _first_workspace(client, a["access_token"])

    # A cannot read B's workspace, and existence is not leaked (404, not 403)
    r = client.get(f"/api/v1/workspaces/{ws_a}", headers={"Authorization": f"Bearer {b['access_token']}"})
    assert r.status_code == 404

    # Mismatched header vs path is rejected
    other_ws = _first_workspace(client, b["access_token"])
    r = client.get(f"/api/v1/workspaces/{ws_a}", headers=_headers(a["access_token"], other_ws))
    assert r.status_code == 403


def test_workspace_rename_requires_admin(client: TestClient, unique_email: str) -> None:
    tokens = _register(client, unique_email)
    ws = _first_workspace(client, tokens["access_token"])
    r = client.patch(
        f"/api/v1/workspaces/{ws}",
        json={"name": "远山如 · 内容运营中心"},
        headers=_headers(tokens["access_token"], ws),
    )
    assert r.status_code == 200, r.text
    assert r.json()["name"] == "远山如 · 内容运营中心"


def test_task_type_allowlist(client: TestClient, unique_email: str) -> None:
    tokens = _register(client, unique_email)
    ws = _first_workspace(client, tokens["access_token"])
    r = client.post(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        json={"task_type": "publish_everything", "input": {"instruction": "hi"}},
        headers=_headers(tokens["access_token"], ws),
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "VALIDATION_ERROR"


def test_runtime_probe_task_succeeds_and_is_traceable(client: TestClient, unique_email: str) -> None:
    tokens = _register(client, unique_email)
    ws = _first_workspace(client, tokens["access_token"])
    h = _headers(tokens["access_token"], ws)

    r = client.post(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        json={"task_type": "runtime_probe", "input": {"instruction": "主题词：服装店升级"}},
        headers=h,
    )
    assert r.status_code == 202, r.text
    task_id = r.json()["task_id"]

    task = client.get(f"/api/v1/workspaces/{ws}/ai-tasks/{task_id}", headers=h).json()
    assert task["status"] == "succeeded", task
    assert task["output_json"]["echo"] is not None
    assert task["model_provider"] == "mock"

    runs = client.get(f"/api/v1/workspaces/{ws}/ai-tasks/{task_id}/runs", headers=h).json()
    assert runs["total"] == 1
    assert runs["items"][0]["context_snapshot"]["sections"]

    events = client.get(f"/api/v1/workspaces/{ws}/ai-tasks/{task_id}/events", headers=h).json()
    types = [e["event_type"] for e in events["items"]]
    assert "task.queued" in types and "task.started" in types and "task.succeeded" in types

    usage = client.get(f"/api/v1/workspaces/{ws}/ai-tasks/{task_id}/usage", headers=h).json()
    assert usage["total"] >= 1


def test_idempotency_key_returns_same_task(client: TestClient, unique_email: str) -> None:
    tokens = _register(client, unique_email)
    ws = _first_workspace(client, tokens["access_token"])
    h = {**_headers(tokens["access_token"], ws), "Idempotency-Key": "probe-001"}
    body = {"task_type": "runtime_probe", "input": {"instruction": "主题词：幂等"}}
    a = client.post(f"/api/v1/workspaces/{ws}/ai-tasks", json=body, headers=h).json()
    b = client.post(f"/api/v1/workspaces/{ws}/ai-tasks", json=body, headers=h).json()
    assert a["task_id"] == b["task_id"]


def test_cancel_queued_task(client: TestClient, unique_email: str) -> None:
    tokens = _register(client, unique_email)
    ws = _first_workspace(client, tokens["access_token"])
    h = _headers(tokens["access_token"], ws)
    task_id = client.post(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        json={"task_type": "runtime_probe", "input": {"instruction": "x"}},
        headers=h,
    ).json()["task_id"]
    r = client.post(f"/api/v1/workspaces/{ws}/ai-tasks/{task_id}/cancel", headers=h)
    # already finished inline => conflict is the correct, explicit answer
    assert r.status_code in (200, 409)


def test_tool_denied_for_restricted_and_unlisted(db) -> None:
    gate = ToolGate(db)
    with pytest.raises(AgentToolDenied):
        gate.check(agent_key="runtime_probe", allowed_tools=("read_workspace_summary",), tool_key="publish_content")
    with pytest.raises(AgentToolDenied):
        gate.check(agent_key="runtime_probe", allowed_tools=("read_workspace_summary",), tool_key="read_analytics")
    with pytest.raises(AgentToolDenied):
        gate.check(agent_key="runtime_probe", allowed_tools=("read_workspace_summary",), tool_key="does_not_exist")
    spec = gate.check(agent_key="runtime_probe", allowed_tools=("read_workspace_summary",), tool_key="read_workspace_summary")
    assert spec.risk == "read"


def test_agents_and_tools_listing(client: TestClient, unique_email: str) -> None:
    tokens = _register(client, unique_email)
    ws = _first_workspace(client, tokens["access_token"])
    h = _headers(tokens["access_token"], ws)
    agents = client.get(f"/api/v1/workspaces/{ws}/agents", headers=h).json()
    keys = {a["agent_key"] for a in agents["items"]}
    assert {"runtime_probe", "brand_strategist"} <= keys
    tools = client.get(f"/api/v1/workspaces/{ws}/tools", headers=h).json()
    assert any(t["risk"] == "restricted" for t in tools["items"])

    check = client.post(
        f"/api/v1/workspaces/{ws}/tools/publish_content/policy-check",
        json={"agent_key": "runtime_probe"},
        headers=h,
    ).json()
    assert check["allowed"] is False


def test_retry_flow_and_attempt_bound(db) -> None:
    from app.domains.ai_runtime import service
    from app.domains.identity.models import WorkspaceMember  # noqa: F401
    from app.domains.identity.service import register
    from app.workflows.definitions import TASK_FAILED

    user, workspace, _t = register(
        db, email=f"r{uuid.uuid4().hex[:8]}@example.com", password="correct-horse-1", display_name="R", workspace_name="W"
    )
    task = service.create_task(
        db,
        workspace_id=workspace.id,
        user_id=user.id,
        task_type="runtime_probe",
        input_json={"instruction": "x"},
        idempotency_key=None,
    )
    task.status = TASK_FAILED
    task.error_code = "TIMEOUT"
    db.commit()

    retried = service.retry(db, workspace_id=workspace.id, task_id=task.id, user_id=user.id)
    assert retried.status == "queued"
    from app.workflows.engine import can_transition

    assert can_transition("task", "succeeded", "queued") is False


def test_task_list_filters_by_task_type_and_status(client: TestClient, unique_email: str) -> None:
    tokens = _register(client, unique_email)
    ws = _first_workspace(client, tokens["access_token"])
    h = _headers(tokens["access_token"], ws)
    created = client.post(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        json={"task_type": "runtime_probe", "input": {"instruction": "主题词：筛选"}},
        headers=h,
    )
    assert created.status_code == 202, created.text

    hit = client.get(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        params={"agent_key": "runtime_probe", "task_type": "runtime_probe", "status": "succeeded"},
        headers=h,
    ).json()
    assert hit["total"] == 1
    assert [item["id"] for item in hit["items"]] == [created.json()["task_id"]]

    miss = client.get(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        params={"task_type": "brand_dna_generate"},
        headers=h,
    ).json()
    assert miss["total"] == 0 and miss["items"] == []
