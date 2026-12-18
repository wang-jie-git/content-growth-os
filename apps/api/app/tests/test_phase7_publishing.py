"""Phase 7 — Assets, publishing readiness, manual publish records, calendar."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.domains.ai_runtime.models import AgentTask
from app.main import app as shared_app
from app.storage import local as storage

SCRIPT = {
    "title": "通勤裤卡胯的版型原因",
    "hook": "量完这两个数",
    "outline": ["痛点", "原因"],
    "script_sections": [
        {"beat": "钩子", "seconds": 5, "voiceover": "量完这两个数", "visual": "手部特写", "on_screen_text": "臀腰差"},
        {"beat": "展开", "seconds": 25, "voiceover": "差 2cm 就差在这", "visual": "平铺对比", "on_screen_text": "2cm"},
    ],
    "voiceover": "量完这两个数，差 2cm 就差在这。",
    "on_screen_text": ["臀腰差"],
    "caption": "通勤裤卡胯？",
    "hashtags": ["通勤穿搭"],
    "cta": "私信量体",
    "notes": "",
    "target_duration_seconds": 30,
}


@pytest.fixture()
def ctx() -> dict:
    client = TestClient(shared_app)
    email = f"a{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    bid = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "远山如"}, headers=h).json()["id"]
    dna = {"positioning": "版型顾问店", "audience": "职场女性", "value_proposition": "先量体", "brand_voice": ["短句"]}
    p = client.post(
        f"/api/v1/workspaces/{ws}/brands/{bid}/profiles", json={"profile_json": {"dna": dna, "meta": {}}}, headers=h
    ).json()
    client.post(f"/api/v1/workspaces/{ws}/brands/{bid}/profiles/{p['id']}/approve", json={}, headers=h)
    pid = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": bid, "name": "通勤版型号", "objective": "leads", "primary_platform": "shipinhao"},
        headers=h,
    ).json()["id"]
    topic = client.post(
        f"/api/v1/workspaces/{ws}/projects/{pid}/topics", json={"title": "通勤裤卡胯", "premise": "臀腰差"}, headers=h
    ).json()
    client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/status", json={"status": "selected"}, headers=h)
    content = client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/content", json={}, headers=h).json()
    return {"client": client, "ws": ws, "h": h, "content": content, "pid": pid, "bid": bid}


def _to_review(c: dict) -> None:
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}"
    for step in ("ready", "in_production", "production_ready", "review"):
        r = c["client"].post(f"{base}/status", json={"status": step}, headers=c["h"])
        assert r.status_code == 200, (step, r.text)


def _approve_content(c: dict) -> None:
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}"
    c["client"].post(f"{base}/versions", json={"content_json": SCRIPT}, headers=c["h"])
    _to_review(c)
    review = c["client"].post(f"{base}/reviews", json={"decision": "approved"}, headers=c["h"])
    assert review.status_code == 201, review.text
    approved = c["client"].post(f"{base}/status", json={"status": "approved"}, headers=c["h"])
    assert approved.status_code == 200, approved.text

    # The deterministic publishing gate also requires platform-format copy.
    from app.db import session as session_module

    with session_module.SessionLocal() as db:
        db.add(
            AgentTask(
                workspace_id=uuid.UUID(c["ws"]),
                project_id=uuid.UUID(c["pid"]),
                subject_type="content",
                subject_id=uuid.UUID(c["content"]["id"]),
                task_type="platform_format",
                agent_key="platform_format_advisor",
                status="succeeded",
                input_json={"content_id": c["content"]["id"]},
                output_json={
                    "title": "发布标题",
                    "caption": "发布正文",
                    "cover_text": "封面文字",
                    "hashtags": [],
                    "platform_notes": [],
                    "guidance_stale": False,
                    "summary": "平台格式",
                },
            )
        )
        db.commit()


# ------------------------------------------------------------------ storage safety
def test_storage_rejects_path_escape(tmp_path) -> None:
    from app.core.errors import ValidationFailed

    with pytest.raises(ValidationFailed):
        storage.resolve("../../etc/passwd")
    with pytest.raises(ValidationFailed):
        storage.resolve("/etc/passwd")


def test_upload_rejects_unknown_mime(ctx) -> None:
    r = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/assets/upload-url",
        json={"filename": "evil.exe", "mime_type": "application/x-msdownload", "size_bytes": 10},
        headers=ctx["h"],
    )
    assert r.status_code == 422


def test_storage_key_is_server_generated(ctx) -> None:
    r = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/assets/upload-url",
        json={"filename": "../../../etc/passwd.png", "mime_type": "image/png", "size_bytes": 10},
        headers=ctx["h"],
    )
    assert r.status_code == 201, r.text
    asset = r.json()["asset"]
    assert ".." not in asset["filename"] or asset["filename"] == "../../../etc/passwd.png"
    # the storage key never carries the client's path
    assert "etc" not in r.json()["upload_url"]


# ------------------------------------------------------------------ assets
def test_asset_upload_roundtrip(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    created = (
        c["client"]
        .post(
            f"{base}/assets/upload-url",
            json={
                "filename": "cover.png",
                "mime_type": "image/png",
                "size_bytes": 4,
                "content_id": c["content"]["id"],
                "tags": ["cover", "封面"],
                "usage_rights_notes": "自有拍摄，可商用",
            },
            headers=c["h"],
        )
        .json()
    )
    asset_id = created["asset"]["id"]
    assert created["asset"]["tags"] == ["cover", "封面"]
    assert created["asset"]["usage_rights_notes"] == "自有拍摄，可商用"

    # complete before upload must fail: no fabricated success
    early = c["client"].post(f"{base}/assets/{asset_id}/complete", headers=c["h"])
    assert early.status_code == 409

    # the signed URL is server-generated and already absolute under /api/v1
    put = c["client"].put(created["upload_url"], content=b"\x89PNG")
    assert put.status_code == 200
    done = c["client"].post(f"{base}/assets/{asset_id}/complete", headers=c["h"])
    assert done.status_code == 200 and done.json()["size_bytes"] == 4

    listed = c["client"].get(f"{base}/assets?content_id={c['content']['id']}", headers=c["h"]).json()
    assert listed["total"] == 1
    deleted = c["client"].delete(f"{base}/assets/{asset_id}", headers=c["h"])
    assert deleted.status_code == 200
    assert c["client"].get(f"{base}/assets?content_id={c['content']['id']}", headers=c["h"]).json()["total"] == 0


def test_asset_link_is_scoped_to_workspace(ctx) -> None:
    c = ctx
    other = TestClient(shared_app)
    other_email = f"b{uuid.uuid4().hex[:10]}@example.com"
    token = other.post(
        "/api/v1/auth/register",
        json={"email": other_email, "password": "correct-horse-1", "display_name": "他人", "workspace_name": "别家"},
    ).json()["access_token"]
    other_ws = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    other_h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": other_ws}
    other_bid = other.post(f"/api/v1/workspaces/{other_ws}/brands", json={"name": "别家"}, headers=other_h).json()["id"]
    other_dna = {"positioning": "别家", "audience": "客户", "value_proposition": "别家", "brand_voice": ["短句"]}
    profile = other.post(
        f"/api/v1/workspaces/{other_ws}/brands/{other_bid}/profiles",
        json={"profile_json": {"dna": other_dna, "meta": {}}},
        headers=other_h,
    ).json()
    other.post(f"/api/v1/workspaces/{other_ws}/brands/{other_bid}/profiles/{profile['id']}/approve", json={}, headers=other_h)
    other_pid = other.post(
        f"/api/v1/workspaces/{other_ws}/projects",
        json={"brand_id": other_bid, "name": "别家项目", "objective": "leads", "primary_platform": "xiaohongshu"},
        headers=other_h,
    ).json()["id"]
    other_topic = other.post(
        f"/api/v1/workspaces/{other_ws}/projects/{other_pid}/topics",
        json={"title": "别家选题", "premise": "别家"},
        headers=other_h,
    ).json()
    other.post(f"/api/v1/workspaces/{other_ws}/topics/{other_topic['id']}/status", json={"status": "selected"}, headers=other_h)
    other_content = other.post(
        f"/api/v1/workspaces/{other_ws}/topics/{other_topic['id']}/content", json={}, headers=other_h
    ).json()

    base = f"/api/v1/workspaces/{c['ws']}"
    created = c["client"].post(
        f"{base}/assets/upload-url",
        json={"filename": "own.png", "mime_type": "image/png", "size_bytes": 4},
        headers=c["h"],
    )
    assert created.status_code == 201, created.text
    asset_id = created.json()["asset"]["id"]

    for payload in (
        {"content_id": other_content["id"]},
        {"project_id": other_pid},
        {"content_id": c["content"]["id"], "project_id": other_pid},
    ):
        r = c["client"].patch(f"{base}/assets/{asset_id}", json=payload, headers=c["h"])
        assert r.status_code in (404, 422), (payload, r.text)

    linked = c["client"].patch(
        f"{base}/assets/{asset_id}",
        json={"content_id": c["content"]["id"], "tags": ["裁切"]},
        headers=c["h"],
    )
    assert linked.status_code == 200, linked.text
    assert linked.json()["content_id"] == c["content"]["id"]
    assert linked.json()["project_id"] == c["pid"]
    assert linked.json()["tags"] == ["裁切"]

    unlinked = c["client"].patch(f"{base}/assets/{asset_id}", json={"content_id": None}, headers=c["h"])
    assert unlinked.status_code == 200, unlinked.text
    assert unlinked.json()["content_id"] is None
    assert unlinked.json()["project_id"] is None


def test_upload_signature_is_checked(ctx) -> None:
    r = ctx["client"].put("/api/v1/storage/upload?key=ws/x/a.png&expires=1&sig=bad", content=b"data")
    assert r.status_code == 422


# ------------------------------------------------------------------ readiness
def test_readiness_blocks_until_everything_is_real(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}"
    first = c["client"].get(f"{base}/readiness", headers=c["h"]).json()
    assert first["ready"] is False
    assert first["publishing_supported"] is False
    assert "自动发布" in first["note"]
    assert any("审核" in b for b in first["blockers"])

    _approve_content(c)
    after = c["client"].get(f"{base}/readiness", headers=c["h"]).json()
    # still blocked: no production plan, no media, no cover
    assert after["ready"] is False
    keys = {ch["key"] for ch in after["checks"]}
    assert {"script_fields", "approval", "production", "assets"} <= keys


def test_placeholder_in_script_blocks_publishing(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}"
    script = dict(SCRIPT)
    script["caption"] = "在⟦待补：门店地址⟧等你"
    c["client"].post(f"{base}/versions", json={"content_json": script}, headers=c["h"])
    _to_review(c)
    review = c["client"].post(f"{base}/reviews", json={"decision": "approved"}, headers=c["h"])
    assert review.status_code == 201, review.text
    approved = c["client"].post(f"{base}/status", json={"status": "approved"}, headers=c["h"])
    assert approved.status_code == 200, approved.text
    r = c["client"].get(f"{base}/readiness", headers=c["h"]).json()
    assert any("占位符" in b for b in r["blockers"])


# ------------------------------------------------------------------ publish record
def test_publish_record_requires_approval_and_evidence(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}"
    early = c["client"].post(
        f"{base}/publish-records",
        json={"platform": "shipinhao", "published_at": datetime.now(UTC).isoformat(), "post_url": "https://x"},
        headers=c["h"],
    )
    assert early.status_code == 409

    _approve_content(c)
    nothing = c["client"].post(
        f"{base}/publish-records",
        json={"platform": "shipinhao", "published_at": datetime.now(UTC).isoformat()},
        headers=c["h"],
    )
    assert nothing.status_code == 422

    url = "https://channels.weixin.qq.com/x/123"
    ok = c["client"].post(
        f"{base}/publish-records",
        json={"platform": "shipinhao", "published_at": datetime.now(UTC).isoformat(), "post_url": url, "account_name": "远山如"},
        headers=c["h"],
    )
    assert ok.status_code == 201, ok.text

    detail = c["client"].get(f"{base}", headers=c["h"]).json()
    assert detail["content"]["status"] == "published"
    assert detail["content"]["actual_published_at"] is not None


# ------------------------------------------------------------------ calendar
def test_calendar_shows_three_distinct_dates(ctx) -> None:
    c = ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    known = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)
    patched = c["client"].patch(
        f"{base}/contents/{c['content']['id']}/schedule",
        json={"planned_shoot_at": known.isoformat(), "planned_publish_at": (known + timedelta(days=2)).isoformat()},
        headers=c["h"],
    )
    assert patched.status_code == 200

    start, end = datetime(2026, 11, 30, tzinfo=UTC), datetime(2026, 12, 5, tzinfo=UTC)
    # datetimes go through params: a raw "+00:00" in a query string decodes to a space
    # and the endpoint rejects it with 422.
    listed = (
        c["client"]
        .get(
            f"{base}/calendar",
            params={"start": start.isoformat(), "end": end.isoformat()},
            headers=c["h"],
        )
        .json()
    )
    kinds = sorted(item["kind"] for item in listed["items"])
    assert kinds == ["publish", "shoot"]

    empty = (
        c["client"]
        .get(
            f"{base}/calendar",
            params={
                "start": datetime(2027, 1, 1, tzinfo=UTC).isoformat(),
                "end": datetime(2027, 1, 2, tzinfo=UTC).isoformat(),
            },
            headers=c["h"],
        )
        .json()
    )
    assert empty["total"] == 0


def test_calendar_isolation(ctx) -> None:
    other = TestClient(shared_app)
    email = f"z{uuid.uuid4().hex[:10]}@example.com"
    r = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    tok = r.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tok}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": ws2}
    start, end = datetime(2026, 1, 1, tzinfo=UTC), datetime(2027, 1, 1, tzinfo=UTC)
    assert (
        other.get(
            f"/api/v1/workspaces/{ws2}/calendar",
            params={"start": start.isoformat(), "end": end.isoformat()},
            headers=h2,
        ).json()["total"]
        == 0
    )
    assert other.get(f"/api/v1/workspaces/{ws2}/assets", headers=h2).json()["total"] == 0
