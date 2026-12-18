"""Phase 2 — Brand Center: versioning, approval invariant, restore, isolation, AI artifact."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(db):
    return TestClient(create_app())


def _signup(client: TestClient) -> dict:
    email = f"b{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"token": token, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


def _create_brand(c: dict, name: str = "远山如") -> str:
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/brands", json={"name": name, "industry": "服装零售"}, headers=c["h"])
    assert r.status_code == 201, r.text
    return r.json()["id"]


PROFILE = {
    "dna": {
        "positioning": "为 35+ 职场女性做「一次买对」的版型顾问店",
        "audience": "38–50 岁职场女性，身高 158–168，久坐偏梨形",
        "value_proposition": "先量体再选衣，避免试十件退八件",
        "brand_voice": ["短句", "先说痛点再给方案", "不用「高级感」这类空词"],
        "pain_points": ["试了十件没一件合适"],
        "products_services": ["通勤套装", "版型改造服务"],
        "content_style": ["店内实拍", "一镜到底的量体过程"],
        "proof_points": [],
        "constraints": ["不承诺瘦身效果"],
        "goals": ["到店客单价提升 30%"],
        "platform_preferences": ["视频号", "小红书"],
        "identity": {"所在城市": "杭州"},
    },
    "meta": {},
}


@pytest.fixture()
def ws_client(client: TestClient) -> dict:
    c = _signup(client)
    c["client"] = client
    return c


def test_brand_crud_and_duplicate_name(ws_client: dict) -> None:
    c = ws_client
    bid = _create_brand(c)
    dup = c["client"].post(f"/api/v1/workspaces/{c['ws']}/brands", json={"name": "远山如"}, headers=c["h"])
    assert dup.status_code == 409

    r = c["client"].patch(f"/api/v1/workspaces/{c['ws']}/brands/{bid}", json={"description": "自营女装"}, headers=c["h"])
    assert r.status_code == 200 and r.json()["description"] == "自营女装"

    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/brands/{bid}/archive", headers=c["h"])
    assert r.status_code == 200 and r.json()["status"] == "archived"
    # archived brand cannot accept new profile versions
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/brands/{bid}/profiles", json={"profile_json": PROFILE}, headers=c["h"])
    assert r.status_code == 409


def test_profile_versioning_approval_invariant_and_restore(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}/brands"
    bid = _create_brand(c)

    v1 = c["client"].post(f"{base}/{bid}/profiles", json={"profile_json": PROFILE}, headers=c["h"])
    assert v1.status_code == 201, v1.text
    v1 = v1.json()
    assert v1["version"] == 1 and v1["status"] == "draft"
    assert v1["completeness"]["ready"] is True

    # approving v1 makes it canonical
    a1 = c["client"].post(f"{base}/{bid}/profiles/{v1['id']}/approve", json={}, headers=c["h"])
    assert a1.status_code == 200 and a1.json()["status"] == "approved"

    # a new draft version, approved → v1 must become superseded (single canonical version)
    v2_json = {**PROFILE, "dna": {**PROFILE["dna"], "positioning": "新的定位表述"}}
    v2 = c["client"].post(f"{base}/{bid}/profiles", json={"profile_json": v2_json}, headers=c["h"]).json()
    assert v2["version"] == 2
    a2 = c["client"].post(f"{base}/{bid}/profiles/{v2['id']}/approve", json={}, headers=c["h"])
    assert a2.status_code == 200

    profiles = c["client"].get(f"{base}/{bid}/profiles", headers=c["h"]).json()["items"]
    approved = [p for p in profiles if p["status"] == "approved"]
    assert len(approved) == 1 and approved[0]["version"] == 2
    assert [p["status"] for p in profiles if p["version"] == 1] == ["superseded"]

    # approved versions are immutable
    frozen = c["client"].patch(f"{base}/{bid}/profiles/{v2['id']}", json={"profile_json": PROFILE}, headers=c["h"])
    assert frozen.status_code == 409

    # restore is non-destructive: creates v3 draft pointing back at v1
    r3 = c["client"].post(f"{base}/{bid}/profiles/{v1['id']}/restore", headers=c["h"])
    assert r3.status_code == 201
    v3 = r3.json()
    assert v3["version"] == 3 and v3["status"] == "draft" and v3["restored_from_id"] == v1["id"]
    assert v3["profile_json"]["dna"]["positioning"] == PROFILE["dna"]["positioning"]
    # v1 still exists, untouched
    assert c["client"].get(f"{base}/{bid}/profiles", headers=c["h"]).json()["total"] == 3


def test_approval_gate_requires_override_reason(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}/brands"
    bid = _create_brand(c, "不完整品牌")
    thin = {"dna": {"positioning": ""}, "meta": {}}
    p = c["client"].post(f"{base}/{bid}/profiles", json={"profile_json": thin}, headers=c["h"]).json()
    assert p["completeness"]["ready"] is False
    assert set(p["completeness"]["essential_missing"]) >= {"定位", "目标受众", "价值主张"}

    blocked = c["client"].post(f"{base}/{bid}/profiles/{p['id']}/approve", json={}, headers=c["h"])
    assert blocked.status_code == 409
    assert "essential_missing" in blocked.json()["error"]["details"]

    forced = c["client"].post(
        f"{base}/{bid}/profiles/{p['id']}/approve", json={"override_reason": "试点阶段先上线，周内补齐"}, headers=c["h"]
    )
    assert forced.status_code == 200
    assert forced.json()["profile_json"]["meta"]["approval_override"].startswith("试点阶段")


def test_interview_skip_and_answer(ws_client: dict) -> None:
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}/brands"
    bid = _create_brand(c, "访谈品牌")
    i = c["client"].get(f"{base}/{bid}/interview", headers=c["h"]).json()
    assert i["total"] >= 6 and i["answered"] == 0

    r = c["client"].post(
        f"{base}/{bid}/interview/answers",
        json={"question_key": "pain", "answer": "试了十件没一件合适"},
        headers=c["h"],
    )
    assert r.status_code == 200 and r.json()["answered"] == 1

    # clearing an answer removes it (skip semantics)
    r = c["client"].post(f"{base}/{bid}/interview/answers", json={"question_key": "pain", "answer": ""}, headers=c["h"])
    assert r.json()["answered"] == 0

    bad = c["client"].post(f"{base}/{bid}/interview/answers", json={"question_key": "nonsense", "answer": "x"}, headers=c["h"])
    assert bad.status_code == 422


def test_brand_isolation(ws_client: dict, client: TestClient) -> None:
    a = ws_client
    bid = _create_brand(a)
    b = _signup(client)
    r = client.get(f"/api/v1/workspaces/{b['ws']}/brands/{bid}", headers=b["h"])
    assert r.status_code == 404
    r = client.get(f"/api/v1/workspaces/{b['ws']}/brands", headers=b["h"])
    assert r.json()["total"] == 0


def test_ai_dna_generation_creates_draft_only(ws_client: dict) -> None:
    """Workflow A: AI produces a draft version; nothing becomes canonical without approval."""
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}/brands"
    bid = _create_brand(c, "AI 品牌")
    c["client"].post(f"{base}/{bid}/interview/answers", json={"question_key": "pain", "answer": "找不到合身版型"}, headers=c["h"])

    ctx = c["client"].get(f"{base}/{bid}/context-preview", headers=c["h"]).json()["context"]
    assert ctx["brand"]["name"] == "AI 品牌"
    assert ctx["interview"][0]["answer"] == "找不到合身版型"

    r = c["client"].post(f"{base}/{bid}/generate-dna", json={}, headers=c["h"])
    assert r.status_code == 202, r.text
    task = c["client"].get(f"/api/v1/workspaces/{c['ws']}/ai-tasks/{r.json()['task_id']}", headers=c["h"]).json()
    assert task["status"] == "succeeded", task
    assert task["artifact_type"] == "brand_profile_draft"

    profiles = c["client"].get(f"{base}/{bid}/profiles", headers=c["h"]).json()["items"]
    assert len(profiles) == 1
    draft = profiles[0]
    assert draft["source"] == "ai" and draft["status"] == "draft" and draft["task_id"] == task["id"]
    # completed interview data reached the prompt (via the Context Builder brand section)
    runs = c["client"].get(f"/api/v1/workspaces/{c['ws']}/ai-tasks/{task['id']}/runs", headers=c["h"]).json()["items"]
    section_keys = [s["key"] for s in runs[0]["context_snapshot"]["sections"]]
    assert "brand" in section_keys, section_keys
    brand_section = next(s for s in runs[0]["context_snapshot"]["sections"] if s["key"] == "brand")
    assert brand_section["status"] == "loaded"

    detail = c["client"].get(f"{base}/{bid}", headers=c["h"]).json()
    assert detail["current_profile"] is None
    assert detail["latest_profile"]["id"] == draft["id"]

    # diff against canonical (none yet) lists every differing section
    diff = c["client"].get(f"{base}/{bid}/profiles/{draft['id']}/diff", headers=c["h"]).json()
    assert diff["total"] > 0


def test_brand_create_accepts_human_confirmed_facts(ws_client: dict) -> None:
    c = ws_client
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/brands",
        json={
            "name": "新建即带事实",
            "industry": "户外用品",
            "facts": {"true_selling_points": ["已核实：防水面料"], "certifications": []},
        },
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    assert r.json()["facts"]["true_selling_points"] == ["已核实：防水面料"]


def test_brand_facts_patch_merge_and_prompt_context(ws_client: dict) -> None:
    """Human-entered facts are editable, merged, and visible to prompt context."""
    c = ws_client
    base = f"/api/v1/workspaces/{c['ws']}/brands"
    bid = _create_brand(c, "外贸事实品牌")

    first = c["client"].patch(
        f"{base}/{bid}",
        json={
            "facts": {
                "true_selling_points": ["小批量快反", "可提供英文规格书"],
                "certifications": ["待补"],
            }
        },
        headers=c["h"],
    )
    assert first.status_code == 200, first.text
    assert first.json()["facts"]["true_selling_points"] == ["小批量快反", "可提供英文规格书"]

    second = c["client"].patch(
        f"{base}/{bid}",
        json={"facts": {"main_markets": ["中东", "拉美"], "true_selling_points": ["已核实：30 天交期"]}},
        headers=c["h"],
    )
    assert second.status_code == 200, second.text
    facts = second.json()["facts"]
    assert facts["certifications"] == ["待补"]
    assert facts["main_markets"] == ["中东", "拉美"]
    assert facts["true_selling_points"] == ["已核实：30 天交期"]

    detail = c["client"].get(f"{base}/{bid}", headers=c["h"]).json()
    assert detail["brand"]["facts"] == facts

    ctx = c["client"].get(f"{base}/{bid}/context-preview", headers=c["h"]).json()["context"]
    assert ctx["facts"] == facts

    cleared = c["client"].patch(
        f"{base}/{bid}",
        json={"facts": {"certifications": None}},
        headers=c["h"],
    )
    assert cleared.status_code == 200, cleared.text
    assert "certifications" not in cleared.json()["facts"]
    assert cleared.json()["facts"]["main_markets"] == ["中东", "拉美"]
