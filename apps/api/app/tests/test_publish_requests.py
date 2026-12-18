"""Publish requests — propose → approve → one door out that never lies.

The point of this file is not coverage. It is to pin the three things that make the
path safe: status is server-owned, approval re-checks readiness, and a platform with
no connector reports *blocked / not sent* instead of a success nobody can verify.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.domains.ai_runtime.models import AgentTask
from app.domains.publishing.models import PublishRequest
from app.main import app as shared_app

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

PLAN = {
    "shoot_mode": "单人固定机位",
    "estimated_duration": 30,
    "locations": ["店内试衣区"],
    "props": ["软尺", "两条对比裤"],
    "shot_list": [
        {"shot_no": 1, "visual": "手部量臀腰差特写", "duration": 5, "note": ""},
        {"shot_no": 2, "visual": "两条裤子平铺对比", "duration": 25, "note": ""},
    ],
    "b_roll": [],
    "edit_notes": "",
    "subtitle_notes": "",
}


# ------------------------------------------------------------------ setup helpers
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


def _make_ready(c: dict) -> None:
    """Drive one content item all the way to a passing readiness check.

    Readiness is not faked here: script, approval, shoot plan and media all have to
    exist for real, exactly as an operator would make them exist.
    """
    client, h = c["client"], c["h"]
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}"

    client.post(f"{base}/versions", json={"content_json": SCRIPT}, headers=h)
    for step in ("ready", "in_production", "production_ready", "review"):
        r = client.post(f"{base}/status", json={"status": step}, headers=h)
        assert r.status_code == 200, (step, r.text)
    assert client.post(f"{base}/reviews", json={"decision": "approved"}, headers=h).status_code == 201
    assert client.post(f"{base}/status", json={"status": "approved"}, headers=h).status_code == 200

    assert client.put(f"{base}/production-plan", json=PLAN, headers=h).status_code == 200
    done = client.post(f"{base}/production-plan/status", json={"status": "completed"}, headers=h)
    assert done.status_code == 200, done.text

    created = client.post(
        f"/api/v1/workspaces/{c['ws']}/assets/upload-url",
        json={
            "filename": "cover.png",
            "mime_type": "image/png",
            "size_bytes": 4,
            "content_id": c["content"]["id"],
            "tags": ["cover"],
        },
        headers=h,
    ).json()
    client.put(created["upload_url"], content=b"\x89PNG")
    assert client.post(f"/api/v1/workspaces/{c['ws']}/assets/{created['asset']['id']}/complete", headers=h).status_code == 200


PLATFORM_COPY = {
    "title": "Instagram 发布标题",
    "caption": "这是按 Instagram 平台生成的发布正文。",
    "cover_text": "封面文字",
    "hashtags": ["foreigntrade", "b2b"],
    "platform_notes": ["规则以平台后台为准"],
    "guidance_stale": True,
    "summary": "Instagram 平台格式建议",
}


def _add_platform_copy(c: dict, db, **overrides) -> AgentTask:
    """A succeeded, human-approved platform-format task — not a script version."""
    output = {**PLATFORM_COPY, **overrides}
    task = AgentTask(
        workspace_id=uuid.UUID(c["ws"]),
        project_id=uuid.UUID(c["pid"]),
        subject_type="content",
        subject_id=uuid.UUID(c["content"]["id"]),
        task_type="platform_format",
        agent_key="platform_format_advisor",
        status="succeeded",
        input_json={"content_id": c["content"]["id"]},
        output_json=output,
    )
    db.add(task)
    db.commit()
    return task


def _propose(c: dict, **payload) -> object:
    return c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}/publish-requests",
        json=payload or {},
        headers=c["h"],
    )


def _ready_request(c: dict) -> dict:
    """An approved request, ready to be executed."""
    _make_ready(c)
    from app.db import session as session_module

    with session_module.SessionLocal() as db:
        _add_platform_copy(c, db)
    created = _propose(c)
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    approved = c["client"].post(f"/api/v1/workspaces/{c['ws']}/publish-requests/{rid}/approve", json={}, headers=c["h"])
    assert approved.status_code == 200, approved.text
    return {**c, "rid": rid, "request": approved.json()}


# ------------------------------------------------------------------ status is server-owned
def test_propose_always_lands_on_proposed(ctx) -> None:
    """A caller cannot ask to be approved, or sent, by adding fields to the body."""
    r = _propose(ctx, status="sent", approved_by=str(uuid.uuid4()), executed_at="2026-01-01T00:00:00Z")
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["status"] == "proposed"
    assert body["approved_by"] is None
    assert body["executed_at"] is None
    assert body["external_receipt"] is None


def test_propose_records_why_it_was_proposed(ctx) -> None:
    """The readiness snapshot travels with the request, so approval has evidence."""
    r = _propose(ctx)
    assert r.status_code == 201
    readiness = r.json()["readiness_json"]
    assert readiness is not None
    # this content is nowhere near ready, and the record must say so
    assert readiness["ready"] is False
    assert readiness["blockers"]
    assert readiness["publishing_supported"] is False


def test_propose_freezes_a_payload_snapshot(ctx) -> None:
    """What gets approved is what was proposed, not whatever the content says later."""
    body = _propose(ctx).json()
    payload = body["payload_json"]
    assert payload["content_id"] == ctx["content"]["id"]
    assert payload["platform"] == "shipinhao"
    assert payload["captured_at"]


def test_propose_rejects_unknown_platform(ctx) -> None:
    assert _propose(ctx, platform="weibo").status_code == 422


def test_foreign_trade_platform_without_connector_is_blocked_not_sent(ctx, db) -> None:
    _make_ready(ctx)
    _add_platform_copy(ctx, db, title="TikTok 标题", caption="TikTok 正文")
    created = _propose(ctx, platform="tiktok")
    assert created.status_code == 201, created.text
    rid = created.json()["id"]
    approved = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/publish-requests/{rid}/approve", json={}, headers=ctx["h"]
    )
    assert approved.status_code == 200, approved.text
    result = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/publish-requests/{rid}/execute", json={"live": True}, headers=ctx["h"]
    )
    assert result.status_code == 409
    assert result.json()["error"]["details"]["error_code"] == "no_connector"


def test_second_open_request_conflicts(ctx) -> None:
    assert _propose(ctx).status_code == 201
    again = _propose(ctx)
    assert again.status_code == 409
    assert again.json()["error"]["details"]["status"] == "proposed"


# ------------------------------------------------------------------ approval is a real gate
def test_approve_refuses_when_readiness_fails(ctx) -> None:
    rid = _propose(ctx).json()["id"]
    r = ctx["client"].post(f"/api/v1/workspaces/{ctx['ws']}/publish-requests/{rid}/approve", json={}, headers=ctx["h"])
    assert r.status_code == 409
    assert r.json()["error"]["details"]["blockers"]
    listed = ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/publish-requests", headers=ctx["h"]).json()
    assert listed["items"][0]["status"] == "proposed"


def test_approve_succeeds_once_ready(ctx) -> None:
    done = _ready_request(ctx)
    assert done["request"]["status"] == "approved"
    assert done["request"]["approved_at"] is not None
    assert done["request"]["approved_by"] is not None


def test_platform_copy_is_required_and_used_in_payload(ctx, db) -> None:
    _make_ready(ctx)
    base = f"/api/v1/workspaces/{ctx['ws']}/contents/{ctx['content']['id']}"
    before = ctx["client"].get(f"{base}/readiness", headers=ctx["h"]).json()
    assert before["ready"] is False
    assert any("平台发布格式" in b for b in before["blockers"])
    assert before["platform"] == ctx["content"]["platform"]
    assert before["connector_configured"] is False

    task = _add_platform_copy(ctx, db)
    after = ctx["client"].get(f"{base}/readiness", headers=ctx["h"]).json()
    assert after["ready"] is True
    assert after["platform_copy"]["task_id"] == str(task.id)
    assert after["connector_configured"] is False
    assert "没有连接器" in after["note"]

    created = _propose(ctx)
    assert created.status_code == 201, created.text
    payload = created.json()["payload_json"]
    assert payload["title"] == PLATFORM_COPY["title"]
    assert payload["body"] == PLATFORM_COPY["caption"]
    assert payload["cover_text"] == PLATFORM_COPY["cover_text"]
    assert payload["hashtags"] == PLATFORM_COPY["hashtags"]
    assert payload["platform_notes"] == PLATFORM_COPY["platform_notes"]
    assert payload["guidance_stale"] is True
    assert payload["platform_copy_task_id"] == str(task.id)


def test_approve_can_edit_the_body_it_approves(ctx, db) -> None:
    """Edit-then-Approve: the approved text is the edited text, and it is flagged."""
    _make_ready(ctx)
    _add_platform_copy(ctx, db)
    rid = _propose(ctx).json()["id"]
    r = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/publish-requests/{rid}/approve",
        json={"body_override": "改过的口播稿", "note": "事实口径修正"},
        headers=ctx["h"],
    )
    assert r.status_code == 200, r.text
    payload = r.json()["payload_json"]
    assert payload["body"] == "改过的口播稿"
    assert payload["body_edited_at_approval"] is True


def test_cancelled_request_cannot_be_approved(ctx) -> None:
    rid = _propose(ctx).json()["id"]
    base = f"/api/v1/workspaces/{ctx['ws']}/publish-requests/{rid}"
    assert ctx["client"].post(f"{base}/cancel", json={}, headers=ctx["h"]).status_code == 200
    assert ctx["client"].post(f"{base}/approve", json={}, headers=ctx["h"]).status_code == 409
    assert ctx["client"].post(f"{base}/cancel", json={}, headers=ctx["h"]).status_code == 409


def test_expired_request_cannot_be_approved(ctx, db) -> None:
    """An old request is dead on read — no cron job needed for that to be true."""
    rid = _propose(ctx).json()["id"]
    row = db.get(PublishRequest, uuid.UUID(rid))
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()

    r = ctx["client"].post(f"/api/v1/workspaces/{ctx['ws']}/publish-requests/{rid}/approve", json={}, headers=ctx["h"])
    assert r.status_code == 409
    assert "expired" in r.text or "过期" in r.text
    listed = ctx["client"].get(f"/api/v1/workspaces/{ctx['ws']}/publish-requests", headers=ctx["h"]).json()
    assert listed["items"][0]["status"] == "expired"


# ------------------------------------------------------------------ the single door out
def test_execute_requires_approval_first(ctx) -> None:
    rid = _propose(ctx).json()["id"]
    r = ctx["client"].post(
        f"/api/v1/workspaces/{ctx['ws']}/publish-requests/{rid}/execute", json={"live": False}, headers=ctx["h"]
    )
    assert r.status_code == 409
    assert r.json()["error"]["details"]["status"] == "proposed"


def test_dry_run_returns_a_preview_and_never_claims_sent(ctx) -> None:
    done = _ready_request(ctx)
    base = f"/api/v1/workspaces/{done['ws']}/publish-requests/{done['rid']}"
    r = done["client"].post(f"{base}/execute", json={"live": False}, headers=done["h"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "dry_run"
    assert body["sent"] is False
    assert body["would_send"]["content_id"] == done["content"]["id"]
    # no connector exists, and the preview says so rather than staying silent
    assert body["connector"] is None
    assert body["blockers"]
    # a rehearsal must not look like a send: status is untouched
    assert body["request"]["status"] == "approved"
    assert body["request"]["executed_at"] is None


def test_live_execute_without_connector_is_blocked_and_says_not_sent(ctx) -> None:
    """The core rule: no connector means blocked, never 'sent'.

    Every platform is in this state today. If this test ever fails because the code
    learned to return success, it has started lying about publishing.
    """
    done = _ready_request(ctx)
    base = f"/api/v1/workspaces/{done['ws']}/publish-requests/{done['rid']}"
    r = done["client"].post(f"{base}/execute", json={"live": True}, headers=done["h"])
    assert r.status_code == 409, r.text
    assert r.json()["error"]["details"]["error_code"] == "no_connector"

    listed = done["client"].get(f"/api/v1/workspaces/{done['ws']}/publish-requests", headers=done["h"]).json()
    request = listed["items"][0]
    assert request["status"] == "blocked"
    assert request["error_code"] == "no_connector"
    assert request["executed_at"] is None
    assert request["external_receipt"] is None


def test_blocked_request_cannot_be_executed_again(ctx) -> None:
    done = _ready_request(ctx)
    base = f"/api/v1/workspaces/{done['ws']}/publish-requests/{done['rid']}"
    done["client"].post(f"{base}/execute", json={"live": True}, headers=done["h"])
    again = done["client"].post(f"{base}/execute", json={"live": True}, headers=done["h"])
    assert again.status_code == 409


# ------------------------------------------------------------------ tenant wall
def test_requests_are_invisible_to_another_workspace() -> None:
    def boot(workspace_name: str) -> dict:
        client = TestClient(shared_app)
        email = f"a{uuid.uuid4().hex[:10]}@example.com"
        r = client.post(
            "/api/v1/auth/register",
            json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": workspace_name},
        )
        token = r.json()["access_token"]
        ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
        h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
        bid = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "牌"}, headers=h).json()["id"]
        p = client.post(
            f"/api/v1/workspaces/{ws}/brands/{bid}/profiles",
            json={"profile_json": {"dna": {"positioning": "x", "audience": "y", "value_proposition": "z"}, "meta": {}}},
            headers=h,
        ).json()
        client.post(f"/api/v1/workspaces/{ws}/brands/{bid}/profiles/{p['id']}/approve", json={}, headers=h)
        pid = client.post(
            f"/api/v1/workspaces/{ws}/projects",
            json={"brand_id": bid, "name": "p", "objective": "leads", "primary_platform": "shipinhao"},
            headers=h,
        ).json()["id"]
        topic = client.post(
            f"/api/v1/workspaces/{ws}/projects/{pid}/topics", json={"title": "t", "premise": "p"}, headers=h
        ).json()
        client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/status", json={"status": "selected"}, headers=h)
        content = client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/content", json={}, headers=h).json()
        return {"client": client, "ws": ws, "h": h, "content": content}

    mine = boot("甲")
    other = boot("乙")
    rid = _propose(mine).json()["id"]

    assert mine["client"].get(f"/api/v1/workspaces/{mine['ws']}/publish-requests", headers=mine["h"]).json()["total"] == 1
    assert other["client"].get(f"/api/v1/workspaces/{other['ws']}/publish-requests", headers=other["h"]).json()["total"] == 0
    # and it cannot be reached by id from the other workspace either
    crossed = other["client"].post(
        f"/api/v1/workspaces/{other['ws']}/publish-requests/{rid}/approve", json={}, headers=other["h"]
    )
    assert crossed.status_code == 404
