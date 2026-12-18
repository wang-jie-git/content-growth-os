"""The Workbench-to-Brand preview is read-only and honest about missing data."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.domains.connectors import runner as connector_runner
from app.domains.connectors.result import success
from app.domains.connectors.workbench import CONNECTOR
from app.domains.connectors.workbench_sources import build_brand_candidate_preview, preview_brand_sources
from app.main import create_app

STATE = {
    "product": [
        {
            "id": "p1",
            "name": "Linen Shirt",
            "category": "women apparel",
            "brand": "Aurora",
            "description": "Relaxed linen shirt for resort retail",
            "website": "https://aurora.example",
        },
        {
            "id": "p2",
            "name": "Bare Product",
            "category": "accessories",
            "brand": None,
            "description": "No invented brand",
        },
    ],
    "product_sku": [{"id": "sku1", "product_id": "p1", "sku": "A-01"}],
    "product_media": [{"id": "m1", "product_id": "p1", "url": "https://cdn.example/shot.jpg"}],
    "content_strategy": [
        {
            "id": "s1",
            "product_id": "p1",
            "brand_name": "Aurora",
            "market": "middle_east",
            "lang": "ar-SA",
            "audience_json": '["women 25-40","retail buyers"]',
            "message": "Linen that travels",
            "channels_json": '["instagram","tiktok"]',
            "status": "active",
        },
        {
            "id": "s2",
            "product_id": None,
            "brand_name": "No Product Strategy",
            "market": "latin_america",
            "lang": "es-ES",
            "status": "draft",
        },
    ],
    "content_piece": [{"id": "c1", "strategy_id": "s1", "channel": "instagram", "title": "Draft"}],
    "content_external_ref": [
        {
            "id": "r1",
            "local_type": "content_strategy",
            "local_id": "s1",
            "cgos_workspace_id": "ws-current",
            "cgos_brand_id": "b1",
            "cgos_project_id": "pr1",
            "synced_at": "2026-12-18T00:00:00Z",
        },
        {
            "id": "r2",
            "local_type": "content_strategy",
            "local_id": "s1",
            "cgos_workspace_id": "another-workspace",
        },
    ],
}

CONFIG = {"base_url": None, "api_key": "workbench-token"}


def _enabled() -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), settings={"connectors": {CONNECTOR: {"enabled": True}}})


def test_preview_maps_products_and_strategies_without_inventing_brand_fields() -> None:
    preview = build_brand_candidate_preview(
        STATE,
        workspace_id="ws-current",
        source_url="http://127.0.0.1:4319/api/mcp",
        fetched_at="2026-12-18T08:00:00Z",
    )
    by_brand = {c["brand"]: c for c in preview["candidates"]}
    assert set(by_brand) == {"Aurora", "Bare Product", "No Product Strategy"}
    aurora = by_brand["Aurora"]
    assert aurora["industry"] == "women apparel"
    assert aurora["description"] == "Relaxed linen shirt for resort retail"
    assert aurora["products"][0]["id"] == "p1"
    assert aurora["strategies"][0]["market"] == "middle_east"
    assert aurora["strategies"][0]["lang"] == "ar-SA"
    assert aurora["strategies"][0]["audience"] == ["women 25-40", "retail buyers"]
    assert aurora["strategies"][0]["channels"] == ["instagram", "tiktok"]
    assert aurora["strategies"][0]["existing_cgos_ref"]["local_id"] == "s1"
    # Only the current workspace's mapping is shown, and no product field is guessed.
    assert len(aurora["existing_cgos_refs"]) == 1
    assert by_brand["Bare Product"]["brand"] == "Bare Product"
    assert by_brand["Bare Product"]["source_ids"] == ["product:p2"]
    assert preview["requires_human_confirmation"] is True
    assert preview["summary"] == {"products": 2, "content_strategies": 2, "candidate_brands": 3}


def test_preview_does_not_copy_cost_or_media_payloads_into_candidates() -> None:
    state = {
        "product": [{"id": "p1", "name": "P", "brand": "B", "cost_cents": 123, "image": "secret"}],
        "product_media": [{"id": "m1", "product_id": "p1", "url": "https://x"}],
        "content_piece": [{"id": "c1", "body": "Draft text"}],
    }
    preview = build_brand_candidate_preview(state, workspace_id="ws", source_url=None, fetched_at=None)
    assert "cost_cents" not in preview["candidates"][0]
    assert "secret" not in str(preview)


def test_preview_blocks_disabled_connector_before_network() -> None:
    from app.domains.connectors.workbench import fetch_workbench

    calls = {"n": 0}

    def fake_post(url, body, headers):  # pragma: no cover - must not run
        calls["n"] += 1
        raise AssertionError("network adapter must not run")

    result = connector_runner.run(
        SimpleNamespace(id=uuid.uuid4(), settings={}),
        CONNECTOR,
        {"tool": "wb_state"},
        http_post=fake_post,
    )
    assert result.ok is False
    assert result.error_kind == "blocked"
    assert calls["n"] == 0
    # The adapter itself also refuses a mutation before touching the transport.
    rejected = fetch_workbench(
        {"tool": "dispatch_task"},
        http_post=fake_post,
        config={"base_url": None, "api_key": "workbench-token"},
    )
    assert rejected.ok is False and rejected.error_kind == "bad_request"
    assert calls["n"] == 0


def test_preview_success_and_unavailable_are_not_zero_data(monkeypatch) -> None:
    workspace = _enabled()
    def ok_call(*args, **kwargs):
        return success(CONNECTOR, data=STATE, source_url="http://127.0.0.1:4319/api/mcp", fetched_at=None)

    old = connector_runner.run
    try:
        connector_runner.run = ok_call
        out = preview_brand_sources(workspace, workspace_id="ws-current")
    finally:
        connector_runner.run = old
    assert out["ok"] is True
    assert out["summary"]["candidate_brands"] == 3
    assert out["source_portal_url"] == "http://127.0.0.1:4319/"

    def failed_call(*args, **kwargs):
        from app.domains.connectors.result import failure
        return failure(CONNECTOR, error_kind="unavailable", message="工作台未启动")

    try:
        connector_runner.run = failed_call
        out = preview_brand_sources(workspace, workspace_id="ws-current")
    finally:
        connector_runner.run = old
    assert out["ok"] is False
    assert out["error_kind"] == "unavailable"
    assert out["candidates"] == []


@pytest.fixture()
def ws_client(db):
    client = TestClient(create_app())
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"w{uuid.uuid4().hex[:10]}@example.com",
            "password": "correct-horse-1",
            "display_name": "主理人",
            "workspace_name": "外贸品牌",
        },
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.get("/api/v1/workspaces", headers=headers).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {**headers, "X-Workspace-Id": ws}}


def test_api_workbench_brand_sources_requires_enabled_connector(ws_client) -> None:
    c = ws_client
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/connectors/smart_trade_workbench/brand-sources",
        headers=c["h"],
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is False and body["error_kind"] == "blocked"


def test_api_preview_does_not_create_brand_and_reports_source(ws_client, monkeypatch) -> None:
    c = ws_client
    c["client"].put(
        f"/api/v1/workspaces/{c['ws']}/connectors/smart_trade_workbench",
        json={"enabled": True, "api_key": "seed"},
        headers=c["h"],
    )
    from app.api.v1.endpoints import connectors as connector_endpoint
    from app.domains.connectors import workbench_sources

    old = workbench_sources.preview_brand_sources
    try:
        workbench_sources.preview_brand_sources = lambda *args, **kwargs: {
            "ok": True,
            "connector": CONNECTOR,
            "source": "smart_trade_workbench",
            "read_only": True,
            "requires_human_confirmation": True,
            "candidates": [{"brand": "Aurora"}],
            "summary": {"candidate_brands": 1},
        }
        # The route endpoint imports the module, so patch its bound reference.
        connector_endpoint.preview_brand_sources = workbench_sources.preview_brand_sources
        r = c["client"].post(
            f"/api/v1/workspaces/{c['ws']}/connectors/smart_trade_workbench/brand-sources",
            headers=c["h"],
        )
    finally:
        workbench_sources.preview_brand_sources = old
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True and body["requires_human_confirmation"] is True
    brands = c["client"].get(f"/api/v1/workspaces/{c['ws']}/brands", headers=c["h"]).json()
    assert brands["total"] == 0, "preview must never create a brand"


def test_success_result_has_truthful_failure_shape() -> None:
    result = runner_failure(CONNECTOR)
    assert result.error_kind == "unavailable"


def runner_failure(connector: str):
    from app.domains.connectors.result import failure
    return failure(connector, error_kind="unavailable", message="x")
