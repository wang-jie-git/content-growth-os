"""End-to-end guard for Workbench-sourced Brand facts entering real generation.

The Workbench connector stays read-only. Facts only enter generation after a human
copies confirmed values into the Brand, and generated scripts remain draft versions
that a human must review. This suite proves that path with the in-process mock model.
"""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.ai.agent_registry import AGENTS
from app.ai.prompts.templates import PROMPTS, get_prompt
from app.main import create_app

WORK_FACTS = {
    "true_selling_points": ["已核实：可提供英文规格书"],
    "certifications": ["待补：认证编号"],
    "main_markets": ["middle_east", "latam"],
    "typical_buyers": ["进口商", "零售店主"],
    "price_or_moq_note": "待补：对外可确认的 MOQ",
    "proof_sources": ["工作台记录：product:p1"],
    "constraints": ["不得补造认证、销量、评价、经营年限或价格"],
    "notes": "工作台原始字段需人工核实后才能作为品牌事实使用",
}

FOREIGN_DNA = {
    "positioning": "为中东和拉美进口商提供可核验资料的服装供应商",
    "audience": "进口商与零售店主，关注规格资料与交期",
    "value_proposition": "先给可核验规格，再谈下单",
    "brand_voice": ["短句", "先说买家关切"],
    "pain_points": ["资料不完整导致询盘反复"],
    "products_services": ["服装产品线"],
    "content_style": ["产品特写", "规格书镜头"],
    "proof_points": [],
    "constraints": ["不得补造认证、销量、评价、经营年限或价格"],
    "goals": ["获得合格询盘"],
    "platform_preferences": ["instagram", "linkedin"],
    "identity": {"主要市场": "middle_east / latam"},
}

STRATEGY = {
    "goal": "Get qualified buyer inquiries",
    "audience": "进口商与零售店主，关注规格资料与交期",
    "positioning_angle": "Verified specification first",
    "message": "Specification before quotation",
    "pillars": [
        {
            "key": "specs",
            "name": "Specification clarity",
            "description": "Show what buyers can verify",
            "objective": "education",
            "target_audience": "Importers and retail buyers",
            "formats": ["short_video"],
            "example_angles": ["Specification sheet walkthrough"],
        }
    ],
    "formats": ["short_video"],
    "cadence": "Two pieces per week",
    "success_metrics": ["Need baseline: qualified inquiries"],
    "risks": [],
    "assumptions": [],
    "research_refs": [],
}


def test_brand_dna_prompt_v2_guards_workbench_source_fields() -> None:
    assert AGENTS["brand_strategist"].prompt_version == "v2"
    assert "v2" in PROMPTS["brand_dna_generate"]
    prompt = get_prompt("brand_dna_generate", "v2")
    assert "外部工作台连接器提供的原始字段" in prompt
    assert "不得反向补造成品牌事实" in prompt
    assert "工作台来源记录只能说明来源，不能替代证书或客户确认" in prompt
    interview_prompt = get_prompt("brand_interview_turn", "v2")
    assert "只是线索" in interview_prompt
    assert "一次只问一个问题" in interview_prompt


