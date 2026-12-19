"""Phase 6 — Production: script → shoot plan, checklist, readiness, constraint conflicts."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.domains.production import plan as plan_logic
from app.main import app as shared_app

GOOD_PLAN = {
    "shoot_mode": "手机固定机位俯拍 + 手部特写",
    "estimated_duration": 30,
    "locations": ["量体台", "货架前", "试衣间外"],
    "props": ["软尺", "H型直筒裤", "微A字通勤裤", "量体表"],
    "shot_list": [
        {
            "shot": "镜头1：软尺绕臀围",
            "duration": 5,
            "dialogue": "量完这两个数",
            "visual": "手部特写量尺",
            "framing": "俯拍特写",
            "b_roll": "软尺静物",
        },
        {
            "shot": "镜头2：两条裤平铺对比",
            "duration": 12,
            "dialogue": "差 2cm 就差在这",
            "visual": "平铺两条裤子",
            "framing": "俯拍全景",
            "b_roll": "布料纹理",
        },
        {
            "shot": "镜头3：量体台空镜",
            "duration": 8,
            "dialogue": "来店里量一次",
            "visual": "量体台",
            "framing": "平视中景",
            "b_roll": "软尺与量体表",
        },
    ],
    "b_roll": ["店面招牌", "软尺特写"],
    "edit_notes": "按脚本顺序剪，字幕跟随口播",
    "subtitle_notes": "每屏不超过 12 字，出现在画面下方 1/3",
    "cover_idea": "两条裤子平铺 + 文字「差这 2cm」",
}


@pytest.fixture()
def content_ctx() -> dict:
    client = TestClient(shared_app)
    email = f"p{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    bid = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "远山如"}, headers=h).json()["id"]
    dna = {
        "positioning": "版型顾问店",
        "audience": "38–50 岁职场女性",
        "value_proposition": "先量体再选衣",
        "brand_voice": ["短句"],
        "constraints": ["不出镜"],
    }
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
        f"/api/v1/workspaces/{ws}/projects/{pid}/topics",
        json={"title": "通勤裤卡胯的版型原因", "premise": "臀腰差"},
        headers=h,
    ).json()
    client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/status", json={"status": "selected"}, headers=h)
    content = client.post(f"/api/v1/workspaces/{ws}/topics/{topic['id']}/content", json={}, headers=h).json()
    return {"client": client, "ws": ws, "h": h, "content": content, "bid": bid, "pid": pid}


def test_normalize_keeps_only_blueprint_fields() -> None:
    payload = plan_logic.strip_meta(plan_logic.normalize({**GOOD_PLAN, "something_else": "ignored"}))
    assert set(payload) == set(plan_logic.PLAN_FIELDS)
    assert all(set(shot) == set(plan_logic.SHOT_FIELDS) for shot in payload["shot_list"])


def test_completeness_blocks_empty_plan() -> None:
    report = plan_logic.completeness(plan_logic.strip_meta(plan_logic.normalize({})))
    assert report["ready"] is False
    assert any("shoot_mode" in b for b in report["blockers"])


def test_non_video_completeness_does_not_require_shoot_fields() -> None:
    plan = {
        "shoot_mode": "",
        "estimated_duration": 0,
        "locations": ["已批准产品图库"],
        "props": ["规格表"],
        "shot_list": [
            {"shot": "第 1 页标题", "duration": 0, "dialogue": "", "visual": "参数对比排版", "framing": "首屏卡片", "b_roll": ""},
            {"shot": "第 2 页标题", "duration": 0, "dialogue": "", "visual": "认证位置说明", "framing": "证据卡片", "b_roll": ""},
        ],
        "b_roll": [],
        "edit_notes": "按 1-2 页顺序导出并人工核对资料",
        "subtitle_notes": "每页不超过 20 字",
        "cover_idea": "产品图 + 可核验规格标题",
    }
    report = plan_logic.completeness(plan_logic.normalize(plan), content_type="carousel")
    assert report["ready"] is True
    assert report["blockers"] == []
    assert not any("拍摄" in b for b in report["blockers"])


def test_completeness_warns_on_duration_drift() -> None:
    plan = dict(GOOD_PLAN)
    plan["shot_list"] = [dict(GOOD_PLAN["shot_list"][0], duration=3), dict(GOOD_PLAN["shot_list"][1], duration=4)]
    report = plan_logic.completeness(plan_logic.normalize(plan), script_duration=60)
    assert report["ready"] is True
    assert any("差距较大" in w for w in report["warnings"])


def test_constraint_conflict_is_surfaced_not_hidden() -> None:
    plan = dict(GOOD_PLAN)
    plan["shoot_mode"] = "本人出镜口播"
    conflicts = plan_logic.constraint_conflicts(plan_logic.normalize(plan), ["不出镜"])
    assert conflicts and "不出镜" in conflicts[0]


def test_checklist_is_derived_from_the_plan() -> None:
    items = plan_logic.checklist_from(plan_logic.normalize(GOOD_PLAN))
    labels = [i["label"] for i in items]
    assert any(label.startswith("场地：") for label in labels)
    assert any(label.startswith("道具：") for label in labels)
    assert any("封面" in label for label in labels)


def test_save_plan_and_checklist_api(content_ctx) -> None:
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}/production-plan"
    saved = c["client"].put(base, json=GOOD_PLAN, headers=c["h"])
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["plan"]["version"] == 1
    assert body["readiness"]["ready"] is True
    assert body["readiness"]["shot_count"] == 3
    assert body["conflicts"] == []
    assert len(body["checklist"]) == 3 + 4 + 1 + 2 + 1

    first = body["checklist"][0]["id"]
    toggled = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/production-checklist/{first}/toggle", json={"is_done": True}, headers=c["h"]
    )
    assert toggled.status_code == 200 and toggled.json()["is_done"] is True

    # saving again bumps the version instead of creating a second plan
    again = c["client"].put(base, json=GOOD_PLAN, headers=c["h"]).json()
    assert again["plan"]["version"] == 2


def test_plan_requires_content_and_isolation(content_ctx) -> None:
    c = content_ctx
    missing = c["client"].get(f"/api/v1/workspaces/{c['ws']}/contents/{uuid.uuid4()}/production-plan", headers=c["h"])
    assert missing.status_code == 404

    other = TestClient(shared_app)
    email = f"x{uuid.uuid4().hex[:10]}@example.com"
    r = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    tok = r.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tok}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": ws2}
    assert other.get(f"/api/v1/workspaces/{ws2}/contents/{c['content']['id']}/production-plan", headers=h2).status_code == 404


def test_incomplete_plan_cannot_be_marked_ready(content_ctx) -> None:
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}/production-plan"
    c["client"].put(base, json={"shoot_mode": "手机"}, headers=c["h"])
    r = c["client"].post(f"{base}/status", json={"status": "ready"}, headers=c["h"])
    assert r.status_code == 409
    assert r.json()["error"]["details"]["blockers"]

    c["client"].put(base, json=GOOD_PLAN, headers=c["h"])
    ok = c["client"].post(f"{base}/status", json={"status": "ready"}, headers=c["h"])
    assert ok.status_code == 200 and ok.json()["plan"]["status"] == "ready"


def test_workflow_e_generates_plan_from_script(content_ctx) -> None:
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}/contents/{c['content']['id']}"
    # A shoot plan is derived from a real script: write one and get the content past draft.
    script = {
        "title": "通勤裤卡胯的版型原因",
        "hook": "量完这两个数",
        "outline": ["痛点", "原因"],
        "script_sections": [
            {"beat": "钩子", "seconds": 5, "voiceover": "量完这两个数", "visual": "手部特写", "on_screen_text": "臀腰差"},
            {"beat": "展开", "seconds": 25, "voiceover": "差 2cm 就差在这", "visual": "平铺对比", "on_screen_text": "2cm"},
        ],
        "voiceover": "量完这两个数，差 2cm 就差在这。",
        "on_screen_text": ["臀腰差", "2cm"],
        "caption": "通勤裤卡胯？",
        "hashtags": ["通勤穿搭"],
        "cta": "私信量体",
        "notes": "",
        "target_duration_seconds": 30,
    }
    c["client"].post(f"{base}/versions", json={"content_json": script}, headers=c["h"])
    c["client"].post(f"{base}/status", json={"status": "ready"}, headers=c["h"])
    plan = c["client"].post(f"{base}/generate-production-plan", headers=c["h"])
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert detail["plan"]["status"] == "awaiting_approval"
    assert [n["key"] for n in detail["nodes"]] == ["production"]

    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200
    assert run.json()["nodes"][0]["status"] == "succeeded"

    saved = c["client"].get(f"{base}/production-plan", headers=c["h"]).json()
    assert saved["plan"]["plan_json"]["shot_list"], "AI 必须产出镜头清单"
    assert saved["plan"]["plan_json"]["locations"]
    assert set(saved["plan"]["plan_json"]) == set(plan_logic.PLAN_FIELDS)


def test_invented_shot_json_is_flattened() -> None:
    """Agnes returned a JSON object inside the `shot` string, inventing shot_type etc."""
    plan = dict(GOOD_PLAN)
    plan["shot_list"] = [
        {"shot": '{"shot_type": "中景", "camera_movement": "推近", "subject": "量体台与软尺"}', "duration": 5, "framing": "俯拍"},
        {"shot": "镜头2", "duration": 6, "framing": "平视"},
    ]
    normalized = plan_logic.normalize(plan)
    first = normalized["shot_list"][0]["shot"]
    assert not first.startswith("{")
    assert "量体台与软尺" in first


def test_self_contradictory_duration_is_corrected() -> None:
    """Plan claimed 55s while its shots summed to 15s."""
    plan = dict(GOOD_PLAN)
    plan["estimated_duration"] = 55
    plan["shot_list"] = [dict(GOOD_PLAN["shot_list"][0], duration=5), dict(GOOD_PLAN["shot_list"][1], duration=10)]
    normalized = plan_logic.normalize({**plan, "script_duration": 30})
    assert normalized["estimated_duration"] == 15
    assert any("校正" in c for c in plan_logic.corrections_of(normalized))
