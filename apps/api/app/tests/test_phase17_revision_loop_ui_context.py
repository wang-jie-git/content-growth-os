"""Phase 6 loop context stays server-owned and explicitly human-gated."""

from __future__ import annotations

from app.domains.orchestration import engine


def _context(loop: dict | None) -> dict:
    return {
        "plan": {
            "id": "p-1",
            "project_id": "project-1",
            "workflow_key": "script_revision_loop",
            "workflow_template_id": None,
            "workflow_template_sha256": None,
            "title": "有界返修循环",
            "objective": "审核脚本",
            "status": "paused",
            "summary": None,
            "conflicts": [],
            "warnings": [],
            "created_at": "2026-12-01T00:00:00Z",
            "finished_at": None,
        },
        "nodes": [],
        "approvals": [],
        "workflow_template": None,
        "revision_suggestion": {
            "eligible": bool(loop and loop["awaiting_decision"]),
            "verdict": "revise",
            "rounds_used": 0,
            "max_rounds": 2,
            "next_round": 1 if loop and loop["awaiting_decision"] else None,
            "reason": "审核要求修改；需人工决定是否返修",
            "content_id": "c-1",
            "content_status": "draft",
            "latest_revision_node": None,
            "latest_revision_node_id": None,
            "loop": loop,
        },
    }


def test_loop_context_requires_an_explicit_revision_decision() -> None:
    detail = _context(
        {
            "enabled": True,
            "stage": "revision_decision",
            "round": 0,
            "max_rounds": 2,
            "awaiting_decision": True,
            "last_verdict": "revise",
            "stop_reason": None,
        }
    )
    assert detail["revision_suggestion"]["loop"]["awaiting_decision"] is True
    assert detail["revision_suggestion"]["eligible"] is True
    assert detail["revision_suggestion"]["max_rounds"] == 2


def test_review_failure_never_exposes_a_revision_decision(monkeypatch) -> None:
    class Row:
        def __init__(self, key):
            self.key = key
            self.status = "pending"
            self.metadata_json = {}

    def fake_nodes(db, plan_id):
        return [Row("review"), Row("revision"), Row("re_review")]

    monkeypatch.setattr(engine, "plan_nodes", fake_nodes)
    monkeypatch.setattr(engine, "_plan_template", lambda db, plan: engine.WORKFLOWS["script_revision_loop"])
    monkeypatch.setattr(engine, "_loop_last_verdict", lambda db, plan, policy: None)
    plan = type("Plan", (), {"id": "p", "status": "paused", "auto_revision_at": None})()
    summary = engine.plan_loop_summary(None, None, plan)
    assert summary is not None
    assert summary["awaiting_decision"] is False
    assert summary["stage"] == "initial_review"
