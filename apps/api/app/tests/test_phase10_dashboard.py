"""Dashboard summary (blueprint §6.1): real saved rows, workspace-scoped, no invented data."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app as shared_app

SCRIPT = {
    "title": "通勤裤卡胯",
    "hook": "量完这两个数",
    "outline": ["痛点", "原因"],
    "script_sections": [
        {"beat": "钩子", "seconds": 5, "voiceover": "量完这两个数", "visual": "手部特写"},
        {"beat": "展开", "seconds": 25, "voiceover": "差 2cm", "visual": "平铺对比"},
    ],
    "voiceover": "量完这两个数，差 2cm 就差在这。",
    "on_screen_text": ["臀腰差"],
    "caption": "通勤裤卡胯？",
    "hashtags": ["通勤穿搭"],
    "cta": "私信量体",
    "notes": "",
    "target_duration_seconds": 30,
}


def _client() -> tuple[TestClient, str, dict, str, str]:
    client = TestClient(shared_app)
    email = f"d{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": "correct-horse-1", "workspace_name": "远山如"})
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    bid = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "远山如"}, headers=h).json()["id"]
    pid = client.post(
        f"/api/v1/workspaces/{ws}/projects", json={"brand_id": bid, "name": "抖音试点", "objective": "leads"}, headers=h
    ).json()["id"]
    return client, ws, h, bid, pid


def _content(client: TestClient, ws: str, h: dict, pid: str, title: str) -> dict:
    topic = client.post(
        f"/api/v1/workspaces/{ws}/projects/{pid}/topics", json={"title": title, "premise": "测试"}, headers=h
    ).json()
    client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/status", json={"status": "selected"}, headers=h)
    return client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/content", json={}, headers=h).json()


def test_empty_dashboard_is_explicit_and_scoped() -> None:
    # Register only: the helper's project would make this an "active project", not an empty workspace.
    client = TestClient(shared_app)
    email = f"d{uuid.uuid4().hex[:10]}@example.com"
    token = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "correct-horse-1", "workspace_name": "空工作区"}
    ).json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    r = client.get(f"/api/v1/workspaces/{ws}/dashboard", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["active_projects"] == []
    assert body["post_review"] == {"published": 0, "analyzed": 0}
    assert body["next_actions"] == []
    assert body["recent_contents"] == []
    assert body["insight"] is None
    assert body["week"]["published"] == 0
    assert body["pipeline"]["draft"] == 0


def test_dashboard_pipeline_review_and_recent_metrics() -> None:
    client, ws, h, _, pid = _client()
    c = _content(client, ws, h, pid, "通勤裤")
    base = f"/api/v1/workspaces/{ws}/contents/{c['id']}"
    client.post(f"{base}/versions", json={"content_json": SCRIPT}, headers=h)
    for step in ("ready", "in_production", "production_ready"):
        assert client.post(f"{base}/status", json={"status": step}, headers=h).status_code == 200
    client.post(f"{base}/status", json={"status": "review"}, headers=h)

    body = client.get(f"/api/v1/workspaces/{ws}/dashboard", headers=h).json()
    assert len(body["active_projects"]) == 1
    assert body["pipeline"]["review"] == 1
    assert body["pipeline"]["production_ready"] == 0
    kinds = [a["kind"] for a in body["next_actions"]]
    assert "needs_review" in kinds
    assert body["recent_contents"][0]["id"] == c["id"]
    assert body["recent_contents"][0]["latest_metric_views"] is None


def test_dashboard_counts_only_post_level_metrics_for_recent_content() -> None:
    client, ws, h, _, pid = _client()
    c = _content(client, ws, h, pid, "通勤裤")
    base = f"/api/v1/workspaces/{ws}/contents/{c['id']}"
    client.post(f"{base}/versions", json={"content_json": SCRIPT}, headers=h)
    for step in ("ready", "in_production", "production_ready", "review"):
        assert client.post(f"{base}/status", json={"status": step}, headers=h).status_code == 200
    assert client.post(f"{base}/reviews", json={"decision": "approved"}, headers=h).status_code == 201
    assert client.post(f"{base}/status", json={"status": "approved"}, headers=h).status_code == 200
    rec = client.post(
        f"{base}/publish-records",
        json={"platform": "douyin", "published_at": datetime.now(UTC).isoformat(), "post_url": "https://example.com/p"},
        headers=h,
    ).json()
    # account-level export is not attributed to a post
    client.post(
        f"/api/v1/workspaces/{ws}/metrics/commit",
        json={"project_id": pid, "platform": "douyin", "rows": [{"metric_date": "2026-11-29", "values": {"views": 9999}}]},
        headers=h,
    )
    body = client.get(f"/api/v1/workspaces/{ws}/dashboard", headers=h).json()
    item = next(x for x in body["recent_contents"] if x["id"] == c["id"])
    assert item["latest_metric_views"] is None
    assert body["week"]["published"] == 1
    # Having a publishing record must remove the post from the pre-publish pipeline.
    assert sum(body["pipeline"].values()) == 0
    assert body["post_review"]["published"] == 1

    client.post(
        f"/api/v1/workspaces/{ws}/metrics/manual",
        json={
            "publishing_record_id": rec["id"],
            "platform": "douyin",
            "metric_date": "2026-11-29",
            "views": 120,
        },
        headers=h,
    )
    body = client.get(f"/api/v1/workspaces/{ws}/dashboard", headers=h).json()
    item = next(x for x in body["recent_contents"] if x["id"] == c["id"])
    assert item["latest_metric_views"] == 120


def test_dashboard_overdue_uses_real_planned_publish_time() -> None:
    client, ws, h, _, pid = _client()
    c = _content(client, ws, h, pid, "过期内容")
    past = datetime.now(UTC) - timedelta(days=2)
    r = client.patch(
        f"/api/v1/workspaces/{ws}/contents/{c['id']}/schedule",
        json={"planned_publish_at": past.isoformat()},
        headers=h,
    )
    assert r.status_code == 200, r.text
    body = client.get(f"/api/v1/workspaces/{ws}/dashboard", headers=h).json()
    assert any(a["kind"] == "overdue_publish" and a["content_id"] == c["id"] for a in body["next_actions"])


def test_dashboard_isolates_other_workspaces() -> None:
    client, ws, h, _, pid = _client()
    _content(client, ws, h, pid, "我们的内容")
    other, ws2, h2, _, _ = _client()
    body = other.get(f"/api/v1/workspaces/{ws2}/dashboard", headers=h2).json()
    assert body["recent_contents"] == []
    assert body["pipeline"]["draft"] == 0
