"""Script generation must follow the selected platform and draft shape."""

from __future__ import annotations

from app.domains.content import script as script_logic
from app.tests.test_phase5_content import content_ctx  # noqa: F401


def test_generate_script_persists_selected_platform_and_shape(content_ctx: dict) -> None:  # noqa: F811
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"

    topic = (
        c["client"]
        .post(
            f"{base}/projects/{c['pid']}/topics",
            json={"title": "规格资料短视频", "premise": "买家需要可核验资料", "hook_idea": "先看规格"},
            headers=c["h"],
        )
        .json()
    )
    c["client"].post(f"{base}/topics/{topic['id']}/status", json={"status": "selected"}, headers=c["h"])
    content = c["client"].post(f"{base}/topics/{topic['id']}/content", json={}, headers=c["h"]).json()
    content_base = f"{base}/contents/{content['id']}"

    plan = c["client"].post(
        f"{content_base}/generate-script",
        json={"platform": "linkedin", "content_type": "article", "script_mode": "article"},
        headers=c["h"],
    )
    assert plan.status_code == 201, plan.text
    detail = plan.json()["plan"]
    assert "目标平台：linkedin" in detail["objective"]
    assert "内容类型：article" in detail["objective"]
    assert "脚本模式：article" in detail["objective"]

    updated = c["client"].get(content_base, headers=c["h"]).json()["content"]
    assert updated["platform"] == "linkedin"
    assert updated["content_type"] == "article"

    approved = c["client"].post(f"{base}/plans/{detail['id']}/approve", headers=c["h"])
    assert approved.status_code == 200, approved.text
    task_id = approved.json()["nodes"][0]["task_id"]
    task = c["client"].get(f"{base}/ai-tasks/{task_id}", headers=c["h"]).json()
    assert task["input_json"]["target_platform"] == "linkedin"
    assert task["input_json"]["content_type"] == "article"
    assert task["input_json"]["script_mode"] == "article"


def test_generate_script_rejects_unknown_shape(content_ctx: dict) -> None:  # noqa: F811
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"

    topic = (
        c["client"]
        .post(
            f"{base}/projects/{c['pid']}/topics",
            json={"title": "无效形态", "premise": "测试校验", "hook_idea": "先看规格"},
            headers=c["h"],
        )
        .json()
    )
    c["client"].post(f"{base}/topics/{topic['id']}/status", json={"status": "selected"}, headers=c["h"])
    content = c["client"].post(f"{base}/topics/{topic['id']}/content", json={}, headers=c["h"]).json()

    response = c["client"].post(
        f"{base}/contents/{content['id']}/generate-script",
        json={"platform": "tiktok", "content_type": "tiktok_script"},
        headers=c["h"],
    )
    assert response.status_code == 422


def test_non_video_readiness_does_not_require_duration() -> None:
    payload = script_logic.normalize(
        {
            "title": "采购商最关心的三件事",
            "hook": "先看这三个问题",
            "script_sections": [
                {"beat": "问题", "voiceover": "采购先问什么", "visual": "要点位置"},
                {"beat": "证据", "voiceover": "可核验资料", "visual": "证据位置"},
            ],
            "caption": "资料清单",
            "cta": "留言索取清单",
            "target_duration_seconds": 0,
        }
    )
    report = script_logic.completeness(payload, content_type="carousel")
    assert report["ready"] is True
    assert "未设定目标时长" not in report["blockers"]

    video_report = script_logic.completeness(payload, content_type="short_video")
    assert video_report["ready"] is False
    assert "未设定目标时长" in video_report["blockers"]


