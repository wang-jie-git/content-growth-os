"""State machine contract tests — every valid and invalid transition."""

from __future__ import annotations

import pytest

from app.workflows.definitions import (
    CONTENT_TRANSITIONS,
    PROJECT_TRANSITIONS,
    TASK_TRANSITIONS,
    TOPIC_TRANSITIONS,
)
from app.workflows.engine import can_transition

CASES = {
    "task": (
        TASK_TRANSITIONS,
        {
            ("queued", "running"),
            ("queued", "cancelled"),
            ("running", "succeeded"),
            ("running", "failed"),
            ("running", "cancelled"),
            ("failed", "queued"),
        },
    ),
    "project": (
        PROJECT_TRANSITIONS,
        {
            ("planning", "active"),
            ("planning", "archived"),
            ("active", "paused"),
            ("active", "completed"),
            ("active", "archived"),
            ("paused", "active"),
            ("paused", "archived"),
            ("completed", "archived"),
        },
    ),
    "topic": (
        TOPIC_TRANSITIONS,
        {
            ("idea", "researched"),
            ("idea", "selected"),
            ("idea", "rejected"),
            ("idea", "archived"),
            ("researched", "selected"),
            ("researched", "rejected"),
            ("researched", "archived"),
            ("selected", "converted"),
            ("selected", "rejected"),
            ("selected", "archived"),
        },
    ),
    "content": (
        CONTENT_TRANSITIONS,
        {
            ("draft", "ready"),
            ("ready", "in_production"),
            ("ready", "draft"),
            ("in_production", "production_ready"),
            ("production_ready", "review"),
            ("review", "approved"),
            ("review", "revision_requested"),
            ("revision_requested", "draft"),
            ("approved", "scheduled"),
            ("approved", "published"),
            ("approved", "review"),
            ("scheduled", "approved"),
            ("scheduled", "published"),
            ("published", "analyzed"),
            ("analyzed", "archived"),
            # WORKFLOW.md: any non-published/analyzed state may be archived
            *{
                (state, "archived")
                for state in (
                    "draft",
                    "ready",
                    "in_production",
                    "production_ready",
                    "review",
                    "revision_requested",
                    "approved",
                    "scheduled",
                )
            },
        },
    ),
}


@pytest.mark.parametrize("entity", list(CASES))
def test_valid_and_invalid_transitions(entity: str) -> None:
    table, valid = CASES[entity]
    states = list(table)
    for frm in states:
        for to in states:
            expected = (frm, to) in valid
            assert can_transition(entity, frm, to) is expected, f"{entity}: {frm}->{to}"


def test_published_history_cannot_jump_back() -> None:
    assert not can_transition("content", "published", "draft")
    assert not can_transition("content", "analyzed", "draft")
    assert not can_transition("content", "approved", "analyzed")


def test_unknown_entity_raises() -> None:
    with pytest.raises(KeyError):
        can_transition("banana", "a", "b")
