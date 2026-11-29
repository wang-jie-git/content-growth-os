"""Explicit transition tables. MUST stay in sync with WORKFLOW.md."""

from __future__ import annotations

# --- AI task ---
TASK_QUEUED, TASK_RUNNING, TASK_SUCCEEDED = "queued", "running", "succeeded"
TASK_FAILED, TASK_CANCELLED = "failed", "cancelled"

TASK_TRANSITIONS: dict[str, set[str]] = {
    TASK_QUEUED: {TASK_RUNNING, TASK_CANCELLED},
    TASK_RUNNING: {TASK_SUCCEEDED, TASK_FAILED, TASK_CANCELLED},
    TASK_FAILED: {TASK_QUEUED},  # retry creates a new attempt record
    TASK_SUCCEEDED: set(),
    TASK_CANCELLED: set(),
}
TASK_TERMINAL = {TASK_SUCCEEDED, TASK_FAILED, TASK_CANCELLED}

# --- Content project (defined now, enforced in Phase 3) ---
PROJECT_TRANSITIONS: dict[str, set[str]] = {
    "planning": {"active", "archived"},
    "active": {"paused", "completed", "archived"},
    "paused": {"active", "archived"},
    "completed": {"archived"},
    "archived": set(),
}

# --- Topic (Phase 4) ---
TOPIC_TRANSITIONS: dict[str, set[str]] = {
    "idea": {"researched", "selected", "rejected", "archived"},
    "researched": {"selected", "rejected", "archived"},
    "selected": {"converted", "rejected", "archived"},
    "converted": set(),
    "rejected": set(),
    "archived": set(),
}

# --- Content (Phase 5+) ---
CONTENT_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"ready", "archived"},
    "ready": {"in_production", "draft", "archived"},
    "in_production": {"production_ready", "archived"},
    "production_ready": {"review", "archived"},
    "review": {"approved", "revision_requested", "archived"},
    "revision_requested": {"draft", "archived"},
    "approved": {"scheduled", "published", "review", "archived"},
    "scheduled": {"approved", "published", "archived"},
    "published": {"analyzed"},
    "analyzed": {"archived"},
    "archived": set(),
}
CONTENT_HISTORY_PROTECTED = {"published", "analyzed"}  # cannot be destructively deleted


def table_for(entity: str) -> dict[str, set[str]]:
    match entity:
        case "task":
            return TASK_TRANSITIONS
        case "project":
            return PROJECT_TRANSITIONS
        case "topic":
            return TOPIC_TRANSITIONS
        case "content":
            return CONTENT_TRANSITIONS
        case _:
            raise KeyError(f"unknown entity type: {entity}")
