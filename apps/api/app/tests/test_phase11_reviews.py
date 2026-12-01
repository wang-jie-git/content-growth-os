"""Content review closed loop: exact-version audits, human gate, AI proposal ingestion."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app as shared_app
from app.tests.test_phase5_content import GOOD_SCRIPT
from app.tests.test_phase5_content import content_ctx as content_ctx

PROFILE_DNA = {
    "positioning": "版型顾问店",
    "audience": "38–50 岁职场女性，久坐偏梨形",
    "value_proposition": "先量体再选衣",
    "brand_voice": ["短句"],
    "pain_points": ["试了十件没一件合适"],
    "products_services": ["通勤套装"],
    "content_style": ["店内实拍"],
    "proof_points": [],
    "constraints": ["不出镜", "不承诺瘦身效果"],
    "goals": ["到店客单价提升 30%"],
    "platform_preferences": ["视频号"],
    "identity": {"所在城市": "杭州"},
}


def _new_content(c: dict) -> tuple[dict, str]:
    base = f"/api/v1/workspaces/{c['ws']}"
    # The preview digit normalisation makes "闭环" and "闭环1" the same topic fingerprint.
    phrase = uuid.uuid4().hex[:6]
    topic = c["client"].post(
        f"{base}/projects/{c['pid']}/topics",
        json={"title": f"审核测试 {phrase}", "premise": f"审核闭环 {phrase}", "hook_idea": "先审后批"},
        headers=c["h"],
    ).json()
    c["client"].post(f"{base}/topics/{topic['id']}/status", json={"status": "selected"}, headers=c["h"])
    content = c["client"].post(f"{base}/topics/{topic['id']}/content", json={}, headers=c["h"]).json()
    cb = f"{base}/contents/{content['id']}"
    c["client"].post(f"{cb}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"])
    return content, cb


def _to_review(c: dict, cb: str) -> None:
    for step in ("ready", "in_production", "production_ready", "review"):
        r = c["client"].post(f"{cb}/status", json={"status": step}, headers=c["h"])
        assert r.status_code == 200, (step, r.text)


def test_approval_requires_approved_review_for_exact_current_version(content_ctx) -> None:
    c = content_ctx
    _, cb = _new_content(c)
    summary = c["client"].get(f"{cb}/reviews", headers=c["h"]).json()["summary"]
    assert summary["approval_ready"] is False and summary["latest"] is None
    _to_review(c, cb)

    blocked = c["client"].post(f"{cb}/status", json={"status": "approved"}, headers=c["h"])
    assert blocked.status_code == 409
    assert "审核" in blocked.json()["error"]["message"]

    old_version = c["client"].get(cb, headers=c["h"]).json()["current_version"]
    review = c["client"].post(
        f"{cb}/reviews",
        json={"decision": "approved", "review_type": "quality", "score": 4.2, "findings": ["钩子清楚"], "notes": "人工确认"},
        headers=c["h"],
    )
    assert review.status_code == 201, review.text
    body = review.json()
    assert body["version_id"] == old_version["id"] and body["reviewer_user_id"]
    assert body["findings"] == [{"text": "钩子清楚"}]

    ok = c["client"].post(f"{cb}/status", json={"status": "approved"}, headers=c["h"])
    assert ok.status_code == 200, ok.text

    summary = c["client"].get(f"{cb}/reviews", headers=c["h"]).json()["summary"]
    assert summary["approval_ready"] is True and summary["latest"]["id"] == body["id"]

    # A new edit reopens review: the old approval cannot unlock the new version.
    reopened = c["client"].post(f"{cb}/versions", json={"content_json": {**GOOD_SCRIPT, "hook": "新钩子"}}, headers=c["h"])
    assert reopened.status_code == 201
    detail = c["client"].get(cb, headers=c["h"]).json()
    assert detail["content"]["status"] == "draft"
    _to_review(c, cb)
    blocked_again = c["client"].post(f"{cb}/status", json={"status": "approved"}, headers=c["h"])
    assert blocked_again.status_code == 409
    summary = c["client"].get(f"{cb}/reviews", headers=c["h"]).json()["summary"]
    assert summary["latest"] is None
    assert summary["approval_blockers"]


def test_revision_and_rejection_decisions_block_approval(content_ctx) -> None:
    c = content_ctx
    _, cb = _new_content(c)
    _to_review(c, cb)
    needs = c["client"].post(
        f"{cb}/reviews",
        json={"decision": "needs_revision", "findings": ["CTA 不具体"], "notes": "改完再送审"},
        headers=c["h"],
    )
    assert needs.status_code == 201
    rejected = c["client"].post(f"{cb}/status", json={"status": "approved"}, headers=c["h"])
    assert rejected.status_code == 409
    assert "需修改" in rejected.json()["error"]["message"]

    # A "needs revision" review does not mutate content status. The human can
    # separately request a revision and then edit a fresh version, which reopens review.
    back = c["client"].post(f"{cb}/status", json={"status": "revision_requested"}, headers=c["h"])
    assert back.status_code == 200, back.text
    redraft = c["client"].post(f"{cb}/status", json={"status": "draft"}, headers=c["h"])
    assert redraft.status_code == 200
    assert c["client"].post(f"{cb}/status", json={"status": "revision_requested"}, headers=c["h"]).status_code == 409

    _, cb2 = _new_content(c)
    _to_review(c, cb2)
    assert c["client"].post(f"{cb2}/reviews", json={"decision": "rejected"}, headers=c["h"]).status_code == 201
    blocked = c["client"].post(f"{cb2}/status", json={"status": "approved"}, headers=c["h"])
    assert blocked.status_code == 409
    assert "拒绝" in blocked.json()["error"]["message"]


def test_old_version_review_cannot_approve_current_version(content_ctx) -> None:
    c = content_ctx
    _, cb = _new_content(c)
    first = c["client"].get(cb, headers=c["h"]).json()["current_version"]
    second = c["client"].post(
        f"{cb}/versions", json={"content_json": {**GOOD_SCRIPT, "hook": "第二个钩子"}}, headers=c["h"]
    ).json()
    assert second["version"] == first["version"] + 1
    review = c["client"].post(f"{cb}/reviews", json={"decision": "approved", "version_id": first["id"]}, headers=c["h"])
    assert review.status_code == 201
    _to_review(c, cb)
    blocked = c["client"].post(f"{cb}/status", json={"status": "approved"}, headers=c["h"])
    assert blocked.status_code == 409
    # Explicit version is validated within the same content/workspace.
    unknown = c["client"].post(f"{cb}/reviews", json={"decision": "approved", "version_id": str(uuid.uuid4())}, headers=c["h"])
    assert unknown.status_code == 404


def test_reviews_are_paginated_filtered_and_workspace_isolated(content_ctx) -> None:
    c = content_ctx
    _, cb = _new_content(c)
    ids = []
    for decision in ("approved", "needs_revision", "approved"):
        r = c["client"].post(f"{cb}/reviews", json={"decision": decision}, headers=c["h"])
        assert r.status_code == 201
        ids.append(r.json()["id"])
    page1 = c["client"].get(f"{cb}/reviews?limit=2&offset=0", headers=c["h"]).json()
    assert page1["total"] == 3 and len(page1["items"]) == 2 and page1["next_cursor"] == "2"
    page2 = c["client"].get(f"{cb}/reviews?limit=2&offset=2", headers=c["h"]).json()
    assert len(page2["items"]) == 1 and page2["next_cursor"] is None
    only = c["client"].get(f"{cb}/reviews?decision=needs_revision", headers=c["h"]).json()
    assert only["total"] == 1
    bad = c["client"].get(f"{cb}/reviews?limit=101", headers=c["h"])
    assert bad.status_code == 422

    other = TestClient(shared_app)
    email = f"r{uuid.uuid4().hex[:10]}@example.com"
    r = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    token = r.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws2}
    unknown_content = uuid.uuid4()
    assert other.get(f"/api/v1/workspaces/{ws2}/contents/{unknown_content}/reviews", headers=h2).status_code == 404
    assert other.get(f"/api/v1/workspaces/{ws2}/contents/{ids[0]}/reviews", headers=h2).status_code == 404


def test_ai_script_review_is_a_pending_proposal_then_version_bound_record(content_ctx) -> None:
    c = content_ctx
    content, cb = _new_content(c)
    _to_review(c, cb)
    current = c["client"].get(cb, headers=c["h"]).json()["current_version"]

    plan = c["client"].post(f"{cb}/script-review", headers=c["h"])
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert detail["plan"]["status"] == "awaiting_approval"
    assert [n["task_type"] for n in detail["nodes"]] == ["script_review"]
    assert detail["nodes"][0]["output_json"] is None
    assert c["client"].get(f"{cb}/reviews", headers=c["h"]).json()["total"] == 0

    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    node = run.json()["nodes"][0]
    assert node["status"] == "succeeded", node
    assert node["output_json"]["verdict"] == "pass"
    reviews = c["client"].get(f"{cb}/reviews", headers=c["h"]).json()
    assert reviews["total"] == 1
    ai = reviews["items"][0]
    assert ai["reviewer_user_id"] is None
    assert ai["review_type"] == "quality" and ai["decision"] == "approved"
    assert ai["version_id"] == current["id"]
    assert reviews["summary"]["approval_ready"] is True

    # The AI review is a proposal, never a status mutation.
    assert c["client"].get(cb, headers=c["h"]).json()["content"]["status"] == "review"
    task = c["client"].get(f"/api/v1/workspaces/{c['ws']}/ai-tasks/{node['task_id']}", headers=c["h"]).json()
    assert task["input_json"]["content_id"] == content["id"]
    assert task["input_json"]["version_id"] == current["id"]
    assert task["input_json"]["review_evidence"]["script_sha256"]

    ok = c["client"].post(f"{cb}/status", json={"status": "approved"}, headers=c["h"])
    assert ok.status_code == 200, ok.text