def test_generate_production_plan_persists_shape_and_platform(content_ctx: dict) -> None:  # noqa: F811
    c = content_ctx
    base = f"/api/v1/workspaces/{c['ws']}"

    topic = (
        c["client"]
        .post(
            f"{base}/projects/{c['pid']}/topics",
            json={"title": "外贸图文制作方案", "premise": "海外买家看规格", "hook_idea": "先看规格"},
            headers=c["h"],
        )
        .json()
    )
    c["client"].post(f"{base}/topics/{topic['id']}/status", json={"status": "selected"}, headers=c["h"])
    content = c["client"].post(f"{base}/topics/{topic['id']}/content", json={}, headers=c["h"]).json()
    content_base = f"{base}/contents/{content['id']}"
    c["client"].patch(
        content_base,
        json={"platform": "linkedin", "content_type": "carousel"},
        headers=c["h"],
    )
    script = {
        "title": "采购商最关心的三件事",
        "hook": "先看这三个问题",
        "script_sections": [
            {"beat": "问题", "voiceover": "采购先问什么", "visual": "要点位置"},
            {"beat": "证据", "voiceover": "可核验资料", "visual": "证据位置"},
        ],
        "caption": "资料清单",
        "cta": "留言索取清单",
        "target_duration_seconds": 0,
    }
    c["client"].post(f"{content_base}/versions", json={"content_json": script}, headers=c["h"])
    c["client"].post(f"{content_base}/status", json={"status": "ready"}, headers=c["h"])

    plan = c["client"].post(f"{content_base}/generate-production-plan", headers=c["h"])
    assert plan.status_code == 201, plan.text
    detail = plan.json()["plan"]
    assert "目标平台：linkedin" in detail["objective"]
    assert "内容类型：carousel" in detail["objective"]
    assert "制作方案" in detail["title"]

    approved = c["client"].post(f"{base}/plans/{detail['id']}/approve", headers=c["h"])
    assert approved.status_code == 200, approved.text
    task_id = approved.json()["nodes"][0]["task_id"]
    task = c["client"].get(f"{base}/ai-tasks/{task_id}", headers=c["h"]).json()
    assert task["input_json"]["target_platform"] == "linkedin"
    assert task["input_json"]["content_type"] == "carousel"
    assert task["input_json"]["script_mode"] == "carousel"


def test_article_readiness_does_not_require_fixed_length() -> None:
    short_payload = script_logic.normalize(
        {
            "title": "新店员也能完成专业搭配",
            "hook": "最怕顾客站半天，店员一句话说不利索",
            "script_sections": [
                {"beat": "开场", "voiceover": "顾客不知道穿什么，新店员也给不出建议。"},
                {"beat": "结尾", "voiceover": "把情况输进去，马上有方案。"},
            ],
            "target_duration_seconds": 0,
        }
    )
    report = script_logic.completeness(short_payload, content_type="article")
    assert report["ready"] is True
    assert report["blockers"] == []
    assert any("正文偏短" in w for w in report["warnings"])
    assert any("证据位置" in w for w in report["warnings"])
    assert any("行动号召" in w for w in report["warnings"])

    structured_payload = script_logic.normalize(
        {
            "title": "新店员也能完成专业搭配",
            "hook": "最怕顾客站半天，店员一句话说不利索",
            "script_sections": [
                {"beat": "问题", "voiceover": "顾客站半天却没人能接住。", "visual": "证据位置：门店流程截图"},
                {"beat": "做法", "voiceover": "把尺码、场景和预算先整理好。", "visual": "证据位置：品牌资料"},
            ],
            "cta": "留言获取搭配清单",
            "target_duration_seconds": 0,
        }
    )
    structured_report = script_logic.completeness(structured_payload, content_type="article")
    assert structured_report["ready"] is True
    assert structured_report["blockers"] == []


def test_script_normalize_preserves_section_images() -> None:
    payload = script_logic.normalize(
        {
            "title": "带图文章",
            "hook": "先看资料",
            "script_sections": [
                {
                    "beat": "proof",
                    "voiceover": "这里有可核验资料",
                    "visual": "证据位置",
                    "on_screen_text": "规格表",
                    "images": [
                        {
                            "asset_id": "asset-1",
                            "filename": "spec.jpg",
                            "alt": "规格表照片",
                            "caption": "图 1：规格表",
                            "evil": "drop-me",
                        },
                        {"filename": "no-asset-id.jpg"},
                        {"asset_id": "asset-2"},
                    ],
                }
            ],
            "target_duration_seconds": 0,
        }
    )
    images = payload["script_sections"][0]["images"]
    assert len(images) == 2
    assert images[0] == {
        "asset_id": "asset-1",
        "filename": "spec.jpg",
        "alt": "规格表照片",
        "caption": "图 1：规格表",
    }
    assert "evil" not in images[0]
    assert images[1] == {"asset_id": "asset-2", "filename": "", "alt": "", "caption": ""}
