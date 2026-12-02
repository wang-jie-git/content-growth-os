"""ADR-0029: bounded, truthful context citations for lexical knowledge retrieval."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.ai.orchestration.context_builder import summarize_context_value
from app.domains.knowledge import retrieval_trace
from app.main import app as shared_app


def _item(title: str) -> dict:
    return {
        "id": str(uuid.uuid4()),
        "title": title,
        "body": "body",
        "scope_type": "workspace",
        "category": "creative",
        "confidence": "low",
        "source_type": "manual",
        "approved_at": "2026-01-01T00:00:00+00:00",
        "expires_at": None,
    }


def test_cite_is_bounded_and_reports_omissions() -> None:
    summary = retrieval_trace.cite([_item(f"K{i}") for i in range(12)], "  通勤裤 配色 ")

    assert len(summary["items"]) == retrieval_trace.MAX_CITED_ITEMS
    assert summary["total_available"] == 12
    assert summary["not_included"] == 4
    assert summary["ranking_query"] == "通勤裤 配色"
    assert summary["retrieval"] == "lexical"
    assert "body" not in summary["items"][0]
    assert "未带入 4 条" in retrieval_trace.note(summary)


def test_citation_view_does_not_invent_a_total_when_scan_window_is_full() -> None:
    summary = retrieval_trace.cite(
        [_item(f"K{i}") for i in range(retrieval_trace.ACTIVE_SCAN_LIMIT)],
        truncated=True,
    )

    assert len(summary["items"]) == retrieval_trace.MAX_CITED_ITEMS
    assert summary["not_included"] is None
    assert summary["truncated"] is True
    assert "未带入数量未知" in retrieval_trace.note(summary)


def test_summary_helper_keeps_the_default_item_cap_for_other_sections() -> None:
    assert len(summarize_context_value([{"i": i} for i in range(12)])) == 8


def _task_fixture() -> tuple[TestClient, dict, str, str, str]:
    client = TestClient(shared_app)
    email = f"trace{uuid.uuid4().hex[:10]}@example.com"
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "correct-horse-1", "display_name": "追踪", "workspace_name": "追踪"},
    )
    token = r.json()["access_token"]
    ws = client.get("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}).json()["items"][0]["workspace"]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": ws}
    brand = client.post(f"/api/v1/workspaces/{ws}/brands", json={"name": "追踪品牌"}, headers=h).json()["id"]
    project = client.post(
        f"/api/v1/workspaces/{ws}/projects",
        json={"brand_id": brand, "name": "追踪项目", "objective": "leads", "primary_platform": "douyin"},
        headers=h,
    ).json()["id"]
    return client, h, ws, project, brand


def _create_knowledge(client: TestClient, h: dict, ws: str, title: str) -> dict:
    r = client.post(
        f"/api/v1/workspaces/{ws}/knowledge",
        json={"scope_type": "workspace", "category": "creative", "title": title, "body": "经验正文", "confidence": "low"},
        headers=h,
    )
    assert r.status_code == 201, r.text
    return r.json()


@pytest.mark.parametrize("extra", [{}, {"user_instruction": "通勤裤 配色"}])
def test_prompt_and_snapshot_share_bounded_citation_view(extra: dict) -> None:
    from app.db.session import SessionLocal
    from app.domains.ai_runtime.models import AgentTaskRun

    client, h, ws, project, brand = _task_fixture()
    keep = []
    for i in range(9):
        item = _create_knowledge(client, h, ws, f"通勤裤 配色 经验{i}")
        keep.append(item["id"])
        client.post(f"/api/v1/workspaces/{ws}/knowledge/{item['id']}/status", json={"status": "approved"}, headers=h)
    # A literal query must be respected and still bounded; the response should cite
    # only items that actually reached the prompt.
    input_json = {"project_id": project, "brand_id": brand, "instruction": "整理经验", **extra}
    created = client.post(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        json={"task_type": "knowledge_extraction", "project_id": project, "input": input_json},
        headers=h,
    )
    assert created.status_code == 202, created.text
    assert created.json()["status"] == "succeeded", created.text

    db = SessionLocal()
    try:
        run = db.scalars(
            select(AgentTaskRun)
            .where(AgentTaskRun.task_id == uuid.UUID(created.json()["task_id"]))
            .order_by(AgentTaskRun.started_at.desc(), AgentTaskRun.attempt.desc())
        ).first()
        assert run is not None, "the created task has no persisted run"
        memory = next(s for s in run.context_snapshot["sections"] if s["key"] == "memory")
        summary = memory["summary"]
        assert summary["total_available"] == 9
        assert len(summary["items"]) == retrieval_trace.MAX_CITED_ITEMS
        assert summary["not_included"] == 1
        assert summary["truncated"] is False
        if extra:
            assert summary["ranking_query"] == "通勤裤 配色"
            assert summary["items"][0]["title"].startswith("通勤裤 配色")
        assert run.prompt_text is not None
        memory_prompt = run.prompt_text.split("## memory", 1)[-1]
        assert "## knowledge" not in memory_prompt
        for cited in summary["items"]:
            assert cited["id"] in keep
            assert cited["title"] in run.prompt_text
    finally:
        db.close()


def test_citation_view_distinguishes_approved_durable_memory_from_working_memory() -> None:
    from app.db.session import SessionLocal
    from app.domains.ai_runtime.models import AgentTaskRun
    from app.domains.knowledge import memory

    client, h, ws, project, brand = _task_fixture()
    db = SessionLocal()
    try:
        memory.create(
            db,
            workspace_id=uuid.UUID(ws),
            user_id=None,
            memory_type="working",
            scope_type="project",
            scope_id=uuid.UUID(project),
            title="临时工作记忆",
            content="不应注入",
            expires_at=None,
        )
        approved = memory.create(
            db,
            workspace_id=uuid.UUID(ws),
            user_id=None,
            memory_type="brand",
            scope_type="brand",
            scope_id=uuid.UUID(brand),
            title="已批准品牌记忆",
            content="品牌不接受荧光色",
            expires_at=None,
        )
        memory.create(
            db,
            workspace_id=uuid.UUID(ws),
            user_id=None,
            memory_type="growth",
            scope_type="brand",
            scope_id=uuid.UUID(brand),
            title="待批准增长记忆",
            content="不应注入",
            expires_at=None,
        )
        memory.change_status(
            db,
            workspace_id=uuid.UUID(ws),
            memory_id=approved.id,
            user_id=None,
            approval_status="approved",
            expires_at=memory._now() + memory.timedelta(days=3),
        )
    finally:
        db.close()

    created = client.post(
        f"/api/v1/workspaces/{ws}/ai-tasks",
        json={"task_type": "knowledge_extraction", "project_id": project, "input": {"project_id": project, "brand_id": brand}},
        headers=h,
    )
    assert created.status_code == 202, created.text
    db = SessionLocal()
    try:
        run = db.scalars(
            select(AgentTaskRun)
            .where(AgentTaskRun.task_id == uuid.UUID(created.json()["task_id"]))
            .order_by(AgentTaskRun.started_at.desc(), AgentTaskRun.attempt.desc())
        ).first()
        memory_section = next(s for s in run.context_snapshot["sections"] if s["key"] == "memory")
        cited_items = memory_section["summary"]["items"]
        assert [item["title"] for item in cited_items] == ["已批准品牌记忆"]
        cited = cited_items[0]
        assert cited["category"] == "brand"
        assert cited["source_type"] == "memory"
        # Citation titles and counts are shared with the model; full bodies are only in
        # the provider input and deliberately not duplicated into context snapshots.
        assert run.prompt_text is not None
        assert "已批准品牌记忆" in run.prompt_text
        assert "待批准增长记忆" not in run.prompt_text
    finally:
        db.close()
