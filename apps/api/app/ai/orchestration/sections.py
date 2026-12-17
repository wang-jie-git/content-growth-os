"""Brand-scoped context section for the Context Builder.

Brand data must flow through the Context Builder (blueprint §12 / §27.10), not only
inside a free-form instruction string, so that every agent downstream gets the same
bounded, inspectable view of the approved Brand DNA.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import and_, or_, select, true
from sqlalchemy.orm import Session


def load_brand_section(db: Session, workspace_id: uuid.UUID, brand_id: uuid.UUID) -> dict[str, Any] | None:
    """Return the brand context payload, or None when the brand is not in this workspace."""
    from app.domains.brands.models import Brand
    from app.domains.brands.service import brand_context

    brand = db.get(Brand, brand_id)
    if brand is None or brand.workspace_id != workspace_id:
        return None
    return brand_context(db, brand)


def load_project_section(db: Session, workspace_id: uuid.UUID, project_id: uuid.UUID) -> dict[str, Any] | None:
    """Project setup + approved strategy + pillars, workspace-scoped."""
    from app.domains.projects.models import ContentProject
    from app.domains.projects.service import current_strategy, list_pillars, strategy_context

    project = db.get(ContentProject, project_id)
    if project is None or project.workspace_id != workspace_id:
        return None
    ctx = strategy_context(db, project)
    approved = current_strategy(db, project.id)
    pillars = list_pillars(db, workspace_id, project.id, limit=100)
    return {
        "project": ctx["project"],
        "approved_strategy": approved.strategy_json if approved else None,
        "approved_strategy_version": approved.version if approved else None,
        "pillars": [{"key": p.key, "name": p.name, "description": p.description, "objective": p.objective} for p in pillars],
        "prior_strategy": ctx["prior_strategy"],
        "research_available": ctx["research_available"],
        "research_note": ctx["research_note"],
    }


def load_schedule_section(
    db: Session,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID | None,
    *,
    horizon_days: int = 30,
    backlog_limit: int = 20,
) -> dict[str, Any]:
    """What is already on the calendar, and what is waiting for a slot.

    A planner without this section is guessing. Everything here is counted from the
    database; anything CGOS does not know (how many pieces a week the team can actually
    produce) is reported as ``unknown`` with a reason, never assumed.
    """
    from datetime import UTC, datetime, timedelta

    from app.domains.content.models import Content
    from app.domains.publishing.models import PublishingRecord

    now = datetime.now(UTC)
    end = now + timedelta(days=horizon_days)

    rows = db.execute(
        select(Content.id, Content.title, Content.planned_shoot_at, Content.planned_publish_at)
        .where(
            Content.workspace_id == workspace_id,
            (Content.project_id == project_id) if project_id else true(),
            or_(
                and_(Content.planned_publish_at.isnot(None), Content.planned_publish_at.between(now, end)),
                and_(Content.planned_shoot_at.isnot(None), Content.planned_shoot_at.between(now, end)),
            ),
        )
        .order_by(Content.planned_publish_at.asc().nullslast(), Content.planned_shoot_at.asc().nullslast())
        .limit(200)
    ).all()

    published = db.execute(
        select(PublishingRecord.published_at)
        .where(
            PublishingRecord.workspace_id == workspace_id,
            PublishingRecord.published_at.between(now - timedelta(days=horizon_days), now),
        )
        .limit(200)
    ).scalars().all()

    per_day: dict[str, dict[str, int]] = {}
    events: list[dict[str, Any]] = []
    for content_id, title, shoot_at, publish_at in rows:
        for kind, moment in (("shoot", shoot_at), ("publish_planned", publish_at)):
            if moment is None or not (now <= moment <= end):
                continue
            day = moment.date().isoformat()
            per_day.setdefault(day, {}).setdefault(kind, 0)
            per_day[day][kind] += 1
            events.append({"date": day, "kind": kind, "content_id": str(content_id), "title": title})

    unscheduled = db.execute(
        select(Content.id, Content.title, Content.status)
        .where(
            Content.workspace_id == workspace_id,
            (Content.project_id == project_id) if project_id else true(),
            Content.status.in_(("approved", "production_ready", "ready", "in_production")),
            Content.planned_publish_at.is_(None),
        )
        .order_by(Content.created_at.asc())
        .limit(backlog_limit)
    ).all()

    if project_id:
        approved_count = len(unscheduled)
        backlog_note = None
    else:
        approved_count = len(unscheduled)
        backlog_note = "未指定项目，积压按整个工作区统计"

    return {
        "horizon_days": horizon_days,
        "as_of": now.isoformat(),
        "scheduled_events": events[:100],
        "load_per_day": {day: counts for day, counts in sorted(per_day.items())},
        "published_last_n_days": len(published),
        "backlog": {
            "count": approved_count,
            "items": [{"content_id": str(i), "title": t, "status": s} for i, t, s in unscheduled],
            "note": backlog_note,
        },
        # Explicit unknowns. The prompt requires filling missing_information instead of
        # inventing a cadence the team never agreed to.
        "capacity": {
            "per_week": None,
            "source": "unset",
            "note": "工作区尚未登记每周产出能力；不得假设一个数字",
        },
    }
