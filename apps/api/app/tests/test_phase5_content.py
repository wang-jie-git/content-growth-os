"""Phase 5 — Content Studio: topic→content, immutable versions, readiness gate, workflow D."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.domains.content import script as script_logic
from app.main import app as shared_app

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

GOOD_SCRIPT = {
    "title": "梨形身材通勤裤卡胯，问题在臀腰差",
    "hook": "量完这两个数，你会发现一直买错版型",
    "outline": ["痛点", "原因", "方法"],
    "script_sections": [
        {
            "beat": "钩子",
            "seconds": 3,
            "voiceover": "量完这两个数，你会发现一直买错版型",
            "visual": "手部特写，软尺绕臀围",
            "on_screen_text": "臀腰差",
        },
        {
            "beat": "原因",
            "seconds": 12,
            "voiceover": "臀腰差超过 24 公分，直筒裤就会卡胯",
            "visual": "平铺两条裤子对比",
            "on_screen_text": "24cm",
        },
        {
            "beat": "方法",
            "seconds": 15,
            "voiceover": "来店里量一次，再选版型",
            "visual": "店内量体台空镜",
            "on_screen_text": "先量体再选衣",
        },
    ],
    "voiceover": "量完这两个数…臀腰差超过 24 公分…来店里量一次。",
    "on_screen_text": ["臀腰差", "24cm", "先量体再选衣"],
    "caption": "通勤裤总卡胯？先量这两个数据。",
    "hashtags": ["通勤穿搭", "梨形身材", "版型"],
    "cta": "私信「量体」预约到店",
    "notes": "不出镜；避免承诺瘦身",
    "target_duration_seconds": 30,
}


@pytest.fixture()
def content_ctx() -> dict:
    client = TestClient(shared_app)
    email = f"c{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    bid = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "远山如"}, headers=h).json()["id"]
    p = client.post(
        f"/api/v1/workspaces/{ws}/brands/{bid}/profiles", json={"profile_json": {"dna": PROFILE_DNA, "meta": {}}}, headers=h
    ).json()
    client.post(f"/api/v1/workspaces/{ws}/brands/{bid}/profiles/{p['id']}/approve", json={}, headers=h)

    pid = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": bid, "name": "通勤版型号", "objective": "leads", "primary_platform": "shipinhao"},
        headers=h,
    ).json()["id"]
    strategy = {
        "goal": "拉起到店咨询",
        "audience": "38–50 岁职场女性",
        "positioning_angle": "版型顾问",
        "message": "不是你不合身，是版型没选对",
        "pillars": [
            {
                "key": "fit",
                "name": "版型踩坑",
                "description": "拆解版型问题",
                "objective": "education",
                "target_audience": "梨形身材职场女性",
                "formats": ["短视频"],
                "example_angles": ["胯宽不是缺点"],
            }
        ],
        "formats": ["短视频"],
        "cadence": "每周 2 条",
        "success_metrics": ["需建立基线：到店咨询数"],
        "risks": [],
        "assumptions": [],
        "research_refs": [],
    }
    s = client.post(f"/api/v1/workspaces/{ws}/projects/{pid}/strategies", json={"strategy_json": strategy}, headers=h).json()
    client.post(f"/api/v1/workspaces/{ws}/projects/{pid}/strategies/{s['id']}/approve", json={}, headers=h)

    topic = client.post(
        f"/api/v1/workspaces/{ws}/projects/{pid}/topics",
        json={"title": "梨形身材通勤裤卡胯", "premise": "臀腰差", "hook_idea": "量完这两个数"},
        headers=h,
    ).json()
    client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/status", json={"status": "selected"}, headers=h)
    return {"client": client, "ws": ws, "h": h, "pid": pid, "topic": topic}


# ------------------------------------------------------------------ script contract
def test_normalize_produces_exactly_the_blueprint_fields() -> None:
    payload = script_logic.normalize(GOOD_SCRIPT)
    assert set(payload) == set(script_logic.REQUIRED_FIELDS)
    assert payload["target_duration_seconds"] == 30


def test_placeholders_are_detected_and_reported() -> None:
    # Placeholders anywhere in the speakable text must surface, including inside sections.
    draft = {**GOOD_SCRIPT, "voiceover": "这条裤子售价 ⟦待补：实际售价⟧，欢迎来店里试"}
    draft["script_sections"] = [
        {**GOOD_SCRIPT["script_sections"][0], "voiceover": "这条裤子售价 ⟦待补：实际售价⟧"},
        *GOOD_SCRIPT["script_sections"][1:],
    ]
    payload = script_logic.normalize(draft)
    report = script_logic.completeness(payload)
    assert report["placeholders"] == ["⟦待补：实际售价⟧"]
    assert any("待补" in w for w in report["warnings"])


def test_machine_generated_beat_is_replaced_by_readable_label() -> None:
    """Agnes emits "__beat_0" for descriptive string fields; a human must never see that."""
    draft = {
        **GOOD_SCRIPT,
        "script_sections": [
            {"beat": "__beat_0", "seconds": 3, "voiceover": "a", "visual": "b", "on_screen_text": "c"},
            {"beat": "", "seconds": 4, "voiceover": "d", "visual": "e", "on_screen_text": "f"},
        ],
    }
    payload = script_logic.normalize(draft)
    beats = [s["beat"] for s in payload["script_sections"]]
    assert beats == ["钩子", "展开"], beats


def test_incomplete_script_reports_blockers() -> None:
    report = script_logic.completeness(script_logic.normalize({"title": "只有标题"}))
    assert report["ready"] is False
    assert any("分段" in b for b in report["blockers"])
    assert any("时长" in b for b in report["blockers"])


def test_claim_without_source_is_flagged() -> None:
    payload = script_logic.normalize({**GOOD_SCRIPT, "voiceover": "数据显示 80% 的女性穿错版型"})
    payload["script_sections"][0]["voiceover"] = "数据显示 80% 的女性穿错版型"
    assert script_logic.check_claims(payload, [])
    assert script_logic.check_claims(script_logic.normalize(GOOD_SCRIPT), []) == []


# ------------------------------------------------------------------ API
def test_create_content_from_topic_seeds_version_1(content_ctx) -> None:
    c = content_ctx
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"])
    assert r.status_code == 201, r.text
    content = r.json()
    assert content["status"] == "draft"
    assert content["content_type"] == "short_video"
    assert content["current_version_id"]

    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}", headers=c["h"]).json()
    assert detail["topic_title"] == c["topic"]["title"]
    assert detail["current_version"]["version"] == 1
    # seeded from the topic: hook carried over, sections still empty -> not ready
    assert detail["current_version"]["content_json"]["hook"] == "量完这两个数"
    assert detail["readiness"]["ready"] is False

    # the topic became converted and cannot be converted twice
    topic = c["client"].get(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}", headers=c["h"]).json()
    assert topic["status"] == "converted"
    again = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"])
    assert again.status_code == 409


def test_content_list_filters_by_status(content_ctx) -> None:
    c = content_ctx
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()

    all_rows = c["client"].get(f"/api/v1/workspaces/{c['ws']}/contents", headers=c["h"]).json()
    assert all_rows["total"] == 1
    assert [row["id"] for row in all_rows["items"]] == [content["id"]]

    drafts = c["client"].get(f"/api/v1/workspaces/{c['ws']}/contents?status=draft", headers=c["h"]).json()
    assert drafts["total"] == 1
    assert [row["id"] for row in drafts["items"]] == [content["id"]]
    assert all(row["status"] == "draft" for row in drafts["items"])

    ready = c["client"].get(f"/api/v1/workspaces/{c['ws']}/contents?status=ready", headers=c["h"]).json()
    assert ready["total"] == 0
    assert ready["items"] == []

    published = c["client"].get(f"/api/v1/workspaces/{c['ws']}/contents?status=published", headers=c["h"]).json()
    assert published["total"] == 0
    assert published["items"] == []


def test_only_selected_topics_become_content(content_ctx) -> None:
    c = content_ctx
    t = (
        c["client"]
        .post(
            f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/topics",
            json={"title": "还没选中的选题"},
            headers=c["h"],
        )
        .json()
    )
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{t['id']}/content", json={}, headers=c["h"])
    assert r.status_code == 409
    assert "已选中" in r.json()["error"]["message"]


def test_versions_are_append_only_and_reset_review(content_ctx) -> None:
    c = content_ctx
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"

    v2 = c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT, "change_summary": "写完第一版"}, headers=c["h"])
    assert v2.status_code == 201
    assert v2.json()["version"] == 2

    versions = c["client"].get(f"{base}/versions", headers=c["h"]).json()
    assert versions["total"] == 2
    # v1 is untouched
    v1 = next(v for v in versions["items"] if v["version"] == 1)
    assert v1["content_json"]["script_sections"] == []

    detail = c["client"].get(base, headers=c["h"]).json()
    assert detail["readiness"]["ready"] is True

    diff = c["client"].get(f"{base}/versions/{v2.json()['id']}/diff", headers=c["h"]).json()
    keys = {i["key"] for i in diff["items"]}
    assert "script_sections" in keys and "voiceover" in keys

    # Newest-first page: offset must be applied by the query, and total stays the
    # full version count, not the page size.
    first_page = c["client"].get(f"{base}/versions?limit=1&offset=0", headers=c["h"]).json()
    assert first_page["total"] == 2
    assert first_page["next_cursor"] == "1"
    assert [v["version"] for v in first_page["items"]] == [2]
    second_page = c["client"].get(f"{base}/versions?limit=1&offset=1", headers=c["h"]).json()
    assert [v["version"] for v in second_page["items"]] == [1]
    assert second_page["next_cursor"] is None


def test_incomplete_script_cannot_move_to_review(content_ctx) -> None:
    c = content_ctx
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"
    r = c["client"].post(f"{base}/status", json={"status": "ready"}, headers=c["h"])
    assert r.status_code == 409
    assert r.json()["error"]["details"]["blockers"]

    c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"])
    ok = c["client"].post(f"{base}/status", json={"status": "ready"}, headers=c["h"])
    assert ok.status_code == 200 and ok.json()["status"] == "ready"


def test_illegal_transition_and_published_is_frozen(content_ctx) -> None:
    c = content_ctx
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"
    bad = c["client"].post(f"{base}/status", json={"status": "published"}, headers=c["h"])
    assert bad.status_code == 409
    assert "allowed" in bad.json()["error"]["details"]

    c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"])
    for step in ("ready", "in_production", "production_ready", "review"):
        r = c["client"].post(f"{base}/status", json={"status": step}, headers=c["h"])
        assert r.status_code == 200, (step, r.text)
    approved = c["client"].post(f"{base}/status", json={"status": "approved"}, headers=c["h"])
    assert approved.status_code == 409
    assert "审核" in approved.json()["error"]["message"]
    review = c["client"].post(f"{base}/reviews", json={"decision": "approved", "score": 4.5}, headers=c["h"])
    assert review.status_code == 201, review.text
    approved = c["client"].post(f"{base}/status", json={"status": "approved"}, headers=c["h"])
    assert approved.status_code == 200, approved.text
    published = c["client"].post(f"{base}/status", json={"status": "published"}, headers=c["h"])
    assert published.status_code == 200, published.text

    frozen = c["client"].post(f"{base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"])
    assert frozen.status_code == 409


def test_generate_script_targets_requested_content_not_newest(content_ctx) -> None:
    """Generating for an older content must not write a version to the newest content."""
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"

    def _new_content(title: str) -> dict:
        topic = (
            c["client"]
            .post(
                f"{base}/projects/{c['pid']}/topics",
                json={"title": title, "premise": title, "hook_idea": title},
                headers=c["h"],
            )
            .json()
        )
        c["client"].post(f"{base}/topics/{topic['id']}/status", json={"status": "selected"}, headers=c["h"])
        return c["client"].post(f"{base}/topics/{topic['id']}/content", json={"title": title}, headers=c["h"]).json()

    older = _new_content("先创建的旧内容")
    newest = _new_content("后创建的新内容")

    older_base = f"{base}/contents/{older['id']}"
    newest_base = f"{base}/contents/{newest['id']}"

    plan = c["client"].post(f"{older_base}/generate-script", headers=c["h"])
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    run = c["client"].post(f"{base}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    assert run.json()["nodes"][0]["status"] == "succeeded"

    older_versions = c["client"].get(f"{older_base}/versions", headers=c["h"]).json()
    newest_versions = c["client"].get(f"{newest_base}/versions", headers=c["h"]).json()
    assert older_versions["total"] == 2, "requested content must receive the generated script"
    assert newest_versions["total"] == 1, "newest content must not be overwritten"


def test_ai_action_targets_requested_content_and_creates_new_version(content_ctx) -> None:
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"

    def _new_content(title: str) -> dict:
        topic = (
            c["client"]
            .post(
                f"{base}/projects/{c['pid']}/topics",
                json={"title": title, "premise": title, "hook_idea": title},
                headers=c["h"],
            )
            .json()
        )
        c["client"].post(f"{base}/topics/{topic['id']}/status", json={"status": "selected"}, headers=c["h"])
        return c["client"].post(f"{base}/topics/{topic['id']}/content", json={"title": title}, headers=c["h"]).json()

    older = _new_content("先创建的旧内容：要改这条")
    newer = _new_content("后创建的新内容：不要碰")
    older_base = f"{base}/contents/{older['id']}"
    newer_base = f"{base}/contents/{newer['id']}"
    old_v2 = c["client"].post(f"{older_base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"]).json()
    newer_versions_before = c["client"].get(f"{newer_base}/versions", headers=c["h"]).json()["total"]

    plan = c["client"].post(
        f"{older_base}/ai-action",
        json={"action": "strengthen_hook", "instruction": "钩子更短，直接说臀腰差"},
        headers=c["h"],
    )
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert detail["plan"]["status"] == "awaiting_approval"
    assert [n["task_type"] for n in detail["nodes"]] == ["script_action"]

    # A proposal must not touch the script until a human approves it.
    assert c["client"].get(f"{older_base}/versions", headers=c["h"]).json()["total"] == 2

    run = c["client"].post(f"{base}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    assert run.json()["nodes"][0]["status"] == "succeeded"

    plan_detail = c["client"].get(f"{base}/plans/{detail['plan']['id']}", headers=c["h"]).json()
    assert plan_detail["nodes"][0]["task_id"]
    task = c["client"].get(f"{base}/ai-tasks/{plan_detail['nodes'][0]['task_id']}", headers=c["h"]).json()
    assert task["input_json"]["content_id"] == older["id"]
    assert task["input_json"]["action"] == "strengthen_hook"
    assert task["input_json"]["user_instruction"] == "钩子更短，直接说臀腰差"
    # The model must see the current script, not only the free-text instruction.
    assert task["input_json"]["_original_script"]["script_sections"] == GOOD_SCRIPT["script_sections"]
    runs = c["client"].get(f"{base}/ai-tasks/{task['id']}/runs", headers=c["h"]).json()["items"]
    assert any(sec["key"] == "content_script" and sec["status"] == "loaded" for sec in runs[0]["context_snapshot"]["sections"])

    versions = c["client"].get(f"{older_base}/versions", headers=c["h"]).json()
    assert versions["total"] == 3
    newest = versions["items"][0]
    assert newest["source"] == "ai"
    assert "AI 优化（加强钩子）" in (newest["change_summary"] or "")
    kept = {v["version"]: v for v in versions["items"]}[2]
    assert kept["id"] == old_v2["id"] and kept["content_json"] == old_v2["content_json"]
    assert c["client"].get(f"{newer_base}/versions", headers=c["h"]).json()["total"] == newer_versions_before


def test_ai_action_requires_a_section_inside_the_current_script(content_ctx) -> None:
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    content = c["client"].post(f"{base}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    content_base = f"{base}/contents/{content['id']}"
    # Seeded v1 has no script sections yet, so every index is out of range.
    missing = c["client"].post(
        f"{content_base}/ai-action",
        json={"action": "rewrite_section", "instruction": "更口语"},
        headers=c["h"],
    )
    assert missing.status_code == 422
    out_of_range = c["client"].post(
        f"{content_base}/ai-action",
        json={"action": "rewrite_section", "target_section_index": 0, "instruction": "更口语"},
        headers=c["h"],
    )
    assert out_of_range.status_code == 422
    assert out_of_range.json()["error"]["details"]["section_count"] == 0


def test_ai_action_without_a_version_is_409(content_ctx) -> None:
    from sqlalchemy import select

    from app.db.session import SessionLocal
    from app.domains.content.models import Content

    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    content = c["client"].post(f"{base}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    # Simulate a legacy row that predates seeded versions.
    with SessionLocal() as db:
        row = db.scalar(select(Content).where(Content.id == uuid.UUID(content["id"])))
        row.current_version_id = None
        db.commit()
    r = c["client"].post(
        f"{base}/contents/{content['id']}/ai-action",
        json={"action": "strengthen_hook"},
        headers=c["h"],
    )
    assert r.status_code == 409


def test_generate_variants_does_not_overwrite_script(content_ctx) -> None:
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    content = c["client"].post(f"{base}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    content_base = f"{base}/contents/{content['id']}"
    original = c["client"].get(f"{content_base}", headers=c["h"]).json()["current_version"]

    plan = c["client"].post(
        f"{content_base}/generate-variants",
        json={"count": 3, "instruction": "一个数字钩子，一个痛点钩子"},
        headers=c["h"],
    )
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert [n["task_type"] for n in detail["nodes"]] == ["script_variants"]

    run = c["client"].post(f"{base}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    assert run.json()["nodes"][0]["status"] == "succeeded"

    versions = c["client"].get(f"{content_base}/versions", headers=c["h"]).json()
    assert versions["total"] == 1, "variants are proposals and must not create a content version"
    current = c["client"].get(f"{content_base}", headers=c["h"]).json()["current_version"]
    assert current["id"] == original["id"] and current["content_json"] == original["content_json"]

    plan_detail = c["client"].get(f"{base}/plans/{detail['plan']['id']}", headers=c["h"]).json()
    task = c["client"].get(f"{base}/ai-tasks/{plan_detail['nodes'][0]['task_id']}", headers=c["h"]).json()
    assert len(task["output_json"]["variants"]) >= 2
    assert task["input_json"]["content_id"] == content["id"]
    assert task["input_json"]["requested"] == 3

    # Current versions stay untouched; the variant format is not itself a version payload.
    assert c["client"].get(f"{content_base}/versions", headers=c["h"]).json()["total"] == 1


def test_restore_version_creates_new_version_without_overwriting_history(content_ctx) -> None:
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"
    content = c["client"].post(f"{base}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    content_base = f"{base}/contents/{content['id']}"

    revised = {**GOOD_SCRIPT, "hook": "换过的钩子"}
    v2 = c["client"].post(f"{content_base}/versions", json={"content_json": GOOD_SCRIPT}, headers=c["h"]).json()
    v3 = c["client"].post(f"{content_base}/versions", json={"content_json": revised}, headers=c["h"]).json()
    restore = c["client"].post(f"{content_base}/versions/{v2['id']}/restore", headers=c["h"])
    assert restore.status_code == 201, restore.text
    restored = restore.json()
    assert restored["version"] == 4
    assert restored["source"] == "restore"
    assert "恢复自 v2" in (restored["change_summary"] or "")
    assert restored["content_json"] == v2["content_json"]

    versions = c["client"].get(f"{content_base}/versions", headers=c["h"]).json()
    assert versions["total"] == 4
    by_version = {v["version"]: v for v in versions["items"]}
    assert by_version[2]["id"] == v2["id"]
    assert by_version[2]["content_json"] == v2["content_json"]
    assert by_version[3]["id"] == v3["id"]
    assert by_version[3]["content_json"] == v3["content_json"]


def test_content_isolation(content_ctx) -> None:
    c = content_ctx
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    other = TestClient(shared_app)
    email = f"x{uuid.uuid4().hex[:10]}@example.com"
    r = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    tok = r.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tok}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": ws2}
    assert other.get(f"/api/v1/workspaces/{ws2}/contents/{content['id']}", headers=h2).status_code == 404
    assert other.get(f"/api/v1/workspaces/{ws2}/contents?project_id={c['pid']}", headers=h2).json()["total"] == 0
