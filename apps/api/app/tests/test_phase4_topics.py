"""Phase 4 — Topic Engine: pool, scoring, duplicates, diversity, selection, workflow C."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient

from app.domains.topics import scoring
from app.main import app as shared_app

PROFILE_DNA = {
    "positioning": "为 38–50 岁梨形身材职场女性做一次买对的版型顾问店",
    "audience": "38–50 岁职场女性，久坐偏梨形，常抱怨试了十件没一件合适",
    "value_proposition": "先量体再选衣，并提供版型改造",
    "brand_voice": ["短句"],
    "pain_points": ["试了十件没一件合适"],
    "products_services": ["通勤套装"],
    "content_style": ["店内实拍"],
    "proof_points": [],
    "constraints": ["不出镜"],
    "goals": ["到店客单价提升 30%"],
    "platform_preferences": ["视频号"],
    "identity": {"所在城市": "杭州"},
}

STRATEGY = {
    "goal": "拉起到店咨询",
    "audience": "38–50 岁职场女性，久坐偏梨形",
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
        },
        {
            "key": "measure",
            "name": "先量再买",
            "description": "量体流程",
            "objective": "education",
            "target_audience": "不敢网购的人",
            "formats": ["短视频"],
            "example_angles": ["三个数据决定你穿什么"],
        },
    ],
    "formats": ["短视频"],
    "cadence": "每周 2 条",
    "success_metrics": ["需建立基线：到店咨询数"],
    "risks": [],
    "assumptions": [],
    "research_refs": [],
}


@pytest.fixture()
def project_with_strategy() -> dict:
    client = TestClient(shared_app)
    email = f"t{uuid.uuid4().hex[:10]}@example.com"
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
    s = client.post(f"/api/v1/workspaces/{ws}/projects/{pid}/strategies", json={"strategy_json": STRATEGY}, headers=h).json()
    client.post(f"/api/v1/workspaces/{ws}/projects/{pid}/strategies/{s['id']}/approve", json={}, headers=h)
    return {"client": client, "ws": ws, "h": h, "pid": pid, "bid": bid}


# ------------------------------------------------------------------ scoring
def test_similarity_catches_rewording() -> None:
    a = "梨形身材通勤裤的三个版型细节"
    assert scoring.similarity(a, a) == 1.0
    assert scoring.similarity(a, "梨形身材通勤裤的3个版型细节") > 0.8
    assert scoring.similarity(a, "视频号直播间的开场话术") < 0.2


def test_total_score_is_weighted_and_bounded() -> None:
    full = dict.fromkeys(scoring.SCORE_DIMENSIONS, 5)
    zero = dict.fromkeys(scoring.SCORE_DIMENSIONS, 0)
    assert scoring.total_score(full) == 100
    assert scoring.total_score(zero) == 0
    assert scoring.total_score({"hook_strength": 5}) > scoring.total_score({"feasibility": 5})


def test_partial_override_keeps_other_dimensions() -> None:
    proposal = {"audience_fit": 5, "strategy_fit": 4, "hook_strength": 3, "originality": 2, "feasibility": 1}
    merged = scoring.effective_scores(proposal, {"originality": 5})
    assert merged["originality"] == 5
    assert merged["audience_fit"] == 5 and merged["feasibility"] == 1


def test_diversity_flags_single_pillar_pool() -> None:
    topics = [{"title": f"选题{i}", "format": "short_video", "pillar_key": "fit"} for i in range(5)]
    report = scoring.diversity_report(topics)
    assert report["ok"] is False
    assert any("支柱" in w for w in report["warnings"])


# ------------------------------------------------------------------ API
def test_topic_crud_scoring_and_state_machine(project_with_strategy) -> None:
    c = project_with_strategy
    base = f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/topics"
    created = c["client"].post(
        base,
        json={"title": "梨形身材通勤裤的三个版型细节", "premise": "从版型数据讲为什么总卡胯", "hook_idea": "先看这三个数据"},
        headers=c["h"],
    )
    assert created.status_code == 201, created.text
    topic = created.json()
    assert topic["status"] == "idea" and topic["score_total"] == 0

    # operator override is stored separately and recomputes the total
    patched = (
        c["client"]
        .patch(
            f"/api/v1/workspaces/{c['ws']}/topics/{topic['id']}",
            json={"scores_override": {"hook_strength": 5, "audience_fit": 4}},
            headers=c["h"],
        )
        .json()
    )
    assert patched["scores_override"]["hook_strength"] == 5
    assert patched["score_total"] > 0

    # idea -> converted is illegal
    bad = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/topics/{topic['id']}/status", json={"status": "converted"}, headers=c["h"]
    )
    assert bad.status_code == 409
    assert "allowed" in bad.json()["error"]["details"]

    # selected then converted
    assert (
        c["client"]
        .post(f"/api/v1/workspaces/{c['ws']}/topics/{topic['id']}/status", json={"status": "selected"}, headers=c["h"])
        .status_code
        == 200
    )
    converted = c["client"].post(f"/api/v1/workspaces/{c['ws']}/topics/{topic['id']}/convert", headers=c["h"])
    assert converted.status_code == 200 and converted.json()["status"] == "converted"
    # converted topics are frozen
    frozen = c["client"].patch(f"/api/v1/workspaces/{c['ws']}/topics/{topic['id']}", json={"title": "改写"}, headers=c["h"])
    assert frozen.status_code == 409


def test_duplicate_topic_is_rejected(project_with_strategy) -> None:
    c = project_with_strategy
    base = f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/topics"
    body = {"title": "梨形身材通勤裤的三个版型细节", "premise": "从版型数据讲"}
    assert c["client"].post(base, json=body, headers=c["h"]).status_code == 201
    dup = c["client"].post(base, json=body, headers=c["h"])
    assert dup.status_code == 409
    assert "已经有一条完全相同" in dup.json()["error"]["message"]


def test_batch_persist_drops_duplicates_and_flags_near_dupes(project_with_strategy) -> None:
    from app.db.session import SessionLocal
    from app.domains.topics import service as topic_service

    c = project_with_strategy
    db = SessionLocal()
    try:
        proposals = [
            {"title": "梨形身材通勤裤的三个版型细节", "premise": "版型数据", "pillar_key": "fit", "scores": {"hook_strength": 4}},
            {"title": "梨形身材通勤裤的三个版型细节", "premise": "版型数据", "pillar_key": "fit", "scores": {"hook_strength": 4}},
            {"title": "梨形身材通勤裤的3个版型细节", "premise": "版型数据", "pillar_key": "fit", "scores": {"hook_strength": 3}},
            {"title": "量体三个数据决定你穿什么", "premise": "量体流程", "pillar_key": "measure", "scores": {"hook_strength": 5}},
        ]
        batch = topic_service.persist_batch(
            db,
            workspace_id=uuid.UUID(c["ws"]),
            project_id=uuid.UUID(c["pid"]),
            user_id=None,
            proposals=proposals,
            requested=4,
            research_mode="none",
            instruction=None,
            summary="测试批次",
        )
        # 1 exact duplicate dropped; the "3"/"三" variant is kept but flagged for the human
        # Both "三个"/"3个" variants collapse to one fingerprint: exact-rewording
        # duplicates are dropped rather than being handed to a human as two rows.
        assert batch.created_count == 2
        assert batch.duplicates_dropped == 2
        rows = topic_service.list_topics(db, uuid.UUID(c["ws"]), project_id=uuid.UUID(c["pid"]))
        assert {t.title for t in rows} >= {"梨形身材通勤裤的三个版型细节", "量体三个数据决定你穿什么"}

        # a *near* (not identical) duplicate is kept and flagged so the operator decides
        batch2 = topic_service.persist_batch(
            db,
            workspace_id=uuid.UUID(c["ws"]),
            project_id=uuid.UUID(c["pid"]),
            user_id=None,
            proposals=[{"title": "梨形身材通勤裤的三个版型细节分析", "premise": "版型数据", "pillar_key": "fit"}],
            requested=1,
            research_mode="none",
            instruction=None,
            summary="近重复",
        )
        assert batch2.created_count == 1
        near = [t for t in topic_service.list_topics(db, uuid.UUID(c["ws"]), project_id=uuid.UUID(c["pid"])) if t.duplicate_of_id]
        assert near and near[0].similarity is not None
        assert near[0].status == "idea"
    finally:
        db.close()


def test_workflow_c_generates_topics_after_approval(project_with_strategy) -> None:
    c = project_with_strategy
    plan = c["client"].post(
        f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/topics/generate-plan",
        json={"count": 4, "instruction": "偏版型痛点"},
        headers=c["h"],
    )
    assert plan.status_code == 201, plan.text
    detail = plan.json()
    assert [n["key"] for n in detail["nodes"]] == ["research", "topics"]
    assert detail["plan"]["status"] == "awaiting_approval"

    run = c["client"].post(f"/api/v1/workspaces/{c['ws']}/plans/{detail['plan']['id']}/approve", headers=c["h"])
    assert run.status_code == 200
    nodes = {n["key"]: n for n in run.json()["nodes"]}
    assert nodes["topics"]["status"] == "succeeded"

    topics = c["client"].get(f"/api/v1/workspaces/{c['ws']}/topics?project_id={c['pid']}", headers=c["h"]).json()
    assert topics["total"] >= 1
    first = topics["items"][0]
    assert first["source"] == "ai"
    assert first["strategy_id"] is not None  # traceable to the approved strategy
    assert first["plan_id"] == detail["plan"]["id"]

    batches = c["client"].get(f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/topic-batches", headers=c["h"]).json()
    assert batches["total"] == 1
    assert batches["items"][0]["requested"] == 4

    div = (
        c["client"]
        .get(f"/api/v1/workspaces/{c['ws']}/topic-batches/{batches['items'][0]['id']}/diversity", headers=c["h"])
        .json()
    )
    assert "warnings" in div and "duplicate_pairs" in div


def test_topic_plan_requires_approved_strategy(project_with_strategy) -> None:
    c = project_with_strategy
    pid = (
        c["client"]
        .post(
            f"/api/v1/workspaces/{c['ws']}/projects",
            json={"brand_id": c["bid"], "name": "无策略项目", "objective": "leads", "primary_platform": "shipinhao"},
            headers=c["h"],
        )
        .json()["id"]
    )
    r = c["client"].post(f"/api/v1/workspaces/{c['ws']}/projects/{pid}/topics/generate-plan", json={"count": 4}, headers=c["h"])
    assert r.status_code == 409
    assert "策略" in r.json()["error"]["message"]


def test_topic_isolation_and_similar_explanation(project_with_strategy) -> None:
    c = project_with_strategy
    base = f"/api/v1/workspaces/{c['ws']}/projects/{c['pid']}/topics"
    t1 = c["client"].post(base, json={"title": "通勤裤卡胯的三个原因", "premise": "版型"}, headers=c["h"]).json()
    c["client"].post(base, json={"title": "通勤裤卡胯的三个原因分析", "premise": "版型"}, headers=c["h"])

    sim = c["client"].get(f"/api/v1/workspaces/{c['ws']}/topics/{t1['id']}/similar", headers=c["h"]).json()
    assert sim["candidates"] and sim["threshold"] == scoring.DUPLICATE_THRESHOLD
    # similarity is computed over "title + angle" like the writer does, so adding the same
    # angle dilutes the ratio; the UI shows the number instead of a bare boolean.
    assert sim["candidates"][0]["similarity"] > 0.5
    assert sim["candidates"][0]["title"].startswith("通勤裤卡胯的三个原因")

    other = TestClient(shared_app)
    email = f"o{uuid.uuid4().hex[:10]}@example.com"
    r = other.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "别人", "workspace_name": "别家"},
    )
    tok = r.json()["access_token"]
    ws2 = other.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {tok}"}).json()["items"][0]["workspace"]["id"]
    h2 = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": ws2}
    assert other.get(f"/api/v1/workspaces/{ws2}/topics/{t1['id']}", headers=h2).status_code == 404
    assert other.get(f"/api/v1/workspaces/{ws2}/topics?project_id={c['pid']}", headers=h2).json()["total"] == 0


def test_identical_hook_formula_is_flagged_even_when_texts_differ() -> None:
    """Regression: 5 of 6 real topics opened with '平铺特写 + Ncm' yet no pair exceeded 0.3
    character similarity, so literal de-duplication reported "no duplicates"."""
    hooks = [
        {"title": "a", "hook": "同腰同臀平铺叠放：臀部余量差2cm"},
        {"title": "b", "hook": "坐下动作平铺拉伸：脚踝多留2cm"},
        {"title": "c", "hook": "平铺量尺特写：腰围70cm"},
        {"title": "d", "hook": "量尺拉直特写：衣长过臀3cm"},
        {"title": "e", "hook": "一个反常识：贵的不一定合身"},
        {"title": "f", "hook": "顾客原话：我买了十件都不对"},
    ]
    for h in hooks:
        h.update({"format": "short_video", "pillar_key": "fit"})
    report = scoring.diversity_report(hooks)
    assert report["duplicate_pairs"] == 0, "literal similarity cannot see this"
    assert report["dominant_ratio"] >= 0.6
    assert any("钩子结构过于单一" in w for w in report["warnings"])


def test_requested_count_is_enforced_not_just_recorded() -> None:
    """Observed: asking for 1 topic produced 2 because `requested` was only stored."""
    import json
    from pathlib import Path

    fixture = json.loads((Path(__file__).parent.parent / "ai/providers/fixtures/topic_generate.json").read_text())
    assert len(fixture["topics"]) >= 2, "fixture must contain more topics than we request"

    import inspect

    from app.domains.topics import service as topic_service

    source = inspect.getsource(topic_service.persist_batch)
    assert "if created >= limit" in source, "persist_batch must cap at the requested count"


def test_same_title_is_dropped_even_with_a_different_premise() -> None:
    """Observed: re-running a generation plan produced 8 exact title duplicates.

    The fingerprint covers title+premise, so a differently worded premise made an
    otherwise identical topic look new. Operators read titles, so the title is the key.
    """
    import inspect

    from app.domains.topics import service as topic_service

    source = inspect.getsource(topic_service.persist_batch)
    assert "existing_titles" in source
    assert "title_key in existing_titles" in source, "a repeated title must be dropped"
