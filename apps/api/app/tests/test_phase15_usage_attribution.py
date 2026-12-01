"""V1.1 — usage and cost attribution uses real call evidence and never fabricates $0."""

from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.orchestration.runner import TaskRunner
from app.ai.providers.mock import MockProvider
from app.core.config import get_settings
from app.domains.ai_runtime.models import AgentTask, AgentUsageRecord
from app.domains.ai_runtime.usage import cost_for, load_prices
from app.domains.identity.models import Workspace, WorkspaceMember
from app.main import app as shared_app


def _signup() -> dict:
    client = TestClient(shared_app)
    email = f"u{uuid.uuid4().hex[:10]}@example.com"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "管理员", "workspace_name": "用量工作区"},
    )
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


def test_price_table_is_opt_in_and_exact_model_only(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PRICING_JSON", '{"priced-model":{"input_per_million":2,"output_per_million":6}}')
    get_settings.cache_clear()
    prices = load_prices()
    class Row:
        model = "priced-model"
        prompt_tokens = 1_000_000
        completion_tokens = 500_000
    input_cost, output_cost = cost_for(Row(), prices)
    assert input_cost == Decimal("2")
    assert output_cost == Decimal("3")
    class Unknown:
        model = "unlisted-model"
        prompt_tokens = 100
        completion_tokens = 100
    assert cost_for(Unknown(), prices) == (None, None)
    get_settings.cache_clear()


def test_empty_price_table_means_unpriced(monkeypatch) -> None:
    monkeypatch.setenv("LLM_PRICING_JSON", "")
    get_settings.cache_clear()
    assert load_prices() == {}
    get_settings.cache_clear()


def test_usage_summary_aggregates_real_rows_and_labels_unpriced(db) -> None:
    ctx = _signup()
    workspace_id = uuid.UUID(ctx["ws"])
    task = AgentTask(workspace_id=workspace_id, task_type="brand_dna_generate", agent_key="brand_strategist", status="succeeded")
    db.add(task)
    db.flush()
    db.add_all(
        [
            AgentUsageRecord(
                workspace_id=workspace_id,
                task_id=task.id,
                provider="mock",
                model="priced-model",
                prompt_tokens=1000,
                completion_tokens=500,
                latency_ms=200,
                agent_key="brand_strategist",
                model_tier="default",
                input_cost_usd=Decimal("0.002"),
                output_cost_usd=Decimal("0.003"),
            ),
            AgentUsageRecord(
                workspace_id=workspace_id,
                task_id=task.id,
                provider="mock",
                model="unknown-model",
                prompt_tokens=200,
                completion_tokens=100,
                latency_ms=100,
                agent_key="content_auditor",
                model_tier="fast",
            ),
        ]
    )
    db.commit()
    resp = ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/ai-usage?days=30&group_by=model", headers=ctx["h"])
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"]["calls"] == 2
    assert body["total"]["total_tokens"] == 1800
    assert body["priced_calls"] == 1
    assert body["cost_complete"] is False  # one call has no configured price; do not claim complete cost
    assert body["total"]["cost_usd"] == 0.005
    by_model = {b["key"]: b for b in body["buckets"]}
    assert by_model["unknown-model"]["unpriced_calls"] == 1
    assert by_model["unknown-model"]["cost_usd"] == 0
    by_agent = ctx["client"].get(
        f"/api/v1/workspaces/{ctx['ws']}/ai-usage?days=30&group_by=agent", headers=ctx["h"]
    ).json()
    assert {b["key"] for b in by_agent["buckets"]} == {"brand_strategist", "content_auditor"}


def test_zero_usage_does_not_report_complete_zero_cost(db) -> None:
    ctx = _signup()
    body = ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/ai-usage", headers=ctx["h"]).json()
    assert body["total"]["calls"] == 0
    assert body["cost_complete"] is False


def test_usage_is_workspace_scoped(db) -> None:
    a = _signup()
    b = _signup()
    workspace_id = uuid.UUID(a["ws"])
    task = AgentTask(workspace_id=workspace_id, task_type="brand_dna_generate", agent_key="brand_strategist", status="succeeded")
    db.add(task)
    db.flush()
    db.add(
        AgentUsageRecord(
            workspace_id=workspace_id,
            task_id=task.id,
            provider="mock",
            model="a-model",
            prompt_tokens=10,
            completion_tokens=10,
        )
    )
    db.commit()
    own = a["client"].get(f"/api/v1/workspaces/{a['ws']}/ai-usage", headers=a["h"]).json()
    other = b["client"].get(f"/api/v1/workspaces/{b['ws']}/ai-usage", headers=b["h"]).json()
    assert own["total"]["calls"] == 1
    assert other["total"]["calls"] == 0
    assert b["client"].get(f"/api/v1/workspaces/{a['ws']}/ai-usage", headers=b["h"]).status_code in (403, 404)


def test_usage_endpoint_rejects_bad_grouping(db) -> None:
    ctx = _signup()
    assert ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/ai-usage?group_by=task", headers=ctx["h"]).status_code == 422
    assert ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/ai-usage?days=0", headers=ctx["h"]).status_code == 422


def test_runner_records_route_tier_and_agent_key(db, monkeypatch) -> None:
    ctx = _signup()
    workspace = db.get(Workspace, uuid.UUID(ctx["ws"]))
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
        input_json={"instruction": "usage probe", "model_tier": "fast"},
        created_by=owner,
    )
    db.add(task)
    db.commit()
    TaskRunner(db, provider=provider).execute(task.id)
    usage = db.scalar(select(AgentUsageRecord).where(AgentUsageRecord.task_id == task.id))
    assert usage is not None
    assert usage.agent_key == "brand_strategist"
    assert usage.model_tier == "fast"
    assert usage.input_cost_usd is None  # test has no price table: unpriced, not zero
