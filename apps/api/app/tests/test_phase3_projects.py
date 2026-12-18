"""Phase 3 — Projects, strategy and the bounded plan engine (workflow B)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.main import app as shared_app

PROFILE_DNA = {
    "positioning": "为 38–50 岁梨形身材职场女性做一次买对的版型顾问店",
    "audience": "38–50 岁职场女性，久坐偏梨形，身高 158–168，常抱怨试了十件没一件合适",
    "value_proposition": "先量体再选衣，并提供版型改造，避免反复退货",
    "brand_voice": ["短句", "先说痛点再给方案"],
    "pain_points": ["试了十件没一件合适"],
    "products_services": ["通勤套装", "版型改造"],
    "content_style": ["店内实拍"],
    "proof_points": [],
    "constraints": ["不承诺瘦身效果", "不出镜"],
    "goals": ["到店客单价提升 30%"],
    "platform_preferences": ["视频号"],
    "identity": {"所在城市": "杭州"},
}


@pytest.fixture()
def client(db):
    return TestClient(shared_app)


def _signup(client: TestClient) -> dict:
    email = f"p{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "主理人", "workspace_name": "远山如"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    return {"client": client, "ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}}


def _brand_with_approved_dna(c: dict) -> str:
    base = f"/api/v1/workspaces/{c['ws']}/brands"
    bid = c["client"].post(base, json={"name": "远山如", "industry": "服装零售"}, headers=c["h"]).json()["id"]
    p = c["client"].post(f"{base}/{bid}/profiles", json={"profile_json": {"dna": PROFILE_DNA, "meta": {}}}, headers=c["h"]).json()
    assert c["client"].post(f"{base}/{bid}/profiles/{p['id']}/approve", json={}, headers=c["h"]).status_code == 200
    return bid


def _project(c: dict, brand_id: str, name: str = "通勤版型号") -> str:
    base = f"/api/v1/workspaces/{c['ws']}/projects"
    r = c["client"].post(
        base,
        json={
            "brand_id": brand_id,
            "name": name,
            "objective": "sales",
            "primary_platform": "shipinhao",
            "success_metrics": ["到店咨询数"],
        },
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


STRATEGY = {
    "goal": "让杭州本地 38–50 岁梨形身材的职场女性认识到「先量体」的价值",
    "audience": "38–50 岁职场女性，久坐偏梨形，试衣反复不合适",
    "positioning_angle": "版型顾问，而不是卖衣服的",
    "message": "不是你不合身，是版型没选对",
    "pillars": [
        {
            "key": "fit-problems",
            "name": "版型踩坑",
            "description": "拆解常见版型问题与身形关系",
            "objective": "education",
            "target_audience": "梨形身材职场女性",
            "formats": ["短视频"],
            "example_angles": ["胯宽不是缺点，是版型不对"],
        },
        {
            "key": "measure-first",
            "name": "先量再买",
            "description": "量体流程与关键数据",
            "objective": "education",
            "target_audience": "不敢网购通勤装的人",
            "formats": ["短视频"],
            "example_angles": ["三个数据决定你该穿什么"],
        },
        {
            "key": "customer-stories",
            "name": "顾客改衣记",
            "description": "真实顾客的改造前后与心路",
            "objective": "awareness",
            "target_audience": "观望中的本地顾客",
            "formats": ["图文"],
            "example_angles": ["她带了十件衣服来店里"],
        },
    ],
    "formats": ["短视频", "图文"],
    "cadence": "每周 2 条短视频 + 1 篇图文",
    "success_metrics": ["需建立基线：到店咨询数", "视频完播率"],
    "risks": ["产能不足", "出镜限制导致素材单一"],
    "assumptions": ["顾客愿意被记录改衣过程"],
    "research_refs": [],
}


def test_project_lifecycle_and_duplicate_name() -> None:
    client = shared_app
    c = _signup(TestClient(client))
    bid = _brand_with_approved_dna(c)
    pid = _project(c, bid)

    dup = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/projects",
        json={"brand_id": bid, "name": "通勤版型号"},
        headers=c["h"],
    )
    assert dup.status_code == 409

    # planning -> paused is illegal
    bad = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{pid}/status", json={"status": "paused"}, headers=c["h"])
    assert bad.status_code == 409

    ok = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{pid}/status", json={"status": "active"}, headers=c["h"])
    assert ok.status_code == 200 and ok.json()["status"] == "active"

    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/projects/{pid}", headers=c["h"]).json()
    assert detail["brand_name"] == "远山如"
    assert detail["brand_dna_version"] == 1


def test_strategy_checks_blocks_and_pillar_sync() -> None:
    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    pid = _project(c, bid)
    base = f"/api/v1/workspaces/{c['ws']}/projects/{pid}"

    v1 = c["client"].post(f"{base}/strategies", json={"strategy_json": STRATEGY}, headers=c["h"])
    assert v1.status_code == 201, v1.text
    s1 = v1.json()
    assert s1["checks"]["ok"] is True
    assert s1["checks"]["pillar_count"] == 3

    approved = c["client"].post(f"{base}/strategies/{s1['id']}/approve", json={}, headers=c["h"])
    assert approved.status_code == 200

    pillars = c["client"].get(f"{base}/pillars", headers=c["h"]).json()["items"]
    assert {p["key"] for p in pillars} == {"fit-problems", "measure-first", "customer-stories"}
    # approving a strategy activates the project
    assert c["client"].get(base, headers=c["h"]).json()["project"]["status"] == "active"

    # v2 drops one pillar and adds another; dropped one is archived, not deleted
    v2_body = {
        **STRATEGY,
        "pillars": [
            STRATEGY["pillars"][0],
            STRATEGY["pillars"][1],
            {**STRATEGY["pillars"][2], "key": "behind-scenes", "name": "店内幕后"},
        ],
    }
    s2 = c["client"].post(f"{base}/strategies", json={"strategy_json": v2_body}, headers=c["h"]).json()
    assert c["client"].post(f"{base}/strategies/{s2['id']}/approve", json={}, headers=c["h"]).status_code == 200

    active = {p["key"] for p in c["client"].get(f"{base}/pillars", headers=c["h"]).json()["items"]}
    archived = {p["key"] for p in c["client"].get(f"{base}/pillars?include_archived=true", headers=c["h"]).json()["items"]}
    assert archived == {"fit-problems", "measure-first", "customer-stories", "behind-scenes"}
    assert active == {"fit-problems", "measure-first", "behind-scenes"}

    statuses = {s["version"]: s["status"] for s in c["client"].get(f"{base}/strategies", headers=c["h"]).json()["items"]}
    assert statuses == {2: "approved", 1: "superseded"}


def test_strategy_without_metrics_is_blocked_but_override_logged() -> None:
    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    pid = _project(c, bid, "无指标项目")
    base = f"/api/v1/workspaces/{c['ws']}/projects/{pid}"

    thin = {**STRATEGY, "success_metrics": []}
    s = c["client"].post(f"{base}/strategies", json={"strategy_json": thin}, headers=c["h"]).json()
    assert s["checks"]["ok"] is False
    assert any("成功指标" in b for b in s["checks"]["blockers"])

    blocked = c["client"].post(f"{base}/strategies/{s['id']}/approve", json={}, headers=c["h"])
    assert blocked.status_code == 409

    forced = c["client"].post(
        f"{base}/strategies/{s['id']}/approve", json={"override_reason": "先定方向，指标本周补"}, headers=c["h"]
    )
    assert forced.status_code == 200
    assert forced.json()["strategy_json"]["approval_override"].startswith("先定方向")


def test_strategy_audience_mismatch_is_blocked() -> None:
    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    pid = _project(c, bid, "受众错位项目")
    base = f"/api/v1/workspaces/{c['ws']}/projects/{pid}"
    wrong = {**STRATEGY, "audience": "Z 世代大学生", "goal": "面向校园男生做潮牌推广"}
    s = c["client"].post(f"{base}/strategies", json={"strategy_json": wrong}, headers=c["h"]).json()
    assert s["checks"]["ok"] is False
    assert any("受众" in b for b in s["checks"]["blockers"])


def test_strategy_requires_approved_brand_dna() -> None:
    c = _signup(TestClient(shared_app))
    base = f"/api/v1/workspaces/{c['ws']}/brands"
    bid = c["client"].post(base, json={"name": "空品牌"}, headers=c["h"]).json()["id"]
    pid = _project(c, bid, "空品牌项目")
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{pid}/strategy/plan", json={}, headers=c["h"])
    assert r.status_code == 409
    assert "Brand DNA" in r.json()["error"]["message"]


def test_workflow_b_plan_gate_and_execution() -> None:
    """Workflow B: plan → human approval → steps execute → optional step skipped with reason."""
    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    pid = _project(c, bid, "工作流 B 项目")
    base = f"/api/v1/workspaces/{c['ws']}/projects/{pid}"

    plan = c["client"].post(f"{base}/strategy/plan", json={"instruction": "重点打版型痛点"}, headers=c["h"])
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert detail["plan"]["status"] == "awaiting_approval"
    assert [n["key"] for n in detail["nodes"]] == ["research", "strategy", "review"]
    # nothing has run yet
    assert all(n["status"] == "pending" for n in detail["nodes"])
    approvals = c["client"].get(f"/api/v1/workspaces/{c['ws']}/approvals?status_filter=pending", headers=c["h"]).json()
    assert approvals["total"] == 1

    # a plan cannot execute before approval
    resumed = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{detail['plan']['id']}/resume", headers=c["h"]).json()
    assert all(n["status"] == "pending" for n in resumed["nodes"])

    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200, run.text
    nodes = {n["key"]: n for n in run.json()["nodes"]}

    assert nodes["research"]["status"] == "skipped"
    assert "PROVIDER_NOT_CONFIGURED" in (nodes["research"]["skipped_reason"] or "") or nodes["research"]["skipped_reason"]
    assert nodes["strategy"]["status"] == "succeeded"
    assert nodes["review"]["status"] == "succeeded"
    assert run.json()["plan"]["status"] == "succeeded"

    # the strategy step consumed the skip reason instead of pretending research happened
    strategy_task = (
        c["client"].get(f"/api/v1/workspaces/{c['ws']}/ai-tasks/{nodes['strategy']['task_id']}", headers=c["h"]).json()
    )
    assert "已跳过" in strategy_task["input_json"]["instruction"]

    # a draft strategy was produced by the artifact sink, but not approved
    strategies = c["client"].get(f"{base}/strategies", headers=c["h"]).json()["items"]
    assert len(strategies) == 1
    assert strategies[0]["status"] == "draft" and strategies[0]["source"] == "ai"
    assert strategies[0]["plan_id"] == detail["plan"]["id"]
    assert c["client"].get(base, headers=c["h"]).json()["current_strategy"] is None


def test_plan_cancel() -> None:
    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    pid = _project(c, bid, "取消计划项目")
    base = f"/api/v1/workspaces/{c['ws']}/projects/{pid}"
    plan = c["client"].post(f"{base}/strategy/plan", json={}, headers=c["h"]).json()
    out = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan['plan']['id']}/cancel", headers=c["h"]).json()
    assert out["plan"]["status"] == "cancelled"
    assert all(n["status"] == "cancelled" for n in out["nodes"])


def test_project_isolation() -> None:
    client = TestClient(shared_app)
    a = _signup(client)
    bid = _brand_with_approved_dna(a)
    pid = _project(a, bid)
    b = _signup(client)
    assert client.get(f"/api/v1/workspaces/{b['ws']}/projects/{pid}", headers=b["h"]).status_code == 404
    assert client.get(f"/api/v1/workspaces/{b['ws']}/projects", headers=b["h"]).json()["total"] == 0


def test_plan_does_not_hang_forever_if_hook_is_lost() -> None:
    """Regression: inline execution finished a node while the plan said 'running' with
    the node still 'queued'. Reconciling must re-drive the plan to a terminal state."""
    from datetime import UTC, datetime, timedelta

    from app.db.session import SessionLocal
    from app.domains.orchestration import engine
    from app.domains.orchestration.models import AgentTaskPlan

    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    pid = _project(c, bid, "心跳回归项目")
    plan = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{pid}/strategy/plan", json={}, headers=c["h"]).json()
    plan_id = plan["plan"]["id"]
    c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{plan_id}/approve", headers=c["h"])

    db = SessionLocal()
    try:
        row = db.get(AgentTaskPlan, __import__("uuid").UUID(plan_id))
        assert row is not None
        # simulate a lost completion hook: running + stale heartbeat + no in-flight nodes
        row.status = "running"
        row.last_progress_at = datetime.now(UTC) - timedelta(seconds=engine.STALE_AFTER_SECONDS + 30)
        db.commit()
        for n in engine.plan_nodes(db, row.id):
            if n.status == "queued":
                n.status = "pending"
        db.commit()
        engine.reconcile_stale_plans(db, row.workspace_id)
        db.refresh(row)
        assert row.status in ("succeeded", "failed")
        assert not any(n.status in ("queued", "running", "pending") for n in engine.plan_nodes(db, row.id))
    finally:
        db.close()


def test_fabricated_citations_are_dropped_from_the_ledger() -> None:
    """Regression: model cited facebook/instagram results it never retrieved."""
    from app.domains.projects.service import validate_citations

    real = "https://zhuanlan.zhihu.com/p/655491690"
    fake = "https://www.facebook.com/watch/hashtag/abc"
    strategy = {"research_refs": [real, fake]}
    unknown = validate_citations(strategy, [real])
    assert unknown == [fake]


def test_source_ledger_keeps_retrieved_sources_when_model_omits_refs() -> None:
    from app.domains.projects.service import collect_sources

    retrieved = [{"url": "https://a.example/x", "origin": "research_step"}]
    ledger = collect_sources({"research_refs": []}, retrieved)
    assert [x["url"] for x in ledger] == ["https://a.example/x"]
    assert ledger[0]["origin"] == "research_step"
    # provider sources keep priority even when the model also cites them
    both = collect_sources({"research_refs": ["https://a.example/x"]}, retrieved)
    assert [x["origin"] for x in both] == ["research_step"]


def test_foreign_trade_project_fields_and_platform_are_structured() -> None:
    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    base = f"/api/v1/workspaces/{c['ws']}/projects"
    r = c["client"].post(
        base,
        json={
            "brand_id": bid,
            "name": "中东经销商 TikTok 线",
            "objective": "leads",
            "primary_platform": "tiktok",
            "market": "middle_east",
            "locale": "ar-SA",
            "buyer_type": "distributor",
            "success_metrics": ["询盘数"],
        },
        headers=c["h"],
    )
    assert r.status_code == 201, r.text
    project = r.json()
    assert project["market"] == "middle_east"
    assert project["locale"] == "ar-SA"
    assert project["buyer_type"] == "distributor"
    detail = c["client"].get(f"{base}/{project['id']}", headers=c["h"]).json()
    assert detail["project"]["primary_platform"] == "tiktok"

    patched = c["client"].patch(
        f"{base}/{project['id']}",
        json={"market": "africa", "buyer_type": "b2b_importer"},
        headers=c["h"],
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["market"] == "africa"
    assert patched.json()["buyer_type"] == "b2b_importer"


def test_unknown_foreign_trade_platform_is_rejected() -> None:
    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    r = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/projects",
        json={"brand_id": bid, "name": "坏平台", "primary_platform": "threads"},
        headers=c["h"],
    )
    assert r.status_code == 422


def test_language_rule_reads_nested_project_section() -> None:
    from app.ai.orchestration.runner import _language_rule

    assert "en-US" in _language_rule({"project": {"project": {"locale": "en-US", "market": "asia"}}})
    assert "外贸项目" in _language_rule({"project": {"project": {"market": "middle_east"}}})
    assert "默认用简体中文" in _language_rule({"project": {"project": {"market": "domestic", "locale": None}}})


def test_foreign_trade_fields_are_in_project_detail() -> None:
    c = _signup(TestClient(shared_app))
    bid = _brand_with_approved_dna(c)
    pid = _project(c, bid, "外贸详情字段")
    detail = c["client"].get(f"/api/v1/workspaces/{c['ws']}/projects/{pid}", headers=c["h"]).json()["project"]
    assert detail["primary_platform"] == "shipinhao"
    assert "market" in detail and "locale" in detail and "buyer_type" in detail
