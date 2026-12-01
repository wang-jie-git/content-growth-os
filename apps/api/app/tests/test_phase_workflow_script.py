"""Workflow D and AI script-targeting regression tests (split from the long Phase 5 suite)."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app as shared_app

PROFILE_DNA = {
    "positioning": "版型顾问店",
    "audience": "38–50 岁职场女性，久坐偏梨形",
    "value_proposition": "先量体再选衣",
    "brand_voice": ["短句"],
    "pain_points": ["试了十件没一件合适"],
    "products_services": ["通勤套装"],
    "content_style": ["店内实拍"],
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


def _content_ctx() -> dict:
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


def test_workflow_d_writes_a_new_version() -> None:
    c = _content_ctx()
    content = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{c['topic']['id']}/content", json={}, headers=c["h"]).json()
    base = f"/api/v1/workspaces/{c['ws']}/contents/{content['id']}"

    plan = c["client"].post(f"{base}/generate-script", headers=c["h"])
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert detail["plan"]["status"] == "awaiting_approval"
    assert [n["key"] for n in detail["nodes"]] == ["script"]

    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200
    assert run.json()["nodes"][0]["status"] == "succeeded"

    versions = c["client"].get(f"{base}/versions", headers=c["h"]).json()
    assert versions["total"] == 2
    newest = versions["items"][0]
    assert newest["source"] == "ai"
    assert newest["content_json"]["script_sections"], "AI 必须产出分段脚本"
