"""API-level pagination regressions (blueprint §9).

The unit test only checks the helper; these tests use the real endpoints so a
missing `limit`/`offset` on any list can't silently come back as "all rows".
"""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app as shared_app


@pytest.fixture()
def client(db):
    return TestClient(shared_app)


def _signup(client: TestClient) -> dict:
    email = f"pg{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "分页测试"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


def _brand(c: dict, name: str) -> str:
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/brands",
        json={"name": name, "industry": "服装零售"},
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _project(c: dict, brand_id: str, name: str) -> str:
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/projects",
        json={"brand_id": brand_id, "name": name, "objective": "sales", "primary_platform": "shipinhao"},
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def test_projects_list_applies_limit_offset_and_returns_true_total() -> None:
    c = _signup(TestClient(shared_app))
    brand_id = _brand(c, "远山如")
    for i in range(3):
        _project(c, brand_id, f"项目 {i}")
    base = f"/api/v1/workspaces/{c['ws']}/projects"

    first = c["client"].get(f"{base}?limit=2&offset=0", headers=c["h"])
    assert first.status_code == 200, first.text
    body = first.json()
    assert len(body["items"]) == 2
    assert body["total"] == 3, "total 必须是筛选后的真实条数，而不是本页条数"
    assert body["next_cursor"] == "2"

    last = c["client"].get(f"{base}?limit=2&offset=2", headers=c["h"])
    assert last.status_code == 200, last.text
    body = last.json()
    assert len(body["items"]) == 1
    assert body["total"] == 3
    assert body["next_cursor"] is None

    # A brand filter is applied to both the page and the count.
    other = _brand(c, "另一个品牌")
    _project(c, other, "别的品牌项目")
    filtered = c["client"].get(f"{base}?brand_id={brand_id}&limit=2&offset=0", headers=c["h"]).json()
    assert filtered["total"] == 3
    assert len(filtered["items"]) == 2


def test_project_strategies_and_pillars_are_paginated() -> None:
    """Nested lists under a project must follow the same contract as top-level lists."""
    c = _signup(TestClient(shared_app))
    brand_id = _brand(c, "嵌套分页品牌")
    project_id = _project(c, brand_id, "嵌套分页项目")
    base = f"/api/v1/workspaces/{c['ws']}/projects/{project_id}"
    for i in range(3):
        r = c["client"].post(f"{base}/strategies", json={"strategy_json": {"message": str(i)}}, headers=c["h"])
        assert r.status_code == 201, r.text
        r = c["client"].post(f"{base}/pillars", json={"key": f"pillar-{i}", "name": f"支柱 {i}", "priority": i}, headers=c["h"])
        assert r.status_code == 201, r.text

    strategies = c["client"].get(f"{base}/strategies?limit=2&offset=0", headers=c["h"]).json()
    assert len(strategies["items"]) == 2
    assert strategies["total"] == 3
    assert strategies["next_cursor"] == "2"

    pillars = c["client"].get(f"{base}/pillars?limit=2&offset=2", headers=c["h"]).json()
    assert len(pillars["items"]) == 1
    assert pillars["total"] == 3
    assert pillars["next_cursor"] is None


def test_insights_and_metrics_are_paginated() -> None:
    """Two filtered lists that used to return every row."""
    c = _signup(TestClient(shared_app))
    brand_id = _brand(c, "分析分页品牌")
    project_id = _project(c, brand_id, "分析分页项目")
    base = f"/api/v1/workspaces/{c['ws']}"
    for i in range(3):
        r = c["client"].post(
            f"{base}/insights",
            json={"project_id": project_id, "title": f"洞察 {i}", "insight_type": "growth_review"},
            headers=c["h"],
        )
        assert r.status_code == 201, r.text

    insight_rows = c["client"].get(f"{base}/insights?project_id={project_id}&limit=2&offset=0", headers=c["h"]).json()
    assert len(insight_rows["items"]) == 2
    assert insight_rows["total"] == 3
    assert insight_rows["next_cursor"] == "2"
    # Human-entered insights never bypass the review gate.
    assert {i["status"] for i in insight_rows["items"]} == {"new"}

    r = c["client"].post(
        f"{base}/metrics/commit",
        json={
            "project_id": project_id,
            "platform": "shipinhao",
            "rows": [
                {"metric_date": "2026-11-01", "values": {"views": 1}},
                {"metric_date": "2026-11-02", "values": {"views": 2}},
                {"metric_date": "2026-11-03", "values": {"views": 3}},
            ],
        },
        headers=c["h"],
    )
    assert r.status_code == 200, r.text

    metrics = c["client"].get(f"{base}/metrics?project_id={project_id}&limit=2&offset=0", headers=c["h"]).json()
    assert len(metrics["items"]) == 2
    assert metrics["total"] == 3
    assert metrics["next_cursor"] == "2"

    # Analytics still aggregates the whole filtered set, not only the first page.
    overview = c["client"].get(f"{base}/analytics/overview?project_id={project_id}", headers=c["h"]).json()
    assert overview["totals"]["views"] == 6


@pytest.mark.parametrize(
    "query",
    ["limit=101", "limit=0", "offset=-1"],
)
def test_pagination_bounds_are_rejected(query: str) -> None:
    c = _signup(TestClient(shared_app))
    r = c["client"].get(f"/api/v1/workspaces/{c['ws']}/contents?{query}", headers=c["h"])
    assert r.status_code == 422, r.text


def test_ai_tasks_accepts_offset() -> None:
    c = _signup(TestClient(shared_app))
    h = {**c["h"], "Idempotency-Key": str(uuid.uuid4())}
    body = {"agent_key": "runtime_probe", "task_type": "runtime_probe", "input": {}}
    for _ in range(2):
        r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/ai-tasks", json=body, headers=h)
        assert r.status_code in (200, 201, 202), r.text
        h["Idempotency-Key"] = str(uuid.uuid4())

    page = c["client"].get(f"/api/v1/workspaces/{c['ws']}/ai-tasks?limit=1&offset=1", headers=c["h"])
    assert page.status_code == 200, page.text
    assert len(page.json()["items"]) == 1
    assert page.json()["total"] == 2

    assert page.json()["next_cursor"] is None
    second = c["client"].get(f"/api/v1/workspaces/{c['ws']}/ai-tasks?limit=1&offset=0", headers=c["h"]).json()
    assert second["next_cursor"] == "1", "ai-tasks must advertise the next offset like every other list"