def test_confirmed_workbench_facts_reach_generation_and_stay_human_gated() -> None:
    client = TestClient(create_app())
    email = f"ft{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "correct-horse-1",
            "display_name": "外贸主理人",
            "workspace_name": "外贸品牌验证",
        },
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    base = f"/api/v1/workspaces/{ws}"

    brand = client.post(
        f"{base}/brands",
        json={
            "name": "Aurora Export",
            "industry": "apparel",
            "website": "https://aurora.example",
            "facts": WORK_FACTS,
        },
        headers=h,
    )
    assert brand.status_code == 201, brand.text
    brand_id = brand.json()["id"]

    profile = client.post(
        f"{base}/brands/{brand_id}/profiles",
        json={"profile_json": {"dna": FOREIGN_DNA, "meta": {}}},
        headers=h,
    )
    assert profile.status_code == 201, profile.text
    approved = client.post(
        f"{base}/brands/{brand_id}/profiles/{profile.json()['id']}/approve",
        json={},
        headers=h,
    )
    assert approved.status_code == 200, approved.text

    project = client.post(
        f"{base}/projects",
        json={
            "brand_id": brand_id,
            "name": "中东拉美询盘",
            "objective": "leads",
            "primary_platform": "linkedin",
            "market": "middle_east",
            "locale": "en-US",
            "buyer_type": "b2b_importer",
        },
        headers=h,
    )
    assert project.status_code == 201, project.text
    project_id = project.json()["id"]

    strategy = client.post(
        f"{base}/projects/{project_id}/strategies",
        json={"strategy_json": STRATEGY},
        headers=h,
    )
    assert strategy.status_code == 201, strategy.text
    strategy_approve = client.post(
        f"{base}/projects/{project_id}/strategies/{strategy.json()['id']}/approve",
        json={},
        headers=h,
    )
    assert strategy_approve.status_code == 200, strategy_approve.text

    topic = client.post(
        f"{base}/projects/{project_id}/topics",
        json={"title": "Specification sheet walkthrough", "premise": "Buyers need verifiable specs", "hook_idea": "Specs first"},
        headers=h,
    )
    assert topic.status_code == 201, topic.text
    topic_id = topic.json()["id"]
    assert client.post(f"{base}/topics/{topic_id}/status", json={"status": "selected"}, headers=h).status_code == 200

    content = client.post(f"{base}/topics/{topic_id}/content", json={}, headers=h)
    assert content.status_code == 201, content.text
    content_id = content.json()["id"]

    plan = client.post(f"{base}/contents/{content_id}/generate-script", headers=h)
    assert plan.status_code == 201, plan.text
    plan_id = plan.json()["plan"]["id"]
    assert plan.json()["plan"]["status"] == "awaiting_approval"

    approve = client.post(f"{base}/plans/{plan_id}/approve", headers=h)
    assert approve.status_code == 200, approve.text
    assert approve.json()["nodes"][0]["status"] == "succeeded"

    detail = client.get(f"{base}/plans/{plan_id}", headers=h).json()
    task_id = detail["nodes"][0]["task_id"]
    task = client.get(f"{base}/ai-tasks/{task_id}", headers=h).json()
    assert task["status"] == "succeeded"
    assert task["prompt_version"] == "v1"

    runs = client.get(f"{base}/ai-tasks/{task_id}/runs", headers=h).json()["items"]
    assert runs
    snapshot = runs[0]["context_snapshot"]["sections"]
    brand_section = next(s for s in snapshot if s["key"] == "brand")
    assert brand_section["status"] == "loaded"
    brand_summary = brand_section["summary"]
    assert brand_summary["facts"]["true_selling_points"] == WORK_FACTS["true_selling_points"]
    assert brand_summary["facts"]["main_markets"] == WORK_FACTS["main_markets"]
    assert brand_summary["facts"]["proof_sources"] == WORK_FACTS["proof_sources"]
    assert brand_summary["current_dna"]["audience"] == FOREIGN_DNA["audience"]

    project_section = next(s for s in snapshot if s["key"] == "project")
    assert project_section["status"] == "loaded"
    assert project_section["summary"]["project"]["locale"] == "en-US"
    assert project_section["summary"]["project"]["market"] == "middle_east"

    versions = client.get(f"{base}/contents/{content_id}/versions", headers=h).json()
    assert versions["total"] == 2
    assert versions["items"][0]["source"] == "ai"
    detail = client.get(f"{base}/contents/{content_id}", headers=h).json()
    assert detail["content"]["status"] in ("draft", "ready")



def test_foreign_workbench_script_prompt_uses_platform_and_shape() -> None:
    assert AGENTS["script_writer"].prompt_version == "v1"
    prompt = get_prompt("script_generate", "v1")
    assert "content_type / script_mode / target_platform" in prompt
    assert "carousel / image_text" in prompt
    assert "article / long_post" in prompt
    assert "TikTok / Reels" in prompt
    assert "LinkedIn" in prompt
    assert "不得编造认证、销量" in prompt
    assert "不按固定字数或固定小节数设硬门槛" in prompt
    assert "证据位置与行动号召" in prompt


def test_foreign_production_prompt_is_shape_aware() -> None:
    assert AGENTS["production_director"].prompt_version == "v2"
    prompt = get_prompt("production_plan", "v2")
    assert "content_type / script_mode / target_platform" in prompt
    assert "carousel / image_text" in prompt
    assert "article / long_post" in prompt
    assert "LinkedIn" in prompt or "TikTok" in prompt or "外贸场景" in prompt
    assert "严禁编造认证、销量" in prompt
